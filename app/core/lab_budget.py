"""Limites de execução antes de cada requisição ao provedor."""
from contextlib import contextmanager
from contextvars import ContextVar
from math import ceil, isfinite
from uuid import uuid4
from time import monotonic
from threading import Lock


class RequestLimit(Exception):
    pass


class Budget:
    def __init__(self, usd, seconds, calls, tokens, cancel, *, parent_journal=None):
        from core.budget_journal import BudgetJournal
        if parent_journal is not None and not isinstance(parent_journal, BudgetJournal):
            raise ValueError('Orçamento pai deve ser um journal persistente do host.')
        self.usd, self.deadline = usd, monotonic() + seconds if seconds else None
        self.calls_limit, self.tokens_limit = calls, tokens
        self.cancel = cancel
        self.calls = self.tokens = 0
        self.spent = 0.0
        self.stop = ""
        self._accounting = Lock()
        self.journal = None
        self._pending = {}
        self._parent_journal = parent_journal
        self._admission_receipts = {}

    def reject(self, reason):
        self.stop = reason
        raise RequestLimit(reason)

    def cancelled(self):
        return self.cancel() if callable(self.cancel) else self.cancel.is_set()

    def time_left(self):
        if self.cancelled():
            self.reject("cancelado")
        if self.deadline is None:
            return 60
        remaining = self.deadline - monotonic()
        if remaining <= 0:
            self.reject("timeout")
        return min(60, remaining)

    def start(self, sdk, params, agent="MAESTRO"):
        with self._accounting:
            return self._reserve(sdk, params, agent)

    def _reserve(self, sdk, params, agent):
        from core.ai_client import MODEL_PRICING, WEB_SEARCH_USD, estimate_cost

        if self.stop:
            self.reject(self.stop)

        if self.calls >= self.calls_limit:
            self.reject("limite de chamadas")
        model = params["model"]
        if not any(model == key or model.startswith(key + "-") for key in MODEL_PRICING):
            self.reject("modelo sem preço cadastrado")
        size = params["max_tokens"]
        if size >= self.tokens_limit - self.tokens:
            self.reject("limite de tokens")
        counter = {key: params[key] for key in ("model", "messages", "system", "thinking", "tools") if key in params}
        if "format" in params.get("output_config", {}):
            counter["output_config"] = {"format": params["output_config"]["format"]}
        count = sdk.messages.count_tokens(**counter, timeout=self.time_left()).input_tokens
        # A contagem é estimada. Reserva margem na entrada, incluindo o pior custo de cache de 5 min.
        input_cap = ceil(count * 1.12) + 256
        reserve_tokens = input_cap + size
        reserve_usd = estimate_cost(model, 0, size, cache_write_tokens=input_cap)
        for tool in params.get("tools", ()):
            if tool.get("name") == "web_search":
                uses = tool.get("max_uses")
                if type(uses) is not int or uses <= 0:
                    self.reject("busca remota sem limite de uso")
                reserve_usd += uses * WEB_SEARCH_USD
        return self._admit(agent, reserve_tokens, reserve_usd)

    def start_local(self, agent, *, context_limit, output_limit):
        """Reserva todo o contexto configurado e o limite máximo de geração."""
        if type(context_limit) is not int or type(output_limit) is not int or not 1 <= output_limit < context_limit:
            raise RequestLimit("Limites locais inválidos.")
        with self._accounting:
            return self._admit(agent, context_limit + output_limit, 0.0)

    def start_gateway(self, agent, reservation):
        """Gateway compatível com OpenAI (C5): reserva o pior caso calculado em core/gateway_conformance."""
        tokens, usd = getattr(reservation, "tokens", None), getattr(reservation, "usd", None)
        if type(tokens) is not int or tokens < 1 or type(usd) is not float or not isfinite(usd) or usd < 0:
            raise RequestLimit("Reserva de gateway inválida.")
        with self._accounting:
            return self._admit(agent, tokens, usd)

    def _admit(self, agent, reserve_tokens, reserve_usd):
        self.time_left()
        if self.stop:
            self.reject(self.stop)
        if self.calls >= self.calls_limit:
            self.reject("limite de chamadas")
        if reserve_tokens > self.tokens_limit - self.tokens:
            self.reject("limite de tokens")
        if reserve_usd > self.usd - self.spent:
            self.reject("orçamento insuficiente para a próxima chamada")
        from core.budget_journal import BudgetDenied, Quota
        import sqlite3
        same_journal = bool(self.journal and self._parent_journal and
            self.journal.path.resolve() == self._parent_journal.path.resolve() and
            self.journal.run_id == self._parent_journal.run_id)
        try:
            parent_id = (self._parent_journal.reserve(agent or 'MAESTRO',
                Quota(0, 1, reserve_tokens, ceil(reserve_usd * 1_000_000))) if self._parent_journal else None)
            identifier = parent_id if same_journal else (self.journal.reserve(agent or "MAESTRO",
                                               Quota(0, 1, reserve_tokens, ceil(reserve_usd * 1_000_000)))
                          if self.journal else uuid4().hex)
        except (BudgetDenied, sqlite3.Error):
            self.reject("reserva persistente do modelo indisponível ou esgotada")
        self._pending[identifier] = (reserve_usd, reserve_tokens)
        self._admission_receipts[identifier] = (None if same_journal else self.journal, parent_id)
        self.calls += 1
        self.spent += reserve_usd
        self.tokens += reserve_tokens
        return identifier

    def settle(self, reserved, meta):
        with self._accounting:
            estimate = self._pending.get(reserved)
            if estimate is None:
                return
            local_journal, parent_id = self._admission_receipts.get(reserved, (self.journal, None))
            def settle_journals(tokens, cost):
                if local_journal:
                    local_journal.settle(reserved, tokens=tokens, cost_usd=cost)
                if parent_id:
                    self._parent_journal.settle(parent_id, tokens=tokens, cost_usd=cost)
            fields = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")
            valid_usage = all(type(meta.get(key)) is int and meta[key] >= 0 for key in fields)
            if meta.get("usage_known", True) is not True or not valid_usage:
                settle_journals(estimate[1], None)
                self._pending.pop(reserved)
                self._admission_receipts.pop(reserved, None)
                self.stop = "uso do provedor desconhecido"
                return
            cost = meta.get("cost_usd") if meta.get("cost_known", True) else None
            known = type(cost) in (int, float) and isfinite(cost) and cost >= 0
            tokens = sum(meta[key] for key in fields)
            settle_journals(tokens, cost if known else None)
            self._pending.pop(reserved)
            self._admission_receipts.pop(reserved, None)
            if not known:
                self.stop = "custo do provedor desconhecido"
            else:
                self.spent += cost - estimate[0]
            self.tokens += tokens - estimate[1]
            if self.spent > self.usd:
                self.stop = "uso informado pelo provedor superou a estimativa de orçamento"
            elif self.tokens > self.tokens_limit:
                self.stop = "uso informado pelo provedor superou o limite de tokens"


current = ContextVar("lab_request_budget", default=None)


@contextmanager
def budget_scope(budget):
    token = current.set(budget)
    try:
        yield budget
    finally:
        current.reset(token)
