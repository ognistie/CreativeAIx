"""G3: tipos de memória, validade, proveniência e elegibilidade ANTES do ranking.

Tipos: trabalho (Goal, DAG, bindings, evidências da execução em curso), episódica (execuções), semântica
(conhecimento), procedural (procedimentos/rotas/skills), usuário (preferências autorizadas) e científica
(experimentos do Lab).
Regras de elegibilidade, decididas em código antes de pontuar qualquer item:
  - sem origem -> fora (memória sem proveniência não entra no prompt);
  - de outra conversa -> fora para trabalho, episódica e usuário (acesso cruzado);
  - validade vencida ou substituída por outra -> fora (contradição resolvida pela versão vigente);
  - nota pessoal/editada -> só com autorização explícita para esta finalidade;
  - o texto é DADO: nada aqui interpreta instruções contidas nele.
"""
from __future__ import annotations

from dataclasses import dataclass
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
import re
import unicodedata

KINDS = ("trabalho", "episodica", "semantica", "procedural", "usuario", "cientifica")
SESSION_SCOPED = {"trabalho", "episodica", "usuario"}
_ACCESS = ContextVar('memory_access', default=(None, False))
_ACCESS_BOUND = ContextVar('memory_access_bound', default=False)


@contextmanager
def access_scope(session: str | None, *, allow_personal=False):
    """Autoridade fornecida pelo host, nunca pelo texto de uma nota."""
    token = _ACCESS.set((session, allow_personal is True))
    bound_token = _ACCESS_BOUND.set(True)
    try:
        yield
    finally:
        _ACCESS.reset(token)
        _ACCESS_BOUND.reset(bound_token)


def current_access():
    return _ACCESS.get()


def access_is_bound():
    """Distingue ausência de escopo de uma sessão explicitamente ausente pelo host."""
    return _ACCESS_BOUND.get()
_FOLDER_KIND = (
    ("30 tarefas de referencia", "procedural"), ("skills", "procedural"), ("playbooks", "procedural"),
    ("execucoes", "episodica"), ("historico", "episodica"), ("diario", "episodica"),
    ("voce", "usuario"), ("perfil", "usuario"), ("preferencias", "usuario"),
    ("lab", "cientifica"), ("experimentos", "cientifica"), ("hipoteses", "cientifica"),
)


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").casefold())
    return "".join(c for c in text if not unicodedata.combining(c))


def kind_of_source(source: str) -> str:
    """Tipo pela pasta de origem (vault ou registro). Sem pasta conhecida: semântica."""
    folded = _fold(source).replace("\\", "/")
    parts = folded.split('/')
    found = {kind for folder, kind in _FOLDER_KIND
             if any(part == folder or part.endswith(' ' + folder) for part in parts)}
    for kind in ('usuario', 'episodica', 'cientifica', 'procedural'):
        if kind in found:
            return kind
    return "semantica"


@dataclass(frozen=True)
class MemoryItem:
    id: str
    kind: str
    text: str
    source: str
    session: str | None = None
    valid_until: str | None = None          # AAAA-MM-DD; depois dela o item não vale mais
    superseded_by: str | None = None
    personal: bool = False


def eligible(item: MemoryItem, *, session: str | None, today: date, allow_personal: bool = False) -> str:
    """'' se o item pode ser considerado; senão o motivo da exclusão."""
    if item.kind not in KINDS:
        return "tipo de memória desconhecido"
    if not isinstance(item.source, str) or not item.source.strip():
        return "sem origem"
    if item.kind in SESSION_SCOPED:
        if (not isinstance(item.session, str) or not item.session.strip()
                or not isinstance(session, str) or not session.strip()):
            return "sessão de origem ausente"
        if item.session != session:
            return "outra conversa"
    if item.superseded_by:
        return "substituída por " + item.superseded_by
    if item.valid_until is not None:
        try:
            if date.fromisoformat(item.valid_until) < today:
                return "validade vencida"
        except (ValueError, TypeError):
            return "validade ilegível"
    if item.personal and allow_personal is not True:
        return "nota pessoal sem autorização"
    return ""


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]{3,}", _fold(text)))


def select(items, query: str, *, session: str | None, today: date, k: int = 3, allow_personal: bool = False,
           min_overlap: int = 1):
    """-> (escolhidos, recusados). Elegibilidade primeiro; só os elegíveis são pontuados (sobreposição lexical).
    Abaixo de `min_overlap` termos em comum, nada é devolvido (ausência de resposta é resposta válida)."""
    allowed, refused = [], []
    for item in items:
        reason = eligible(item, session=session, today=today, allow_personal=allow_personal)
        (refused.append((item.id, reason)) if reason else allowed.append(item))
    want = _words(query)
    scored = []
    for item in allowed:
        overlap = len(want & _words(item.text))
        if overlap >= min_overlap:
            scored.append((overlap, item.id, item))
    scored.sort(key=lambda row: (-row[0], row[1]))
    return [item for _, _, item in scored[:max(0, k)]], refused
