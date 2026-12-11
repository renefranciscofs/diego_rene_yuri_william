"""Testes de unidade do agente de atendimento (tp5/atendente.py).

Não exigem rede nem credencial Anthropic: o loop é exercitado com um
cliente scriptado (respostas falsas do modelo) e as chamadas HTTP da
ferramenta são testadas com mocks de `requests`.
"""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from pydantic import BaseModel, Field

# O código do agente vive em tp5/ e usa imports absolutos locais.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tp5"))

from atendente import (  # noqa: E402
    AgenteConfig,
    ApiAtendimento,
    AtendenteAgente,
    _REGISTRO,
    function_tool,
)

# ---------------------------------------------------------------------------
# Ferramenta stub registrada nos testes (nunca toca a rede)
# ---------------------------------------------------------------------------


class StubInput(BaseModel):
    texto: str = Field(..., min_length=1, max_length=5000)


@function_tool(
    nome="stub_ferramenta",
    descricao="Ferramenta stub de teste.",
    modelo_entrada=StubInput,
)
def stub_handler(dados: StubInput) -> dict:
    return {"eco": dados.texto}


# ---------------------------------------------------------------------------
# Fakes do modelo
# ---------------------------------------------------------------------------


def msg_tool_use(nome: str, tool_id: str, entrada: dict, stop_reason="tool_use"):
    return SimpleNamespace(
        content=[
            SimpleNamespace(type="tool_use", name=nome, id=tool_id, input=entrada)
        ],
        stop_reason=stop_reason,
    )


def msg_texto(texto: str, stop_reason="end_turn"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=texto)],
        stop_reason=stop_reason,
    )


class AgenteScriptado(AtendenteAgente):
    """Agente cujo modelo responde a partir de um roteiro fixo."""

    def __init__(self, config: AgenteConfig, respostas: list):
        super().__init__(config=config)
        self._respostas = list(respostas)
        self.chamadas = 0

    def _completar(self, messages):
        self.chamadas += 1
        return self._respostas.pop(0)


# ---------------------------------------------------------------------------
# @function_tool
# ---------------------------------------------------------------------------


def test_function_tool_gera_schema_a_partir_do_modelo_pydantic():
    definicao = _REGISTRO["stub_ferramenta"].definicao
    assert definicao["name"] == "stub_ferramenta"
    schema = definicao["input_schema"]
    assert schema["type"] == "object"
    assert schema["properties"]["texto"]["type"] == "string"
    assert schema["required"] == ["texto"]
    assert schema["properties"]["texto"]["maxLength"] == 5000


def test_function_tool_handler_recebe_instancia_pydantic_validada():
    # Entrada válida: o handler é chamado com uma instância de StubInput.
    registro = _REGISTRO["stub_ferramenta"]
    instancia = registro.modelo_entrada.model_validate({"texto": "oi"})
    assert isinstance(instancia, StubInput)
    assert registro.handler(instancia) == {"eco": "oi"}

    # Entrada inválida (campo obrigatório ausente): validação falha.
    with pytest.raises(Exception):
        registro.modelo_entrada.model_validate({})


# ---------------------------------------------------------------------------
# AgenteConfig -> parâmetro tool_choice da Messages API
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("config", "esperado"),
    [
        (AgenteConfig(tool_choice="auto"), None),
        (AgenteConfig(tool_choice="any"), {"type": "any"}),
        (AgenteConfig(tool_choice="none"), {"type": "none"}),
        (
            AgenteConfig(tool_choice="specific", specific_tools=["stub_ferramenta"]),
            {"type": "tool", "name": "stub_ferramenta"},
        ),
    ],
)
def test_parametro_tool_choice(config, esperado):
    assert AtendenteAgente(config=config)._parametro_tool_choice() == esperado


def test_tool_choice_specific_exige_uma_ferramenta():
    agente = AtendenteAgente(config=AgenteConfig(tool_choice="specific"))
    with pytest.raises(ValueError, match="exatamente uma"):
        agente._parametro_tool_choice()


# ---------------------------------------------------------------------------
# O ciclo: stop_on_first_tool
# ---------------------------------------------------------------------------


def test_loop_completo_quando_stop_on_first_tool_e_false():
    respostas = [
        msg_tool_use("stub_ferramenta", "toolu_1", {"texto": "olá"}),
        msg_texto("Entendi: a intenção é Billing inquiry."),
    ]
    config = AgenteConfig(stop_on_first_tool=False, fallbacks=None)
    agente = AgenteScriptado(config, respostas)

    atendimento = agente.atender("mensagem do cliente")

    assert agente.chamadas == 2  # chamada + turno final
    assert atendimento.resposta_final == "Entendi: a intenção é Billing inquiry."
    assert atendimento.ferramentas_executadas == ["stub_ferramenta"]
    assert atendimento.resultado_ferramentas == [{"eco": "olá"}]
    assert atendimento.stop_on_first_tool is False


def test_loop_encerra_apos_a_ferramenta_quando_stop_on_first_tool_true():
    respostas = [msg_tool_use("stub_ferramenta", "toolu_1", {"texto": "olá"})]
    config = AgenteConfig(stop_on_first_tool=True, fallbacks=None)
    agente = AgenteScriptado(config, respostas)

    atendimento = agente.atender("mensagem do cliente")

    # O modelo é consultado UMA única vez: o resultado da ferramenta é a
    # saída final e não volta ao modelo para um novo turno.
    assert agente.chamadas == 1
    assert atendimento.resposta_final == ""  # sem resposta em linguagem natural
    assert atendimento.ferramentas_executadas == ["stub_ferramenta"]
    assert atendimento.resultado_ferramentas == [{"eco": "olá"}]
    assert atendimento.stop_on_first_tool is True


def test_loop_termina_quando_modelo_responde_sem_ferramenta():
    respostas = [msg_texto("Bom dia! Em que posso ajudar?")]
    config = AgenteConfig(stop_on_first_tool=True, fallbacks=None)
    agente = AgenteScriptado(config, respostas)

    atendimento = agente.atender("oi")

    assert agente.chamadas == 1
    assert atendimento.resposta_final == "Bom dia! Em que posso ajudar?"
    assert atendimento.ferramentas_executadas == []


# ---------------------------------------------------------------------------
# O ciclo: tool_use_behavior
# ---------------------------------------------------------------------------


def test_tool_use_behavior_deny_nao_executa_a_ferramenta():
    respostas = [
        msg_tool_use("stub_ferramenta", "toolu_1", {"texto": "olá"}),
        msg_texto("Não consegui classificar, mas sigo à disposição."),
    ]
    config = AgenteConfig(tool_use_behavior="deny", fallbacks=None)
    agente = AgenteScriptado(config, respostas)

    atendimento = agente.atender("mensagem")

    assert atendimento.ferramentas_executadas == ["stub_ferramenta"]
    assert atendimento.resultado_ferramentas == []  # nada foi executado
    evento = atendimento.historico[1]
    assert evento["tipo"] == "ferramenta"
    assert evento["is_error"] is True
    # O modelo recebeu o erro e ainda produziu a resposta final.
    assert agente.chamadas == 2
    assert atendimento.resposta_final != ""


def test_tool_use_behavior_wait_for_approval_recusa_execucao():
    respostas = [
        msg_tool_use("stub_ferramenta", "toolu_1", {"texto": "olá"}),
        msg_texto("Sem aprovação, respondo sem classificar."),
    ]
    config = AgenteConfig(tool_use_behavior="wait_for_approval", fallbacks=None)
    agente = AgenteScriptado(config, respostas)
    agente.aprovador = lambda bloco: False  # operador recusa

    atendimento = agente.atender("mensagem")

    assert atendimento.resultado_ferramentas == []
    assert atendimento.historico[1]["is_error"] is True


def test_tool_use_behavior_wait_for_approval_aprovado_executa():
    respostas = [
        msg_tool_use("stub_ferramenta", "toolu_1", {"texto": "olá"}),
        msg_texto("Classificação concluída."),
    ]
    config = AgenteConfig(tool_use_behavior="wait_for_approval", fallbacks=None)
    agente = AgenteScriptado(config, respostas)
    agente.aprovador = lambda bloco: True  # operador aprova

    atendimento = agente.atender("mensagem")

    assert atendimento.resultado_ferramentas == [{"eco": "olá"}]
    assert atendimento.historico[1]["is_error"] is False


def test_entrada_invalida_do_modelo_vira_tool_result_com_erro():
    respostas = [
        msg_tool_use("stub_ferramenta", "toolu_1", {"campo_errado": 1}),
        msg_texto("Houve um problema com a entrada."),
    ]
    config = AgenteConfig(fallbacks=None)
    agente = AgenteScriptado(config, respostas)

    atendimento = agente.atender("mensagem")

    assert atendimento.resultado_ferramentas == []
    assert atendimento.historico[1]["is_error"] is True


# ---------------------------------------------------------------------------
# ApiAtendimento (requests)
# ---------------------------------------------------------------------------


def resposta_falsa(status_code: int, payload: dict):
    r = mock.Mock()
    r.status_code = status_code
    r.raise_for_status = mock.Mock()
    r.json.return_value = payload
    return r


def test_api_classificar_autentica_e_envia_bearer():
    api = ApiAtendimento("http://api", "admin", "admin123")
    with mock.patch("atendente.requests.post") as post:
        post.side_effect = [
            resposta_falsa(200, {"access_token": "token-abc"}),
            resposta_falsa(200, {"intent": "Billing inquiry", "probability": 0.4}),
        ]

        resultado = api.classificar("cartão cobrado duas vezes")

    assert resultado == {"intent": "Billing inquiry", "probability": 0.4}
    # 1ª chamada: login OAuth2 (form-encoded).
    login_kwargs = post.call_args_list[0].kwargs
    assert post.call_args_list[0].args[0] == "http://api/auth/token"
    assert login_kwargs["data"] == {"username": "admin", "password": "admin123"}
    # 2ª chamada: POST /classify com o Bearer do login.
    post_kwargs = post.call_args_list[1].kwargs
    assert post.call_args_list[1].args[0] == "http://api/classify"
    assert post_kwargs["json"] == {"text": "cartão cobrado duas vezes"}
    assert post_kwargs["headers"] == {"Authorization": "Bearer token-abc"}


def test_api_classificar_renova_token_uma_vez_em_401():
    api = ApiAtendimento("http://api", "admin", "admin123")
    with mock.patch("atendente.requests.post") as post:
        post.side_effect = [
            resposta_falsa(200, {"access_token": "token-velho"}),
            resposta_falsa(401, {"detail": "Token expirado"}),
            resposta_falsa(200, {"access_token": "token-novo"}),
            resposta_falsa(200, {"intent": "Refund request", "probability": 0.9}),
        ]

        resultado = api.classificar("quero reembolso")

    assert resultado == {"intent": "Refund request", "probability": 0.9}
    headers = [
        c.kwargs["headers"]["Authorization"]
        for c in post.call_args_list[1:]
        if "headers" in c.kwargs  # ignora a chamada de login (sem headers)
    ]
    # Bearer antigo -> 401 -> renovação -> Bearer novo.
    assert headers == ["Bearer token-velho", "Bearer token-novo"]


def test_api_buscar_predicao_faz_get_com_bearer():
    api = ApiAtendimento("http://api", "admin", "admin123")
    with (
        mock.patch("atendente.requests.post") as post,
        mock.patch("atendente.requests.get") as get,
    ):
        post.return_value = resposta_falsa(200, {"access_token": "token-abc"})
        get.return_value = resposta_falsa(
            200, {"id": "abc", "intent": "Technical issue", "confidence": 0.0}
        )

        resultado = api.buscar_predicao("abc")

    assert resultado["id"] == "abc"
    assert get.call_args.args[0] == "http://api/predictions/abc"
    assert get.call_args.kwargs["headers"] == {"Authorization": "Bearer token-abc"}
