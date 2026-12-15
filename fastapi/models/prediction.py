from datetime import datetime, timezone
from uuid import uuid4

from sqlmodel import Field, SQLModel


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Prediction(SQLModel, table=True):
    """Tabela `prediction`: histórico de predições por usuário.

    `owner_id` (FK para `user.id`) é o dono da predição — base da checagem
    BOLA em GET /predictions/{id} e do filtro de GET /predictions. O `id` é
    UUID4 (não sequencial), o que dificulta enumeração; a checagem de dono
    é o controle propriamente dito.
    """

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    owner_id: int = Field(foreign_key="user.id", index=True)
    # Rota que gerou a predição: "predict" (placeholder) ou "classify" (modelo).
    source: str = Field(max_length=20)
    text: str = Field(max_length=5300)
    intent: str = Field(max_length=50)
    confidence: float
    created_at: datetime = Field(default_factory=_utcnow)
