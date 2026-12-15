RELATÓRIO DO SCAN PASSIVO COM OWASP ZAP: FINDINGS DE SEVERIDADE MÉDIA E ALTA 


Authentication Credentials Captured.

1.1. Finding
	Authentication Credentials Captured.
1.2. Severidade
	High.
1.3. Confiança
	Não listada.
1.4. URL afetada
	http://127.0.0.1:8000/auth/token
1.5. O que foi detectado
	O OWASP ZAP detectou que o endpoint /auth/token utiliza autenticação Basic Authentication, transmitindo as credenciais no cabeçalho da requisição.
1.6. Por que é um problema
	Basic Authentication não fornece criptografia das credenciais por si só. As credenciais podem ser recuperadas por alguém capaz de interceptar o tráfego, especialmente quando a comunicação ocorre por HTTP em vez de HTTPS. 
No ambiente local, a URL utilizada pelo teste é http://127.0.0.1:8000/auth/token. Portanto, a comunicação não está protegida por TLS.
1.7. Correção realizada
A correção deve garantir que, em ambiente de produção, o endpoint de autenticação seja disponibilizado exclusivamente por HTTPS, impedindo que credenciais sejam transmitidas por conexões HTTP não protegidas. 
Neste projeto, a API foi desenvolvida para fins de demonstração e execução em ambiente local. Dessa forma, o uso de HTTP está restrito ao ambiente de desenvolvimento local e não representa a configuração prevista para um ambiente de produção. 
Em uma eventual implantação em produção, a comunicação deverá ser protegida por HTTPS, garantindo a confidencialidade das credenciais e reduzindo o risco de interceptação de informações durante o processo de autenticação.
1.8. Validação
Após a correção/configuração de HTTPS, executar novamente o passive scan do ZAP e verificar se o alerta Authentication Credentials Captured não é mais reportado para /auth/token.
1.9. Risco aceito, se não corrigido
No ambiente local de desenvolvimento, o risco pode ser aceito temporariamente porque a API está vinculada a 127.0.0.1. Entretanto, esse risco não deve ser aceito em um ambiente exposto à rede. HTTPS deve ser utilizado antes da implantação.

Content Security Policy Header Not Set

2.1. Finding
		Content Security Policy (CSP) Header Not Set 
2.2. Severidade
	Medium
2.3. Confiança
Não listada.
2.4. URL afetada
	http://127.0.0.1:8000/docs 
2.5. O que foi detectado
	O ZAP detectou que a resposta da página /docs não contém o cabeçalho Content-Security-Policy.
2.6. Por que é um problema
	Uma CSP permite restringir quais scripts, estilos, imagens e outros recursos podem ser carregados pelo navegador. A ausência desse cabeçalho reduz uma camada de proteção contra determinados ataques, incluindo XSS e injeção de conteúdo. 
2.7. Correção efetuada (CORRIGIDO)
	O cabeçalho Content-Security-Policy passou a ser aplicado a TODAS as rotas da API, inclusive /docs. Em security/headers.py havia uma exceção que removia o CSP de /docs porque o Swagger UI carregava CSS/JS do CDN externo (cdn.jsdelivr.net) e o CSP restritivo deixaria a página em branco. Essa exceção foi REMOVIDA: os assets do Swagger agora são auto-hospedados em fastapi/static/ (swagger-ui-dist@5.36.0) e servidos pela própria API em /static, via rota /docs customizada (get_swagger_ui_html com swagger_js_url/swagger_css_url locais; docs_url=None desativa o /docs padrão). A CSP aplicada é:
	default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'
	O 'unsafe-inline' em script-src/style-src é necessário porque o HTML do Swagger inicializa via <script> inline e injeta estilos em runtime (conteúdo variável, sem hash estável nem nonce exposto pelo FastAPI); 'unsafe-eval' NÃO é usado. Detalhamento em fastapi/security/headers.py.
2.8. Validação
	Re-scan do OWASP ZAP (2.17.0) executado SOMENTE contra a API local: o alerta "Content Security Policy (CSP) Header Not Set" NÃO aparece mais para /docs — relatório em zap/rescan_pos_correcao.html e resumo em zap/rescan_pos_correcao.md. Evidência via curl do header presente em /docs e /auth/token em pentest/evidencias/headers_pos_fix.txt; teste automatizado em tests/test_security.py (test_csp_and_hsts_headers_present, test_docs_returns_200_and_swagger_html).

Cross-Domain Misconfiguration 

3.1. Finding
	Cross-Domain Misconfiguration.
3.2. Severidade
	Medium.
3.3. Confiança
	Não listada.
3.4. URL afetada
https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js
https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css
3.5. O que foi detectado
	O ZAP identificou o cabeçalho: Access-Control-Allow-Origin: * nos recursos disponibilizados pelo CDN jsDelivr utilizados pelo Swagger UI. Entretanto, a configuração CORS da aplicação FastAPI é restritiva.
3.6. Por que é um problema
	O valor Access-Control-Allow-Origin: * pode representar um risco quando aplicado a uma API que disponibiliza dados sensíveis, pois permite requisições cross-origin de qualquer origem em determinadas situações. Porém, esse não é o caso da configuração apresentada da aplicação. O alerta do ZAP refere-se aos recursos estáticos externos do jsDelivr, enquanto o CORS da API utiliza ALLOWED_ORIGINS e não permite credenciais via cookies. Portanto, o finding não evidencia uma configuração CORS permissiva na própria API.
3.7. Correção realizada
Nenhuma alteração no CORS da aplicação é necessária com base neste finding. 
3.8. Validação
	A configuração deve ser validada diretamente contra a API, e não contra o CDN. 
3.9. Risco aceito, se não corrigido
	O finding pode ser aceito como risco de terceiro.

Sub Resource Integrity Attribute Missing.

4.1. Finding
	Sub Resource Integrity Attribute Missing.
4.2. Severidade
	Medium.
4.3. Confiança
	Não listada.
4.4. URL afetada
	http://127.0.0.1:8000/docs
	https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css
	https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js
4.5. O que foi detectado
	Os recursos externos carregados pelo Swagger UI não possuem o atributo integrity="..."
4.6. Por que é um problema
Subresource Integrity permite que o navegador verifique se o arquivo recebido de um servidor externo corresponde exatamente ao arquivo esperado. Sem SRI, se o conteúdo de um recurso externo fosse alterado, o navegador poderia carregar o conteúdo modificado.
4.7. Correção efetuada (CORRIGIDO)
	O SRI (atributo integrity="...") só se aplica a recursos de ORIGEM EXTERNA (cross-origin), permitindo ao navegador verificar que o arquivo recebido de um servidor de terceiros corresponde ao esperado. A correção eliminou a dependência externa na raiz: o Swagger UI deixou de carregar CSS/JS do CDN jsDelivr e passou a servir esses arquivos da PRÓPRIA API, auto-hospedados em fastapi/static/ (swagger-ui-dist@5.36.0), referenciados como /static/swagger-ui-bundle.js e /static/swagger-ui.css. Como os recursos agora são de MESMA ORIGEM ('self'), não há mais subresource externo a verificar — o atributo integrity deixa de ser aplicável e o finding não tem mais recurso-alvo. (Para mesma origem, a integridade já é garantida pelo próprio controle do servidor; a CSP restritiva — ver finding 2 — limita script-src/style-src a 'self'.)
4.8. Validação
	Re-scan do OWASP ZAP (2.17.0) executado SOMENTE contra a API local: o alerta "Sub Resource Integrity Attribute Missing" NÃO aparece mais — relatório em zap/rescan_pos_correcao.html e resumo em zap/rescan_pos_correcao.md. O corpo de /docs referencia apenas /static (sem cdn.jsdelivr.net) — ver pentest/evidencias/headers_pos_fix.txt e o teste tests/test_security.py::test_docs_returns_200_and_swagger_html (que verifica a ausência de "cdn.jsdelivr.net" e a presença dos assets locais).



