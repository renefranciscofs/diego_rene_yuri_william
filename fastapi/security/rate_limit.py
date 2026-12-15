"""Rate limiting para o endpoint de autenticação (``POST /auth/token``).

Escolha e justificativa técnica
--------------------------------
OWASP API4:2023 (Unrestricted Resource Consumption) e o OWASP
Authentication Cheat Sheet recomendam limitar tentativas de login para
mitigar ataques de força bruta e credential stuffing. Sem um limite, um
atacante pode testar milhares de combinações de usuário/senha por
segundo contra ``/auth/token``.

Limite escolhido: **10 requisições por minuto**, em duas dimensões:

1. **Por cliente (IP) — SlowAPI** (requisito da Questão 6 do TP2).
   ``limiter = Limiter(key_func=get_remote_address)`` é definido aqui e
   aplicado em ``routes/auth.py`` com ``@limiter.limit("10/minute")``.
   ``main.py`` registra ``app.state.limiter`` e o handler de
   ``RateLimitExceeded`` (``_rate_limit_exceeded_handler``), que responde
   ``429 Too Many Requests`` com ``Retry-After``. O ``limiter`` vive neste
   módulo (e não em ``main.py``) para evitar import circular entre
   ``main.py`` e ``routes/auth.py``.
2. **Por ``username`` — complemento manual** (``check_rate_limit``), com
   o mesmo limite (10 / 60s, configurável via
   ``AUTH_RATE_LIMIT_MAX_ATTEMPTS``/``AUTH_RATE_LIMIT_WINDOW_SECONDS``).
   O SlowAPI identifica o cliente pelo IP; isso não impede credential
   stuffing distribuído (muitos IPs testando a mesma conta-alvo). O
   contador por username cobre esse cenário. Como usa o mesmo valor do
   SlowAPI, para um único cliente os dois limites coincidem e não há
   conflito: o SlowAPI (checado antes) é quem responde a 11ª requisição.

- **Por que 10/min?** Equilíbrio entre usabilidade e defesa contra brute
  force: um usuário legítimo raramente faz mais de 2-3 tentativas de login
  por minuto (mesmo errando a senha), e 10/min ainda acomoda clientes
  atrás de NAT compartilhado. Para um atacante, 10 tentativas/min = 14.400
  por dia: varrer um espaço de senhas numéricas de 6 dígitos (10^6) levaria
  cerca de 70 dias por conta/IP, o que torna o ataque impraticável (NIST
  SP 800-63B §5.2.2 recomenda limitar tentativas falhas consecutivas).
- **Armazenamento:** ambos usam memória de processo (padrão do SlowAPI,
  ``memory://``), suficiente para a instância única deste projeto. Com
  múltiplas réplicas, basta passar ``storage_uri="redis://..."`` ao
  ``Limiter`` (e trocar o ``dict`` do contador por username por Redis)
  para que o limite valha globalmente.

A resposta ao exceder o limite é ``HTTP 429 Too Many Requests`` com
header ``Retry-After``, conforme RFC 6585.
"""

import time
from collections import defaultdict
from threading import Lock

from fastapi import HTTPException, status
from slowapi import Limiter
from slowapi.util import get_remote_address

from security.config import (
    AUTH_RATE_LIMIT_MAX_ATTEMPTS,
    AUTH_RATE_LIMIT_WINDOW_SECONDS,
)

# Limite por cliente (IP) via SlowAPI. headers_enabled=True faz o SlowAPI
# devolver X-RateLimit-* nas respostas e Retry-After no 429.
limiter = Limiter(key_func=get_remote_address, headers_enabled=True)

_attempts_by_key: dict[str, list[float]] = defaultdict(list)
_lock = Lock()


def _prune_and_count(key: str, now: float) -> int:
    window_start = now - AUTH_RATE_LIMIT_WINDOW_SECONDS
    attempts = [ts for ts in _attempts_by_key[key] if ts > window_start]
    _attempts_by_key[key] = attempts
    return len(attempts)


def check_rate_limit(key: str) -> None:
    """Levanta HTTP 429 se ``key`` (ex.: ``user:...``) já acumulou
    ``AUTH_RATE_LIMIT_MAX_ATTEMPTS`` tentativas dentro da janela de
    ``AUTH_RATE_LIMIT_WINDOW_SECONDS``. Caso contrário, registra a
    tentativa atual. Complementa o limite por IP do SlowAPI."""
    now = time.monotonic()
    with _lock:
        count = _prune_and_count(key, now)
        if count >= AUTH_RATE_LIMIT_MAX_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Muitas tentativas de login. Tente novamente em instantes.",
                headers={"Retry-After": str(AUTH_RATE_LIMIT_WINDOW_SECONDS)},
            )
        _attempts_by_key[key].append(now)


def reset_rate_limits() -> None:
    """Zera os dois limitadores (SlowAPI e por username). Usado pelos
    testes para isolar o estado em memória entre casos de teste."""
    limiter.reset()
    with _lock:
        _attempts_by_key.clear()
