"""Fronteira de recuperação: política antes de ranking e texto para o prompt.

Adapta os armazenamentos existentes sem substituir seus critérios de evidência.
O escopo de leitura só é ativado nos leitores de contexto, nunca no editor humano.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
import re

from core.memory_types import MemoryItem, current_access, eligible, kind_of_source

_READING = ContextVar("memory_retrieval_reading", default=False)
_FIELDS = {"memory_kind", "session_id", "valid_until", "superseded_by"}


@contextmanager
def retrieval_scope():
    token = _READING.set(True)
    try:
        yield
    finally:
        _READING.reset(token)


def reading_memory():
    return _READING.get()


def metadata_of(text):
    """Subconjunto plano de metadados; ambiguidade de segurança resulta em recusa."""
    result = {}
    if not text.startswith("---"):
        return result
    match = re.match(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", text, re.S)
    if not match:
        raise ValueError("metadados de memória incompletos")
    for line in match.group(1).splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key, value = key.strip(), value.strip()
        if key in _FIELDS:
            if key in result or not value:
                raise ValueError("metadados de memória ambíguos")
            if value[:1] in ("'", '"'):
                if len(value) < 2 or value[-1] != value[0]:
                    raise ValueError("metadados de memória ilegíveis")
                value = value[1:-1]
            elif any(c in value for c in "[]{}#"):
                raise ValueError("metadados de memória não escalares")
            if not value.strip():
                raise ValueError("metadados de memória vazios")
            result[key] = value
    return result


def note_eligible(rel, text, *, personal, approved=False, origin_session=None):
    """A origem vem do Store; Markdown não pode reclassificar uma origem privada."""
    try:
        metadata = metadata_of(text)
    except ValueError:
        return False
    inferred = kind_of_source(rel)
    kind = metadata.get("memory_kind", inferred)
    if inferred in {"episodica", "usuario", "cientifica"} and kind != inferred:
        return False
    session, allow_personal = current_access()
    declared_session = metadata.get("session_id")
    # Um vínculo declarado restringe qualquer tipo, inclusive procedural e científico.
    # Não confere autoridade: para dados de sessão exigimos recibo externo ao Markdown.
    from core.memory_types import SESSION_SCOPED
    if declared_session or kind in SESSION_SCOPED:
        if not isinstance(origin_session, str) or not origin_session.strip() or origin_session != session:
            return False
        if declared_session and declared_session != origin_session:
            return False
    item = MemoryItem(rel, kind, text, rel, session=origin_session,
                      valid_until=metadata.get("valid_until"),
                      superseded_by=metadata.get("superseded_by"), personal=personal)
    return not eligible(item, session=session, today=date.today(),
                        allow_personal=allow_personal or approved)


def prompt_text(text):
    """Reutiliza o filtro de egress das ferramentas de leitura antes de retornar dados."""
    from core.chat_tools import mask_secrets
    return mask_secrets(text)


def record_eligible(record, *, kind, source, origin_session=None, session_fallback=None):
    """Elegibilidade de registros, com tipo/origem fornecidos pelo leitor em código.

    `session_fallback` só serve ao objeto Session explicitamente recebido pelo host
    fora de uma execução. Um access_scope(None) ou de outra sessão nunca é substituído.
    Metadados de registro podem restringir, mas não concedem acesso nem evidência.
    """
    from core.memory_types import access_is_bound
    if not isinstance(record, dict):
        return False
    if record.get('superseded_by') is not None and not isinstance(record['superseded_by'], str):
        return False
    active, _ = current_access()
    session = active if access_is_bound() else session_fallback
    declared = record.get('session_id')
    if 'session_id' in record:
        if not isinstance(declared, str) or not declared.strip() or declared != session:
            return False
        if origin_session is not None and declared != origin_session:
            return False
    if origin_session is not None and origin_session != session:
        return False
    item = MemoryItem(source, kind, '', source, session=origin_session,
                      valid_until=record.get('valid_until'), superseded_by=record.get('superseded_by'))
    return not eligible(item, session=session, today=date.today())


def prompt_value(value):
    """Cópia de dados estruturados para prompts, sem modificar o armazenamento."""
    if isinstance(value, str):
        return prompt_text(value)
    if isinstance(value, list):
        return [prompt_value(item) for item in value]
    if isinstance(value, dict):
        return {prompt_text(key) if isinstance(key, str) else key: prompt_value(item)
                for key, item in value.items()}
    return value


def read_memory_file(path, *, max_bytes):
    """Bytes locais delimitados e estáveis; reutiliza identidade e recusa de redirecionamento."""
    import os
    import stat
    from pathlib import Path
    from core.paths import is_network_path
    from core.resumable_reads import _plain_source
    from core.verification import file_identity
    path = Path(path)
    try:
        if is_network_path(str(path)) or not _plain_source(path):
            return None
        before = file_identity(str(path))
        if before is None or not stat.S_ISREG(before[3]) or before[4] > max_bytes:
            return None
        with path.open('rb') as stream:
            opened = os.fstat(stream.fileno())
            if (opened.st_dev, opened.st_ino) != before[1:3]:
                return None
            raw = stream.read(before[4] + 1)
        if len(raw) != before[4] or file_identity(str(path)) != before or not _plain_source(path):
            return None
        return raw
    except (OSError, ValueError):
        return None
