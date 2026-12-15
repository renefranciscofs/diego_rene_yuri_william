"""Verificação de ownership (BOLA — OWASP API1:2023: Broken Object Level
Authorization).

Aplicada em ``GET /predictions/{prediction_id}`` (routes/predict.py): a
predição é lida do SQLite (tabela ``prediction``) por ID com uma query
parametrizada e, em seguida, o ``owner_id`` gravado é comparado com o
``id`` do usuário autenticado (carregado do banco por ``get_current_user``):

    prediction = session.get(Prediction, prediction_id)
    if prediction is None:
        raise HTTPException(status_code=404, detail="Recurso não encontrado")
    ensure_owner(prediction.owner_id, current_user)  # checagem BOLA
    return prediction

``GET /predictions`` (listagem) não precisa desta função: a própria query
já filtra ``WHERE owner_id = current_user.id``.

Por que 404 e não 403 quando o dono não confere? Retornar 403
confirmaria para um atacante que o recurso existe (só que pertence a
outra pessoa), permitindo enumerar IDs válidos por tentativa e erro.
Responder 404 — idêntico ao caso "recurso realmente não existe" — evita
esse vazamento de informação.
"""

from fastapi import HTTPException, status

from models.user import User


def ensure_owner(resource_owner_id: int, current_user: User) -> None:
    """Garante que ``current_user`` é o dono do recurso. Levanta 404
    (não 403 — ver docstring do módulo) caso contrário."""
    if current_user.id is None or resource_owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurso não encontrado",
        )
