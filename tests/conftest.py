import os
import sys
import tempfile
from pathlib import Path

# O código da API vive em fastapi/ e usa imports absolutos (`from routes ...`).
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fastapi"))

# Valores fixos para os testes, definidos ANTES de importar a app:
# security/config.py lê o ambiente no import (e falha sem JWT_SECRET_KEY).
# load_dotenv() não sobrescreve variáveis já definidas, então o .env local
# não interfere nos testes.
os.environ["JWT_SECRET_KEY"] = "test-secret-key-somente-para-pytest"
os.environ["AUTH_RATE_LIMIT_MAX_ATTEMPTS"] = "10"
os.environ["AUTH_RATE_LIMIT_WINDOW_SECONDS"] = "60"
# Banco SQLite isolado: um arquivo temporário por sessão de testes, para
# nunca tocar em fastapi/database.db. Precisa ser definido antes do import
# (sqlite_database.py cria o engine no import a partir de DATABASE_URL).
_TEST_DB_DIR = tempfile.mkdtemp(prefix="pytest-atendimento-db-")
TEST_DB_PATH = Path(_TEST_DB_DIR) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"

import pytest
from fastapi.testclient import TestClient

from sqlmodel import Session, delete

import sqlite_database
from main import app
from models.prediction import Prediction
from security import rate_limit

# Tabelas + seed dos usuários no banco temporário (o lifespan também faz
# isso quando o TestClient é usado como context manager; init_db é idempotente).
sqlite_database.init_db()


def _clear_predictions() -> None:
    with Session(sqlite_database.engine) as session:
        session.exec(delete(Prediction))
        session.commit()


@pytest.fixture(autouse=True)
def reset_state():
    """Zera o estado (rate limit do SlowAPI, contador por username e a
    tabela de predições do banco temporário) antes e depois de cada teste, para
    que os testes sejam independentes da ordem de execução. Sem isso o
    storage em memória do SlowAPI acumularia logins entre testes e
    estouraria o limite de 10/min."""
    rate_limit.reset_rate_limits()
    _clear_predictions()
    yield
    rate_limit.reset_rate_limits()
    _clear_predictions()


@pytest.fixture
def client():
    # Context manager: dispara o lifespan da app (create_all + seed).
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session():
    with Session(sqlite_database.engine) as session:
        yield session


def login(client: TestClient, username: str, password: str):
    return client.post(
        "/auth/token", data={"username": username, "password": password}
    )


def auth_header(client: TestClient, username: str, password: str) -> dict:
    response = login(client, username, password)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin_headers(client) -> dict:
    return auth_header(client, "admin", "admin123")


@pytest.fixture
def analista_headers(client) -> dict:
    return auth_header(client, "analista", "analista123")
