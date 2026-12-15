from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from routes import auth, classify, health, predict
from security.config import ALLOWED_ORIGINS
from security.headers import SecurityHeadersMiddleware
from security.rate_limit import limiter
from sqlite_database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Persistência (TP2, Questão 2): cria as tabelas `user` e `prediction`
    # no SQLite (fastapi/database.db, gerado em runtime) e faz o seed
    # idempotente dos usuários de demonstração — ver sqlite_database.py.
    init_db()
    yield


app = FastAPI(
    title="Sistema de Atendimento ao Cliente com IA",
    description="API que infere a intenção por trás de um ticket de suporte.",
    version="0.1.0",
    lifespan=lifespan,
)

# Rate limit com SlowAPI (TP2, Questão 6): POST /auth/token aceita no máximo
# 10 requisições/minuto por cliente (IP) — @limiter.limit("10/minute") em
# routes/auth.py. O `limiter` é criado em security/rate_limit.py como
# Limiter(key_func=get_remote_address), para evitar import circular entre
# main.py e routes/auth.py; aqui ele é registrado na app e o estouro do
# limite (RateLimitExceeded) vira HTTP 429 com Retry-After.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS: allowlist explícita de origens configurada via ALLOWED_ORIGINS
# (.env). allow_credentials=False porque a autenticação é via Bearer
# token no header Authorization, não via cookies — ver security/config.py.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

# Headers de segurança (HSTS, X-Frame-Options, X-Content-Type-Options,
# CSP, Referrer-Policy) em toda resposta — ver security/headers.py.
app.add_middleware(SecurityHeadersMiddleware)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(predict.router)
app.include_router(classify.router)
