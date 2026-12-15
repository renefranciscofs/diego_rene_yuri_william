"""Testes de segurança e contrato do endpoint POST /classify (TP4).

O endpoint classifica o texto de um ticket com o pipeline TF-IDF +
regressão logística treinado em tp4/classificacao_intencoes.ipynb
(fastapi/ml/intent_classifier.joblib). Fixtures de conftest.py.
"""

import pytest

from models.predict import Intent

VALID_TEXT = "The screen freezes when I open the camera app."


# ---------------------------------------------------------------------------
# 1. Autenticação — /classify é protegido por Bearer token, como /predict
# ---------------------------------------------------------------------------


def test_classify_without_token_returns_401(client):
    response = client.post("/classify", json={"text": VALID_TEXT})

    assert response.status_code == 401


def test_classify_with_invalid_token_returns_401(client):
    response = client.post(
        "/classify",
        json={"text": VALID_TEXT},
        headers={"Authorization": "Bearer token-invalido"},
    )

    assert response.status_code == 401


# ---------------------------------------------------------------------------
# 2. Validação de entrada — Pydantic (extra='forbid', tipos, tamanhos)
# ---------------------------------------------------------------------------


def test_classify_rejects_extra_body_field(client, admin_headers):
    payload = {"text": VALID_TEXT, "is_admin": True}

    response = client.post("/classify", json=payload, headers=admin_headers)

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert any(
        err["type"] == "extra_forbidden" and err["loc"][-1] == "is_admin"
        for err in errors
    )


@pytest.mark.parametrize(
    "payload, bad_field",
    [
        ({}, "text"),  # campo obrigatório ausente
        ({"text": ""}, "text"),  # min_length=1
        ({"text": "x" * 5001}, "text"),  # max_length=5000
        ({"text": 123}, "text"),  # tipo errado
    ],
)
def test_classify_rejects_invalid_input(client, admin_headers, payload, bad_field):
    response = client.post("/classify", json=payload, headers=admin_headers)

    assert response.status_code == 422
    assert any(err["loc"][-1] == bad_field for err in response.json()["detail"])


# ---------------------------------------------------------------------------
# 3. Contrato da resposta — intent + probability
# ---------------------------------------------------------------------------


def test_classify_accepts_valid_input(client, admin_headers):
    response = client.post("/classify", json={"text": VALID_TEXT}, headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"id", "intent", "probability"}
    assert body["intent"] in {e.value for e in Intent}
    assert 0.0 <= body["probability"] <= 1.0
