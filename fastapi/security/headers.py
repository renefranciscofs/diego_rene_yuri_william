"""Middleware de headers de segurança HTTP.

Headers aplicados a toda resposta da API:

- ``Strict-Transport-Security`` (HSTS): instrui o navegador a só falar
  HTTPS com este host pelos próximos 2 anos, incluindo subdomínios.
  Mitiga downgrade attacks / SSL stripping. Só tem efeito real quando a
  API é servida atrás de HTTPS (ex.: proxy reverso em produção) — é
  inofensivo em desenvolvimento HTTP local, o navegador simplesmente
  ignora o header fora de um contexto HTTPS.
- ``X-Content-Type-Options: nosniff`` — impede que o navegador tente
  "adivinhar" o MIME type de uma resposta, mitigando ataques de MIME
  sniffing.
- ``X-Frame-Options: DENY`` — impede que qualquer resposta da API seja
  embutida em um ``<iframe>``, mitigando clickjacking.
- ``Content-Security-Policy`` — ver abaixo.
- ``Referrer-Policy: no-referrer`` — evita vazar a URL completa da
  requisição (que pode conter tokens/IDs em query string) para
  terceiros via header ``Referer``.

Content-Security-Policy
------------------------
Uma única CSP é aplicada a **todas** as rotas, inclusive ``/docs``. Não
há mais exceção para o Swagger UI: os assets do Swagger agora são
servidos localmente (``/static/swagger-ui-bundle.js`` e
``/static/swagger-ui.css``, montados em ``main.py``) em vez de virem de
um CDN externo, então a política pode ser restritiva e ainda assim
deixar o ``/docs`` funcionar. Isso fecha os findings do ZAP "CSP ausente
em /docs" e "SRI ausente" (SRI só se aplica a recursos de origem
externa; sem CDN, não há subresource externo a verificar).

A política:

    default-src 'none'; base-uri 'none'; frame-ancestors 'none';
    form-action 'none'; script-src 'self' 'unsafe-inline';
    style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'

Diretriz por diretriz:

- ``default-src 'none'`` — nega tudo por padrão (postura secure by
  default). Para as respostas JSON da API, essa é efetivamente a política
  inteira: nenhum recurso é carregado.
- ``base-uri 'none'`` / ``frame-ancestors 'none'`` / ``form-action 'none'``
  — bloqueiam injeção de ``<base>``, enquadramento da página
  (clickjacking, reforçando o ``X-Frame-Options``) e o envio de
  ``<form>`` para qualquer destino. Essas três diretivas NÃO usam
  ``default-src`` como fallback, por isso são declaradas explicitamente
  (o ``/docs`` não submete formulários de navegação; a autorização do
  Swagger usa ``fetch`` coberto por ``connect-src``).
- ``script-src 'self' 'unsafe-inline'`` — ``'self'`` libera o
  ``swagger-ui-bundle.js`` local; ``'unsafe-inline'`` é necessário porque
  o HTML gerado por ``get_swagger_ui_html`` do FastAPI inclui um bloco
  ``<script>`` inline que inicializa o ``SwaggerUIBundle``. O conteúdo
  desse inline varia com os parâmetros do Swagger, então não dá para fixar
  um hash estável; o FastAPI tampouco expõe um nonce para ele. O risco de
  ``'unsafe-inline'`` aqui é baixo: ``/docs`` não reflete entrada do
  usuário e os únicos scripts da página são de origem própria (não há
  mais CDN). ``'unsafe-eval'`` NÃO é usado — o bundle só recorre a
  ``new Function`` no fallback de detecção de ``globalThis`` do webpack,
  dentro de try/catch, caminho não exercido em navegadores modernos.
- ``style-src 'self' 'unsafe-inline'`` — ``'self'`` libera o
  ``swagger-ui.css`` local; ``'unsafe-inline'`` é necessário porque o
  Swagger UI injeta ``<style>`` e atributos ``style`` inline em runtime.
- ``img-src 'self' data:`` — o favicon local e os ícones do Swagger UI
  (embutidos como ``data:image/svg+xml`` no CSS).
- ``connect-src 'self'`` — o Swagger UI faz ``fetch`` do
  ``/openapi.json`` na mesma origem; sem isso o ``default-src 'none'``
  bloquearia essa requisição e a página ficaria vazia.

Usamos ``setdefault`` ao aplicar os headers para nunca sobrescrever um
valor que uma rota específica já tenha definido explicitamente.
"""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

_CSP = (
    "default-src 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'none'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'self'"
)

_SECURITY_HEADERS = {
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": _CSP,
    "Referrer-Policy": "no-referrer",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        for header, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        return response
