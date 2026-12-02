"""Cliente mínimo de autenticação na API de atendimento (JWT Bearer).

Busca um token em POST /auth/token (form OAuth2 password) e o mantém em
cache de módulo para reaproveitar entre chamadas da mesma execução.
"""

import time

import requests

from config import (
    ATENDIMENTO_API_BASE,
    ATENDIMENTO_API_PASSWORD,
    ATENDIMENTO_API_USER,
    HTTP_TIMEOUT,
)

_token_cache: dict[str, float | str] = {"value": "", "exp": 0.0}


def obter_token(forcar: bool = False) -> str:
    """Retorna um JWT válido, buscando um novo se necessário.

    O cache expira 60s antes do tempo nominal (margem de segurança). Como
    a API não devolve o `expires_in`, assumimos a janela padrão de 30min
    configurada em fastapi/security/config.py (ACCESS_TOKEN_EXPIRE_MINUTES).
    """
    agora = time.time()
    if not forcar and _token_cache["value"] and float(_token_cache["exp"]) > agora:
        return str(_token_cache["value"])

    resp = requests.post(
        f"{ATENDIMENTO_API_BASE}/auth/token",
        data={"username": ATENDIMENTO_API_USER, "password": ATENDIMENTO_API_PASSWORD},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=HTTP_TIMEOUT,
    )
    resp.raise_for_status()
    token = resp.json()["access_token"]
    _token_cache["value"] = token
    _token_cache["exp"] = agora + 29 * 60  # 30min - 1min de margem
    return token
