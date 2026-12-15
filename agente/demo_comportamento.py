"""Demonstração de tool_use_behavior e tool_choice (comparado ao padrão).

Roda o MESMO input em configurações diferentes e mostra o efeito:

A) tool_use_behavior
   - padrao        ("run_llm_again"): após a tool de classificação, o LLM
     roda de novo e redige uma resposta em linguagem natural.
   - stop_on_tool  ("stop_on_first_tool"): a saída CRUA da tool vira a
     resposta final; o LLM NÃO roda de novo.

B) tool_choice
   - padrao (auto): diante de um "Bom dia!" o modelo decide NÃO usar tool.
   - forcar_tool   (tool_choice="classificar_intencao"): o modelo é
     OBRIGADO a chamar a tool de classificação mesmo nesse caso.

Requer OPENAI_API_KEY no ambiente. As APIs (fastapi/ e mock_crm) podem
estar fora do ar: as tools devolvem string de erro e a demonstração do
COMPORTAMENTO (rodar/não rodar, chamar/não chamar) continua válida.
"""

from agents import Runner, SQLiteSession

from agent import construir_agente


def _conta_tool_calls(resultado) -> int:
    return sum(1 for i in resultado.new_items if type(i).__name__ == "ToolCallItem")


def demo_tool_use_behavior() -> None:
    print("=" * 72)
    print("A) tool_use_behavior — mesma mensagem, duas configurações")
    print("=" * 72)
    msg = "Não consigo conectar meu notebook no Wi-Fi, a rede nem aparece."

    for modo, rotulo in [("padrao", "PADRÃO (run_llm_again)"),
                         ("stop_on_tool", "stop_on_first_tool")]:
        agente = construir_agente(modo)
        # Sessão em memória e isolada por execução (sem persistir aqui).
        res = Runner.run_sync(agente, msg, session=SQLiteSession(f"demo-tub-{modo}"))
        print(f"\n--- {rotulo} ---")
        print(f"tool calls: {_conta_tool_calls(res)}")
        print(f"final_output: {res.final_output!r}")

    print(
        "\nLeitura: no PADRÃO, final_output é uma frase cordial redigida "
        "pelo LLM depois da tool. Com stop_on_first_tool, final_output é a "
        "string crua retornada pela tool (intent=... probability=...), sem "
        "segunda volta do modelo."
    )


def demo_tool_choice() -> None:
    print("\n" + "=" * 72)
    print("B) tool_choice — mensagem que normalmente NÃO dispararia a tool")
    print("=" * 72)
    msg = "Bom dia!"

    for modo, rotulo in [("padrao", "PADRÃO (tool_choice=auto)"),
                         ("forcar_tool", 'tool_choice="classificar_intencao"')]:
        agente = construir_agente(modo)
        res = Runner.run_sync(agente, msg, session=SQLiteSession(f"demo-tc-{modo}"))
        print(f"\n--- {rotulo} ---")
        print(f"classificar_intencao foi chamada? {_conta_tool_calls(res) > 0}")
        print(f"final_output: {res.final_output!r}")

    print(
        "\nLeitura: com auto, o modelo responde ao 'Bom dia!' sem classificar. "
        "Com tool_choice fixado, ele é obrigado a chamar classificar_intencao "
        "mesmo sem um ticket real — útil para garantir uma etapa, arriscado "
        "como padrão (pode classificar o que não deve)."
    )


if __name__ == "__main__":
    demo_tool_use_behavior()
    demo_tool_choice()
