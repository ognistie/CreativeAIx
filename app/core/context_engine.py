"""Recuperação de turnos com léxico, conceitos locais e proveniência."""
from dataclasses import dataclass
import json
import re
import unicodedata


def session_allowed(session) -> bool:
    """O host delimita a sessão antes de consultar histórico, arquivos ou alvos."""
    if session is None:
        return False
    allowed = getattr(session, '_prompt_allowed', None)
    if callable(allowed):
        return allowed()
    from core.memory_types import access_is_bound, current_access
    return not access_is_bound() or (
        isinstance(getattr(session, 'id', None), str) and session.id == current_access()[0])


def session_turns(session):
    if not session_allowed(session):
        return []
    reader = getattr(session, 'prompt_turns', None)
    if callable(reader):
        return reader()
    # Compatibilidade com adaptadores antigos; o Session real usa a interface acima.
    from copy import copy
    from core.memory_retrieval import prompt_value, record_eligible
    result = []
    owner = getattr(session, 'id', None)
    for turn in getattr(session, 'turns', ()) or ():
        fields = vars(turn).copy()
        declared = fields.get('session_id')
        if owner and not record_eligible(fields, kind='episodica', source='conversation',
                                         origin_session=declared or owner, session_fallback=owner):
            continue
        row = copy(turn)
        for key, value in prompt_value(fields).items():
            setattr(row, key, value)
        result.append(row)
    return result


# Conceitos pequenos e auditáveis do domínio. Nenhum conteúdo é enviado para indexação.
CONCEPTS = tuple(map(frozenset, (
    ("orcamento", "verba", "dotacao", "custeio", "budget"),
    ("planilha", "excel", "spreadsheet", "workbook"),
    ("backup", "copia", "resguardo"),
    ("nota", "obsidian", "anotacao", "vault"),
    ("arquivo", "documento", "ficheiro"),
    ("reuniao", "encontro", "meeting"),
)))


def words(text: str) -> set[str]:
    folded = unicodedata.normalize("NFKD", text.casefold())
    return set(re.findall(r"[^\W_]{4,}", "".join(c for c in folded if not unicodedata.combining(c))))


@dataclass(frozen=True)
class ContextBlock:
    text: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class ContextPacket:
    """Seleção local de dados para o agente, com origem e limite explícitos."""
    agent: str
    objective: str
    blocks: tuple[ContextBlock, ...]
    max_chars: int

    @classmethod
    def select(cls, agent, objective, blocks, max_chars):
        chosen, seen = [], set()
        remaining = max_chars
        for text, sources in blocks:
            if not text or text in seen:
                continue
            separator = 2 if chosen else 0
            if len(text) + separator > remaining:
                if chosen:
                    continue
                text = text[:remaining].rsplit("\n", 1)[0]
                if not text:
                    continue
            seen.add(text)
            chosen.append(ContextBlock(text, tuple(dict.fromkeys(sources))))
            remaining -= len(text) + separator
        return cls(agent, objective, tuple(chosen), max_chars)

    @property
    def sources(self):
        return tuple(dict.fromkeys(source for block in self.blocks for source in block.sources))

    def render(self):
        return "\n\n".join(block.text for block in self.blocks)


@dataclass(frozen=True)
class RememberedTurn:
    turn: int
    user: str
    assistant: str

    def excerpt(self):
        return {"turno": self.turn, "origem": "histórico desta conversa",
                "pedido": self.user[:360], "resposta": self.assistant[:520]}


def retrieve(turns: list[RememberedTurn], query: str, *, limit: int = 6) -> list[RememberedTurn]:
    requested = words(query)
    concepts = [concept for concept in CONCEPTS if requested & concept]
    ranked = []
    for turn in turns:
        candidate = words(turn.user)
        lexical = len(requested & candidate)
        semantic = sum(bool((concept - requested) & candidate) for concept in concepts)
        if lexical or semantic:
            ranked.append((2 * lexical + semantic, turn.turn, turn))
    selected = [row[2] for row in sorted(ranked, key=lambda row: row[:2], reverse=True)[:limit]]
    from core.panorama import activity
    activity("memory", agent="CHAT", count=len(selected), action="conversation_turns")
    return selected


def quoted_excerpts(turns: list[RememberedTurn]) -> str:
    return json.dumps([turn.excerpt() for turn in turns], ensure_ascii=True).replace("<", "\\u003c")


def conversation_packet(turns, references, *, budget_bytes=4096):
    """Monta um pacote de dados citados, intercalando fontes já elegíveis."""
    history = [turn.excerpt() for turn in turns]
    knowledge = [{"origem": "vault de fábrica", "nota": ref["note"],
                  "trecho": ref["path"][:480]} for ref in references]
    def encode(rows):
        return json.dumps(rows, ensure_ascii=True).replace("<", "\\u003c")

    from itertools import zip_longest
    chosen, seen = [], set()
    for pair in zip_longest(history, knowledge):
        for row in pair:
            if row is None:
                continue
            key = encode(row)
            if key not in seen and len(encode([*chosen, row]).encode("utf-8")) <= budget_bytes:
                chosen.append(row)
                seen.add(key)
    return encode(chosen)


class ConversationIndex:
    """Índice incremental restrito à conversa em uso, sem armazenar dados em disco."""

    def __init__(self, turns=()):
        self._turns: dict[int, tuple[RememberedTurn, set[str], set[str]]] = {}
        for turn in turns:
            self.upsert(turn)

    def upsert(self, turn: RememberedTurn):
        if turn.turn in self._turns and self._turns[turn.turn][0] == turn:
            return
        self._turns[turn.turn] = turn, words(turn.user), words(turn.assistant)

    def select(self, query: str, *, limit: int = 6, budget_bytes: int = 4096) -> list[RememberedTurn]:
        requested = words(query)
        concepts = [group for group in CONCEPTS if requested & group]
        ranked = []
        for turn, user, assistant in self._turns.values():
            score = 4 * len(requested & user) + 2 * len((requested & assistant) - user)
            score += sum(bool((group - requested) & (user | assistant)) for group in concepts)
            if score:
                ranked.append((score, turn.turn, turn))
        selected = []
        for _, _, turn in sorted(ranked, reverse=True):
            if len(selected) >= limit:
                break
            if len(quoted_excerpts([*selected, turn]).encode("utf-8")) <= budget_bytes:
                selected.append(turn)
        from core.panorama import activity
        activity("memory", agent="CHAT", count=len(selected), action="conversation_turns")
        return selected
