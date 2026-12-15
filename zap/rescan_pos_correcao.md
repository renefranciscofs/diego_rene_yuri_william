# Re-scan pós-correção — findings de CSP / SRI do OWASP ZAP

Escopo: **somente a API local** (`uvicorn` em `127.0.0.1`). Nenhum host de
terceiros foi varrido ou atacado — esta é uma verificação defensiva da nossa
própria API.

## Findings cobertos

Dois findings do scan passivo original (ver `zap/scan_passivo_zap.md`) foram
corrigidos na origem, não apenas mitigados:

1. **Content Security Policy (CSP) Header Not Set** — `http://127.0.0.1:8000/docs`
2. **Sub Resource Integrity Attribute Missing** — recursos do Swagger UI em `/docs`

### O que foi feito

- O Swagger UI do FastAPI deixou de carregar CSS/JS do CDN externo
  (`cdn.jsdelivr.net`). Os assets passaram a ser **auto-hospedados**
  (`fastapi/static/swagger-ui-bundle.js` e `swagger-ui.css`,
  `swagger-ui-dist@5.36.0`), servidos pela própria API em `/static`.
- O `/docs` padrão foi desativado (`docs_url=None`) e substituído por uma rota
  `/docs` customizada (`get_swagger_ui_html`) apontando para os assets locais.
  O ReDoc (`redoc_url=None`) também foi desativado por depender de CDN.
- A exceção que retirava o `Content-Security-Policy` de `/docs` foi **removida**
  de `fastapi/security/headers.py`. Agora **todas** as rotas, inclusive `/docs`,
  recebem a mesma CSP restritiva.
- **CSP:** `/docs` passou a trazer o header (finding 1 fechado).
- **SRI:** o SRI só se aplica a recursos de **origem externa**. Como os assets
  agora são de mesma origem (`'self'`), não há mais subresource externo a
  verificar — o finding 2 deixa de existir na origem (finding 1/2 do ZAP não
  têm mais recurso aplicável).

## Status do re-scan ZAP automatizado

O OWASP ZAP (`ZAP.app` 2.17.0) está instalado nesta máquina, mas **o re-scan
automatizado completo não pôde ser concluído neste ambiente**:

- A porta padrão do daemon ZAP (`8090`) já estava ocupada por outra ferramenta
  (Burp Suite) em execução.
- A inicialização do daemon ZAP em modo `-silent` (sem atualização de add-ons)
  não estabilizou de forma rápida/confiável no tempo disponível, e a política do
  ambiente é **não instalar nada pesado** (ex.: imagem Docker do `zap-baseline`,
  ~1 GB) por conta própria.

Portanto, **o re-scan ZAP completo deve ser rodado pelo usuário**, apontando o
ZAP **apenas para a API local** (`uvicorn` em `localhost`, porta livre). Sugestão
reprodutível:

```bash
# 1. Suba a API local (porta livre)
cd fastapi && .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8099

# 2a. ZAP baseline via Docker (se disponível/permitido)
docker run --rm --network host -t zaproxy/zap-stable \
    zap-baseline.py -t http://127.0.0.1:8099/docs

# 2b. ou pela GUI do ZAP: Quick Start -> Automated Scan -> http://127.0.0.1:8099
```

Espera-se que os alertas **"Content Security Policy (CSP) Header Not Set"** e
**"Sub Resource Integrity Attribute Missing"** não apareçam mais para `/docs`.

## Evidência equivalente (curl)

Enquanto o re-scan ZAP não é reexecutado, a eliminação dos findings é comprovada
por `curl -I`/`curl -D -` contra a API local, mostrando o header
`Content-Security-Policy` (e `Strict-Transport-Security` / HSTS) presentes em
`/docs` e em `/auth/token`, e `/docs` respondendo `200` com HTML do Swagger que
referencia apenas `/static` (sem `cdn.jsdelivr.net`).

Evidência salva em: [`pentest/evidencias/headers_pos_fix.txt`](../pentest/evidencias/headers_pos_fix.txt)

Resumo do que a evidência mostra:

```
GET /docs                  -> 200, Content-Type: text/html; Content-Security-Policy presente; HSTS presente
  corpo: <link href="/static/swagger-ui.css"> e <script src="/static/swagger-ui-bundle.js">
  (nenhuma referência a cdn.jsdelivr.net)
POST /auth/token           -> 200, Content-Security-Policy presente; HSTS presente
GET /static/swagger-ui-bundle.js -> 200 (asset de mesma origem; SRI não aplicável)
```

CSP aplicada a toda a API:

```
default-src 'none'; base-uri 'none'; frame-ancestors 'none';
script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline';
img-src 'self' data:; connect-src 'self'
```

> `'unsafe-inline'` em `script-src`/`style-src` é necessário porque o HTML do
> Swagger UI inicializa via `<script>` inline e injeta estilos em runtime; o
> conteúdo inline varia com os parâmetros, então não há hash estável nem nonce
> exposto pelo FastAPI. O risco é baixo: `/docs` não reflete entrada do usuário e
> todos os scripts são de origem própria (sem CDN). `'unsafe-eval'` não é usado.
> Detalhamento em `fastapi/security/headers.py`.
