from datetime import datetime, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from extensions import db

ph = PasswordHasher()


def agora():
    """Data/hora em UTC, sem fuso (é como o MySQL guarda DATETIME)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = "usuarios"
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    telefone = db.Column(db.String(25), unique=True, nullable=False, index=True)
    senha = db.Column(db.String(255), nullable=False)
    criado_em = db.Column(db.DateTime, default=agora, nullable=False)

    viagens = db.relationship("Trip", backref="usuario", lazy=True, cascade="all, delete-orphan")
    favoritos = db.relationship("FavoritePlace", backref="usuario", lazy=True, cascade="all, delete-orphan")
    alertas = db.relationship("PriceAlert", backref="usuario", lazy=True, cascade="all, delete-orphan")
    carrinho = db.relationship("BudgetItem", backref="usuario", lazy=True, cascade="all, delete-orphan")
    pedidos = db.relationship("BudgetOrder", backref="usuario", lazy=True, cascade="all, delete-orphan")

    def set_password(self, raw):
        self.senha = ph.hash(raw)

    def check_password(self, raw):
        try:
            ok = ph.verify(self.senha, raw)
        except (VerifyMismatchError, VerificationError, InvalidHashError, ValueError):
            return False
        if ok and ph.check_needs_rehash(self.senha):
            self.senha = ph.hash(raw)
        return ok


class Trip(db.Model):
    """Histórico das pesquisas de viagem."""
    __tablename__ = "viagens"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    origem = db.Column(db.String(180), nullable=False)
    destino = db.Column(db.String(180), nullable=False)
    data_ida = db.Column(db.Date, nullable=False)
    data_volta = db.Column(db.Date, nullable=True)
    criada_em = db.Column(db.DateTime, default=agora, nullable=False)


class FavoritePlace(db.Model):
    __tablename__ = "lugares_favoritos"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    nome = db.Column(db.String(180), nullable=False)
    cidade = db.Column(db.String(180), nullable=False, default="")
    tipo = db.Column(db.String(60), nullable=False, default="lugar")
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    lista = db.Column(db.String(20), nullable=False, default="favorito")  # favorito | visitar
    criado_em = db.Column(db.DateTime, default=agora, nullable=False)


class PriceAlert(db.Model):
    __tablename__ = "alertas_preco"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    destino = db.Column(db.String(180), nullable=False)
    tipo = db.Column(db.String(40), nullable=False, default="pacote")
    preco_alvo = db.Column(db.Float, nullable=False)
    ativo = db.Column(db.Boolean, nullable=False, default=True)
    criado_em = db.Column(db.DateTime, default=agora, nullable=False)


class BudgetItem(db.Model):
    __tablename__ = "itens_carrinho"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    categoria = db.Column(db.String(40), nullable=False)
    nome = db.Column(db.String(220), nullable=False)
    quantidade = db.Column(db.Integer, nullable=False, default=1)
    preco_unitario = db.Column(db.Float, nullable=False, default=0)
    total = db.Column(db.Float, nullable=False, default=0)
    origem = db.Column(db.String(40), nullable=False, default="simulado")
    criado_em = db.Column(db.DateTime, default=agora, nullable=False)


class BudgetOrder(db.Model):
    __tablename__ = "pedidos_orcamento"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    total = db.Column(db.Float, nullable=False, default=0)
    status = db.Column(db.String(30), nullable=False, default="planejamento")
    criado_em = db.Column(db.DateTime, default=agora, nullable=False)


class Roteiro(db.Model):
    __tablename__ = "roteiros"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    destino = db.Column(db.String(180), nullable=False)
    data_inicio = db.Column(db.Date, nullable=False)
    dias = db.Column(db.Integer, nullable=False)
    criado_em = db.Column(db.DateTime, default=agora, nullable=False)
    itens = db.relationship("RoteiroItem", backref="roteiro", lazy=True, cascade="all, delete-orphan")
    membros = db.relationship("RoteiroMembro", backref="roteiro", lazy=True, cascade="all, delete-orphan")


class RoteiroItem(db.Model):
    __tablename__ = "roteiro_itens"
    id = db.Column(db.Integer, primary_key=True)
    roteiro_id = db.Column(db.Integer, db.ForeignKey("roteiros.id", ondelete="CASCADE"), nullable=False, index=True)
    dia = db.Column(db.Integer, nullable=False)
    horario_inicio = db.Column(db.String(5), nullable=False, default="12:00")
    horario_fim = db.Column(db.String(5), nullable=False, default="13:00")
    titulo = db.Column(db.String(180), nullable=False)
    tipo = db.Column(db.String(50), nullable=False, default="atividade")
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    notas = db.Column(db.String(500), nullable=False, default="")
    criado_em = db.Column(db.DateTime, default=agora, nullable=False)


class RoteiroMembro(db.Model):
    __tablename__ = "roteiro_membros"
    __table_args__ = (db.UniqueConstraint("roteiro_id", "usuario_id", name="uq_roteiro_membro"),)
    id = db.Column(db.Integer, primary_key=True)
    roteiro_id = db.Column(db.Integer, db.ForeignKey("roteiros.id", ondelete="CASCADE"), nullable=False, index=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    papel = db.Column(db.String(20), nullable=False, default="membro")
    criado_em = db.Column(db.DateTime, default=agora, nullable=False)
    usuario = db.relationship("User")


class ViagemGrupo(db.Model):
    __tablename__ = "viagens_grupo"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    nome = db.Column(db.String(180), nullable=False)
    destino = db.Column(db.String(180), nullable=False)
    data_inicio = db.Column(db.Date, nullable=True)
    dias = db.Column(db.Integer, nullable=False, default=1)
    descricao = db.Column(db.String(500), nullable=False, default="")
    token = db.Column(db.String(64), unique=True, nullable=False, index=True)
    criado_em = db.Column(db.DateTime, default=agora, nullable=False)
    membros = db.relationship("GrupoMembro", backref="grupo", lazy=True, cascade="all, delete-orphan")
    itens = db.relationship("GrupoItem", backref="grupo", lazy=True, cascade="all, delete-orphan")


class GrupoMembro(db.Model):
    __tablename__ = "viagens_grupo_membros"
    __table_args__ = (db.UniqueConstraint("grupo_id", "usuario_id", name="uq_grupo_membro"),)
    id = db.Column(db.Integer, primary_key=True)
    grupo_id = db.Column(db.Integer, db.ForeignKey("viagens_grupo.id", ondelete="CASCADE"), nullable=False, index=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    papel = db.Column(db.String(20), nullable=False, default="membro")
    criado_em = db.Column(db.DateTime, default=agora, nullable=False)
    usuario = db.relationship("User")


class GrupoItem(db.Model):
    __tablename__ = "viagens_grupo_itens"
    id = db.Column(db.Integer, primary_key=True)
    grupo_id = db.Column(db.Integer, db.ForeignKey("viagens_grupo.id", ondelete="CASCADE"), nullable=False, index=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    categoria = db.Column(db.String(50), nullable=False, default="atividade")
    nome = db.Column(db.String(220), nullable=False)
    quantidade = db.Column(db.Integer, nullable=False, default=1)
    preco = db.Column(db.Float, nullable=False, default=0)
    criado_em = db.Column(db.DateTime, default=agora, nullable=False)
    usuario = db.relationship("User")


class AlertaEnviado(db.Model):
    """Registra cada aviso de preço já enviado por e-mail, para não repetir."""
    __tablename__ = "alertas_enviados"
    __table_args__ = (db.UniqueConstraint("alerta_id", "destino", name="uq_alerta_enviado"),)
    id = db.Column(db.Integer, primary_key=True)
    alerta_id = db.Column(db.Integer, db.ForeignKey("alertas_preco.id", ondelete="CASCADE"), nullable=False, index=True)
    destino = db.Column(db.String(180), nullable=False)
    preco = db.Column(db.Float, nullable=False)
    enviado_em = db.Column(db.DateTime, default=agora, nullable=False)
