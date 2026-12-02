"""API externa SIMULADA de atendimento/CRM.

Existe só para a `@function_tool` adicional do agente ter um destino HTTP
real para chamar via `requests` (requisito do TP: "chamar a API FastAPI
local ou uma API externa simulada via requests"). Os dados são fixos e
determinísticos — não há banco de dados nem estado.

Subir (porta 8001):
    uvicorn mock_crm:app --app-dir agente --port 8001 --reload
"""

from fastapi import FastAPI, HTTPException, Query

app = FastAPI(
    title="CRM de Atendimento (mock)",
    description="API simulada: histórico de pedidos e FAQ por categoria.",
    version="1.0.0",
)

# Base fixa de pedidos por cliente (id -> lista de pedidos).
_PEDIDOS: dict[int, list[dict]] = {
    4821: [
        {"pedido": "P-4821-01", "item": "Notebook UltraSlim 14", "status": "entregue", "valor": 4299.00},
        {"pedido": "P-4821-02", "item": "Mouse sem fio", "status": "em transporte", "valor": 149.90},
        {"pedido": "P-4821-03", "item": "Capa de notebook", "status": "cancelado", "valor": 89.90},
    ],
    1007: [
        {"pedido": "P-1007-01", "item": "Smartphone Z Pro", "status": "entregue", "valor": 3599.00},
    ],
}

# FAQ por categoria (as 5 intenções do dataset, em minúsculas).
_FAQ: dict[str, list[str]] = {
    "technical issue": [
        "Reinicie o aparelho mantendo o botão liga/desliga por 10s.",
        "Verifique se o firmware está na versão mais recente em Ajustes > Sistema.",
    ],
    "billing inquiry": [
        "A fatura fecha todo dia 5 e vence no dia 15.",
        "Segundas vias ficam disponíveis na área do cliente por 90 dias.",
    ],
    "product inquiry": [
        "A garantia padrão é de 12 meses a partir da data de entrega.",
        "Especificações completas estão na página do produto.",
    ],
    "refund request": [
        "Reembolsos são processados em até 7 dias úteis após a aprovação.",
        "O valor retorna pelo mesmo meio de pagamento da compra.",
    ],
    "cancellation request": [
        "Cancelamentos antes do envio não têm custo.",
        "Após o envio, aplica-se a política de devolução de 7 dias.",
    ],
}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/pedidos/{cliente_id}")
def historico_pedidos(cliente_id: int, incluir_cancelados: bool = True) -> dict:
    """Histórico de pedidos de um cliente."""
    pedidos = _PEDIDOS.get(cliente_id)
    if pedidos is None:
        raise HTTPException(status_code=404, detail="Cliente sem pedidos registrados")
    if not incluir_cancelados:
        pedidos = [p for p in pedidos if p["status"] != "cancelado"]
    return {"cliente_id": cliente_id, "total": len(pedidos), "pedidos": pedidos}


@app.get("/faq")
def faq(categoria: str = Query(..., description="Uma das 5 intenções do dataset")) -> dict:
    """Perguntas frequentes por categoria de intenção."""
    itens = _FAQ.get(categoria.strip().lower())
    if itens is None:
        raise HTTPException(
            status_code=404,
            detail=f"Categoria desconhecida. Use uma de: {list(_FAQ)}",
        )
    return {"categoria": categoria.lower(), "itens": itens}
