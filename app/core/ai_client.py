"""
AI Client v3 — Cliente Anthropic centralizado.

Todas as chamadas ao modelo (agentes, visao, narrador, reparo de JSON)
passam por aqui. Isso garante:
- Custo REAL por modelo, incluindo leitura/escrita de prompt cache
- Prompt caching automatico do system prompt (prefixo estavel)
- `effort` por agente (Sonnet 5: adaptive thinking ligado por padrao)
- Streaming interno (evita timeout HTTP com max_tokens alto)
- Texto extraido so dos blocos `text` (Sonnet 5 devolve blocos `thinking`
  antes do texto — `content[0].text` quebraria)
- Singleton com metricas agregadas
"""

from __future__ import annotations

import copy
import json
import os
import threading
import time
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Optional

from core.phase_timing import timed

from anthropic import Anthropic, APIError, Timeout
from core.model_provider import OllamaProvider, OpenAICompatProvider, ProviderError

logger = logging.getLogger("ai_client")

_call_observation: ContextVar[Optional[list]] = ContextVar("ai_call_observation", default=None)


@contextmanager
def observe_calls():
    """Mede apenas chamadas do fluxo atual, inclusive reparos de JSON."""
    rows = []
    token = _call_observation.set(rows)
    try:
        yield rows
    finally:
        _call_observation.reset(token)


# Precos por modelo (USD por 1M tokens). Prefixo mais longo vence, entao cada versao nova precisa da
# propria linha: sem "claude-sonnet-5-5", o Sonnet 5.5 caia no preco do "claude-sonnet-5".
# "cache_read" (opcional) = preco proprio da leitura de cache, quando nao e 10% do input.
# Fonte: tabela de modelos da Anthropic (cache de 2026-11-03).
MODEL_PRICING: dict[str, dict[str, float]] = {
    "claude-fable-5-2":  {"input": 8.00, "output": 40.00, "cache_read": 0.20},
    "claude-fable-5":    {"input": 10.00, "output": 50.00},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.10},
    "claude-sonnet-5":   {"input": 2.00, "output": 10.00},
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-sonnet-4":   {"input": 3.00, "output": 15.00},
    "claude-haiku-5-5":  {"input": 0.10, "output": 0.50},
    "claude-haiku-4-5":  {"input": 1.00, "output": 5.00},
    "claude-opus-5-5":   {"input": 4.00, "output": 20.00, "cache_read": 0.20},
    "claude-opus-5":     {"input": 5.00, "output": 25.00},
    "claude-opus-4-8":   {"input": 5.00, "output": 25.00},
    "claude-opus-4-7":   {"input": 5.00, "output": 25.00},
    "claude-opus-4-6":   {"input": 5.00, "output": 25.00},
    "claude-opus-4":     {"input": 15.00, "output": 75.00},
}

# Busca na web do servidor (web_search): US$ 10 por 1.000 buscas, alem dos tokens dos resultados.
WEB_SEARCH_USD = 0.01

# Multiplicadores do prompt cache sobre o preco de input (TTL de 5 min).
CACHE_WRITE_MULTIPLIER = 1.25
CACHE_READ_MULTIPLIER = 0.10

# Modelos que aceitam `output_config.effort`. Em modelos fora desta lista
# o parametro e omitido (ex.: Haiku 4.5 devolve 400 com effort).
_EFFORT_MODELS = (
    "claude-sonnet-5", "claude-sonnet-4-6",
    "claude-opus-5", "claude-opus-4-6", "claude-opus-4-7", "claude-opus-4-8",
    "claude-fable", "claude-haiku-5-5",
)


def _pricing_for(model: str) -> dict[str, float]:
    """Pricing do modelo; se desconhecido, usa Sonnet 5."""
    m = (model or "").lower()
    matches = [k for k in MODEL_PRICING if m.startswith(k)]
    if matches:
        return MODEL_PRICING[max(matches, key=len)]
    return MODEL_PRICING["claude-sonnet-5"]


# Modelos que aceitam desligar o raciocinio (thinking disabled). Sonnet 5.5, Opus 5.5 e Fable
# recusam com 400: nesses o "off" vira so effort baixo.
_THINKING_OFF_MODELS = ("claude-opus-4-7", "claude-opus-4-8", "claude-haiku-5-5")


def can_disable_thinking(model: str) -> bool:
    m = (model or "").lower()
    return m == "claude-sonnet-5" or m.startswith(_THINKING_OFF_MODELS)


def thinking_off_for(agent: str) -> bool:
    """config.yaml > agent_thinking: <agente>: off -> resposta direta, sem raciocinio
    (rotas curtas e sensiveis a latencia: entender a fala, rotear, passo do piloto)."""
    if not agent:
        return False
    try:
        from core.config import get_config
        v = get_config().get(f"agent_thinking.{agent.lower()}")
    except Exception:
        return False
    return str(v).lower() in ("off", "false", "0", "no")


# Limites da saída estruturada da Anthropic (output_config.format / strict). Conferidos aqui, sem custo: antes o
# erro só aparecia como 400 depois da chamada (documento do agente CODE: "Schema is too complex").
MAX_OPTIONAL_PARAMS, MAX_UNION_PARAMS = 24, 16
_UNSUPPORTED_KEYWORDS = ("minLength", "maxLength", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
                         "multipleOf", "maxItems", "oneOf", "not", "uniqueItems")


class StructuredSchemaError(RuntimeError):
    """Schema que a API recusaria: erro de programação, nunca reenviado ao modelo."""


def api_error_reason(error: BaseException) -> str:
    """Motivo curto de uma falha de chamada para mostrar à pessoa: tipo + mensagem técnica da API (ex.: 400
    "Schema is too complex."), nunca o conteúdo do pedido."""
    body = getattr(error, "body", None)
    detail = body.get("error", {}).get("message", "") if isinstance(body, dict) and isinstance(
        body.get("error"), dict) else ""
    if not detail and isinstance(error, StructuredSchemaError):
        detail = str(error)
    reason = type(error).__name__ + (f" ({getattr(error, 'status_code', '')})" if getattr(error, "status_code", None)
                                     else "")
    return f"{reason}: {str(detail)[:200]}" if detail else reason


def schema_problems(schema) -> list[str]:
    """Motivos pelos quais a API recusaria o schema de saída estruturada (vazio = aceito pelos limites públicos).
    A gramática ainda tem limites internos; opcionais dentro de arrays são o principal fator de tamanho."""
    problems, counts = [], {"optional": 0, "union": 0}

    def walk(node, where, repeated=False):
        if isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{where}[{i}]", repeated)
            return
        if not isinstance(node, dict):
            return
        for key in _UNSUPPORTED_KEYWORDS:
            if key in node:
                problems.append(f"{where}: '{key}' não é aceito")
        if node.get("minItems", 0) not in (0, 1):
            problems.append(f"{where}: minItems só aceita 0 ou 1")
        if "$ref" in node and not str(node["$ref"]).startswith("#"):
            problems.append(f"{where}: $ref externo")
        if "anyOf" in node or isinstance(node.get("type"), list):
            counts["union"] += 1
            if "anyOf" in node and ("type" in node or "properties" in node):
                problems.append(f"{where}: anyOf junto de type/properties")
        if node.get("type") == "object":
            if node.get("additionalProperties") is not False:
                problems.append(f"{where}: objeto sem additionalProperties false")
            props = node.get("properties") or {}
            optional = set(props) - set(node.get("required") or ())
            counts["optional"] += len(optional)
            if repeated and optional:
                # Regra do projeto (incidente CODE): opcional em item de array multiplica a gramática e estourou o
                # limite interno com 17 opcionais, abaixo do limite público de 24. Use variantes em anyOf.
                problems.append(f"{where}: opcionais em item de array ({', '.join(sorted(optional))})")
        for key, value in node.items():
            if key in ("properties", "$defs", "definitions") and isinstance(value, dict):
                for name, sub in value.items():
                    walk(sub, f"{where}.{name}", repeated)
            elif key in ("items", "anyOf", "allOf"):
                walk(value, f"{where}.{key}", repeated or key == "items")

    walk(schema, "$")
    if counts["optional"] > MAX_OPTIONAL_PARAMS:
        problems.append(f"{counts['optional']} parâmetros opcionais (limite {MAX_OPTIONAL_PARAMS})")
    if counts["union"] > MAX_UNION_PARAMS:
        problems.append(f"{counts['union']} parâmetros com união (limite {MAX_UNION_PARAMS})")
    return problems


def _supports_effort(model: str) -> bool:
    return (model or "").lower().startswith(_EFFORT_MODELS)


_EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")


def effort_for(model: str, effort: Optional[str]) -> Optional[str]:
    """Nivel aceito pelo modelo (None = omitir): valor desconhecido nao vai a API (seria 400) e `xhigh`, que so
    existe do Opus 4.7 em diante, vira `high` nos 4.6."""
    level = str(effort or "").strip().lower()
    if level not in _EFFORT_LEVELS or not _supports_effort(model):
        if effort:
            logger.warning(f"effort '{effort}' omitido para {model}")
        return None
    if level == "xhigh" and (model or "").lower().startswith(("claude-opus-4-6", "claude-sonnet-4-6")):
        return "high"
    return level


def estimate_cost(model: str, input_tokens: int, output_tokens: int,
                  cache_read_tokens: int = 0, cache_write_tokens: int = 0) -> float:
    """Custo em USD de uma chamada, contando o prompt cache."""
    p = _pricing_for(model)
    cache_read_price = p.get("cache_read", p["input"] * CACHE_READ_MULTIPLIER)
    return (
        input_tokens * p["input"]
        + cache_write_tokens * p["input"] * CACHE_WRITE_MULTIPLIER
        + cache_read_tokens * cache_read_price
        + output_tokens * p["output"]
    ) / 1_000_000


# ─────────────────────────────────────────────────────────────────────
#  Singleton
# ─────────────────────────────────────────────────────────────────────

_instance: Optional["AIClient"] = None


def get_client() -> "AIClient":
    global _instance
    if _instance is None:
        _instance = AIClient()
    return _instance


def _observe_gateway(name, base_url, **result):
    """Conformidade observada (C5): nunca derruba a chamada."""
    try:
        from core.gateway_conformance import observe
        observe(name, base_url, **result)
    except Exception:
        logger.warning("Conformidade do gateway %s não registrada", name, exc_info=True)


class LLMCancelled(RuntimeError):
    """A tarefa que pediu a chamada foi cancelada, ou a chamada passou do prazo total."""


# Cancelamento por thread: so a thread da tarefa e interrompida; a voz e a resposta final (outras threads) nao
_scope = threading.local()


def bind_cancel(should_stop) -> None:
    """A thread atual passa a abortar chamadas ao modelo quando should_stop() for verdadeiro (None desliga)."""
    _scope.should_stop = should_stop


def call_limit_s() -> float:
    try:
        from core.config import get_config
        return max(30.0, float(get_config().get("limits.llm_call_s", 300)))
    except Exception:
        return 300.0


def _gate(model: str, service: str) -> str:
    """Provedor do modelo. O modo offline estrito bloqueia todos (loopback não prova que o servidor local não
    usa a rede); privacy.allow_local_models libera só os provedores locais, por escolha explícita."""
    from core.config import get_config
    from core.egress import require_online
    from core.provider_registry import provider_of
    provider = provider_of(model)
    if not (provider.local and get_config().get("privacy.allow_local_models", False) is True):
        require_online(service)
    from core.file_egress import require_permission
    require_permission(model)
    return provider.kind


def _external_cost(model: str, input_tokens: int, output_tokens: int):
    """Custo fora da Anthropic: local = 0; remoto = preço de providers.prices ou 0 (desconhecido).
    None = modelo da Anthropic (tabela própria)."""
    from core.provider_registry import price, provider_of
    provider = provider_of(model)
    if provider.kind == "anthropic":
        return None
    if provider.local:
        return 0.0
    known = price(model)
    return (input_tokens * known[0] + output_tokens * known[1]) / 1_000_000 if known else 0.0


def _other_provider_chosen() -> bool:
    """Algum modelo configurado é de outro provedor: o app abre sem chave da Anthropic."""
    from core.config import get_config
    from core.provider_registry import provider_of
    from core.user_settings import MODEL_TIERS, model_override
    chosen = list((get_config().models or {}).values()) + [model_override(t) for t in MODEL_TIERS]
    return any(provider_of(str(m)).kind != "anthropic" for m in chosen if m)


class AIClient:
    """Cliente centralizado para a API Anthropic."""

    on_progress = None   # callback de andamento (ver __init__)

    def __init__(self, *, transport=None, local_provider=None, compat_provider=None) -> None:
        from core.config import get_config
        self._local_provider = local_provider
        # DeepSeek, OpenAI, OpenRouter, Groq, LM Studio... (core/provider_registry.py)
        self._compat_provider = compat_provider or OpenAICompatProvider()
        if self._local_provider is None and get_config().get("providers.ollama_enabled", False) is True:
            self._local_provider = OllamaProvider()
        if transport is None:
            from core.provider_registry import PRESETS, api_key as provider_key
            api_key = provider_key(PRESETS["anthropic"])
            if not api_key and self._local_provider is None and not _other_provider_chosen():
                raise ValueError("ANTHROPIC_API_KEY nao configurada no .env")

            # O SDK repete erros transitórios. Em streaming, o timeout de leitura
            # vale entre pedaços da resposta.
            transport = Anthropic(
                api_key=api_key, max_retries=2,
                timeout=Timeout(180.0, connect=10.0, read=60.0),
            ) if api_key else None
        self._client = transport
        self._metrics: dict[str, Any] = {
            "total_calls": 0,
            "total_input_tokens": 0,
            "total_output_tokens": 0,
            "total_cache_read_tokens": 0,
            "total_cache_write_tokens": 0,
            "total_cost_usd": 0.0,
            "total_llm_ms": 0,      # tempo esperando o modelo (latencia percebida)
            "calls_by_model": {},   # {model_short: {calls, in_tokens, out_tokens, cost_usd}}
            "calls_by_agent": {},   # {agent: {calls, cost_usd}}
            "errors": 0,
            "truncated": 0,
        }
        # A tarefa, a resposta final (thread propria) e a voz chamam o modelo ao mesmo tempo: sem trava,
        # dois `+=` simultaneos perdiam chamadas e custo no total mostrado na tela.
        self._metrics_lock = threading.Lock()
        # Andamento de respostas longas (quem usa: a UI). Chamado com
        # (agente, "thinking"|"writing", caracteres de texto ja gerados).
        self.on_progress = None
        logger.info("AIClient v3 inicializado (cache + effort + custo real)")

    # ─── API publica ───────────────────────────────────────────────

    @property
    def metrics(self) -> dict[str, Any]:
        """Copia profunda — quem guarda um snapshot nao ve alteracoes futuras."""
        with self._lock_for_metrics():
            snapshot = copy.deepcopy(self._metrics)
        snapshot["total_cost_usd"] = round(snapshot["total_cost_usd"], 6)
        return snapshot

    def message(self, model: str, system: str, user_content,
                max_tokens: int = 8000, images=None,
                effort: Optional[str] = None, agent: str = "", json_schema: Optional[dict] = None) -> str:
        """Wrapper que retorna apenas o texto."""
        return self.message_with_meta(
            model=model, system=system, user_content=user_content,
            max_tokens=max_tokens, images=images, effort=effort, agent=agent, json_schema=json_schema,
        )["text"]

    @timed("inference")
    def message_with_meta(self, model: str, system: str, user_content,
                          max_tokens: int = 8000, images=None,
                          effort: Optional[str] = None,
                          agent: str = "", json_schema: Optional[dict] = None) -> dict[str, Any]:
        """
        Envia mensagem e retorna {text, model_used, input_tokens,
        output_tokens, cache_read_tokens, cache_write_tokens, cost_usd,
        duration_ms, stop_reason}.
        """
        kind = _gate(model, "modelo remoto")
        from core.context_budget import check_request
        check_request(model, system=system, messages=[{'role': 'user', 'content': self._build_content(user_content, images)}],
                      tools=None, max_tokens=max_tokens, schema=json_schema)
        stop = getattr(_scope, "should_stop", None)
        if callable(stop) and stop():
            raise LLMCancelled("Execução interrompida antes de chamar o modelo.")
        from core.panorama import activity
        activity("model", agent=agent, status="started", action=model)
        if kind != "anthropic":
            return self._local(model, system, [{"role": "user", "content": self._build_content(user_content, images)}],
                               max_tokens=max_tokens, schema=json_schema, agent=agent)
        params: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user",
                          "content": self._build_content(user_content, images)}],
        }
        if system:
            # System prompt e o prefixo estavel de cada agente: marcado para
            # cache. Abaixo do minimo cacheavel (1024 tokens no Sonnet 5) a
            # API simplesmente nao cacheia — sem custo extra.
            params["system"] = [{"type": "text", "text": system,
                                 "cache_control": {"type": "ephemeral"}}]
        level = effort_for(model, effort)
        if level:
            params["output_config"] = {"effort": level}
        if json_schema is not None:
            problems = schema_problems(json_schema)
            if problems:
                raise StructuredSchemaError(f"Schema de saída recusado antes da chamada ({agent or model}): "
                                            + "; ".join(problems[:5]))
            params.setdefault('output_config', {})['format'] = {'type': 'json_schema', 'schema': json_schema}
        if thinking_off_for(agent) and can_disable_thinking(model) and not images:
            # Sem raciocinio: a resposta sai direto (rotas curtas). Com imagem fica o padrao.
            params["thinking"] = {"type": "disabled"}

        start = time.time()
        from core.lab_budget import current
        budget = current.get()
        client = self._anthropic()
        if budget is not None:
            client = client.with_options(max_retries=0)
            reserved = budget.start(client, params, agent)
            params["timeout"] = budget.time_left()
        try:
            with client.messages.stream(**params) as stream:
                if budget is not None:
                    for _ in stream:
                        budget.time_left()
                elif self.on_progress or callable(getattr(_scope, "should_stop", None)):
                    # Consome o stream aqui: entre um pedaco e outro confere o cancelamento da tarefa desta
                    # thread e o prazo total (antes o Parar so valia depois da resposta inteira)
                    self._relay_progress(stream, agent, start)
                resp = stream.get_final_message()
        except APIError as e:
            self._count("errors")
            logger.error(f"API erro ({agent or 'sem agente'}): {e}")
            raise

        duration_ms = round((time.time() - start) * 1000)

        if resp.stop_reason == "refusal":
            self._count("errors")
            if budget is not None:
                budget.settle(reserved, self._record_success(resp, model, duration_ms, agent))
            details = getattr(resp, "stop_details", None)
            category = getattr(details, "category", None) if details else None
            raise RuntimeError(f"Modelo recusou a tarefa (categoria: {category})")
        if resp.stop_reason == "max_tokens":
            self._count("truncated")
            logger.warning(f"Resposta truncada em max_tokens={max_tokens} "
                           f"({agent or model})")

        meta = self._record_success(resp, model, duration_ms, agent)
        if budget is not None:
            budget.settle(reserved, meta)
        observer = _call_observation.get()
        if observer is not None:
            observer.append({
                "agent": agent, "model": getattr(resp, "model", None) or model, "max_tokens": max_tokens,
                "effort": params.get("output_config", {}).get("effort"),
                "tokens": sum(meta[key] for key in ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")),
                "cost_usd": meta["cost_usd"], "cost_known": meta["cost_known"],
            })
        return meta

    @timed("inference")
    def converse(self, model: str, system: str, messages: list, tools: Optional[list] = None,
                 max_tokens: int = 16000, effort: Optional[str] = None, agent: str = "",
                 on_text=None, should_stop=None):
        """Uma volta de conversa com historico e ferramentas (o laco de ferramentas fica com quem chama).

        Diferente de `message`: recebe a lista de mensagens inteira (multi-turno) e devolve a Message
        final da API (blocos text/tool_use), para o chamador executar as ferramentas e continuar.
        on_text(trecho) recebe o texto conforme chega; should_stop() True interrompe o streaming (a
        resposta parcial ainda volta, com stop_reason "cancelled").
        Cache: system marcado e cache automatico no fim do historico (o prefixo cresce a cada volta)."""
        provider = _gate(model, "conversa e busca remotas")
        from core.context_budget import check_request
        check_request(model, system=system, messages=messages, tools=tools, max_tokens=max_tokens)
        from core.panorama import activity
        activity("model", agent=agent, status="started", action=model)
        if provider != "anthropic":
            return self._local(model, system, messages, max_tokens=max_tokens, tools=tools or (),
                               agent=agent, on_text=on_text, should_stop=should_stop, conversation=True)
        params: dict[str, Any] = {"model": model, "max_tokens": max_tokens, "messages": messages,
                                  "cache_control": {"type": "ephemeral"}}
        if system:
            params["system"] = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        if tools:
            params["tools"] = tools
        level = effort_for(model, effort)
        if level:
            params["output_config"] = {"effort": level}
        start = time.time()
        cancelled = False
        # Mesmo cancelamento da thread da tarefa (bind_cancel) e o mesmo prazo total das outras chamadas
        thread_stop = getattr(_scope, "should_stop", None)
        if (should_stop is not None and should_stop()) or (callable(thread_stop) and thread_stop()):
            return None
        limit = call_limit_s()
        from core.lab_budget import current
        budget = current.get()
        client = self._anthropic()
        if budget is not None:
            client = client.with_options(max_retries=0)
            reserved = budget.start(client, params, agent)
            params["timeout"] = budget.time_left()
        from core.phase_timing import first_text_marker
        first_text = first_text_marker()
        try:
            with client.messages.stream(**params) as stream:
                for event in stream:
                    if (should_stop is not None and should_stop()) or (callable(thread_stop) and thread_stop()):
                        cancelled = True
                        break
                    if budget is not None:
                        budget.time_left()
                    if time.time() - start > limit:
                        raise LLMCancelled(f"O modelo passou de {limit:.0f} s sem terminar; parei para não travar.")
                    if getattr(event, "type", "") == "text":
                        first_text()
                    if on_text is not None and getattr(event, "type", "") == "text":
                        try:
                            on_text(event.text)
                        except Exception:
                            pass                         # a tela nunca derruba a resposta
                resp = None if cancelled else stream.get_final_message()
        except APIError as e:
            self._count("errors")
            logger.error(f"API erro ({agent or 'sem agente'}): {e}")
            raise
        if resp is None:
            return None
        duration_ms = round((time.time() - start) * 1000)
        if resp.stop_reason == "max_tokens":
            self._count("truncated")
        elif resp.stop_reason == "refusal":
            self._count("errors")
        meta = self._record_success(resp, model, duration_ms, agent)
        if budget is not None:
            budget.settle(reserved, meta)
        return resp

    # ─── Helpers internos ──────────────────────────────────────────

    def _anthropic(self):
        if self._client is None:
            # Chave adicionada depois de abrir o app (Configuracoes > Modelos): cria o cliente na hora
            from core.provider_registry import PRESETS, api_key
            key = api_key(PRESETS["anthropic"])
            if not key:
                raise ProviderError("Falta a chave da Anthropic: adicione em Configurações > Modelos.")
            self._client = Anthropic(api_key=key, max_retries=2, timeout=Timeout(180.0, connect=10.0, read=60.0))
        return self._client

    @staticmethod
    def capabilities(model):
        from core.provider_registry import capabilities
        return capabilities(model)

    def count_input_tokens(self, model, system, messages, tools=()) -> int:
        """Conta a requisição montada antes de admitir a geração."""
        if _gate(model, "contagem de contexto") != "anthropic":
            raise ProviderError("A contagem exata de tokens só existe para modelos da Anthropic.")
        stop = getattr(_scope, "should_stop", None)
        if callable(stop) and stop():
            raise LLMCancelled("Execução interrompida antes de contar tokens.")
        params = {"model": model, "messages": messages, "timeout": 10}
        if system:
            params["system"] = system
        if tools:
            params["tools"] = tools
        return self._anthropic().messages.count_tokens(**params).input_tokens

    def _local(self, model, system, messages, *, max_tokens, agent, tools=(), schema=None,
               on_text=None, should_stop=None, conversation=False):
        from core.lab_budget import RequestLimit, current
        from core.provider_registry import api_key, split
        target, name = split(model)
        key = ""
        if target.kind == "ollama":
            provider = getattr(self, "_local_provider", None)
            if provider is None:                 # escolher um modelo ollama: ja e a autorizacao
                provider = self._local_provider = OllamaProvider()
        else:
            provider = getattr(self, "_compat_provider", None) or OpenAICompatProvider()
            key = api_key(target)
            if target.needs_key and not key:
                raise ProviderError(f"Falta a chave de {target.label}: adicione em Configurações > Modelos.")
        budget = current.get()
        reserved = None
        options = {}
        if budget is not None:
            from core.config import get_config
            cap = get_config().get("execution.ollama_context_tokens", 0)
            input_bytes = len(json.dumps([system, messages, tools, schema], ensure_ascii=False).encode("utf-8"))
            if target.kind != "ollama":
                from core.gateway_conformance import GatewayRefused, reservation
                if any(isinstance(message.get("content"), list) and any(
                        isinstance(block, dict) and block.get("type") == "image" for block in message["content"])
                       for message in messages):
                    raise RequestLimit("Gateway sob orçamento ainda não conta entradas visuais.")
                try:
                    plan = reservation(model, max_tokens=max_tokens, input_bytes=input_bytes)
                except GatewayRefused as error:
                    raise RequestLimit(str(error)) from error
                reserved = budget.start_gateway(agent, plan)
            elif not target.local or type(cap) is not int or cap < 512:
                raise RequestLimit(f"{target.label} não oferece contagem exata de tokens antes do despacho; "
                                   "configure um limite para Ollama local ou use a Anthropic.")
        if budget is not None and target.kind == "ollama":
            if any(isinstance(message.get("content"), list) and any(
                    isinstance(block, dict) and block.get("type") == "image" for block in message["content"])
                   for message in messages):
                raise RequestLimit("Ollama sob orçamento ainda não conta entradas visuais.")
            if input_bytes + max_tokens + 256 > cap:
                raise RequestLimit("Contexto local excede a janela configurada.")
            reserved = budget.start_local(agent, context_limit=cap, output_limit=max_tokens)
            options["context_limit"] = cap
        stop = getattr(_scope, "should_stop", None)
        started = time.monotonic()
        timeout = min(call_limit_s(), budget.time_left()) if budget else call_limit_s()
        deadline = started + timeout

        def cancelled():
            return time.monotonic() >= deadline or (callable(stop) and stop()) or (
                callable(should_stop) and should_stop())

        from core.phase_timing import first_text_marker
        first_text = first_text_marker()

        def relay(piece):
            first_text()
            if on_text is not None:
                try:
                    on_text(piece)
                except Exception:
                    pass

        try:
            if target.kind == "ollama":
                response = provider.generate(model, system, messages, max_tokens=max_tokens, tools=tools,
                                             schema=schema, timeout=min(60, timeout),
                                             on_text=relay, cancelled=cancelled, **options)
            else:
                response = provider.generate(name, system, messages, base_url=target.base_url, api_key=key,
                                             capabilities=self.capabilities(model), max_tokens=max_tokens,
                                             tools=tools, schema=schema, timeout=min(120, call_limit_s()),
                                             on_text=relay, cancelled=cancelled)
        except ProviderError as error:
            self._count("errors")
            if target.kind != "ollama" and str(error).startswith("Fluxo"):
                _observe_gateway(name, target.base_url, completed=False, usage_known=False)
            raise
        if response is not None and target.kind != "ollama":
            _observe_gateway(name, target.base_url, completed=True,
                             usage_known=getattr(response.usage, "known", True) is True)
        if response is None:
            if conversation:
                return None
            raise LLMCancelled("Geração local interrompida.")
        if response.stop_reason == "max_tokens":
            self._count("truncated")
        meta = self._record_success(response, model, round((time.monotonic() - started) * 1000), agent)
        if reserved is not None:
            budget.settle(reserved, meta)
        observer = _call_observation.get()
        if observer is not None:
            observer.append({"agent": agent, "model": model, "max_tokens": max_tokens, "effort": None,
                             "tokens": meta["input_tokens"] + meta["output_tokens"], "cost_usd": meta["cost_usd"],
                             "cost_known": meta["cost_known"]})
        return response if conversation else meta

    def _lock_for_metrics(self) -> threading.Lock:
        lock = getattr(self, "_metrics_lock", None)
        if lock is None:                      # testes montam o cliente com __new__
            lock = self._metrics_lock = threading.Lock()
        return lock

    def _count(self, key: str) -> None:
        with self._lock_for_metrics():
            self._metrics[key] = self._metrics.get(key, 0) + 1

    def _relay_progress(self, stream, agent: str, start: float) -> None:
        """Repassa o andamento do streaming (no maximo ~1x/s, so em respostas
        que passam de 1,5 s). Erro no callback nunca afeta a resposta."""
        chars, thinking, last = 0, False, 0.0
        stop = getattr(_scope, "should_stop", None)
        limit = call_limit_s()
        for event in stream:
            if callable(stop) and stop():
                raise LLMCancelled("Chamada ao modelo interrompida: a tarefa foi cancelada.")
            if time.time() - start > limit:
                raise LLMCancelled(f"O modelo passou de {limit:.0f} s sem terminar; parei para não travar.")
            if not self.on_progress or getattr(event, "type", "") != "content_block_delta":
                continue
            kind = getattr(event.delta, "type", "")
            if kind == "thinking_delta":
                thinking = True
            elif kind == "text_delta":
                chars += len(event.delta.text or "")
                thinking = False
            else:
                continue
            now = time.time()
            if now - last >= 0.9 and now - start >= 1.5:
                last = now
                try:
                    self.on_progress(agent, "thinking" if thinking else "writing", chars)
                except Exception:
                    pass

    def _build_content(self, user_content, images) -> list:
        """Monta content blocks (imagens opcionais + texto)."""
        if not isinstance(user_content, str):
            return user_content
        content: list = []
        for img in images or []:
            content.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": img.get("media_type", "image/png"),
                    "data": img["base64"],
                },
            })
        content.append({"type": "text", "text": user_content})
        return content

    def _record_success(self, resp, model: str, duration_ms: int,
                        agent: str) -> dict[str, Any]:
        """Registra metricas e retorna meta-dict."""
        usage = resp.usage
        input_tokens = usage.input_tokens or 0
        output_tokens = usage.output_tokens or 0
        from core.panorama import activity
        activity("model", agent=agent, status="completed", action=model, count=input_tokens + output_tokens)
        cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
        cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0

        cost = _external_cost(model, input_tokens, output_tokens)
        from core.provider_registry import price, provider_of
        target = provider_of(model)
        usage_known = getattr(usage, "known", True) is True
        cost_known = target.local or (usage_known and (target.kind == "anthropic" or price(model) is not None))
        if cost is None:
            cost = estimate_cost(model, input_tokens, output_tokens, cache_read, cache_write)
        # Busca na web (ferramenta do servidor, usada pela conversa): cobrada por busca, fora dos tokens
        server_use = getattr(usage, "server_tool_use", None)
        searches = getattr(server_use, "web_search_requests", 0) if server_use is not None else 0
        if isinstance(searches, int) and searches > 0:
            cost += searches * WEB_SEARCH_USD

        short = self._short_name(model)
        with self._lock_for_metrics():
            m = self._metrics
            m["total_calls"] += 1
            m["total_input_tokens"] += input_tokens
            m["total_output_tokens"] += output_tokens
            m["total_cache_read_tokens"] += cache_read
            m["total_cache_write_tokens"] += cache_write
            m["total_cost_usd"] += cost
            m["unknown_usage_calls"] = m.get("unknown_usage_calls", 0) + int(not usage_known)
            m["unknown_cost_calls"] = m.get("unknown_cost_calls", 0) + int(not cost_known)
            m["total_llm_ms"] = m.get("total_llm_ms", 0) + duration_ms

            per = m["calls_by_model"].setdefault(
                short, {"calls": 0, "in_tokens": 0, "out_tokens": 0, "cost_usd": 0.0, "ms": 0}
            )
            per["calls"] += 1
            per["ms"] = per.get("ms", 0) + duration_ms
            per["in_tokens"] += input_tokens
            per["out_tokens"] += output_tokens
            per["cost_usd"] = round(per["cost_usd"] + cost, 6)

            if agent:
                per_agent = m["calls_by_agent"].setdefault(
                    agent, {"calls": 0, "cost_usd": 0.0, "ms": 0}
                )
                per_agent["calls"] += 1
                per_agent["ms"] = per_agent.get("ms", 0) + duration_ms
                per_agent["cost_usd"] = round(per_agent["cost_usd"] + cost, 6)

        # Sonnet 5 devolve blocos `thinking` antes do texto — so o texto importa.
        text = "".join(
            b.text for b in resp.content if getattr(b, "type", "") == "text"
        ).strip()
        logger.debug(
            f"API {short} [{agent}] | in={input_tokens} cache_r={cache_read} "
            f"cache_w={cache_write} out={output_tokens} ${cost:.5f} | {duration_ms}ms"
        )

        return {
            "text": text,
            "model_used": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cache_read_tokens": cache_read,
            "cache_write_tokens": cache_write,
            "cost_usd": round(cost, 6),
            "cost_known": cost_known,
            "cost_status": "known" if cost_known else "unknown",
            "usage_known": usage_known,
            "duration_ms": duration_ms,
            "stop_reason": resp.stop_reason,
        }

    @staticmethod
    def _short_name(model: str) -> str:
        """claude-sonnet-5 -> sonnet-5 ; claude-haiku-4-5-20251001 -> haiku-4-5"""
        parts = model.split("-")
        if len(parts) >= 4 and parts[3].isdigit() and len(parts[3]) <= 2:
            return "-".join(parts[1:4])
        if len(parts) >= 3:
            return "-".join(parts[1:3])
        return model
