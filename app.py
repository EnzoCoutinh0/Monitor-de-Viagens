import os
import re
import secrets
from datetime import date, datetime, timedelta
from functools import wraps
from urllib.parse import urlparse

import requests
from flask import (Flask, flash, g, has_request_context, jsonify, redirect, render_template, request,
                   session, url_for)
from flask_wtf.csrf import CSRFError
from itsdangerous import BadSignature, URLSafeSerializer
from sqlalchemy import desc, or_
from sqlalchemy.exc import IntegrityError

from config import Config
from extensions import csrf, db, limiter
from models import (AlertaEnviado, BudgetItem, BudgetOrder, FavoritePlace, GrupoItem, GrupoMembro, PriceAlert,
                    Roteiro, RoteiroItem, RoteiroMembro, Trip, User, ViagemGrupo)
from services.catalogo import buscar_cidades, pacotes_base, pacotes_para_orcamento, resultado_demo
from services.destinations import DESTINATIONS
from services.email import (EmailError, email_alerta_preco, email_configurado, email_convite_roteiro, email_teste,
                            enviar_email)
from services.travel import geocode, normalize_text, search_trip

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)
csrf.init_app(app)
limiter.init_app(app)
share_serializer = URLSafeSerializer(app.config["SECRET_KEY"], salt="travel-monitor-roteiro")

with app.app_context():
    db.create_all()

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
PHONE_RE = re.compile(r"^[0-9+() .-]{8,25}$")
HORA_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
SENHA_MIN, SENHA_MAX = 15, 128
MAX_PRECO = 10_000_000


# ---------------------------------------------------------------- utilidades

def normalize_phone(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


def user_id() -> int:
    return int(session["user_id"])


def current_user():
    if "user" not in g:
        uid = session.get("user_id")
        g.user = db.session.get(User, uid) if uid else None
    return g.user


def body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def text(data: dict, key: str, limit: int, default: str = "") -> str:
    return str(data.get(key) or default).strip()[:limit]


def as_float(value, minimum=None, maximum=None):
    """Converte para float aceitando vírgula. Retorna None se for inválido."""
    if value is None or value == "":
        return None
    try:
        n = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    if n != n or (minimum is not None and n < minimum) or (maximum is not None and n > maximum):
        return None
    return n


def parse_date(value):
    try:
        return datetime.strptime(str(value or ""), "%Y-%m-%d").date()
    except ValueError:
        return None


def safe_next(target):
    """Só aceita redirecionamentos internos (evita open redirect)."""
    if not target or not isinstance(target, str):
        return None
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return None
    return target


def link_externo(endpoint: str, **values) -> str:
    """URL completa. Dentro de uma requisição usa o endereço acessado; fora dela
    (comando agendado), usa APP_URL do .env."""
    if has_request_context():
        return url_for(endpoint, _external=True, **values)
    base = os.getenv("APP_URL", "http://localhost:5000").rstrip("/")
    with app.test_request_context(base_url=base):
        return url_for(endpoint, _external=True, **values)


def api_error(message: str, status: int = 400):
    return jsonify(error=message), status


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            session.clear()
            if request.path.startswith("/api/"):
                return api_error("Sua sessão expirou. Entre novamente.", 401)
            return redirect(url_for("login", next=request.full_path.rstrip("?")))
        return fn(*args, **kwargs)
    return wrapper


@app.context_processor
def inject_user():
    return {"usuario": current_user() if session.get("user_id") else None}


@app.template_filter("brl")
def brl(value):
    n = float(value or 0)
    return "R$ " + f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' https://unpkg.com; "
        "style-src 'self' https://unpkg.com; "
        "img-src 'self' data: https://unpkg.com https://tile.openstreetmap.org https://*.tile.openstreetmap.org; "
        "connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    if not request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


# ---------------------------------------------------------------- autenticação

@app.get("/")
def login():
    if current_user():
        return redirect(safe_next(request.args.get("next")) or url_for("dashboard"))
    return render_template("login.html", next=safe_next(request.args.get("next")) or "")


@app.post("/login")
@limiter.limit("8 per minute")
def autenticar():
    identificador = (request.form.get("identificador") or "").strip()
    senha = request.form.get("senha", "")
    destino = safe_next(request.form.get("next"))

    user = None
    if len(identificador) <= 180 and len(senha) <= SENHA_MAX:
        if EMAIL_RE.match(identificador.lower()):
            user = User.query.filter_by(email=identificador.lower()).first()
        else:
            telefone = normalize_phone(identificador)
            if telefone:
                user = User.query.filter(or_(User.telefone == telefone, User.telefone == identificador)).first()
                if not user:  # contas antigas que salvavam o telefone com máscara
                    user = next((u for u in User.query.all() if normalize_phone(u.telefone) == telefone), None)

    if not user or not user.check_password(senha):
        flash("E-mail/telefone ou senha inválidos.", "error")
        return redirect(url_for("login", next=destino) if destino else url_for("login"))

    db.session.commit()  # salva o hash atualizado, se o argon2 pediu rehash
    session.clear()
    session.permanent = True
    session["user_id"] = user.id
    return redirect(destino or url_for("dashboard"))


@app.route("/cadastro", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def cadastro():
    destino = safe_next(request.values.get("next")) or ""
    form = {"nome": "", "email": request.args.get("email", "")[:180], "telefone": ""}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in form}
        form["email"] = form["email"].lower()
        telefone = normalize_phone(form["telefone"])
        senha = request.form.get("senha", "")

        erro = None
        if not form["nome"] or len(form["nome"]) > 120:
            erro = "Informe seu nome."
        elif not EMAIL_RE.match(form["email"]) or len(form["email"]) > 180:
            erro = "Informe um e-mail válido."
        elif not PHONE_RE.match(form["telefone"]) or not 10 <= len(telefone) <= 15:
            erro = "Informe um telefone válido, com DDD."
        elif not SENHA_MIN <= len(senha) <= SENHA_MAX:
            erro = f"A senha precisa ter de {SENHA_MIN} a {SENHA_MAX} caracteres. Uma frase curta funciona bem."
        elif senha != request.form.get("confirmar_senha", ""):
            erro = "As senhas não conferem."
        elif User.query.filter_by(email=form["email"]).first():
            erro = "Este e-mail já está cadastrado."
        elif User.query.filter_by(telefone=telefone).first():
            erro = "Este telefone já está cadastrado."

        if erro:
            flash(erro, "error")
        else:
            user = User(nome=form["nome"], email=form["email"], telefone=telefone)
            user.set_password(senha)
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("Este e-mail ou telefone já está cadastrado.", "error")
            else:
                flash("Conta criada! Agora é só entrar.", "success")
                return redirect(url_for("login", next=destino) if destino else url_for("login"))
    return render_template("cadastro.html", form=form, senha_min=SENHA_MIN, next=destino)


@app.post("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------- páginas

@app.get("/dashboard")
@login_required
def dashboard():
    recentes, vistas = [], set()
    for v in Trip.query.filter_by(usuario_id=user_id()).order_by(desc(Trip.criada_em)).limit(60).all():
        chave = (v.origem.lower(), v.destino.lower(), v.data_ida)
        if chave not in vistas:  # a mesma pesquisa aparece uma vez só
            vistas.add(chave)
            recentes.append(v)
    return render_template("dashboard.html", viagens=recentes[:9])


@app.get("/destinos")
@login_required
def destinos_page():
    favoritos = {x.nome for x in FavoritePlace.query.filter_by(usuario_id=user_id(), lista="favorito", tipo="destino")}
    return render_template("destinos.html", destinos=DESTINATIONS, favorite_destinations=favoritos)


@app.get("/roteiro")
@login_required
def roteiro_page():
    return render_template("roteiro.html")


@app.get("/roteiro-compartilhado")
@login_required
def roteiro_compartilhado_page():
    return render_template("compartilhado.html")


@app.get("/grupo")
@login_required
def grupo_page():
    return render_template("grupo.html")


@app.get("/orcamento")
@login_required
def orcamento_page():
    return render_template("orcamento.html")


@app.get("/clima")
@login_required
def clima_page():
    return render_template("clima.html")


@app.get("/perfil")
@login_required
def perfil():
    uid = user_id()
    return render_template(
        "perfil.html",
        user=current_user(),
        trips=Trip.query.filter_by(usuario_id=uid).order_by(desc(Trip.data_ida)).limit(50).all(),
        favorites=FavoritePlace.query.filter_by(usuario_id=uid, lista="favorito").order_by(desc(FavoritePlace.criado_em)).all(),
        wishlist=FavoritePlace.query.filter_by(usuario_id=uid, lista="visitar").order_by(desc(FavoritePlace.criado_em)).all(),
        alerts=PriceAlert.query.filter_by(usuario_id=uid).order_by(desc(PriceAlert.criado_em)).all(),
        orders=BudgetOrder.query.filter_by(usuario_id=uid).order_by(desc(BudgetOrder.criado_em)).limit(30).all(),
        today=date.today(),
        email_ativo=email_configurado(),
    )


# ---------------------------------------------------------------- pesquisa

@app.get("/api/cidades")
@limiter.limit("60 per minute")
def cidades():
    return jsonify(buscar_cidades(request.args.get("q", "")[:60]))


@app.post("/api/viagens/pesquisar")
@login_required
@limiter.limit("15 per minute")
def pesquisar():
    data = body()
    origem, destino = text(data, "origem", 180), text(data, "destino", 180)
    data_ida = parse_date(data.get("data_ida"))
    if not origem or not destino or not data.get("data_ida"):
        return api_error("Informe origem, destino e data.")
    if not data_ida:
        return api_error("Data inválida.")
    if data_ida < date.today():
        return api_error("A data da viagem não pode estar no passado.")
    try:
        noites = max(1, min(int(data.get("noites") or 1), 30))
    except (TypeError, ValueError):
        return api_error("Número de noites inválido.")

    try:
        if data.get("demo"):
            result = resultado_demo(origem, destino, data_ida, noites)
        else:
            result = search_trip(origem, destino, data_ida, noites)
    except ValueError as exc:
        return api_error(str(exc))
    except Exception:
        app.logger.exception("Falha na pesquisa")
        return api_error("Não foi possível concluir a pesquisa agora. Tente novamente.", 502)

    try:
        trip = Trip(usuario_id=user_id(), origem=origem, destino=destino, data_ida=data_ida)
        db.session.add(trip)
        db.session.commit()
        result["trip_id"] = trip.id
    except Exception:
        db.session.rollback()
        app.logger.exception("Falha ao salvar histórico")
        result["trip_id"] = None
    result.update(origem=origem, data_ida=data_ida.isoformat(), noites=noites)
    return jsonify(result)


@app.get("/api/destinos")
@login_required
def destinos_api():
    q = normalize_text(request.args.get("q", "").strip())
    regiao = request.args.get("regiao", "").strip().lower()
    rows = DESTINATIONS
    if q:
        rows = [x for x in rows if q in normalize_text(x["cidade"]) or q in normalize_text(x["pais"])
                or any(q in normalize_text(p) for p in x["pontos"])]
    if regiao:
        rows = [x for x in rows if x["regiao"].lower() == regiao]
    return jsonify(destinos=rows)


# ---------------------------------------------------------------- clima

@app.get("/api/clima")
@login_required
@limiter.limit("30 per minute")
def weather():
    destino = str(request.args.get("destino") or "").strip()[:180]
    inicio = parse_date(request.args.get("data"))
    if not destino or not request.args.get("data"):
        return api_error("Informe o destino e a data.")
    if not inicio:
        return api_error("Data inválida.")
    hoje = date.today()
    limite = hoje + timedelta(days=15)  # o Open-Meteo prevê até 16 dias (hoje + 15)
    if inicio < hoje or inicio > limite:
        return api_error(f"A previsão vai até {limite.strftime('%d/%m/%Y')}. Escolha uma data entre hoje e esse dia.")
    geo = geocode(destino)
    if not geo:
        return api_error("Não encontramos esse destino. Tente incluir o estado ou o país.", 404)

    fim = min(inicio + timedelta(days=6), limite)
    try:
        r = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": geo["lat"], "longitude": geo["lon"], "timezone": "auto",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum",
                "start_date": inicio.isoformat(), "end_date": fim.isoformat(),
            },
            timeout=6,
        )
        r.raise_for_status()
        daily = r.json().get("daily") or {}
    except (requests.RequestException, ValueError):
        app.logger.exception("Falha no Open-Meteo")
        return api_error("A previsão do tempo não está disponível agora. Tente de novo em instantes.", 502)

    def col(name, i):
        values = daily.get(name) or []
        return values[i] if i < len(values) else None

    previsao = [
        {"data": day, "max": col("temperature_2m_max", i), "min": col("temperature_2m_min", i),
         "chuva": col("precipitation_probability_max", i), "chuva_mm": col("precipitation_sum", i),
         "codigo": col("weather_code", i)}
        for i, day in enumerate(daily.get("time") or [])
    ]
    return jsonify(destino=geo["display_name"], previsao=previsao)


# ---------------------------------------------------------------- orçamento e carrinho

def serialize_cart(uid):
    items = BudgetItem.query.filter_by(usuario_id=uid).order_by(BudgetItem.id.desc()).all()
    rows = [{"id": x.id, "categoria": x.categoria, "nome": x.nome, "quantidade": x.quantidade,
             "preco_unitario": x.preco_unitario, "total": x.total, "origem": x.origem} for x in items]
    return rows, round(sum(x["total"] for x in rows), 2)


@app.get("/api/carrinho")
@login_required
def cart_get():
    items, total = serialize_cart(user_id())
    return jsonify(items=items, total=total)


@app.post("/api/carrinho")
@login_required
def cart_add():
    data = body()
    nome = text(data, "nome", 220)
    categoria = text(data, "categoria", 40, "outro")
    preco = as_float(data.get("preco_unitario"), 0, MAX_PRECO)
    try:
        qtd = max(1, min(int(data.get("quantidade") or 1), 20))
    except (TypeError, ValueError):
        qtd = None
    if not nome or preco is None or qtd is None:
        return api_error("Item inválido.")
    db.session.add(BudgetItem(usuario_id=user_id(), categoria=categoria, nome=nome, quantidade=qtd,
                              preco_unitario=preco, total=round(preco * qtd, 2), origem=text(data, "origem", 40, "simulado")))
    db.session.commit()
    items, total = serialize_cart(user_id())
    return jsonify(items=items, total=total)


@app.delete("/api/carrinho/<int:item_id>")
@login_required
def cart_delete(item_id):
    item = BudgetItem.query.filter_by(id=item_id, usuario_id=user_id()).first()
    if not item:
        return api_error("Item não encontrado.", 404)
    db.session.delete(item)
    db.session.commit()
    return cart_get()


@app.post("/api/carrinho/finalizar")
@login_required
def cart_checkout():
    items, total = serialize_cart(user_id())
    if not items:
        return api_error("O carrinho está vazio.")
    order = BudgetOrder(usuario_id=user_id(), total=total, status="planejamento")
    db.session.add(order)
    db.session.commit()
    return jsonify(id=order.id, total=total, status=order.status)


@app.get("/api/orcamento/destinos")
@login_required
def budget_destinations():
    orcamento = as_float(request.args.get("orcamento", 0), 0, MAX_PRECO)
    try:
        noites = max(1, min(int(request.args.get("noites", 4)), 15))
        pessoas = max(1, min(int(request.args.get("pessoas", 1)), 10))
    except (TypeError, ValueError):
        return api_error("Parâmetros inválidos.")
    if orcamento is None:
        return api_error("Orçamento inválido.")
    return jsonify(packages=pacotes_para_orcamento(orcamento, noites, pessoas), simulado=True)


@app.get("/api/pacotes")
@login_required
def pacotes():
    return jsonify(packages=pacotes_base(), simulado=True)


# ---------------------------------------------------------------- favoritos e alertas

def _fav_json(x):
    return {"id": x.id, "nome": x.nome, "cidade": x.cidade, "tipo": x.tipo, "lista": x.lista,
            "latitude": x.latitude, "longitude": x.longitude}


@app.get("/api/favoritos")
@login_required
def favorite_list():
    items = FavoritePlace.query.filter_by(usuario_id=user_id()).order_by(desc(FavoritePlace.criado_em)).all()
    return jsonify(items=[_fav_json(x) for x in items])


@app.post("/api/favoritos")
@login_required
def favorite_add():
    data = body()
    nome, lista = text(data, "nome", 180), text(data, "lista", 20, "favorito")
    if not nome or lista not in {"favorito", "visitar"}:
        return api_error("Lugar inválido.")
    existente = FavoritePlace.query.filter_by(usuario_id=user_id(), nome=nome, lista=lista).first()
    if existente:
        return jsonify(id=existente.id, ja_existia=True)
    item = FavoritePlace(usuario_id=user_id(), nome=nome, cidade=text(data, "cidade", 180), lista=lista,
                         tipo=text(data, "tipo", 60, "lugar"),
                         latitude=as_float(data.get("latitude"), -90, 90),
                         longitude=as_float(data.get("longitude"), -180, 180))
    db.session.add(item)
    db.session.commit()
    return jsonify(id=item.id)


@app.post("/api/favoritos/destino")
@login_required
def favorite_destination_toggle():
    data = body()
    cidade, uf = text(data, "cidade", 180), text(data, "uf", 10)
    if not cidade:
        return api_error("Destino inválido.")
    item = FavoritePlace.query.filter_by(usuario_id=user_id(), nome=cidade, lista="favorito", tipo="destino").first()
    if item:
        db.session.delete(item)
        db.session.commit()
        return jsonify(favorited=False)
    pais = text(data, "pais", 180)
    item = FavoritePlace(usuario_id=user_id(), nome=cidade, tipo="destino", lista="favorito",
                         cidade=f"{cidade}, {uf}" if uf else (f"{cidade}, {pais}" if pais and pais != "Brasil" else cidade))
    db.session.add(item)
    db.session.commit()
    return jsonify(id=item.id, favorited=True)


@app.delete("/api/favoritos/<int:item_id>")
@login_required
def favorite_delete(item_id):
    item = FavoritePlace.query.filter_by(id=item_id, usuario_id=user_id()).first()
    if not item:
        return api_error("Lugar não encontrado.", 404)
    db.session.delete(item)
    db.session.commit()
    return jsonify(ok=True)


@app.post("/api/alertas")
@login_required
def alert_add():
    data = body()
    destino = text(data, "destino", 180)
    alvo = as_float(data.get("preco_alvo"), 1, MAX_PRECO)
    if not destino or alvo is None:
        return api_error("Informe o destino e um preço máximo válido.")
    item = PriceAlert(usuario_id=user_id(), destino=destino, preco_alvo=alvo)
    db.session.add(item)
    db.session.commit()
    envio = enviar_alertas(user_id())
    return jsonify(id=item.id, emails_enviados=envio["enviados"], email_ativo=email_configurado(),
                   erro_email=envio["erros"][0].split(": ", 1)[-1] if envio["erros"] else None)


@app.delete("/api/alertas/<int:item_id>")
@login_required
def alert_delete(item_id):
    item = PriceAlert.query.filter_by(id=item_id, usuario_id=user_id()).first()
    if not item:
        return api_error("Alerta não encontrado.", 404)
    db.session.delete(item)
    db.session.commit()
    return jsonify(ok=True)


def alertas_atingidos(alertas) -> list:
    hits = []
    pacotes = pacotes_base()
    for a in alertas:
        termo = normalize_text(a.destino.split(",")[0]).strip()
        for p in pacotes:
            if termo and termo in normalize_text(p["destino"]) and p["total"] <= a.preco_alvo:
                hits.append({"alerta": a, "destino": p["destino"], "preco": p["total"], "alvo": a.preco_alvo,
                             "destaque": p["destaque"]})
    return hits


def enviar_alertas(usuario_id=None) -> dict:
    """Envia por e-mail os alertas atingidos que ainda não foram avisados.
    Usado ao criar um alerta e pelo comando agendado `flask --app app alertas`."""
    resultado = {"enviados": 0, "erros": []}
    if not email_configurado():
        return resultado
    consulta = PriceAlert.query.filter_by(ativo=True)
    if usuario_id:
        consulta = consulta.filter_by(usuario_id=usuario_id)
    por_usuario = {}
    for hit in alertas_atingidos(consulta.all()):
        if not AlertaEnviado.query.filter_by(alerta_id=hit["alerta"].id, destino=hit["destino"]).first():
            por_usuario.setdefault(hit["alerta"].usuario_id, []).append(hit)
    for uid, hits in por_usuario.items():
        user = db.session.get(User, uid)
        assunto, html, texto = email_alerta_preco(user.nome, hits, link_externo("perfil"))
        try:
            enviar_email(user.email, assunto, html, texto)
        except EmailError as exc:
            resultado["erros"].append(f"{user.email}: {exc}")
            continue
        for h in hits:
            db.session.add(AlertaEnviado(alerta_id=h["alerta"].id, destino=h["destino"], preco=h["preco"]))
        db.session.commit()
        resultado["enviados"] += len(hits)
    return resultado


@app.get("/api/alertas/verificar")
@login_required
def alert_check():
    alertas = PriceAlert.query.filter_by(usuario_id=user_id(), ativo=True).all()
    hits = [{k: v for k, v in h.items() if k != "alerta"} for h in alertas_atingidos(alertas)]
    return jsonify(hits=hits, email_ativo=email_configurado())


@app.post("/api/email/teste")
@login_required
@limiter.limit("3 per minute")
def email_test():
    user = current_user()
    try:
        enviar_email(user.email, *email_teste(user.nome))
    except EmailError as exc:
        return api_error(str(exc), 503 if not email_configurado() else 502)
    return jsonify(ok=True, para=user.email)


# ---------------------------------------------------------------- roteiros

def _roteiro_json(r, papel):
    return {"id": r.id, "destino": r.destino, "data_inicio": r.data_inicio.isoformat(), "dias": r.dias, "papel": papel}


def roteiro_access(roteiro_id):
    r = db.session.get(Roteiro, roteiro_id)
    if not r:
        return None, None
    if r.usuario_id == user_id():
        return r, "owner"
    if RoteiroMembro.query.filter_by(roteiro_id=r.id, usuario_id=user_id()).first():
        return r, "membro"
    return None, None


def roteiro_do_dono(roteiro_id):
    return Roteiro.query.filter_by(id=roteiro_id, usuario_id=user_id()).first()


@app.get("/api/roteiros")
@login_required
def roteiro_list():
    uid = user_id()
    proprios = Roteiro.query.filter_by(usuario_id=uid).all()
    participando = Roteiro.query.join(RoteiroMembro).filter(RoteiroMembro.usuario_id == uid).all()
    rows = {x.id: x for x in proprios + participando}
    ordenados = sorted(rows.values(), key=lambda z: z.criado_em, reverse=True)
    return jsonify(roteiros=[_roteiro_json(x, "owner" if x.usuario_id == uid else "membro") for x in ordenados])


@app.post("/api/roteiros")
@login_required
def roteiro_create():
    data = body()
    destino = text(data, "destino", 180)
    inicio = parse_date(data.get("data_inicio"))
    try:
        dias = int(data.get("dias"))
    except (TypeError, ValueError):
        dias = 0
    if not destino or not inicio:
        return api_error("Informe o destino e a data de início.")
    if not 1 <= dias <= 60:
        return api_error("A viagem deve ter entre 1 e 60 dias.")
    if inicio < date.today():
        return api_error("A data de início não pode estar no passado.")
    r = Roteiro(usuario_id=user_id(), destino=destino, data_inicio=inicio, dias=dias)
    db.session.add(r)
    db.session.commit()
    return jsonify(id=r.id)


@app.get("/api/roteiros/<int:roteiro_id>")
@login_required
def roteiro_detail(roteiro_id):
    r, papel = roteiro_access(roteiro_id)
    if not r:
        return api_error("Roteiro não encontrado ou sem acesso.", 404)
    itens = RoteiroItem.query.filter_by(roteiro_id=r.id).order_by(RoteiroItem.dia, RoteiroItem.horario_inicio).all()
    return jsonify(roteiro=_roteiro_json(r, papel), itens=[
        {"id": x.id, "dia": x.dia, "horario_inicio": x.horario_inicio, "horario_fim": x.horario_fim, "titulo": x.titulo,
         "tipo": x.tipo, "notas": x.notas, "latitude": x.latitude, "longitude": x.longitude} for x in itens])


@app.post("/api/roteiros/<int:roteiro_id>/itens")
@login_required
@limiter.limit("40 per minute")
def roteiro_item_add(roteiro_id):
    r, _ = roteiro_access(roteiro_id)
    if not r:
        return api_error("Roteiro não encontrado ou sem acesso.", 404)
    data = body()
    try:
        dia = int(data.get("dia"))
    except (TypeError, ValueError):
        dia = 0
    inicio, fim, titulo = text(data, "horario_inicio", 5), text(data, "horario_fim", 5), text(data, "titulo", 180)
    if not titulo:
        return api_error("Informe a atividade.")
    if not 1 <= dia <= r.dias:
        return api_error("Dia inválido para esse roteiro.")
    if not HORA_RE.match(inicio) or not HORA_RE.match(fim):
        return api_error("Informe os horários no formato HH:MM.")
    if inicio >= fim:
        return api_error("O horário final deve ser depois do inicial.")

    lat = as_float(data.get("latitude"), -90, 90)
    lon = as_float(data.get("longitude"), -180, 180)
    if lat is None or lon is None:
        lat = lon = None
        geo = geocode(f"{titulo}, {r.destino}")
        if geo:
            lat, lon = geo["lat"], geo["lon"]
    item = RoteiroItem(roteiro_id=r.id, dia=dia, horario_inicio=inicio, horario_fim=fim, titulo=titulo,
                       tipo=text(data, "tipo", 50, "atividade"), latitude=lat, longitude=lon, notas=text(data, "notas", 500))
    db.session.add(item)
    db.session.commit()
    return jsonify(id=item.id, latitude=lat, longitude=lon)


@app.delete("/api/roteiros/<int:roteiro_id>/itens/<int:item_id>")
@login_required
def roteiro_item_delete(roteiro_id, item_id):
    r, _ = roteiro_access(roteiro_id)  # dono e colaboradores podem retirar atividades
    item = RoteiroItem.query.filter_by(id=item_id, roteiro_id=roteiro_id).first() if r else None
    if not item:
        return api_error("Atividade não encontrada.", 404)
    db.session.delete(item)
    db.session.commit()
    return jsonify(ok=True)


@app.delete("/api/roteiros/<int:roteiro_id>")
@login_required
def roteiro_delete(roteiro_id):
    r = roteiro_do_dono(roteiro_id)
    if not r:
        return api_error("Roteiro não encontrado ou você não é o proprietário.", 404)
    db.session.delete(r)
    db.session.commit()
    return jsonify(ok=True)


@app.post("/api/roteiros/<int:roteiro_id>/compartilhar")
@login_required
def roteiro_share(roteiro_id):
    r = roteiro_do_dono(roteiro_id)
    if not r:
        return api_error("Apenas o proprietário pode compartilhar este roteiro.", 403)
    token = share_serializer.dumps({"id": r.id})
    return jsonify(link=url_for("shared_route_public", token=token, _external=True))


@app.get("/api/roteiros/<int:roteiro_id>/membros")
@login_required
def roteiro_members(roteiro_id):
    r, papel = roteiro_access(roteiro_id)
    if not r:
        return api_error("Roteiro não encontrado ou sem acesso.", 404)
    dono = db.session.get(User, r.usuario_id)
    membros = [{"id": dono.id, "nome": dono.nome, "email": dono.email, "papel": "owner"}]
    membros += [{"id": m.usuario_id, "nome": m.usuario.nome, "email": m.usuario.email, "papel": "membro"}
                for m in RoteiroMembro.query.filter_by(roteiro_id=r.id).all()]
    return jsonify(membros=membros, papel=papel)


@app.post("/api/roteiros/<int:roteiro_id>/membros")
@login_required
def roteiro_member_add(roteiro_id):
    r = roteiro_do_dono(roteiro_id)
    if not r:
        return api_error("Apenas o proprietário pode adicionar pessoas.", 403)
    email = text(body(), "email", 180).lower()
    if not EMAIL_RE.match(email):
        return api_error("Informe um e-mail válido.")
    alvo = User.query.filter_by(email=email).first()
    if not alvo:
        return api_error("Essa pessoa ainda não tem conta. Envie o link de convite para ela.", 404)
    if alvo.id == r.usuario_id:
        return api_error("Você já é o dono do roteiro.")
    if RoteiroMembro.query.filter_by(roteiro_id=r.id, usuario_id=alvo.id).first():
        return api_error("Essa pessoa já está no roteiro.", 409)
    db.session.add(RoteiroMembro(roteiro_id=r.id, usuario_id=alvo.id, papel="membro"))
    db.session.commit()
    return jsonify(ok=True, membro={"id": alvo.id, "nome": alvo.nome, "email": alvo.email})


@app.post("/api/roteiros/<int:roteiro_id>/convidar")
@login_required
@limiter.limit("20 per hour")
def roteiro_invite(roteiro_id):
    """Convida qualquer e-mail. Quem já tem conta entra no roteiro na hora;
    quem não tem recebe o link, cria a conta e cai direto no roteiro."""
    r = roteiro_do_dono(roteiro_id)
    if not r:
        return api_error("Apenas o proprietário pode convidar pessoas.", 403)
    email = text(body(), "email", 180).lower()
    if not EMAIL_RE.match(email):
        return api_error("Informe um e-mail válido.")
    dono = current_user()
    if email == dono.email:
        return api_error("Esse é o seu próprio e-mail.")

    alvo = User.query.filter_by(email=email).first()
    adicionado = False
    if alvo and not RoteiroMembro.query.filter_by(roteiro_id=r.id, usuario_id=alvo.id).first():
        db.session.add(RoteiroMembro(roteiro_id=r.id, usuario_id=alvo.id, papel="membro"))
        db.session.commit()
        adicionado = True

    token = share_serializer.dumps({"id": r.id})
    link = link_externo("shared_route_public", token=token)
    if not alvo:  # leva direto ao cadastro, já com o e-mail preenchido
        link = link_externo("cadastro", email=email, next=url_for("shared_route_public", token=token))

    enviado, erro = False, None
    if email_configurado():
        assunto, html, texto = email_convite_roteiro(dono.nome, r.destino, r.data_inicio.strftime("%d/%m/%Y"), r.dias,
                                                     link, ja_tem_conta=bool(alvo))
        try:
            enviar_email(email, assunto, html, texto)
            enviado = True
        except EmailError as exc:
            erro = str(exc)
    return jsonify(ok=True, enviado=enviado, erro_email=erro, email_ativo=email_configurado(),
                   tem_conta=bool(alvo), adicionado=adicionado, link=link)


@app.delete("/api/roteiros/<int:roteiro_id>/membros/<int:membro_id>")
@login_required
def roteiro_member_delete(roteiro_id, membro_id):
    r = roteiro_do_dono(roteiro_id)
    if not r:
        return api_error("Apenas o proprietário pode remover pessoas.", 403)
    m = RoteiroMembro.query.filter_by(roteiro_id=r.id, usuario_id=membro_id).first()
    if not m:
        return api_error("Pessoa não encontrada no roteiro.", 404)
    db.session.delete(m)
    db.session.commit()
    return jsonify(ok=True)


@app.get("/roteiro-compartilhado/<token>")
def shared_route_public(token):
    try:
        payload = share_serializer.loads(token)
        r = db.session.get(Roteiro, int(payload.get("id", 0)))
    except (BadSignature, TypeError, ValueError, AttributeError):
        r = None
    if not r:
        return render_template("erro.html", titulo="Convite inválido",
                               mensagem="Esse link de roteiro não existe mais ou foi digitado errado."), 404
    if not current_user():
        flash("Entre na sua conta para abrir o roteiro compartilhado.", "success")
        return redirect(url_for("login", next=url_for("shared_route_public", token=token)))
    if r.usuario_id != user_id() and not RoteiroMembro.query.filter_by(roteiro_id=r.id, usuario_id=user_id()).first():
        db.session.add(RoteiroMembro(roteiro_id=r.id, usuario_id=user_id(), papel="membro"))
        db.session.commit()
    return redirect(url_for("roteiro_compartilhado_page", abrir=r.id))


# ---------------------------------------------------------------- viagens em grupo

def grupo_access(gid):
    g_ = db.session.get(ViagemGrupo, gid)
    if not g_:
        return None, None
    if g_.usuario_id == user_id():
        return g_, "owner"
    if GrupoMembro.query.filter_by(grupo_id=gid, usuario_id=user_id()).first():
        return g_, "membro"
    return None, None


@app.get("/api/grupos")
@login_required
def grupo_list():
    uid = user_id()
    proprios = ViagemGrupo.query.filter_by(usuario_id=uid).all()
    participando = ViagemGrupo.query.join(GrupoMembro).filter(GrupoMembro.usuario_id == uid).all()
    rows = sorted({x.id: x for x in proprios + participando}.values(), key=lambda z: z.criado_em, reverse=True)
    return jsonify(grupos=[{"id": x.id, "nome": x.nome, "destino": x.destino, "dias": x.dias,
                            "data_inicio": x.data_inicio.isoformat() if x.data_inicio else None,
                            "papel": "owner" if x.usuario_id == uid else "membro"} for x in rows])


@app.post("/api/grupos")
@login_required
def grupo_create():
    data = body()
    nome, destino = text(data, "nome", 180), text(data, "destino", 180)
    inicio = parse_date(data.get("data_inicio")) if data.get("data_inicio") else None
    try:
        dias = max(1, min(int(data.get("dias") or 1), 60))
    except (TypeError, ValueError):
        return api_error("Quantidade de dias inválida.")
    if data.get("data_inicio") and not inicio:
        return api_error("Data de início inválida.")
    if not nome or not destino:
        return api_error("Informe o nome da viagem e o destino.")
    grupo = ViagemGrupo(usuario_id=user_id(), nome=nome, destino=destino, data_inicio=inicio, dias=dias,
                        descricao=text(data, "descricao", 500), token=secrets.token_urlsafe(32))
    db.session.add(grupo)
    db.session.flush()
    db.session.add(GrupoMembro(grupo_id=grupo.id, usuario_id=user_id(), papel="owner"))
    db.session.commit()
    return jsonify(id=grupo.id)


@app.get("/api/grupos/<int:gid>")
@login_required
def grupo_detail(gid):
    grupo, papel = grupo_access(gid)
    if not grupo:
        return api_error("Viagem em grupo não encontrada ou sem acesso.", 404)
    dono = db.session.get(User, grupo.usuario_id)
    membros = [{"id": dono.id, "nome": dono.nome, "email": dono.email, "papel": "owner"}]
    membros += [{"id": m.usuario_id, "nome": m.usuario.nome, "email": m.usuario.email, "papel": "membro"}
                for m in grupo.membros if m.usuario_id != grupo.usuario_id]
    itens = [{"id": i.id, "categoria": i.categoria, "nome": i.nome, "quantidade": i.quantidade, "preco": i.preco,
              "autor": i.usuario.nome, "pode_remover": papel == "owner" or i.usuario_id == user_id()}
             for i in sorted(grupo.itens, key=lambda x: x.id, reverse=True)]
    total = round(sum(i["preco"] * i["quantidade"] for i in itens), 2)
    return jsonify(
        grupo={"id": grupo.id, "nome": grupo.nome, "destino": grupo.destino, "dias": grupo.dias,
               "data_inicio": grupo.data_inicio.isoformat() if grupo.data_inicio else None,
               "descricao": grupo.descricao, "papel": papel,
               "link": url_for("grupo_invite", token=grupo.token, _external=True)},
        membros=membros, itens=itens, total=total,
        por_pessoa=round(total / max(1, len(membros)), 2),
    )


@app.delete("/api/grupos/<int:gid>")
@login_required
def grupo_delete(gid):
    grupo, papel = grupo_access(gid)
    if not grupo or papel != "owner":
        return api_error("Apenas quem criou pode excluir a viagem.", 403)
    db.session.delete(grupo)
    db.session.commit()
    return jsonify(ok=True)


@app.post("/api/grupos/<int:gid>/membros")
@login_required
def grupo_member_add(gid):
    grupo, papel = grupo_access(gid)
    if not grupo or papel != "owner":
        return api_error("Apenas quem criou pode adicionar pessoas.", 403)
    email = text(body(), "email", 180).lower()
    if not EMAIL_RE.match(email):
        return api_error("Informe um e-mail válido.")
    alvo = User.query.filter_by(email=email).first()
    if not alvo:
        return api_error("Essa pessoa ainda não tem conta. Envie o link de convite para ela.", 404)
    if GrupoMembro.query.filter_by(grupo_id=gid, usuario_id=alvo.id).first():
        return api_error("Essa pessoa já participa.", 409)
    db.session.add(GrupoMembro(grupo_id=gid, usuario_id=alvo.id, papel="membro"))
    db.session.commit()
    return jsonify(ok=True)


@app.delete("/api/grupos/<int:gid>/membros/<int:uid>")
@login_required
def grupo_member_delete(gid, uid):
    grupo, papel = grupo_access(gid)
    if not grupo or papel != "owner":
        return api_error("Apenas quem criou pode remover pessoas.", 403)
    if uid == grupo.usuario_id:
        return api_error("Quem criou a viagem não pode ser removido.")
    m = GrupoMembro.query.filter_by(grupo_id=gid, usuario_id=uid).first()
    if not m:
        return api_error("Pessoa não encontrada.", 404)
    db.session.delete(m)
    db.session.commit()
    return jsonify(ok=True)


@app.post("/api/grupos/<int:gid>/itens")
@login_required
def grupo_item_add(gid):
    grupo, _ = grupo_access(gid)
    if not grupo:
        return api_error("Viagem em grupo não encontrada.", 404)
    data = body()
    nome = text(data, "nome", 220)
    preco = as_float(data.get("preco") or 0, 0, MAX_PRECO)
    try:
        qtd = max(1, min(int(data.get("quantidade") or 1), 50))
    except (TypeError, ValueError):
        qtd = None
    if not nome or preco is None or qtd is None:
        return api_error("Informe o item e um preço válido.")
    item = GrupoItem(grupo_id=gid, usuario_id=user_id(), categoria=text(data, "categoria", 50, "atividade"),
                     nome=nome, quantidade=qtd, preco=preco)
    db.session.add(item)
    db.session.commit()
    return jsonify(ok=True, id=item.id)


@app.delete("/api/grupos/<int:gid>/itens/<int:item_id>")
@login_required
def grupo_item_delete(gid, item_id):
    grupo, papel = grupo_access(gid)
    if not grupo:
        return api_error("Viagem em grupo não encontrada.", 404)
    item = GrupoItem.query.filter_by(id=item_id, grupo_id=gid).first()
    if not item:
        return api_error("Item não encontrado.", 404)
    if papel != "owner" and item.usuario_id != user_id():
        return api_error("Só quem adicionou o item (ou quem criou a viagem) pode removê-lo.", 403)
    db.session.delete(item)
    db.session.commit()
    return jsonify(ok=True)


@app.get("/grupo/convite/<token>")
def grupo_invite(token):
    grupo = ViagemGrupo.query.filter_by(token=token).first() if len(token) <= 64 else None
    if not grupo:
        return render_template("erro.html", titulo="Convite inválido",
                               mensagem="Esse convite não existe mais ou foi digitado errado."), 404
    if not current_user():
        flash("Entre na sua conta para participar da viagem em grupo.", "success")
        return redirect(url_for("login", next=url_for("grupo_invite", token=token)))
    if not GrupoMembro.query.filter_by(grupo_id=grupo.id, usuario_id=user_id()).first() and grupo.usuario_id != user_id():
        db.session.add(GrupoMembro(grupo_id=grupo.id, usuario_id=user_id(), papel="membro"))
        db.session.commit()
    return redirect(url_for("grupo_page", abrir=grupo.id))


# ---------------------------------------------------------------- erros

@app.errorhandler(CSRFError)
def csrf_error(_):
    if request.path.startswith("/api/"):
        return api_error("A página ficou aberta por muito tempo. Recarregue e tente de novo.", 400)
    flash("A página ficou aberta por muito tempo. Tente de novo.", "error")
    return redirect(request.referrer if safe_next(urlparse(request.referrer or "").path) else url_for("login"))


@app.errorhandler(404)
def not_found(_):
    if request.path.startswith("/api/"):
        return api_error("Não encontrado.", 404)
    return render_template("erro.html", titulo="Página não encontrada",
                           mensagem="O endereço que você abriu não existe."), 404


@app.errorhandler(413)
def request_too_large(_):
    return api_error("Requisição muito grande.", 413)


@app.errorhandler(429)
def too_many_requests(_):
    if request.path.startswith("/api/"):
        return api_error("Muitas tentativas. Aguarde um minuto e tente de novo.", 429)
    flash("Muitas tentativas. Aguarde um minuto e tente de novo.", "error")
    return redirect(url_for("login"))


@app.errorhandler(500)
def server_error(_):
    db.session.rollback()
    if request.path.startswith("/api/"):
        return api_error("Erro interno. Tente de novo.", 500)
    return render_template("erro.html", titulo="Algo deu errado",
                           mensagem="Tivemos um problema ao abrir esta página. Tente de novo em instantes."), 500


@app.cli.command("alertas")
def comando_alertas():
    """Verifica os alertas de preço e envia os e-mails pendentes."""
    if not email_configurado():
        print("E-mail não configurado no .env (SMTP_HOST, SMTP_USER, SMTP_PASSWORD, SMTP_FROM).")
        return
    resultado = enviar_alertas()
    print(f"{resultado['enviados']} aviso(s) enviado(s).")
    for erro in resultado["erros"]:
        print("Erro:", erro)


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "0") == "1", port=int(os.getenv("PORT", "5000")))
