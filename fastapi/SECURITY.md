# Controles de segurança aplicados

Este documento registra os controles de segurança aplicados à API (`fastapi/`) e a
justificativa técnica de cada escolha, conforme pedido na etapa de hardening do
Projeto de Bloco.

## 1. Controles OWASP Top 10 / API Security Top 10

### 1.1 Pydantic com `extra='forbid'` em todos os modelos de entrada

- Adicionado `models/base.py::StrictBaseModel`, com `model_config =
  ConfigDict(extra="forbid")`.
- `models/predict.py::PredictRequest` — único modelo usado como corpo de
  requisição (`Body`) na API hoje — passa a herdar de `StrictBaseModel`.
- Efeito: um payload em `POST /predict` com qualquer campo além de
  `ticket_subject`/`ticket_description` é rejeitado com `422 Unprocessable
  Entity`, em vez de ter o campo extra ignorado silenciosamente. Mitiga
  ataques de "mass assignment" / API3:2023 (Broken Object Property Level
  Authorization).
- `POST /auth/token` usa `OAuth2PasswordRequestForm` (dependência nativa do
  FastAPI baseada em `Form(...)`, não um `BaseModel`), então `extra='forbid'`
  não se aplica diretamente a ela — campos de formulário extras são apenas
  ignorados pelo parser, sem risco de mass assignment (não há nenhum campo
  sensível como `is_admin` no formulário de login).

### 1.2 SQLModel com queries parametrizadas (sem SQL raw)

A API persiste usuários e predições em **SQLite via SQLModel**
(`sqlite_database.py`; TP2, Questão 2):

- Banco `fastapi/database.db`, caminho resolvido a partir de `__file__` (não
  do cwd), sobrescrevível por `DATABASE_URL`. É gerado em runtime no startup
  (lifespan em `main.py`: `create_all` + seed idempotente dos usuários de
  demonstração) e **não é versionado** (`.gitignore`). Os testes usam um
  arquivo temporário. No Render (plano free, disco efêmero) o banco é
  recriado a cada deploy/restart.
- Tabelas: `user` (`id`, `username` único, `hashed_password` bcrypt — a
  senha em texto puro nunca é gravada) e `prediction` (`id` UUID4,
  `owner_id` FK → `user.id`, `source`, `text`, `intent`, `confidence`,
  `created_at`). `PRAGMA foreign_keys=ON` em cada conexão.
- Sessão por requisição via `Depends(get_session)`; o login e
  `get_current_user` carregam o usuário com
  `session.exec(select(User).where(User.username == username))`, e
  `POST /predict` / `POST /classify` gravam a predição com
  `owner_id = current_user.id`.
- Toda query é construída pela API do SQLModel, que envia os valores como
  **bind parameters** — nunca SQL montado por f-string/`%`/concatenação
  com input do usuário —, eliminando a classe de SQL Injection (OWASP
  A03:2021). Há teste (`tests/test_persistence.py`) com payload clássico
  `admin' OR '1'='1` no login → `401`.

### 1.3 Verificação de ownership (BOLA) nas rotas que retornam recursos por ID

`security/ownership.py::ensure_owner(resource_owner_id, current_user)` é
aplicado em `GET /predictions/{prediction_id}` (`routes/predict.py`), sobre a
predição lida do SQLite:

```python
prediction = session.get(Prediction, prediction_id)
if prediction is None:
    raise HTTPException(status_code=404, detail="Recurso não encontrado")
ensure_owner(prediction.owner_id, current_user)  # checagem BOLA
return prediction
```

`GET /predictions` (listagem) filtra na própria query
(`WHERE owner_id = current_user.id`), então nunca retorna predições alheias.

A função responde com `404` (não `403`) quando o usuário autenticado não é o
dono do recurso, para não confirmar a um atacante que o ID existe mas
pertence a outra pessoa (evita enumeração de recursos — OWASP API1:2023,
Broken Object Level Authorization).

## 2. Headers de segurança HTTP e CORS

Implementado em `security/headers.py` (`SecurityHeadersMiddleware`,
registrado em `main.py`), aplicado a toda resposta:

| Header | Valor | Objetivo |
| --- | --- | --- |
| `Strict-Transport-Security` | `max-age=63072000; includeSubDomains` | Força HTTPS por 2 anos, mitiga downgrade/SSL stripping (só tem efeito atrás de HTTPS) |
| `X-Content-Type-Options` | `nosniff` | Impede MIME sniffing pelo navegador |
| `X-Frame-Options` | `DENY` | Impede embutir respostas em `<iframe>` (clickjacking) |
| `Content-Security-Policy` | `default-src 'none'; frame-ancestors 'none'` | API JSON pura: política mais restritiva possível |
| `Referrer-Policy` | `no-referrer` | Evita vazar a URL (possíveis tokens/IDs) via header `Referer` |

**Exceção:** `/docs`, `/redoc` e `/openapi.json` (Swagger UI/ReDoc nativos do FastAPI)
não recebem o header `Content-Security-Policy`. Essas páginas carregam CSS/JS de um
CDN externo (`cdn.jsdelivr.net`); `default-src 'none'` bloquearia esses recursos e
deixaria a página em branco no navegador. Os demais headers de segurança continuam
aplicados normalmente a essas rotas.

CORS (`CORSMiddleware` em `main.py`) configurado com:

- `allow_origins`: allowlist explícita via variável de ambiente
  `ALLOWED_ORIGINS` (lista separada por vírgula) — nunca `"*"` em produção.
- `allow_credentials=False`: a autenticação é via Bearer token no header
  `Authorization`, não via cookies, então não há necessidade (nem é seguro)
  combinar `allow_credentials=True` com origens amplas.
- `allow_methods`/`allow_headers` restritos ao que a API realmente usa
  (`GET`, `POST`; `Authorization`, `Content-Type`).

## 3. Rate limiting em `POST /auth/token`

Implementado com a biblioteca **SlowAPI** (requisito da Questão 6 do TP2):

- `security/rate_limit.py` cria `limiter = Limiter(key_func=get_remote_address)`
  (num módulo próprio para evitar import circular entre `main.py` e `routes/auth.py`);
- `main.py` registra `app.state.limiter = limiter` e
  `app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)`;
- `routes/auth.py` decora `POST /auth/token` com `@limiter.limit("10/minute")`
  (a função recebe `request: Request`, exigido pelo SlowAPI).

**Limite escolhido: 10 requisições por minuto por cliente (IP).** A 11ª requisição
dentro da janela recebe `HTTP 429 Too Many Requests` com header `Retry-After` (RFC 6585)
e corpo `{"error": "Rate limit exceeded: 10 per 1 minute"}` — antes mesmo de a senha ser
verificada. Respostas dentro do limite trazem os headers `X-RateLimit-Limit`,
`X-RateLimit-Remaining` e `X-RateLimit-Reset`.

**Complemento por `username`:** além do SlowAPI (que identifica o cliente pelo IP), a rota
mantém um contador manual por `username` (`check_rate_limit`), com o **mesmo limite de
10 tentativas / 60 s** (`AUTH_RATE_LIMIT_MAX_ATTEMPTS`/`AUTH_RATE_LIMIT_WINDOW_SECONDS`).
Como os valores coincidem, não há conflito para um cliente único: o SlowAPI é checado
primeiro e é ele quem bloqueia a 11ª requisição. O contador por username só entra em ação
quando vários IPs atacam a mesma conta.

**Justificativa técnica:**

- OWASP API4:2023 (Unrestricted Resource Consumption) e o OWASP
  Authentication Cheat Sheet recomendam limitar tentativas de login para
  mitigar força bruta e credential stuffing.
- 10/min equilibra usabilidade e defesa: um usuário legítimo raramente faz
  mais de 2-3 tentativas de login por minuto, e o valor ainda acomoda vários
  usuários atrás de um mesmo NAT. Para um atacante, 10/min = 14.400 tentativas/dia:
  varrer um espaço de senhas numéricas de 6 dígitos levaria ~70 dias por IP/conta
  (NIST SP 800-63B §5.2.2 recomenda limitar tentativas falhas consecutivas).
- Limitar **só** por IP não impede credential stuffing distribuído (vários
  IPs testando a mesma conta); limitar **só** por username não impede um
  único IP de testar várias contas. As duas dimensões juntas cobrem ambos os
  cenários.

**Limitação conhecida:** o SlowAPI usa por padrão storage em memória de processo
(`memory://`), assim como o contador por username — suficiente para a instância única
deste projeto acadêmico. Em produção com múltiplas réplicas, basta passar
`storage_uri="redis://..."` ao `Limiter` (e mover o contador por username para Redis) para
que o limite valha globalmente. Atrás de proxy reverso, `get_remote_address` vê o IP do
proxy; nesse caso é preciso rodar o uvicorn com `--proxy-headers` / `--forwarded-allow-ips`
para que o IP real do cliente seja usado.

## Variáveis de ambiente novas

Ver `.env.example`:

```
ALLOWED_ORIGINS=http://localhost:3000
AUTH_RATE_LIMIT_MAX_ATTEMPTS=10      # complemento por username (o SlowAPI é fixo em 10/minute)
AUTH_RATE_LIMIT_WINDOW_SECONDS=60
```

## 4. Organização da autenticação e testes de token (feedback da avaliação)

- `security/config.py` foi reorganizado em seções numeradas: **(1) Autenticação (JWT +
  OAuth2PasswordBearer)**, **(2) CORS**, **(3) Rate limiting**. É o único módulo que lê o
  ambiente.
- A rota de emissão do token passou a ser definida uma única vez (`AUTH_ROUTER_PREFIX`,
  `AUTH_TOKEN_PATH`, `AUTH_TOKEN_URL`) e é usada tanto pelo router (`routes/auth.py`) quanto pelo
  `OAuth2PasswordBearer(tokenUrl=AUTH_TOKEN_URL)` (`security/oauth2.py`) — antes eram duas strings
  soltas que podiam divergir.
- `JWT_EXPIRE_MINUTES` precisa ser um inteiro positivo; caso contrário a API não inicia (falha
  segura, assim como já acontece sem `JWT_SECRET_KEY`).
- O fluxo JWT/OAuth2PasswordBearer não mudou: login → JWT HS256 com `sub`/`exp` →
  `Depends(get_current_user)` nas rotas protegidas.

Testes automatizados de token em `tests/test_security.py` (todos esperam `401`):

| Caso | Teste |
| --- | --- |
| Token ausente | `test_predict_without_token_returns_401`, `test_get_prediction_without_token_returns_401` |
| Token malformado / assinatura forjada | `test_predict_with_invalid_token_returns_401` |
| Token sem assinatura (`"alg": "none"`) | `test_predict_with_alg_none_token_returns_401` |
| Token sem a claim `sub` | `test_predict_with_token_without_sub_returns_401` |
| Token de usuário inexistente | `test_predict_with_token_for_unknown_user_returns_401` |
| Token expirado | `test_predict_with_expired_token_returns_401` |

