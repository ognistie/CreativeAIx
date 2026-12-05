"""C3/C4: estado compartilhado do alvo real de um efeito (processo, janela, aba, documento, elemento, foco).

Os pilotos (core/browser_uia, core/uia_driver, core/app_pilot) e a porta de efeito (AutomationEngine._authorize_ui)
falam a mesma língua: a aprovação é vinculada a `TargetState.key()` e revalidada imediatamente antes do efeito.
Regras:
  - título de janela é volátil ("(2) WhatsApp", contadores): NUNCA entra na identidade quando existe identidade
    estrutural (processo + janela + origem + elemento);
  - texto da página não entra na chave (privacidade e injeção): só um resumo SHA-256 do documento quando o
    adaptador o fornece, para detectar troca de conteúdo;
  - foco é pré-condição do despacho (`dispatch_allowed`), não parte da chave: a própria pergunta de confirmação
    tira o foco do alvo, e o piloto devolve o foco e confere de novo antes de agir;
  - a pós-condição é observada pelo recibo do efeito (nonce/id), nunca por "conteúdo igual" — mensagem idêntica
    enviada por outra pessoa não prova que esta execução agiu.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
from typing import Iterable, Optional
from urllib.parse import urlsplit


def origin(url: str) -> str:
    try:
        parts = urlsplit(url or "")
    except ValueError:
        return ""
    if not parts.scheme or not parts.hostname:
        return ""
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme.lower()}://{parts.hostname.lower()}{port}"


def digest(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8", "replace")).hexdigest()[:32]


@dataclass(frozen=True)
class ElementId:
    runtime_id: tuple = ()          # UIA RuntimeId / id estável do DOM
    role: str = ""
    name: str = ""
    target: str = ""                # href/ação do elemento: mesmo rótulo com outro destino é outro alvo
    value_digest: str = ""          # valor editável (resumo), para campos com texto pendente


@dataclass(frozen=True)
class TargetState:
    adapter: str                    # uia | dom | api | vision
    process_id: int = 0
    window: int = 0                 # hwnd ou id da janela
    url: str = ""
    document: str = ""              # resumo do documento (não o texto)
    element: Optional[ElementId] = None
    focused: bool = False
    title: str = ""                 # só exibição; fora da identidade quando há identidade estrutural
    capabilities: tuple = field(default_factory=tuple)

    @property
    def origin(self) -> str:
        return origin(self.url)

    @property
    def structural(self) -> bool:
        return bool(self.window and (self.process_id or self.origin) and self.element is not None)

    def key(self) -> list:
        """Lista serializável em JSON usada no vínculo da aprovação."""
        element = asdict(self.element) if self.element else None
        if element:
            element["runtime_id"] = list(element["runtime_id"])
        return [self.adapter, self.process_id, self.window, self.origin, self.url, self.document, element,
                "" if self.structural else self.title]


def mismatch(bound: TargetState, now: Optional[TargetState], *, require_focus: bool = False) -> str:
    """'' quando é o mesmo alvo; senão o motivo legível (para registro e para a pessoa)."""
    if now is None:
        return "alvo indisponível"
    checks = (
        ("adaptador", bound.adapter, now.adapter),
        ("processo", bound.process_id, now.process_id),
        ("janela", bound.window, now.window),
        ("origem", bound.origin, now.origin),
        ("endereço", bound.url, now.url),
        ("documento", bound.document, now.document),
        ("elemento", bound.element, now.element),
    )
    for name, before, after in checks:
        if before != after:
            return f"{name} mudou"
    if require_focus and not now.focused:
        return "foco perdido"
    if not bound.structural and bound.title != now.title:
        return "título mudou (sem identidade estrutural)"
    return ""


def dispatch_allowed(state: Optional[TargetState]) -> str:
    """Pré-condição local do despacho: alvo identificado e em primeiro plano."""
    if state is None:
        return "alvo indisponível"
    if not state.focused:
        return "foco do alvo não confirmado"
    if state.element is None:
        return "elemento do efeito não identificado"
    return ""


def effect_observed(before: Iterable[dict], after: Iterable[dict], nonce: str) -> str:
    """Pós-condição independente do 'done' do piloto, pelo recibo do efeito.

    -> 'confirmed' (há registro novo com o nonce desta execução), 'absent' (nenhum registro novo com ele) ou
    'ambiguous' (o nonce já existia antes: não dá para atribuir o efeito a esta execução)."""
    if not nonce:
        return "ambiguous"
    prior = [row for row in before if isinstance(row, dict) and row.get("nonce") == nonce]
    if prior:
        return "ambiguous"
    fresh = [row for row in after if isinstance(row, dict) and row.get("nonce") == nonce]
    return "confirmed" if len(fresh) == 1 else ("ambiguous" if fresh else "absent")


def from_uia(win, raw_element=None, *, url: str = "", focused: Optional[bool] = None) -> Optional[TargetState]:
    """Estado a partir de pywinauto/UIA (melhor esforço; None quando o alvo não responde)."""
    try:
        hwnd = int(win.handle)
        pid = int(win.process_id())
        title = str(win.window_text() or "")
    except Exception:
        return None
    element = None
    if raw_element is not None:
        try:
            from core.browser_uia import _value, wrap
            value = _value(wrap(raw_element)) or ""
            element = ElementId(tuple(raw_element.GetRuntimeId()), str(raw_element.CurrentControlType),
                                str(raw_element.CurrentName or ""), "", digest(value) if value else "")
        except Exception:
            return None
    if focused is None:
        try:
            from core.automation import _is_front
            focused = bool(_is_front(hwnd))
        except Exception:
            focused = False
    return TargetState("uia", pid, hwnd, url, "", element, focused, title)
