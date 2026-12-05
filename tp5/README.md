# TP5 — Agente de atendimento ao cliente com ferramenta própria

Agente de atendimento que conversa com o cliente e, quando necessário,
chama a API FastAPI local (TP4) por HTTP via `requests`:

| Ferramenta (`@function_tool`) | Endpoint local | Entrada Pydantic |
|---|---|---|
| `classificar_intencao` | `POST /classify` | `ClassificarIntencaoInput` (`texto: str`, 1–5000) |
| `buscar_predicao` | `GET /predictions/{id}` | `BuscarPredicaoInput` (`prediction_id: str`) |

As entradas são **modelos Pydantic tipados**: o `input_schema` enviado ao
modelo é gerado de `BaseModel.model_json_schema()`, e o handler recebe uma
instância validada do modelo — nunca um dict cru. A autenticação da API
(OAuth2 `POST /auth/token`, JWT de 30 min) fica dentro das ferramentas, com
reuso e renovação automática do token.

## Como executar

```bash
# 1. Suba a API (em outro terminal), a partir de fastapi/:
fastapi/.venv/bin/uvicorn main:app --app-dir fastapi --port 8000

# 2. Credencial Anthropic: export ANTHROPIC_API_KEY=... (ou rode dentro de
#    uma sessão autenticada do Claude Code)

# 3. Demonstrações (fastapi/.venv já tem anthropic + requests):
fastapi/.venv/bin/python tp5/demos.py padrao        # base: auto + ciclo completo
fastapi/.venv/bin/python tp5/demos.py stop          # stop_on_first_tool=True
fastapi/.venv/bin/python tp5/demos.py tool_choice   # tool_choice='specific'
fastapi/.venv/bin/python tp5/demos.py any           # tool_choice='any'
fastapi/.venv/bin/python tp5/demos.py aprovacao     # wait_for_approval (interativo)
```

Variáveis de ambiente opcionais: `ATENDIMENTO_API_URL` (padrão
`http://127.0.0.1:8000`), `ATENDIMENTO_API_USERNAME/PASSWORD` (padrão
`admin`/`admin123`), `AGENTE_MODEL` (padrão `claude-opus-5`).

## Comportamento com e sem cada configuração

### `stop_on_first_tool` — quem escreve a saída final

| | `False` (padrão) | `True` |
|---|---|---|
| Após executar a ferramenta | o `tool_result` **volta ao modelo**, que produz um novo turno | o loop **encerra imediatamente** |
| Saída final | resposta em linguagem natural explicando a intenção/probabilidade | o resultado estruturado (JSON) da ferramenta |
| Turnos de modelo | ≥ 2 (chamada + resposta final) | 1 (só a chamada) |
| Custo/latência | maior | menor |
| Indicado para | atendimento conversacional | pipelines em que o JSON é consumido por código |

Demonstração: `demos.py padrao` (a) versus `demos.py stop` (b) — mesma
mensagem de cliente; em (a) o transcripto termina com a resposta do
assistente, em (b) termina com o resultado da ferramenta e o aviso
"ciclo encerrado".

> Observação: sem `stop_on_first_tool`, o modelo **vê** o resultado e pode
> reescrevê-lo/contextualizá-lo (e pode errar ao citá-lo); com ele, a saída
> é exatamente o JSON produzido pela API — fiel, porém sem texto amigável.

### `tool_choice` — quem decide usar ferramenta

| Valor | Comportamento observado |
|---|---|
| `"auto"` | o modelo **decide**, sem garantia. No demo, com o system prompt que orienta "classifique antes de responder", ele classificou até um cumprimento — mas, para mensagens triviais, pode simplesmente responder sem chamar ferramenta nenhuma. A chamada depende da decisão do modelo a cada mensagem. |
| `"any"` | o modelo é **obrigado a usar ao menos uma** ferramenta, mas escolhe qual. No demo (d), ele opta por `classificar_intencao` (a `buscar_predicao` exigiria um ID que não existe na conversa). |
| `"specific"` | a chamada é **garantida pelo contrato da API** (`tool_choice={"type": "tool"}`): no demo (c), mesmo diante de um simples cumprimento — situação em que o modelo, se pudesse, responderia sem classificar — ele é obrigado a chamar `classificar_intencao`. |
| `"none"` | nenhuma ferramenta é oferecida ao modelo (útil para desligar a classificação em atendimento puramente informativo). |

Diferença prática: `auto` deixa a decisão com o modelo (comportamento pode
variar por mensagem); `any` garante *que haja* uma chamada; `specific`
garante *qual* ferramenta será chamada — essencial quando o fluxo de
negócio exige que **toda** mensagem passe pelo classificador antes de
qualquer resposta.

### `tool_use_behavior` — o que acontece quando o modelo pede a ferramenta

| Valor | Comportamento observado |
|---|---|
| `"allow"` (padrão) | a ferramenta executa **imediatamente**, sem interação humana. O cliente nunca espera por aprovação. |
| `"wait_for_approval"` | antes de executar, o loop consulta um aprovador (padrão: prompt no terminal, demo (e)). Recusar devolve `tool_result` com `is_error=True` e o modelo se adapta (ex.: responde sem classificar ou explica a limitação). |
| `"deny"` | a execução é **sempre negada** (mesma mecânica de erro acima). Útil para depurar o raciocínio do modelo ou em ambientes sem acesso à API local. |

Com `"allow"`, falhas reais de rede/API também viram `tool_result` com
`is_error=True` — o modelo tenta se recuperar (renovando token, por
exemplo, já tratado dentro da ferramenta).

## Estrutura

- `atendente.py` — `function_tool`, modelos Pydantic, `ApiAtendimento`
  (requests), `AgenteConfig` e o loop do `AtendenteAgente`;
- `demos.py` — cinco cenários executáveis, com transcripto comentado;
- `tests/test_tp5_atendente.py` — testes de unidade (sem rede/API key).

## Notas

- O modelo de classificação usado é o artefato do TP4
  (`fastapi/ml/intent_classifier.joblib`). Conforme a análise do TP4, o
  dataset não carrega sinal que separe as intenções a partir do texto
  (desempenho próximo do acaso) — os demos aqui avaliam o **ciclo do
  agente** (quem chama a ferramenta, quando, e quem escreve a saída), não a
  qualidade da predição.
- O agente é implementado sobre a Messages API (pacote `anthropic`) em um
  loop manual, porque `tool_choice` é parâmetro nativo dessa API e
  `tool_use_behavior`/`stop_on_first_tool` são decisões de fluxo de
  controle do harness. Os nomes correspondem a opções do Claude Code/Agent
  SDK de gerações anteriores, removidas das versões atuais do SDK.
