from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    """Tabela `user` (SQLite, ver sqlite_database.py).

    É também o objeto repassado às rotas por `get_current_user`
    (security/oauth2.py): as rotas usam `current_user.id` como `owner_id`
    das predições. Nunca é devolvido como resposta da API, então
    `hashed_password` não vaza em nenhum endpoint.
    """

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True, max_length=50)
    hashed_password: str
