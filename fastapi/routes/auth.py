from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlmodel import Session

from models.token import Token
from security.config import AUTH_ROUTER_PREFIX, AUTH_TOKEN_PATH
from security.jwt import create_access_token
from security.rate_limit import check_rate_limit, limiter
from security.users import authenticate_user
from sqlite_database import get_session

router = APIRouter(prefix=AUTH_ROUTER_PREFIX, tags=["auth"])


@router.post(AUTH_TOKEN_PATH, response_model=Token)
# Rate limit por cliente (IP) via SlowAPI: 10 requisições/minuto
# por cliente. A 11ª requisição na janela recebe
# 429, tratado pelo handler de RateLimitExceeded registrado em main.py.
# O SlowAPI exige o parâmetro `request: Request`; `response: Response` é
# usado para injetar os headers X-RateLimit-*. Justificativa em
# security/rate_limit.py e fastapi/SECURITY.md.
@limiter.limit("10/minute")
def login(
    request: Request,
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    session: Session = Depends(get_session),
) -> Token:
    # Segunda dimensão (complemento): limite por username, mesmo valor
    # (10/60s), contra credential stuffing distribuído em vários IPs.
    check_rate_limit(f"user:{form_data.username}")

    user = authenticate_user(session, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário ou senha incorretos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(data={"sub": user.username})
    return Token(access_token=access_token)
