import os
import re
import sys
from pathlib import Path

import pytest

# Banco SQLite temporário e sem limite de tentativas durante os testes.
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["RATELIMIT_ENABLED"] = "0"
os.environ.setdefault("SECRET_KEY", "chave-de-teste")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as app_module  # noqa: E402
from extensions import db  # noqa: E402

SENHA = "uma frase longa de teste"


@pytest.fixture(autouse=True)
def banco_limpo():
    with app_module.app.app_context():
        if hasattr(db, "reset"):
            db.reset()
        else:
            db.drop_all()
            db.create_all()
    yield


@pytest.fixture
def app():
    app_module.app.config.update(TESTING=True)
    return app_module.app


class Cliente:
    """Cliente de teste que cuida do token CSRF como o navegador faria."""

    def __init__(self, flask_app):
        self.c = flask_app.test_client()
        self.token = None

    def _token(self):
        html = self.c.get("/cadastro").get_data(as_text=True)
        self.token = re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)
        return self.token

    def form(self, url, data, **kw):
        return self.c.post(url, data={**data, "csrf_token": self.token or self._token()}, **kw)

    def api(self, method, url, json=None):
        headers = {"X-CSRFToken": self.token or self._token()}
        return self.c.open(url, method=method, json=json, headers=headers)

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def cadastrar(self, nome, email, telefone, senha=SENHA):
        return self.form("/cadastro", {"nome": nome, "email": email, "telefone": telefone,
                                       "senha": senha, "confirmar_senha": senha})

    def entrar(self, identificador, senha=SENHA, next_=None):
        dados = {"identificador": identificador, "senha": senha}
        if next_:
            dados["next"] = next_
        r = self.form("/login", dados)
        self.token = None  # a sessão muda após o login
        return r


@pytest.fixture
def cliente(app):
    return Cliente(app)


@pytest.fixture
def logado(app):
    c = Cliente(app)
    c.cadastrar("Enzo Coutinho", "enzo@teste.com", "(27) 99999-0001")
    c.entrar("enzo@teste.com")
    return c


@pytest.fixture
def outro(app):
    c = Cliente(app)
    c.cadastrar("Maria Souza", "maria@teste.com", "(27) 98888-0002")
    c.entrar("maria@teste.com")
    return c
