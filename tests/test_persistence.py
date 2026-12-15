"""Testes da camada de persistência SQLite/SQLModel (TP2, Questão 2).

Rodam contra o banco temporário configurado em conftest.py (DATABASE_URL),
nunca contra fastapi/database.db.
"""

from pathlib import Path

from sqlmodel import select

import sqlite_database
from conftest import TEST_DB_PATH
from models.prediction import Prediction
from models.user import User
from security.users import verify_password

VALID_TICKET = {
    "ticket_subject": "Product setup",
    "ticket_description": "I can't connect my device to the Wi-Fi network.",
}


def _user_id(db_session, username: str) -> int:
    return db_session.exec(select(User).where(User.username == username)).one().id


def test_tests_use_temporary_database_not_project_file():
    assert Path(sqlite_database.engine.url.database) == TEST_DB_PATH
    assert sqlite_database.engine.url.database != str(sqlite_database.DB_PATH)


def test_seed_users_is_idempotent_and_stores_only_hash(db_session):
    sqlite_database.init_db()
    sqlite_database.init_db()

    users = db_session.exec(select(User)).all()
    assert sorted(u.username for u in users) == ["admin", "analista"]
    for user in users:
        assert user.hashed_password.startswith("$2")  # bcrypt, nunca texto puro
        assert user.hashed_password != f"{user.username}123"
        assert verify_password(f"{user.username}123", user.hashed_password)


def test_predict_persists_prediction_with_owner_id(client, admin_headers, db_session):
    created = client.post("/predict", json=VALID_TICKET, headers=admin_headers)
    assert created.status_code == 200
    prediction_id = created.json()["id"]

    row = db_session.get(Prediction, prediction_id)
    assert row is not None
    assert row.owner_id == _user_id(db_session, "admin")
    assert row.source == "predict"
    assert row.intent == "Technical issue"
    assert VALID_TICKET["ticket_description"] in row.text


def test_classify_persists_prediction_with_owner_id(client, analista_headers, db_session):
    created = client.post(
        "/classify", json={"text": "I was charged twice this month."}, headers=analista_headers
    )
    assert created.status_code == 200
    body = created.json()

    row = db_session.get(Prediction, body["id"])
    assert row is not None
    assert row.owner_id == _user_id(db_session, "analista")
    assert row.source == "classify"
    assert row.intent == body["intent"]
    assert row.confidence == body["probability"]

    # O dono consegue ler a predição de /classify por GET /predictions/{id}.
    read = client.get(f"/predictions/{body['id']}", headers=analista_headers)
    assert read.status_code == 200
    assert read.json()["intent"] == body["intent"]


def test_user_cannot_read_classify_prediction_of_another_user(
    client, admin_headers, analista_headers
):
    created = client.post(
        "/classify", json={"text": "Please cancel my subscription."}, headers=admin_headers
    )
    prediction_id = created.json()["id"]

    foreign = client.get(f"/predictions/{prediction_id}", headers=analista_headers)
    missing = client.get("/predictions/id-inexistente", headers=analista_headers)

    assert foreign.status_code == 404
    assert foreign.json() == missing.json()


def test_list_predictions_returns_only_own_predictions(
    client, admin_headers, analista_headers
):
    admin_ids = {
        client.post("/predict", json=VALID_TICKET, headers=admin_headers).json()["id"]
        for _ in range(2)
    }
    analista_id = client.post(
        "/predict", json=VALID_TICKET, headers=analista_headers
    ).json()["id"]

    admin_list = client.get("/predictions", headers=admin_headers)
    analista_list = client.get("/predictions", headers=analista_headers)

    assert admin_list.status_code == 200
    assert {p["id"] for p in admin_list.json()} == admin_ids
    assert {p["id"] for p in analista_list.json()} == {analista_id}


def test_list_predictions_without_token_returns_401(client):
    assert client.get("/predictions").status_code == 401


def test_login_sql_injection_attempt_is_rejected(client):
    response = client.post(
        "/auth/token", data={"username": "admin' OR '1'='1", "password": "x' OR '1'='1"}
    )
    assert response.status_code == 401
