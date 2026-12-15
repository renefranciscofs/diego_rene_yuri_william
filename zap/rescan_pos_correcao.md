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

## Re-scan ZAP executado (passive scan)

O OWASP ZAP (`ZAP.app` 2.17.0, `/Applications/ZAP.app/Contents/Java/zap.sh`) foi
executado em modo daemon **somente contra a API local** — nenhum host de
terceiros/deploy foi varrido.

Como foi feito (reprodutível):

```bash
# 1. API local em porta livre
cd fastapi && .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8099

# 2. ZAP em daemon, modo -silent (sem baixar add-ons), porta livre 8091
#    (a 8090 padrao estava ocupada por outra ferramenta nesta maquina)
/Applications/ZAP.app/Contents/Java/zap.sh -daemon -silent \
    -host 127.0.0.1 -port 8091 -config api.disablekey=true

# 3. Acessar as URLs do alvo pelo proxy do ZAP (dispara o passive scan),
#    spider do alvo, aguardar a fila do pscan e exportar o relatorio HTML
ZAP=http://127.0.0.1:8091 ; T=http://127.0.0.1:8099
for u in /docs /openapi.json /static/swagger-ui-bundle.js /static/swagger-ui.css \
         /static/favicon.png /health ; do
  curl -s -o /dev/null "$ZAP/JSON/core/action/accessUrl/?url=$T$u" ; done
curl -s "$ZAP/JSON/spider/action/scan/?url=$T/"            # spider
curl -s "$ZAP/OTHER/core/other/htmlreport/" -o zap/rescan_pos_correcao.html
```

### Resultado

Relatório HTML exportado: [`zap/rescan_pos_correcao.html`](rescan_pos_correcao.html)
(ZAP 2.17.0). Os dois findings originais **NÃO aparecem mais** para `/docs`:

- "Content Security Policy (CSP) Header Not Set" — **ausente** (0 ocorrências).
- "Sub Resource Integrity Attribute Missing" — **ausente** (0 ocorrências).

Alertas que o ZAP ainda reporta (nenhum é um dos dois findings fechados):

| Alerta | Risco | Nota |
|---|---|---|
| CSP: `script-src unsafe-inline` | Medium | Esperado/justificado: o HTML do Swagger inicializa via `<script>` inline (conteúdo variável; sem hash estável nem nonce exposto pelo FastAPI). Só aparece porque **o CSP agora existe** e é analisado. |
| CSP: `style-src unsafe-inline` | Medium | Esperado/justificado: o Swagger UI injeta `<style>`/estilos inline em runtime. |
| Timestamp Disclosure - Unix | Low | Falso-positivo: números no `swagger-ui-bundle.js` minificado interpretados como timestamps. |
| Information Disclosure - Suspicious Comments | Informational | Comentário no template do Swagger (`SwaggerUIBundle is now available`). |
| Modern Web Application | Informational | Apenas informativo (SPA detectada). |

> Observação: o alerta "CSP: Failure to Define Directive with No Fallback" que
> aparecia na primeira passada foi eliminado ao declarar `form-action 'none'`
> explicitamente (essa diretiva não usa `default-src` como fallback).

## Evidência complementar (curl)

A presença do header `Content-Security-Policy` (e `Strict-Transport-Security` /
HSTS) em `/docs` e `/auth/token`, com `/docs` respondendo `200` e HTML do Swagger
referenciando apenas `/static` (sem `cdn.jsdelivr.net`), também está capturada via
`curl` em:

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
form-action 'none'; script-src 'self' 'unsafe-inline';
style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'
```

> `'unsafe-inline'` em `script-src`/`style-src` é necessário porque o HTML do
> Swagger UI inicializa via `<script>` inline e injeta estilos em runtime; o
> conteúdo inline varia com os parâmetros, então não há hash estável nem nonce
> exposto pelo FastAPI. O risco é baixo: `/docs` não reflete entrada do usuário e
> todos os scripts são de origem própria (sem CDN). `'unsafe-eval'` não é usado.
> Detalhamento em `fastapi/security/headers.py`.
