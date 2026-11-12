from datetime import date, timedelta

import pytest

import app as app_module
from services import travel

HOJE = date.today()
AMANHA = (HOJE + timedelta(days=1)).isoformat()


@pytest.fixture(autouse=True)
def sem_internet(monkeypatch):
    """Nenhum teste acessa a internet: geocodificação e mapas são simulados."""
    monkeypatch.setattr(travel, "geocode", lambda q: {"lat": -20.3, "lon": -40.3, "display_name": q})
    monkeypatch.setattr(app_module, "geocode", lambda q: {"lat": -20.3, "lon": -40.3, "display_name": q})
    monkeypatch.setattr(travel, "overpass", lambda lat, lon: [
        {"lat": -20.31, "lon": -40.29, "tags": {"tourism": "hotel", "name": "Hotel Real", "stars": "4"}},
        {"lat": -20.32, "lon": -40.30, "tags": {"tourism": "museum", "name": "Museu Real"}},
        {"center": {"lat": -20.30, "lon": -40.31}, "tags": {"leisure": "park", "name": "Parque Real"}},
    ])


# ------------------------------------------------------------ cadastro e login

def test_cadastro_valida_e_cria_conta(cliente):
    r = cliente.cadastrar("Enzo", "enzo@teste.com", "(27) 99999-0001", senha="curta")
    assert "de 15 a 128" in r.get_data(as_text=True)
    r = cliente.cadastrar("Enzo", "enzo@teste.com", "(27) 99999-0001")
    assert r.status_code == 302


def test_cadastro_recusa_email_e_telefone_repetidos(cliente):
    cliente.cadastrar("Enzo", "enzo@teste.com", "(27) 99999-0001")
    assert "e-mail já está" in cliente.cadastrar("X", "ENZO@teste.com", "27 90000-0000").get_data(as_text=True)
    assert "telefone já está" in cliente.cadastrar("X", "x@teste.com", "27999990001").get_data(as_text=True)


def test_login_por_email_e_por_telefone_formatado(cliente):
    cliente.cadastrar("Enzo", "enzo@teste.com", "(27) 99999-0001")
    assert cliente.entrar("enzo@teste.com", "errada").headers["Location"].startswith("/")
    assert "/dashboard" not in cliente.entrar("enzo@teste.com", "errada").headers["Location"]
    assert cliente.entrar("27 99999-0001").headers["Location"].endswith("/dashboard")


def test_login_volta_para_o_convite_mas_bloqueia_redirect_externo(cliente):
    cliente.cadastrar("Enzo", "enzo@teste.com", "(27) 99999-0001")
    assert cliente.entrar("enzo@teste.com", next_="/grupo?abrir=1").headers["Location"].endswith("/grupo?abrir=1")
    assert cliente.entrar("enzo@teste.com", next_="//site-malicioso.com").headers["Location"].endswith("/dashboard")
    assert cliente.entrar("enzo@teste.com", next_="https://site-malicioso.com").headers["Location"].endswith("/dashboard")


def test_formulario_sem_csrf_e_recusado(cliente):
    r = cliente.c.post("/cadastro", data={"nome": "x"})
    assert r.status_code in (302, 400)
    assert cliente.c.post("/api/carrinho", json={}).status_code in (400, 401)


def test_api_sem_login_responde_401_em_json(cliente):
    r = cliente.get("/api/roteiros")
    assert r.status_code == 401 and "sessão" in r.get_json()["error"]
    assert cliente.get("/perfil").headers["Location"].startswith("/?next=")


def test_todas_as_paginas_abrem(logado):
    for url in ["/dashboard", "/destinos", "/roteiro", "/roteiro-compartilhado", "/grupo", "/orcamento", "/clima", "/perfil"]:
        r = logado.get(url)
        assert r.status_code == 200, url
        assert "Enzo Coutinho" in r.get_data(as_text=True), url
    assert logado.get("/nao-existe").status_code == 404


# ------------------------------------------------------------ pesquisa

def test_pesquisa_demo_e_real(logado):
    r = logado.api("POST", "/api/viagens/pesquisar", {"origem": "Vitória, ES", "destino": "Salvador, BA", "data_ida": AMANHA, "noites": 3, "demo": True})
    d = r.get_json()
    assert r.status_code == 200 and d["data_sources"]["demo"] and len(d["flights"]) == 3
    assert d["hotels"][0]["preco"] == round(d["hotels"][0]["preco_noite"] * 3, 2)

    d = logado.api("POST", "/api/viagens/pesquisar", {"origem": "Vitória, ES", "destino": "Salvador, BA", "data_ida": AMANHA, "noites": 2}).get_json()
    assert [h["name"] for h in d["hotels"]] == ["Hotel Real"]
    assert {a["name"] for a in d["attractions"]} == {"Museu Real", "Parque Real"}
    assert "google.com/travel/flights" in d["links"]["voos"] and "booking.com" in d["links"]["hoteis"]
    assert "Vit%C3%B3ria" in d["links"]["voos"]


def test_pesquisa_recusa_data_no_passado(logado):
    r = logado.api("POST", "/api/viagens/pesquisar", {"origem": "A", "destino": "B", "data_ida": "2020-01-01"})
    assert r.status_code == 400


# ------------------------------------------------------------ clima

class _Resp:
    def __init__(self, payload): self.payload = payload
    def raise_for_status(self): pass
    def json(self): return self.payload


def test_clima_usa_datas_validas_para_o_open_meteo(logado, monkeypatch):
    chamadas = []

    def fake_get(url, params=None, timeout=None):
        chamadas.append(params)
        return _Resp({"daily": {"time": [params["start_date"]], "temperature_2m_max": [30], "temperature_2m_min": [21],
                                "precipitation_probability_max": [10], "precipitation_sum": [0], "weather_code": [1]}})

    monkeypatch.setattr(app_module.requests, "get", fake_get)
    dia = (HOJE + timedelta(days=12)).isoformat()
    r = logado.get(f"/api/clima?destino=Vitória&data={dia}")
    assert r.status_code == 200 and r.get_json()["previsao"][0]["max"] == 30
    p = chamadas[0]
    assert "forecast_days" not in p
    assert p["start_date"] == dia and p["end_date"] <= (HOJE + timedelta(days=15)).isoformat()
    assert logado.get(f"/api/clima?destino=Vitória&data={(HOJE + timedelta(days=20)).isoformat()}").status_code == 400


# ------------------------------------------------------------ carrinho, favoritos, alertas

def test_carrinho_completo(logado):
    d = logado.api("POST", "/api/carrinho", {"categoria": "hotel", "nome": "Hotel X", "preco_unitario": "199,90", "quantidade": 2}).get_json()
    assert d["total"] == 399.8
    assert logado.api("POST", "/api/carrinho", {"nome": "X", "preco_unitario": "abc"}).status_code == 400
    item = d["items"][0]["id"]
    pedido = logado.api("POST", "/api/carrinho/finalizar").get_json()
    assert pedido["total"] == 399.8
    assert logado.api("DELETE", f"/api/carrinho/{item}").get_json()["total"] == 0


def test_favoritos(logado, outro):
    assert logado.api("POST", "/api/favoritos/destino", {"cidade": "Paris", "pais": "França"}).get_json()["favorited"]
    assert not logado.api("POST", "/api/favoritos/destino", {"cidade": "Paris", "pais": "França"}).get_json()["favorited"]
    a = logado.api("POST", "/api/favoritos", {"nome": "Museu", "latitude": "abc"}).get_json()
    b = logado.api("POST", "/api/favoritos", {"nome": "Museu"}).get_json()
    assert b.get("ja_existia") and a["id"] == b["id"]
    assert outro.api("DELETE", f"/api/favoritos/{a['id']}").status_code == 404


def test_alertas_encontram_pacote_simulado(logado):
    logado.api("POST", "/api/alertas", {"destino": "Curitiba", "preco_alvo": 3000})
    hits = logado.get("/api/alertas/verificar").get_json()["hits"]
    assert hits and hits[0]["destino"] == "Curitiba, PR"


# ------------------------------------------------------------ roteiros

def _novo_roteiro(c, dias=3):
    return c.api("POST", "/api/roteiros", {"destino": "Salvador, BA", "data_inicio": AMANHA, "dias": dias}).get_json()["id"]


def test_roteiro_itens_e_validacoes(logado):
    rid = _novo_roteiro(logado)
    ok = logado.api("POST", f"/api/roteiros/{rid}/itens", {"dia": 3, "horario_inicio": "09:00", "horario_fim": "11:00", "titulo": "Pelourinho"})
    assert ok.status_code == 200 and ok.get_json()["latitude"] == -20.3
    assert logado.api("POST", f"/api/roteiros/{rid}/itens", {"dia": 4, "horario_inicio": "09:00", "horario_fim": "11:00", "titulo": "X"}).status_code == 400
    assert logado.api("POST", f"/api/roteiros/{rid}/itens", {"dia": 1, "horario_inicio": "11:00", "horario_fim": "09:00", "titulo": "X"}).status_code == 400
    itens = logado.get(f"/api/roteiros/{rid}").get_json()["itens"]
    assert [(i["dia"], i["titulo"]) for i in itens] == [(3, "Pelourinho")]


def test_roteiro_compartilhado_por_link(logado, outro):
    rid = _novo_roteiro(logado)
    assert outro.get(f"/api/roteiros/{rid}").status_code == 404
    link = logado.api("POST", f"/api/roteiros/{rid}/compartilhar").get_json()["link"]
    assert outro.api("POST", f"/api/roteiros/{rid}/compartilhar").status_code == 403

    caminho = link.split("localhost", 1)[1]
    assert outro.get(caminho).headers["Location"].endswith(f"/roteiro-compartilhado?abrir={rid}")
    assert outro.get(f"/api/roteiros/{rid}").get_json()["roteiro"]["papel"] == "membro"
    item = outro.api("POST", f"/api/roteiros/{rid}/itens", {"dia": 1, "horario_inicio": "12:00", "horario_fim": "13:00", "titulo": "Almoço"}).get_json()["id"]
    assert outro.api("DELETE", f"/api/roteiros/{rid}/itens/{item}").status_code == 200
    assert outro.api("DELETE", f"/api/roteiros/{rid}").status_code == 404
    nomes = [m["nome"] for m in logado.get(f"/api/roteiros/{rid}/membros").get_json()["membros"]]
    assert nomes == ["Enzo Coutinho", "Maria Souza"]
    assert outro.get("/roteiro-compartilhado/token-falso").status_code == 404


def test_link_de_convite_leva_ao_login_e_volta(app, logado):
    rid = _novo_roteiro(logado)
    link = logado.api("POST", f"/api/roteiros/{rid}/compartilhar").get_json()["link"]
    caminho = link.split("localhost", 1)[1]
    from tests.conftest import Cliente
    novo = Cliente(app)
    novo.cadastrar("Ana", "ana@teste.com", "(27) 97777-0003")
    destino = novo.get(caminho).headers["Location"]
    assert destino.startswith("/?next=")
    assert novo.entrar("ana@teste.com", next_=caminho).headers["Location"].endswith(caminho)


def test_adicionar_membro_por_email(logado, outro):
    rid = _novo_roteiro(logado)
    assert logado.api("POST", f"/api/roteiros/{rid}/membros", {"email": "ninguem@teste.com"}).status_code == 404
    assert logado.api("POST", f"/api/roteiros/{rid}/membros", {"email": "maria@teste.com"}).status_code == 200
    assert logado.api("POST", f"/api/roteiros/{rid}/membros", {"email": "maria@teste.com"}).status_code == 409
    assert outro.get("/api/roteiros").get_json()["roteiros"][0]["papel"] == "membro"


# ------------------------------------------------------------ grupos

def test_viagem_em_grupo(logado, outro):
    gid = logado.api("POST", "/api/grupos", {"nome": "Férias", "destino": "Salvador", "dias": 5}).get_json()["id"]
    link = logado.get(f"/api/grupos/{gid}").get_json()["grupo"]["link"]
    outro.get(link.split("localhost", 1)[1])
    d = outro.get(f"/api/grupos/{gid}").get_json()
    assert d["grupo"]["papel"] == "membro" and len(d["membros"]) == 2

    item_dono = logado.api("POST", f"/api/grupos/{gid}/itens", {"nome": "Hotel", "preco": "1000"}).get_json()["id"]
    item_maria = outro.api("POST", f"/api/grupos/{gid}/itens", {"nome": "Passeio", "preco": 200}).get_json()["id"]
    d = logado.get(f"/api/grupos/{gid}").get_json()
    assert d["total"] == 1200 and d["por_pessoa"] == 600

    assert outro.api("DELETE", f"/api/grupos/{gid}/itens/{item_dono}").status_code == 403
    assert outro.api("DELETE", f"/api/grupos/{gid}/itens/{item_maria}").status_code == 200
    assert logado.api("DELETE", f"/api/grupos/{gid}/itens/{item_dono}").status_code == 200
    assert outro.api("DELETE", f"/api/grupos/{gid}").status_code == 403
    assert logado.api("DELETE", f"/api/grupos/{gid}").status_code == 200
    assert outro.get(f"/api/grupos/{gid}").status_code == 404


# ------------------------------------------------------------ serviços

def test_links_de_comparacao():
    links = travel.compare_links("Vitória, ES", "Rio de Janeiro, RJ", date(2027, 1, 10), 3)
    assert "checkin=2027-01-10" in links["hoteis"] and "checkout=2027-01-13" in links["hoteis"]


def test_safe_next():
    s = app_module.safe_next
    assert s("/grupo?abrir=2") == "/grupo?abrir=2"
    assert s("//evil.com") is None and s("https://evil.com") is None and s("/\\evil.com") is None and s(None) is None


def test_historico_sem_pesquisas_repetidas(logado):
    for _ in range(3):
        logado.api("POST", "/api/viagens/pesquisar", {"origem": "Vitória, ES", "destino": "Salvador, BA", "data_ida": AMANHA, "demo": True})
    html = logado.get("/dashboard").get_data(as_text=True)
    assert html.count('class="history-item"') == 1


# ------------------------------------------------------------ e-mails

@pytest.fixture
def caixa(monkeypatch):
    """Substitui o envio real: guarda os e-mails numa lista."""
    enviados = []
    monkeypatch.setattr(app_module, "email_configurado", lambda: True)
    monkeypatch.setattr(app_module, "enviar_email", lambda para, assunto, html, texto: enviados.append(
        {"para": para, "assunto": assunto, "html": html, "texto": texto}))
    return enviados


def test_convite_para_quem_ja_tem_conta(logado, outro, caixa):
    rid = _novo_roteiro(logado)
    d = logado.api("POST", f"/api/roteiros/{rid}/convidar", {"email": "MARIA@teste.com"}).get_json()
    assert d["enviado"] and d["tem_conta"] and d["adicionado"]
    assert caixa[0]["para"] == "maria@teste.com" and "Salvador" in caixa[0]["assunto"]
    assert outro.get(f"/api/roteiros/{rid}").get_json()["roteiro"]["papel"] == "membro"
    assert outro.api("POST", f"/api/roteiros/{rid}/convidar", {"email": "x@teste.com"}).status_code == 403


def test_convite_para_quem_nao_tem_conta_leva_ao_cadastro(app, logado, caixa):
    rid = _novo_roteiro(logado)
    d = logado.api("POST", f"/api/roteiros/{rid}/convidar", {"email": "nova@teste.com"}).get_json()
    assert d["enviado"] and not d["tem_conta"] and "/cadastro?" in d["link"]
    assert d["link"] in caixa[0]["texto"]

    from tests.conftest import Cliente, SENHA
    nova = Cliente(app)
    caminho = d["link"].split("localhost", 1)[1]
    html = nova.get(caminho).get_data(as_text=True)
    assert 'value="nova@teste.com"' in html  # e-mail já preenchido
    nxt = caminho.split("next=", 1)[1]
    from urllib.parse import unquote
    nxt = unquote(nxt)
    r = nova.form("/cadastro", {"nome": "Nova", "email": "nova@teste.com", "telefone": "(27) 96666-0004",
                                "senha": SENHA, "confirmar_senha": SENHA, "next": nxt})
    assert "next=" in r.headers["Location"]
    r = nova.entrar("nova@teste.com", next_=nxt)
    assert nova.get(r.headers["Location"]).headers["Location"].endswith(f"/roteiro-compartilhado?abrir={rid}")
    assert nova.get(f"/api/roteiros/{rid}").status_code == 200


def test_convite_sem_email_configurado_devolve_o_link(logado):
    rid = _novo_roteiro(logado)
    d = logado.api("POST", f"/api/roteiros/{rid}/convidar", {"email": "nova@teste.com"}).get_json()
    assert not d["enviado"] and not d["email_ativo"] and d["link"]


def test_alerta_envia_email_uma_unica_vez(logado, caixa):
    d = logado.api("POST", "/api/alertas", {"destino": "Curitiba", "preco_alvo": 3000}).get_json()
    assert d["emails_enviados"] == 1 and "Curitiba" in caixa[0]["assunto"] and caixa[0]["para"] == "enzo@teste.com"
    assert "/perfil" in caixa[0]["texto"]
    assert app_module.enviar_alertas()["enviados"] == 0  # já avisado
    logado.api("POST", "/api/alertas", {"destino": "Belo Horizonte", "preco_alvo": 100})  # não atingido
    assert len(caixa) == 1


def test_comando_agendado_de_alertas(app, logado, caixa, monkeypatch):
    monkeypatch.setattr(app_module, "email_configurado", lambda: False)
    logado.api("POST", "/api/alertas", {"destino": "Curitiba", "preco_alvo": 3000})  # criado com e-mail desligado
    monkeypatch.setattr(app_module, "email_configurado", lambda: True)
    saida = app.test_cli_runner().invoke(args=["alertas"]).output
    assert "1 aviso(s) enviado(s)" in saida and len(caixa) == 1
    assert "http://localhost:5000/perfil" in caixa[0]["texto"]


def test_email_de_teste(logado, caixa):
    assert logado.api("POST", "/api/email/teste").get_json()["para"] == "enzo@teste.com"
    assert len(caixa) == 1
