from pydantic import BaseModel, Field

from models.base import StrictBaseModel
from models.predict import Intent


class ClassifyRequest(StrictBaseModel):
    """Corpo de POST /classify. Herda de StrictBaseModel (extra='forbid'):
    campos além de `text` resultam em 422 (OWASP API3:2023 — mass
    assignment). O texto é a descrição livre do ticket, na mesma variante
    de entrada usada no treino (tp4/classificacao_intencoes.ipynb)."""

    text: str = Field(..., min_length=1, max_length=5000)


class ClassifyResponse(BaseModel):
    """Resposta de POST /classify: o id da predição gravada no histórico do
    usuário (consultável em GET /predictions/{id}), a intenção prevista
    (enum Intent) e a probabilidade atribuída pelo modelo à classe vencedora."""

    id: str
    intent: Intent
    probability: float = Field(..., ge=0.0, le=1.0)
