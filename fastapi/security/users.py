from passlib.context import CryptContext
from sqlmodel import Session, select

from models.user import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Usuários de demonstração, usados apenas como SEED da tabela `user`
# (sqlite_database.seed_users, no startup). Só o hash bcrypt é gravado no
# banco; as senhas de demonstração são as mesmas documentadas no README.
SEED_USERS: dict[str, str] = {
    "admin": pwd_context.hash("admin123"),
    # Segundo usuário de demonstração, necessário para exercitar a checagem
    # de ownership (BOLA) entre usuários distintos em GET /predictions/{id}.
    "analista": pwd_context.hash("analista123"),
}


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_user(session: Session, username: str) -> User | None:
    # Query parametrizada pelo SQLModel (bind parameter): sem superfície de
    # SQL injection — nunca montar SQL com f-string/% a partir do username.
    return session.exec(select(User).where(User.username == username)).first()


def authenticate_user(session: Session, username: str, password: str) -> User | None:
    user = get_user(session, username)
    if not user or not verify_password(password, user.hashed_password):
        return None
    return user
