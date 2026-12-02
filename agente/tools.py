"""Ferramentas (@function_tool) expostas ao agente.

Duas ferramentas:

1. `classificar_intencao` — a ferramenta de CLASSIFICAÇÃO. Chama o
   endpoint POST /predict da API de atendimento (fastapi/) e devolve a
   intenção inferida. É a ferramenta usada na demonstração de
   `tool_use_behavior="stop_on_first_tool"` e de `tool_choice`.

2. `buscar_historico_pedidos` — a @function_tool ADICIONAL exigida pelo
   TP. Recebe os inputs como um modelo Pydantic tipado
   (`HistoricoPedidosInput`) e chama a API externa simulada (mock_crm.py)
   via `requests`.

As duas tools degradam com elegância: se a API-alvo estiver fora do ar,
retornam uma string de erro legível em vez de levantar exceção — assim a
demonstração de memória nunca quebra por causa de rede.
"""

import requests
from pydantic import BaseModel, Field

from agents import function_tool

from auth import obter_token
from config import ATENDIMENTO_API_BASE, CRM_API_BASE, HTTP_TIMEOUT


# --------------------------------------------------------------------------
# Ferramenta 1: classificação de intenção (chama POST /predict)
# --------------------------------------------------------------------------
class ClassificacaoInput(BaseModel):
    """Inputs tipados da ferramenta de classificação (schema Pydantic).

    Os limites (min/max_length) espelham os de PredictRequest em
    fastapi/models/predict.py, para falhar cedo antes mesmo da chamada HTTP.
    """

    ticket_subject: str = Field(
        ..., min_length=1, max_length=200, description="Assunto do ticket."
    )
    ticket_description: str = Field(
        ..., min_length=1, max_length=5000, description="Texto livre do cliente."
    )


@function_tool
def classificar_intencao(dados: ClassificacaoInput) -> str:
    """Classifica a intenção de um ticket de suporte em uma das 5 classes
    (Technical issue, Billing inquiry, Product inquiry, Refund request,
    Cancellation request). Use SEMPRE que o cliente descrever um problema
    ou pedido, antes de formular a resposta."""
    try:
        token = obter_token()
        resp = requests.post(
            f"{ATENDIMENTO_API_BASE}/predict",
            json=dados.model_dump(),
            headers={"Authorization": f"Bearer {token}"},
            timeout=HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        body = resp.json()
        return (
            f"intent={body['intent']} confidence={body['confidence']:.2f} "
            f"prediction_id={body['id']}"
        )
    except requests.RequestException as exc:
        return f"[erro ao classificar: {exc}]"


# --------------------------------------------------------------------------
# Ferramenta 2 (ADICIONAL): histórico de pedidos (chama o CRM simulado)
# --------------------------------------------------------------------------
class HistoricoPedidosInput(BaseModel):
    """Inputs tipados da ferramenta adicional (schema Pydantic)."""

    cliente_id: int = Field(
        ..., ge=1, description="Identificador numérico do cliente (ex.: 4821)."
    )
    incluir_cancelados: bool = Field(
        True, description="Se falso, omite pedidos com status 'cancelado'."
    )


@function_tool
def buscar_historico_pedidos(dados: HistoricoPedidosInput) -> str:
    """Busca o histórico de pedidos de um cliente pelo ID no sistema de
    atendimento. Use quando o cliente perguntar sobre pedidos, entregas,
    status de compra ou valores."""
    try:
        resp = requests.get(
            f"{CRM_API_BASE}/pedidos/{dados.cliente_id}",
            params={"incluir_cancelados": str(dados.incluir_cancelados).lower()},
            timeout=HTTP_TIMEOUT,
        )
        if resp.status_code == 404:
            return f"Nenhum pedido encontrado para o cliente {dados.cliente_id}."
        resp.raise_for_status()
        body = resp.json()
        linhas = [
            f"- {p['pedido']}: {p['item']} ({p['status']}) R$ {p['valor']:.2f}"
            for p in body["pedidos"]
        ]
        return f"Cliente {dados.cliente_id} — {body['total']} pedido(s):\n" + "\n".join(linhas)
    except requests.RequestException as exc:
        return f"[erro ao buscar pedidos: {exc}]"
