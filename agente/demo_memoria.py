"""Demonstração da MEMÓRIA PERSISTENTE entre execuções (SQLiteSession).

Cada execução deste script é um PROCESSO NOVO. A SQLiteSession aponta
para um arquivo em disco (config.MEMORIA_DB_PATH) e é identificada por um
`session_id`. Como o histórico é gravado no SQLite, ele sobrevive ao
fechamento do programa: rode duas vezes com o MESMO session_id e o agente
lembra do que foi dito na execução anterior.

Uso:
    python demo_memoria.py <session_id> "<mensagem>"

Sequência de demonstração (dois processos distintos, mesmo session_id):
    python demo_memoria.py conversa-01 "Oi, meu nome é William e meu pedido é o 4821."
    python demo_memoria.py conversa-01 "Qual era mesmo o número do meu pedido?"
                                        ^ o agente responde 4821, vindo do histórico persistido.

Inspecione o banco a qualquer momento:
    sqlite3 agente/memoria.db ".tables"      # lista as tabelas criadas pela SQLiteSession
    sqlite3 agente/memoria.db "SELECT * FROM sqlite_master WHERE type='table';"
"""

import sys

from agents import Runner, SQLiteSession

from agent import construir_agente
from config import MEMORIA_DB_PATH


def main() -> None:
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    session_id = sys.argv[1]
    mensagem = sys.argv[2]

    # Mesmo session_id + mesmo arquivo .db => histórico persiste entre execuções.
    session = SQLiteSession(session_id, MEMORIA_DB_PATH)
    agente = construir_agente("padrao")

    print(f"[session={session_id}] cliente> {mensagem}")
    resultado = Runner.run_sync(agente, mensagem, session=session)
    print(f"[session={session_id}] agente > {resultado.final_output}")

    # Quantas mensagens já há no histórico persistido desta conversa.
    historico = session.get_items()
    print(f"[session={session_id}] (itens no histórico persistido: {len(historico)})")


if __name__ == "__main__":
    main()
