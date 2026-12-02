"""Configuração do agente, lida do ambiente (.env opcional via python-dotenv).

Nenhum segredo fica hardcoded. Copie `.env.example` para `.env` e preencha
OPENAI_API_KEY antes de rodar os demos.
"""

import os

try:
    from dotenv import load_dotenv

    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
except Exception:  # dotenv é opcional
    pass

# Modelo usado pelo agente (qualquer modelo de chat da OpenAI serve).
OPENAI_AGENT_MODEL = os.getenv("OPENAI_AGENT_MODEL", "gpt-4o-mini")

# API de atendimento (a FastAPI deste repositório, pasta fastapi/).
ATENDIMENTO_API_BASE = os.getenv("ATENDIMENTO_API_BASE", "http://localhost:8000")
ATENDIMENTO_API_USER = os.getenv("ATENDIMENTO_API_USER", "admin")
ATENDIMENTO_API_PASSWORD = os.getenv("ATENDIMENTO_API_PASSWORD", "admin123")

# CRM externo simulado (agente/mock_crm.py).
CRM_API_BASE = os.getenv("CRM_API_BASE", "http://localhost:8001")

# Caminho do banco SQLite da memória persistente do agente.
MEMORIA_DB_PATH = os.getenv(
    "MEMORIA_DB_PATH", os.path.join(os.path.dirname(__file__), "memoria.db")
)

# Timeout padrão das chamadas HTTP das tools (segundos).
HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "10"))
