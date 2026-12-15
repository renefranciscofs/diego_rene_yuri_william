# Agente de Atendimento ao Cliente (TP5)

Agente construído com o **OpenAI Agents SDK** que classifica a intenção de
um ticket, consulta o histórico de pedidos do cliente e mantém o contexto
da conversa em **memória persistente** entre execuções.

## Componentes

| Arquivo | Papel |
|---|---|
| `config.py` | Configuração via ambiente (`.env`). Nenhum segredo no código. |
| `auth.py` | Obtém e cacheia o JWT da API de atendimento (`POST /auth/token`). |
| `tools.py` | As duas `@function_tool` com **inputs Pydantic tipados**. |
| `agent.py` | Fábrica do agente nos 3 modos (padrão / `stop_on_first_tool` / `tool_choice`). |
| `mock_crm.py` | API externa **simulada** (histórico de pedidos + FAQ) chamada via `requests`. |
| `demo_memoria.py` | Demonstra a memória persistente entre processos (SQLiteSession). |
| `demo_comportamento.py` | Demonstra `tool_use_behavior` e `tool_choice` vs. o padrão. |

As ferramentas:

- **`classificar_intencao`** (classificação) — inputs `ClassificacaoInput`
  (`ticket_subject`, `ticket_description`). Chama `POST /classify` da API
  deste repositório (pasta `fastapi/`), que serve o modelo treinado no TP4;
  assunto e descrição são enviados concatenados no campo `text`.
- **`buscar_historico_pedidos`** (adicional) — inputs
  `HistoricoPedidosInput` (`cliente_id: int`, `incluir_cancelados: bool`).
  Chama o CRM simulado (`mock_crm.py`) via `requests`.

## Instalação

```bash
cd agente
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # edite e coloque sua OPENAI_API_KEY
```

## Execução (3 terminais)

```bash
# 1) API de atendimento (na raiz do repo)
uvicorn main:app --app-dir fastapi --port 8000 --reload
#    exige JWT_SECRET_KEY no ambiente/.env da API (ver fastapi/.env.example)

# 2) CRM externo simulado
uvicorn mock_crm:app --app-dir agente --port 8001 --reload

# 3) Demos (no venv do agente, dentro de agente/)
```

### Demo 1 — Memória persistente entre execuções

Dois **processos separados**, mesmo `session_id`. O segundo lembra do primeiro:

```bash
python demo_memoria.py conversa-01 "Oi, meu nome é William e meu pedido é o 4821."
python demo_memoria.py conversa-01 "Qual era mesmo o número do meu pedido?"
#   -> o agente responde 4821, recuperado do histórico gravado em agente/memoria.db
```

Prova de que persiste em disco:

```bash
sqlite3 agente/memoria.db ".tables"
```

### Demo 2 — tool_use_behavior e tool_choice

```bash
python demo_comportamento.py
```

## Diferença de comportamento (com e sem cada configuração)

### `tool_use_behavior`

| Config | O que acontece após a tool de classificação | `final_output` |
|---|---|---|
| **Padrão** (`run_llm_again`) | O LLM roda **de novo** com o resultado da tool e redige a resposta. | Frase cordial em linguagem natural (ex.: *"Entendi, parece um problema técnico de conexão. Vou te ajudar..."*). |
| `stop_on_first_tool` | O ciclo **encerra** assim que a primeira tool retorna; o LLM não roda de novo. | A **string crua** da tool (ex.: `intent=Product inquiry probability=0.40`). |

**Quando usar cada um:** `stop_on_first_tool` é ideal quando a tool já
produz a saída final desejada (ex.: um classificador cujo rótulo é a
resposta), economizando uma chamada ao LLM e removendo a chance de o
modelo reescrever/alucinar em cima do resultado. O padrão é melhor quando
você quer uma resposta conversacional construída a partir do resultado.

### `tool_choice`

| Config | Diante de uma mensagem trivial (*"Bom dia!"*) |
|---|---|
| **Padrão** (`auto`) | O modelo decide sozinho e **não** chama a tool — apenas responde. |
| `tool_choice="classificar_intencao"` | O modelo é **obrigado** a chamar a tool de classificação, mesmo sem um ticket real. |

**Quando usar cada um:** forçar a tool garante uma etapa obrigatória do
fluxo (útil em pipelines onde a classificação é mandatória), mas aplicada
como padrão ela faz o agente classificar até saudações — por isso o SDK,
após a primeira chamada forçada, reseta `tool_choice` para `auto`
(`reset_tool_choice=True`) e evita laço infinito de tool.

> **Uso de IA:** este agente e seus demos foram desenvolvidos com apoio de
> IA (Claude, Anthropic — nov/2026), revisados e integrados ao contrato da
> API deste repositório. Ver citação no relatório/entrega.
