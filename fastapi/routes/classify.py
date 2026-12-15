from functools import lru_cache
from pathlib import Path

import joblib
from fastapi import APIRouter, Depends
from sqlmodel import Session

from ml.normalization import normalize_text
from models.classify import ClassifyRequest, ClassifyResponse
from models.prediction import Prediction
from models.predict import Intent
from models.user import User
from security.oauth2 import get_current_user
from sqlite_database import get_session

router = APIRouter(tags=["classify"])

# Artefato treinado no TP4 (tp4/classificacao_intencoes.ipynb): pipeline
# TF-IDF + LogisticRegression otimizado por GridSearchCV e salvo com
# joblib. Vive junto do código de inferência para que a API não dependa
# do diretório de execução (resolve a partir de __file__, não do cwd).
MODEL_PATH = Path(__file__).resolve().parents[1] / "ml" / "intent_classifier.joblib"


@lru_cache(maxsize=1)
def load_model():
    """Carrega o pipeline uma única vez (no primeiro uso) e o mantém em cache."""
    if not MODEL_PATH.exists():
        raise RuntimeError(
            f"Modelo não encontrado em {MODEL_PATH}. Execute o treinamento "
            "(tp4/classificacao_intencoes.ipynb) para gerar o artefato."
        )
    return joblib.load(MODEL_PATH)


@router.post("/classify", response_model=ClassifyResponse)
def classify(
    request: ClassifyRequest,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> ClassifyResponse:
    model = load_model()
    # Mesma normalização aplicada no treino (ml/normalization.py): o
    # pré-processamento de produção não pode divergir do de treino.
    proba = model.predict_proba([normalize_text(request.text)])[0]
    idx = int(proba.argmax())
    intent = Intent(model.classes_[idx])
    probability = float(proba[idx])

    # Persiste a predição no histórico do usuário (owner_id), consultável
    # depois em GET /predictions/{id} com checagem BOLA.
    prediction = Prediction(
        owner_id=current_user.id,
        source="classify",
        text=request.text,
        intent=intent.value,
        confidence=probability,
    )
    session.add(prediction)
    session.commit()
    session.refresh(prediction)

    return ClassifyResponse(id=prediction.id, intent=intent, probability=probability)
