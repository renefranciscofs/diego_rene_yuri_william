"""Camada de persistência: SQLite via SQLModel (TP2, Questão 2).

- Banco padrão: ``fastapi/database.db``, resolvido a partir de ``__file__``
  (não do cwd), para funcionar igual localmente (``uvicorn main:app`` dentro
  de ``fastapi/``) e no Render (``--app-dir fastapi``). Pode ser trocado via
  ``DATABASE_URL`` (security/config.py) — os testes usam um arquivo
  temporário. O arquivo é gerado em runtime e não é versionado (.gitignore).
- Tabelas: ``user`` (models/user.py) e ``prediction`` (models/prediction.py,
  com ``owner_id`` FK para ``user.id``).
- ``init_db()`` cria as tabelas e faz o seed idempotente dos usuários de
  demonstração (security/users.py); é chamado no startup da API (lifespan em
  main.py).
- ``get_session()`` é a dependência FastAPI (``Depends(get_session)``): uma
  sessão por requisição.

Todas as consultas usam a API do SQLModel (``select(...).where(...)``), que
envia os valores como bind parameters — nunca SQL montado com f-string.
"""

from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine, select

from models.prediction import Prediction  # noqa: F401  (registra a tabela)
from models.user import User
from security.config import DATABASE_URL as _DATABASE_URL_OVERRIDE
from security.users import SEED_USERS

DB_PATH = Path(__file__).resolve().parent / "database.db"
DATABASE_URL = _DATABASE_URL_OVERRIDE or f"sqlite:///{DB_PATH}"

# check_same_thread=False: o FastAPI executa rotas síncronas num threadpool,
# então a conexão pode ser usada por uma thread diferente da que a criou.
# Cada requisição recebe sua própria Session (get_session), sem compartilhar
# objetos entre threads.
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


@event.listens_for(engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _record) -> None:
    # O SQLite só aplica FOREIGN KEY (prediction.owner_id -> user.id) com
    # este PRAGMA ligado, por conexão.
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_db_and_tables() -> None:
    SQLModel.metadata.create_all(engine)


def seed_users() -> None:
    """Insere os usuários de demonstração que ainda não existem (idempotente:
    pode rodar a cada startup sem duplicar nem sobrescrever)."""
    with Session(engine) as session:
        for username, hashed_password in SEED_USERS.items():
            exists = session.exec(select(User).where(User.username == username)).first()
            if exists is None:
                session.add(User(username=username, hashed_password=hashed_password))
        session.commit()


def init_db() -> None:
    create_db_and_tables()
    seed_users()


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
