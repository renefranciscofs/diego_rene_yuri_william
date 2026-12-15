from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from models.prediction import Prediction
from models.predict import Intent, PredictRequest, PredictResponse
from models.user import User
from security.oauth2 import get_current_user
from security.ownership import ensure_owner
from sqlite_database import get_session

router = APIRouter(tags=["predict"])

# Histórico de predições persistido no SQLite (tabela `prediction`, ver
# sqlite_database.py), com `owner_id` = id do usuário autenticado. IDs são
# UUID4 (não sequenciais), o que já dificulta a enumeração; a checagem de
# ownership em GET /predictions/{id} é o controle de BOLA propriamente dito.

_AUTH_ERRORS = {401: {"description": "Token ausente, inválido ou expirado"}}


def _to_response(prediction: Prediction) -> PredictResponse:
    return PredictResponse(
        id=prediction.id,
        intent=Intent(prediction.intent),
        confidence=prediction.confidence,
    )


@router.post(
    "/predict",
    response_model=PredictResponse,
    responses={
        **_AUTH_ERRORS,
        422: {"description": "Corpo inválido: campo ausente, vazio, longo demais, tipo errado ou campo extra"},
    },
)
def predict(
    request: PredictRequest,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> PredictResponse:
    """Infere a intenção de um ticket e grava a predição no histórico do
    usuário autenticado (tabela `prediction`, `owner_id = current_user.id`).

    **Placeholder:** o modelo de classificação ainda não foi integrado. A
    resposta é sempre `intent="Technical issue"` com `confidence=0.0` — o
    0.0 indica que não houve inferência real (ver `PredictResponse`).
    """
    prediction = Prediction(
        owner_id=current_user.id,
        source="predict",
        text=f"{request.ticket_subject}. {request.ticket_description}",
        intent=Intent.TECHNICAL_ISSUE.value,
        confidence=0.0,
    )
    session.add(prediction)
    session.commit()
    session.refresh(prediction)
    return _to_response(prediction)


@router.get(
    "/predictions",
    response_model=list[PredictResponse],
    responses=_AUTH_ERRORS,
)
def list_predictions(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[PredictResponse]:
    """Lista as predições do usuário autenticado (mais recentes primeiro).
    A query filtra por `owner_id`, então predições de outros usuários
    nunca aparecem."""
    predictions = session.exec(
        select(Prediction)
        .where(Prediction.owner_id == current_user.id)
        .order_by(Prediction.created_at.desc())
    ).all()
    return [_to_response(p) for p in predictions]


@router.get(
    "/predictions/{prediction_id}",
    response_model=PredictResponse,
    responses={
        **_AUTH_ERRORS,
        404: {"description": "Predição inexistente ou pertencente a outro usuário"},
    },
)
def get_prediction(
    prediction_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> PredictResponse:
    """Retorna uma predição do histórico, somente se pertencer ao usuário
    autenticado (checagem BOLA)."""
    prediction = session.get(Prediction, prediction_id)
    if prediction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurso não encontrado",
        )
    # Checagem BOLA: mesmo 404 do caso "não existe" — ver security/ownership.py.
    ensure_owner(prediction.owner_id, current_user)
    return _to_response(prediction)
