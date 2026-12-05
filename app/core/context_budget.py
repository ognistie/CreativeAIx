"""G3: orçamento TOTAL de contexto por provedor (sistema, histórico, ferramentas, resultados, memória e reserva
de saída), antes de montar o pedido ao modelo.

Medida honesta: sem chamar o provedor, o único teto garantido é o número de BYTES UTF-8 (nenhum tokenizador BPE
usado por esses modelos gera mais tokens que bytes). Ele é rotulado "teto_bytes", nunca "tokens exatos". A contagem
exata só existe onde o provedor a oferece antes do despacho (Anthropic count_tokens, usado pelo orçamento de custo
em core/lab_budget.py) e não é chamada aqui.

Janela por provedor:
  - Anthropic: providers.context_limits ou 200 000 (janela padrão dos modelos Claude atuais);
  - compatível com OpenAI: providers.context_limits declarado pela pessoa (sem isso, 8 192 conservador);
  - Ollama local: execution.ollama_context_tokens (sem isso, 2 048, o padrão do servidor).
A memória entra por último: se o resto não couber, ela fica de fora inteira (nunca cortada no meio).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json

ANTHROPIC_WINDOW = 200_000
UNKNOWN_WINDOW = 8_192
OLLAMA_DEFAULT = 2_048
PARTS = ("sistema", "historico", "ferramentas", "resultados", "memoria")


def ceiling(value) -> int:
    """Teto conservador em tokens = bytes UTF-8 da serialização JSON (ou do texto)."""
    if value is None:
        return 0
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return len(text.encode("utf-8"))


def window(model: str) -> tuple[int, str]:
    """(janela em tokens, origem da informação)."""
    from core.config import get_config
    from core.provider_registry import provider_of
    cfg = get_config()
    declared = (cfg.get("providers.context_limits", {}) or {}).get(model)
    if type(declared) is int and 512 <= declared <= 2_000_000:
        return declared, "declarada em providers.context_limits"
    target = provider_of(model)
    if target.kind == "anthropic":
        return ANTHROPIC_WINDOW, "padrão Anthropic"
    if target.kind == "ollama":
        cap = cfg.get("execution.ollama_context_tokens", 0)
        if type(cap) is int and cap >= 512:
            return cap, "execution.ollama_context_tokens"
        return OLLAMA_DEFAULT, "padrão do Ollama (sem configuração)"
    return UNKNOWN_WINDOW, "desconhecida: teto conservador"


@dataclass
class ContextBudget:
    model: str
    output_reserve: int
    total: int = 0
    source: str = ""
    used: dict = field(default_factory=dict)

    def __post_init__(self):
        if type(self.output_reserve) is not int or self.output_reserve < 1:
            raise ValueError("Reserva de saída inválida.")
        self.total, self.source = window(self.model)

    def add(self, part: str, value) -> int:
        if part not in PARTS:
            raise ValueError("Parte de contexto desconhecida: " + str(part))
        self.used[part] = self.used.get(part, 0) + ceiling(value)
        return self.used[part]

    @property
    def spent(self) -> int:
        return sum(self.used.values())

    @property
    def available(self) -> int:
        """Quanto ainda cabe (teto em bytes) depois da reserva de saída."""
        return max(0, self.total - self.output_reserve - self.spent)

    def fits(self) -> bool:
        return self.spent + self.output_reserve <= self.total

    def report(self) -> dict:
        return {"modelo": self.model, "janela": self.total, "origem_janela": self.source,
                "reserva_saida": self.output_reserve, "partes_teto_bytes": dict(self.used),
                "disponivel_teto_bytes": self.available, "cabe": self.fits(),
                "medida": "teto conservador (bytes UTF-8), não contagem exata de tokens"}


def memory_allowance(model: str, *, system, messages, tools, max_tokens: int, cap: int = 4096) -> int:
    """Bytes que a memória citada pode ocupar neste pedido (0 = não cabe: memória fica de fora)."""
    budget = ContextBudget(model, max(1, int(max_tokens)))
    budget.add("sistema", system)
    budget.add("historico", messages)
    budget.add("ferramentas", tools)
    return max(0, min(cap, budget.available))


def check_request(model: str, *, system, messages, tools, max_tokens: int, schema=None):
    """Aplica limites declarados ao envelope completo antes de qualquer transporte de modelo.

    Não trunca pedido nem ferramentas. Sem limite declarado mantém o comportamento anterior.
    O teto é conservador e não é apresentado como tokenização exata.
    """
    from core.config import get_config
    from core.lab_budget import RequestLimit
    cfg = get_config()
    declared = (cfg.get('providers.context_limits', {}) or {}).get(model)
    input_cap = cfg.get('execution.context_input_tokens', 0)
    limited_window = type(declared) is int and 512 <= declared <= 2_000_000
    limited_input = type(input_cap) is int and input_cap > 0
    if not (limited_window or limited_input):
        return None
    budget = ContextBudget(model, max_tokens)
    budget.add('sistema', system)
    budget.add('historico', messages)
    budget.add('ferramentas', [tools, schema])
    if (limited_input and budget.spent > input_cap) or (limited_window and not budget.fits()):
        raise RequestLimit('Contexto completo excede o teto declarado (bytes UTF-8 conservadores); reduza as fontes ou o histórico.')
    return budget.report()
