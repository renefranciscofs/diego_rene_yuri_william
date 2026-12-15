from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt import InvalidTokenError
from sqlmodel import Session

from models.user import User
from security.config import AUTH_TOKEN_URL
from security.jwt import decode_access_token
from security.users import get_user
from sqlite_database import get_session

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=AUTH_TOKEN_URL)


def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: Session = Depends(get_session),
) -> User:
    """Dependency das rotas protegidas. Responde 401 (com
    WWW-Authenticate: Bearer) para token ausente — já no
    OAuth2PasswordBearer —, malformado, com assinatura inválida, expirado,
    sem claim "sub" ou de um usuário que não existe mais. O usuário é
    carregado do banco (tabela `user`), expondo `current_user.id` às rotas."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Não foi possível validar as credenciais",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        username = payload.get("sub")
        if username is None:
            raise credentials_exception
    except InvalidTokenError:
        raise credentials_exception

    user = get_user(session, username)
    if user is None:
        raise credentials_exception
    return user
