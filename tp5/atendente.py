"""TP5 — Agente de atendimento ao cliente com ferramenta própria.

O agente conversa com o cliente e, quando necessário, chama a API FastAPI
local (TP4) por HTTP: `classificar_intencao` infere a intenção de uma
mensagem (POST /classify) e `buscar_predicao` consulta uma predição já
gravada (GET /predictions/{id}).

Nota sobre a API usada
----------------------
Os nomes `@function_tool`, `tool_use_behavior`, `tool_choice` e
`stop_on_first_tool` correspondem a opções do Claude Code/Agent SDK em
gerações anteriores (hoje removidas do SDK Python e da CLI). Aqui o agente
é implementado sobre a API oficial (`anthropic`, Messages API), onde:

- `@function_tool`  -> decorator próprio: registra a função e gera o
  `input_schema` a partir de um modelo Pydantic tipado;
- `tool_choice`     -> parâmetro nativo da Messages API
  (`auto`/`any`/`none`/`tool`), configurado via `AgenteConfig.tool_choice`;
- `tool_use_behavior` -> política aplicada pelo loop antes de executar a
  ferramenta (`allow`/`wait_for_approval`/`deny`);
- `stop_on_first_tool` -> encerra o loop logo após a execução da(s)
  ferramenta(s), sem devolver o resultado ao modelo para um novo turno.

O loop manual (em vez do tool runner do SDK) é proposital: as duas últimas
configurações são decisões de fluxo de controle que o runner não expõe.
"""

from __future__ import annotations

import dataclasses
import json
import os
import time
from typing import Any, Callable, Literal

import requests
from anthropic import Anthropic
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# @function_tool: registro de funções Python como ferramentas do agente
# ---------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class FerramentaRegistrada:
    """Uma ferramenta registrada com `@function_tool`."""

    nome: str
    definicao: dict[str, Any]  # tool definition enviada à Messages API
    modelo_entrada: type[BaseModel]
    handler: Callable[[BaseModel], dict[str, Any]]


_REGISTRO: dict[str, FerramentaRegistrada] = {}


def function_tool(
    nome: str,
    descricao: str,
    modelo_entrada: type[BaseModel],
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator que expõe uma função Python como ferramenta do agente.

    O `input_schema` enviado ao modelo é gerado de ``modelo_entrada``
    (``BaseModel.model_json_schema()``), então tipos, obrigatoriedade e
    limites ficam definidos uma única vez, no modelo Pydantic. O handler
    recebe uma instância já validada desse modelo — nunca um dict cru.
    """

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        _REGISTRO[nome] = FerramentaRegistrada(
            nome=nome,
            definicao={
                "name": nome,
                "description": descricao,
                "input_schema": modelo_entrada.model_json_schema(),
            },
            modelo_entrada=modelo_entrada,
            handler=fn,
        )
        return fn

    return decorator


# ---------------------------------------------------------------------------
# Modelos Pydantic de entrada das ferramentas
# ---------------------------------------------------------------------------


class ClassificarIntencaoInput(BaseModel):
    """Entrada de `classificar_intencao` (espelha ClassifyRequest da API)."""

    texto: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description=(
            "Texto da mensagem/ticket do cliente, na mesma variante de "
            "entrada usada no treino do classificador."
        ),
    )


class BuscarPredicaoInput(BaseModel):
    """Entrada de `buscar_predicao` (espelha GET /predictions/{id})."""

    prediction_id: str = Field(
        ...,
        min_length=1,
        description=(
            "Identificador (UUID4) da predição retornada por POST /predict "
            "e pertencente ao usuário autenticado."
        ),
    )


# ---------------------------------------------------------------------------
# Cliente HTTP da API FastAPI local (requests)
# ---------------------------------------------------------------------------

_API_BASE_URL = os.getenv("ATENDIMENTO_API_URL", "http://127.0.0.1:8000")
_API_USERNAME = os.getenv("ATENDIMENTO_API_USERNAME", "admin")
_API_PASSWORD = os.getenv("ATENDIMENTO_API_PASSWORD", "admin123")


class ApiAtendimento:
    """Chamadas à API FastAPI local via `requests`.

    Autentica com o fluxo OAuth2 da API (POST /auth/token) e reaproveita o
    token em memória; renova quando próximo do vencimento (30 min) ou após
    um 401, que indica token revogado/expirado.
    """

    # Renova o token com folga antes dos 30 minutos do JWT da API.
    _MAX_IDADE_TOKEN_S = 25 * 60

    def __init__(
        self,
        base_url: str = _API_BASE_URL,
        username: str = _API_USERNAME,
        password: str = _API_PASSWORD,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.timeout = timeout
        self._token: str | None = None
        self._token_obtido_em: float = 0.0

    def _login(self) -> str:
        resposta = requests.post(
            f"{self.base_url}/auth/token",
            data={"username": self.username, "password": self.password},
            timeout=self.timeout,
        )
        resposta.raise_for_status()
        return resposta.json()["access_token"]

    def _headers(self) -> dict[str, str]:
        if self._token is None or (time.time() - self._token_obtido_em) > self._MAX_IDADE_TOKEN_S:
            self._token = self._login()
            self._token_obtido_em = time.time()
        return {"Authorization": f"Bearer {self._token}"}

    def classificar(self, texto: str) -> dict[str, Any]:
        """POST /classify — intenção prevista e probabilidade."""
        for tentativa in (1, 2):
            resposta = requests.post(
                f"{self.base_url}/classify",
                json={"text": texto},
                headers=self._headers(),
                timeout=self.timeout,
            )
            if resposta.status_code == 401 and tentativa == 1:
                # Token expirado/revogado: renova uma vez e repete.
                self._token = None
                continue
            resposta.raise_for_status()
            return resposta.json()
        raise RuntimeError("Falha de autenticação após renovar o token.")

    def buscar_predicao(self, prediction_id: str) -> dict[str, Any]:
        """GET /predictions/{id} — predição gravada no histórico do usuário."""
        for tentativa in (1, 2):
            resposta = requests.get(
                f"{self.base_url}/predictions/{prediction_id}",
                headers=self._headers(),
                timeout=self.timeout,
            )
            if resposta.status_code == 401 and tentativa == 1:
                self._token = None
                continue
            resposta.raise_for_status()
            return resposta.json()
        raise RuntimeError("Falha de autenticação após renovar o token.")


# Instância padrão, configurada pelas variáveis de ambiente acima. Em testes,
# substitua por um stub: ``atendente._api = StubApi()``.
_api = ApiAtendimento()


# ---------------------------------------------------------------------------
# Ferramentas do agente de atendimento
# ---------------------------------------------------------------------------


@function_tool(
    nome="classificar_intencao",
    descricao=(
        "Classifica a intenção de uma mensagem de cliente de suporte via "
        "POST /classify da API local. Retorna a intenção prevista (uma de: "
        "Technical issue, Billing inquiry, Product inquiry, Refund request, "
        "Cancellation request) e a probabilidade do modelo. Use esta "
        "ferramenta sempre que precisar saber o que o cliente quer, antes "
        "de responder."
    ),
    modelo_entrada=ClassificarIntencaoInput,
)
def classificar_intencao(dados: ClassificarIntencaoInput) -> dict[str, Any]:
    return _api.classificar(dados.texto)


@function_tool(
    nome="buscar_predicao",
    descricao=(
        "Busca uma predição já gravada no histórico do usuário autenticado "
        "via GET /predictions/{id} da API local. Use esta ferramenta quando "
        "a conversa mencionar um ID de predição (UUID)."
    ),
    modelo_entrada=BuscarPredicaoInput,
)
def buscar_predicao(dados: BuscarPredicaoInput) -> dict[str, Any]:
    return _api.buscar_predicao(dados.prediction_id)


# ---------------------------------------------------------------------------
# Configuração do agente
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class AgenteConfig:
    """Knobs do agente — espelham os nomes do enunciado do TP.

    ``tool_use_behavior`` — o que o loop faz quando o modelo pede uma
        ferramenta:
        * "allow" — executa imediatamente (padrão);
        * "wait_for_approval" — consulta um aprovador (default: terminal)
          antes de executar;
        * "deny" — nunca executa; devolve tool_result com is_error.
    ``tool_choice`` — quem decide o uso de ferramentas:
        * "auto" — o modelo decide (padrão; pode responder sem ferramenta);
        * "any" — o modelo é obrigado a usar ao menos uma ferramenta;
        * "none" — nenhuma ferramenta é oferecida;
        * "specific" — o modelo é obrigado a usar a ferramenta nomeada em
          ``specific_tools`` (exatamente uma).
    ``stop_on_first_tool`` — se True, o ciclo encerra logo após a execução
        da(s) ferramenta(s) do primeiro turno: o resultado estruturado é a
        saída final e o modelo NÃO produz resposta em linguagem natural.
        Se False (padrão), o resultado volta ao modelo, que então escreve a
        resposta final ao cliente.
    """

    tool_use_behavior: Literal["allow", "wait_for_approval", "deny"] = "allow"
    tool_choice: Literal["auto", "any", "none", "specific"] = "auto"
    specific_tools: list[str] = dataclasses.field(default_factory=list)
    stop_on_first_tool: bool = False
    max_turns: int = 6
    model: str = os.getenv("AGENTE_MODEL", "claude-opus-5")
    # Fallback servidor para recusas de classificadores de segurança
    # (recomendado p/ claude-opus-5). Desative com None (ex.: testes).
    fallbacks: str | None = "default"


SYSTEM_PROMPT = (
    "Você é o assistente virtual de atendimento ao cliente do "
    "'Sistema de Atendimento ao Cliente com IA'. "
    "Atenda em português, com tom cordial e objetivo. "
    "Use a ferramenta `classificar_intencao` para descobrir a intenção da "
    "mensagem do cliente antes de responder; use `buscar_predicao` apenas "
    "quando a conversa mencionar um ID de predição. "
    "Ao classificar, explique ao cliente a intenção identificada e a "
    "probabilidade, em linguagem natural."
)


@dataclasses.dataclass
class Atendimento:
    """Resultado de uma conversa com o agente."""

    resposta_final: str
    ferramentas_executadas: list[str]
    resultado_ferramentas: list[dict[str, Any]]
    turnos: int
    stop_on_first_tool: bool
    historico: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# O agente (loop manual sobre a Messages API)
# ---------------------------------------------------------------------------


class AtendenteAgente:
    """Agente de atendimento: loop modelo <-> ferramentas sobre a API local."""

    def __init__(
        self,
        config: AgenteConfig | None = None,
        client: Anthropic | None = None,
        aprovador: Callable[[Any], bool] | None = None,
    ) -> None:
        self.config = config or AgenteConfig()
        self.client = client or Anthropic()
        # Aprovador usado apenas com tool_use_behavior="wait_for_approval".
        self.aprovador = aprovador or _aprovar_no_terminal

    # -- helpers ------------------------------------------------------------

    def _definicoes_ferramentas(self) -> list[dict[str, Any]]:
        return [registro.definicao for registro in _REGISTRO.values()]

    def _parametro_tool_choice(self) -> dict[str, Any] | None:
        """Traduz AgenteConfig.tool_choice para o parâmetro da Messages API."""
        match self.config.tool_choice:
            case "auto":
                return None
            case "any":
                return {"type": "any"}
            case "none":
                return {"type": "none"}
            case "specific":
                if len(self.config.specific_tools) != 1:
                    raise ValueError(
                        "tool_choice='specific' exige exatamente uma "
                        "ferramenta em specific_tools."
                    )
                return {"type": "tool", "name": self.config.specific_tools[0]}
        raise AssertionError("tool_choice inválido")  # pragma: no cover

    def _completar(self, messages: list[dict[str, Any]]) -> Any:
        """Um pedido ao modelo. Separado para ser substituível em testes."""
        kwargs: dict[str, Any] = dict(
            model=self.config.model,
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            tools=self._definicoes_ferramentas(),
            messages=messages,
        )
        tool_choice = self._parametro_tool_choice()
        if tool_choice is not None:
            kwargs["tool_choice"] = tool_choice
        if self.config.fallbacks is not None:
            # Fallback servidor recomendado para claude-opus-5: recusas de
            # classificadores de segurança são reexecutadas automaticamente.
            return self.client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"],
                fallbacks=self.config.fallbacks,
                **kwargs,
            )
        return self.client.messages.create(**kwargs)

    def _executar_ferramenta(self, bloco: Any) -> dict[str, Any]:
        """Aplica tool_use_behavior e executa um tool_use pedido pelo modelo.

        Retorna ``{"tool_result": ..., "dados": dict | None}``.
        """
        registro = _REGISTRO.get(bloco.name)
        erro = None
        if registro is None:
            erro = f"Ferramenta desconhecida: {bloco.name}"
        elif self.config.tool_use_behavior == "deny":
            erro = (
                "Execução negada pela política tool_use_behavior='deny'."
            )
        elif self.config.tool_use_behavior == "wait_for_approval" and not self.aprovador(bloco):
            erro = "Execução recusada pelo operador."
        if erro:
            return {
                "tool_result": {
                    "type": "tool_result",
                    "tool_use_id": bloco.id,
                    "content": erro,
                    "is_error": True,
                },
                "dados": None,
            }
        try:
            # Entrada validada como instância tipada do modelo Pydantic.
            dados = registro.modelo_entrada.model_validate(bloco.input)
            resultado = registro.handler(dados)
        except Exception as exc:  # noqa: BLE001 — devolver ao modelo p/ adaptar
            return {
                "tool_result": {
                    "type": "tool_result",
                    "tool_use_id": bloco.id,
                    "content": f"Falha ao executar a ferramenta: {exc}",
                    "is_error": True,
                },
                "dados": None,
            }
        return {
            "tool_result": {
                "type": "tool_result",
                "tool_use_id": bloco.id,
                "content": json.dumps(resultado, ensure_ascii=False),
            },
            "dados": resultado,
        }

    # -- ciclo ---------------------------------------------------------------

    def atender(self, mensagem: str) -> Atendimento:
        """Conduz uma conversa completa e devolve o Atendimento.

        Fluxo: pedido ao modelo -> (tool_use?) executa ferramenta(s) sob a
        política tool_use_behavior -> devolve resultado ao modelo -> repete
        até end_turn ou max_turns. Com stop_on_first_tool, o ciclo encerra
        logo após o primeiro turno com ferramenta.
        """
        messages: list[dict[str, Any]] = [{"role": "user", "content": mensagem}]
        historico: list[dict[str, Any]] = []
        ferramentas_executadas: list[str] = []
        resultado_ferramentas: list[dict[str, Any]] = []
        turnos = 0

        for _ in range(self.config.max_turns):
            response = self._completar(messages)
            turnos += 1
            blocos_ferramenta = [
                b for b in response.content if b.type == "tool_use"
            ]
            texto = _texto_da_resposta(response)
            historico.append({"turno": turnos, "tipo": "assistente", "texto": texto})

            if not blocos_ferramenta or response.stop_reason != "tool_use":
                # Fim natural: resposta em linguagem natural.
                return Atendimento(
                    resposta_final=texto,
                    ferramentas_executadas=ferramentas_executadas,
                    resultado_ferramentas=resultado_ferramentas,
                    turnos=turnos,
                    stop_on_first_tool=self.config.stop_on_first_tool,
                    historico=historico,
                )

            messages.append({"role": "assistant", "content": response.content})
            resultados_turno = []
            for bloco in blocos_ferramenta:
                executado = self._executar_ferramenta(bloco)
                ferramentas_executadas.append(bloco.name)
                historico.append(
                    {
                        "turno": turnos,
                        "tipo": "ferramenta",
                        "nome": bloco.name,
                        "entrada": dict(bloco.input),
                        "resultado": executado["dados"],
                        "is_error": executado["tool_result"].get("is_error", False),
                    }
                )
                if executado["dados"] is not None:
                    resultado_ferramentas.append(executado["dados"])
                resultados_turno.append(executado["tool_result"])
            messages.append({"role": "user", "content": resultados_turno})

            if self.config.stop_on_first_tool:
                # Encerra o ciclo aqui: o resultado estruturado da(s)
                # ferramenta(s) é a saída final; o modelo não vê o resultado
                # nem produz resposta em linguagem natural.
                break

        return Atendimento(
            resposta_final="",
            ferramentas_executadas=ferramentas_executadas,
            resultado_ferramentas=resultado_ferramentas,
            turnos=turnos,
            stop_on_first_tool=self.config.stop_on_first_tool,
            historico=historico,
        )


def _texto_da_resposta(response: Any) -> str:
    return "\n".join(b.text for b in response.content if b.type == "text").strip()


def _aprovar_no_terminal(bloco: Any) -> bool:
    """Aprovador padrão de tool_use_behavior='wait_for_approval'."""
    decisao = input(
        f"[tool_use_behavior=wait_for_approval] Aprovar execução de "
        f"'{bloco.name}' com entrada {dict(bloco.input)}? [s/N] "
    )
    return decisao.strip().lower().startswith("s")
