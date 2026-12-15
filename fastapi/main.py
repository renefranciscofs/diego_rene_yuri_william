from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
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


# docs_url=None / redoc_url=None: desativamos as rotas padrão de
# documentação. O Swagger UI padrão (/docs) carrega CSS/JS de um CDN
# externo (cdn.jsdelivr.net), o que gerava os findings do ZAP "CSP
# ausente em /docs" e "SRI ausente". Servimos uma rota /docs customizada
# com os assets locais (ver abaixo). O ReDoc (/redoc) também depende de
# CDN externo e não é auto-hospedado aqui, então fica desativado para que
# a CSP restritiva valha para toda a API sem deixar uma página quebrada.
app = FastAPI(
    title="Sistema de Atendimento ao Cliente com IA",
    description="API que infere a intenção por trás de um ticket de suporte.",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
)

# Assets do Swagger UI servidos localmente (auto-hospedados), resolvidos
# a partir de __file__ para funcionar independentemente do diretório de
# trabalho. Baixados de swagger-ui-dist@5.36.0 (versão compatível com o
# FastAPI instalado) e versionados em fastapi/static/ — não são segredo.
_STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.get("/docs", include_in_schema=False)
def custom_swagger_ui_html() -> HTMLResponse:
    # Swagger UI apontando para os assets locais (/static) em vez do CDN.
    # Com isso, /docs não carrega mais recursos de origem externa: a CSP
    # restritiva (security/headers.py) deixa a página funcionar e não há
    # subresource externo exigindo SRI.
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=f"{app.title} - Swagger UI",
        swagger_js_url="/static/swagger-ui-bundle.js",
        swagger_css_url="/static/swagger-ui.css",
        swagger_favicon_url="/static/favicon.png",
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
