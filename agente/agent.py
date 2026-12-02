"""Definição do agente de atendimento ao cliente.

Expõe uma fábrica `construir_agente(...)` que monta o agente em três
configurações, para a demonstração exigida pelo TP:

  modo="padrao"       -> tool_use_behavior padrão ("run_llm_again"):
                         após a tool, o LLM roda de novo e redige a
                         resposta final em linguagem natural.
  modo="stop_on_tool" -> tool_use_behavior="stop_on_first_tool":
                         a saída CRUA da primeira tool vira a resposta
                         final; o ciclo encerra sem nova chamada ao LLM.
  modo="forcar_tool"  -> tool_choice fixado em "classificar_intencao":
                         o modelo é OBRIGADO a chamar essa tool na
                         primeira volta (em vez de decidir sozinho).

A memória persistente é responsabilidade do chamador: passe uma
SQLiteSession para Runner.run (ver demo_memoria.py / memoria.py).
"""

from agents import Agent, ModelSettings

from config import OPENAI_AGENT_MODEL
from tools import buscar_historico_pedidos, classificar_intencao

INSTRUCOES = """\
Você é o agente de atendimento ao cliente da loja de tecnologia. Seu
trabalho é: (1) entender a mensagem do cliente, (2) classificar a
intenção com a ferramenta `classificar_intencao` antes de responder, e
(3) formular uma resposta curta, cordial e em português do Brasil.

Quando o cliente perguntar sobre pedidos, entregas ou valores, use
`buscar_historico_pedidos` com o ID informado. Nunca invente números de
pedido, status ou valores — use sempre o que a ferramenta retornar.

Aproveite o histórico da conversa: se o cliente já informou nome, ID ou
número de pedido antes, não peça de novo.
"""

TOOLS = [classificar_intencao, buscar_historico_pedidos]


def construir_agente(modo: str = "padrao") -> Agent:
    """Monta o agente na configuração pedida (ver docstring do módulo)."""
    if modo == "padrao":
        return Agent(
            name="Atendimento",
            instructions=INSTRUCOES,
            model=OPENAI_AGENT_MODEL,
            tools=TOOLS,
            # tool_use_behavior default = "run_llm_again"
        )
    if modo == "stop_on_tool":
        return Agent(
            name="Atendimento (stop_on_first_tool)",
            instructions=INSTRUCOES,
            model=OPENAI_AGENT_MODEL,
            tools=TOOLS,
            tool_use_behavior="stop_on_first_tool",
        )
    if modo == "forcar_tool":
        return Agent(
            name="Atendimento (tool_choice forçado)",
            instructions=INSTRUCOES,
            model=OPENAI_AGENT_MODEL,
            tools=TOOLS,
            model_settings=ModelSettings(tool_choice="classificar_intencao"),
        )
    raise ValueError(f"modo desconhecido: {modo!r}")
