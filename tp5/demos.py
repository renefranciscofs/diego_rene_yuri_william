"""TP5 — Demonstrações do agente de atendimento.

Cada cenário roda o mesmo agente com uma combinação diferente de
`tool_use_behavior`, `tool_choice` e `stop_on_first_tool`, imprimindo o
transcripto do ciclo. A documentação do comportamento com/sem cada
configuração está em tp5/README.md.

Pré-requisitos:
  1. API FastAPI local no ar (fastapi/.venv/bin/uvicorn main:app ...);
  2. credencial Anthropic no ambiente (ANTHROPIC_API_KEY ou o auth token
     da sessão Claude Code).

Uso:
  python demos.py [padrao|stop|tool_choice|any|aprovacao|todos]
"""

from __future__ import annotations

import argparse
import json
import sys

import anthropic

from atendente import AgenteConfig, AtendenteAgente, Atendimento

MENSAGEM_CLIENTE = (
    "Meu cartão foi cobrado duas vezes esse mês! Preciso resolver isso "
    "com urgência."
)

MENSAGEM_SEM_PEDIDO = "Bom dia! Só passei para dar um oi."


def imprimir(atendimento: Atendimento, titulo: str, config: AgenteConfig) -> None:
    print(f"\n{'=' * 70}\n{'-' * 3} {titulo}\n{'=' * 70}")
    print(
        f"tool_use_behavior={config.tool_use_behavior} | "
        f"tool_choice={config.tool_choice}"
        + (f" specific_tools={config.specific_tools}" if config.specific_tools else "")
        + f" | stop_on_first_tool={config.stop_on_first_tool}"
    )
    for evento in atendimento.historico:
        if evento["tipo"] == "assistente":
            texto = evento["texto"] or "(nenhum texto — só chamada de ferramenta)"
            print(f"\n[turno {evento['turno']}] ASSISTENTE:\n{texto}")
        else:
            print(
                f"\n[turno {evento['turno']}] FERRAMENTA {evento['nome']} "
                f"(entrada={json.dumps(evento['entrada'], ensure_ascii=False)})"
            )
            if evento["is_error"]:
                print("  -> ERRO/negada (ver conteúdo do tool_result)")
            else:
                print(
                    "  -> resultado: "
                    + json.dumps(evento["resultado"], ensure_ascii=False)
                )
    if atendimento.resposta_final:
        print(
            f"\n>>> RESPOSTA FINAL AO CLIENTE (turnos={atendimento.turnos}):\n"
            f"{atendimento.resposta_final}"
        )
    else:
        print(
            f"\n>>> CICLO ENCERRADO APÓS A FERRAMENTA "
            f"(stop_on_first_tool=True, turnos={atendimento.turnos}): "
            "a saída final é o resultado estruturado da ferramenta acima; "
            "o modelo NÃO produziu resposta em linguagem natural."
        )


def rodar(config: AgenteConfig, mensagem: str, titulo: str) -> None:
    try:
        atendimento = AtendenteAgente(config=config).atender(mensagem)
    except anthropic.AuthenticationError:
        sys.exit(
            "Sem credencial Anthropic: defina ANTHROPIC_API_KEY (ou rode "
            "dentro de uma sessão autenticada do Claude Code)."
        )
    except anthropic.APIStatusError as exc:
        sys.exit(f"Erro da API Anthropic ({exc.status_code}): {exc.message}")
    imprimir(atendimento, titulo, config)


def cenario_padrao() -> None:
    """Linha de base: o modelo decide, chama a ferramenta e ainda responde."""
    rodar(
        AgenteConfig(tool_choice="auto", stop_on_first_tool=False),
        MENSAGEM_CLIENTE,
        "(a) base — tool_choice=auto, stop_on_first_tool=False",
    )


def cenario_stop_on_first_tool() -> None:
    """stop_on_first_tool=True: o ciclo encerra após executar a ferramenta."""
    rodar(
        AgenteConfig(tool_choice="auto", stop_on_first_tool=True),
        MENSAGEM_CLIENTE,
        "(b) stop_on_first_tool=True — ciclo encerra após a ferramenta",
    )


def cenario_tool_choice() -> None:
    """tool_choice='specific': o modelo é FORÇADO a usar classificar_intencao
    mesmo quando a mensagem não pede nada."""
    rodar(
        AgenteConfig(
            tool_choice="specific",
            specific_tools=["classificar_intencao"],
        ),
        MENSAGEM_SEM_PEDIDO,
        "(c) tool_choice='specific' — forçando classificar_intencao "
        "em um simples cumprimento",
    )


def cenario_any() -> None:
    """tool_choice='any': ao menos uma ferramenta, mas o modelo escolhe qual."""
    rodar(
        AgenteConfig(tool_choice="any"),
        MENSAGEM_CLIENTE,
        "(d) tool_choice='any' — ao menos uma ferramenta, à escolha do modelo",
    )


def cenario_aprovacao() -> None:
    """tool_use_behavior='wait_for_approval': o operador aprova/recusa no
    terminal antes de cada execução."""
    rodar(
        AgenteConfig(tool_use_behavior="wait_for_approval"),
        MENSAGEM_CLIENTE,
        "(e) tool_use_behavior='wait_for_approval' — aprovação no terminal",
    )


CENARIOS = {
    "padrao": cenario_padrao,
    "stop": cenario_stop_on_first_tool,
    "tool_choice": cenario_tool_choice,
    "any": cenario_any,
    "aprovacao": cenario_aprovacao,
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "cenario",
        nargs="?",
        default="todos",
        choices=[*CENARIOS, "todos"],
        help="cenário a executar (padrão: todos)",
    )
    args = parser.parse_args()

    if args.cenario == "todos":
        for funcao in CENARIOS.values():
            funcao()
    else:
        CENARIOS[args.cenario]()


if __name__ == "__main__":
    main()
