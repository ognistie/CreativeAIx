"""Consentimento de conteúdo por arquivo, versão, conversa e provedor.

Ler localmente nunca concede transmissão. Autorizações são temporárias e só o
host pode confirmá-las; o inventário de fontes persiste na conversa, sem conteúdo.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
from threading import RLock
from time import monotonic

from core.egress import EgressDenied

_scope = ContextVar('file_egress', default=None)
_lock = RLock()
_grants = {}
TTL = 3600
MAX_SOURCES = 1000


@contextmanager
def scope(session, confirmer=None):
    existing = _scope.get()
    if existing and existing[0] is session and confirmer is None:
        yield
        return
    token = _scope.set((session, confirmer))
    try:
        yield
    finally:
        _scope.reset(token)


def conversational(method):
    @wraps(method)
    def wrapped(agent, said, session=None, **kwargs):
        if session is None:
            from core.session import Session
            session = Session()
        with scope(session, getattr(agent, 'confirm_file_egress', None)):
            return method(agent, said, session, **kwargs)
    return wrapped


def _file_state(path):
    from core.resumable_reads import _plain_source
    from core.verification import file_identity
    from core.paths import is_network_path
    if not isinstance(path, str) or is_network_path(path):
        raise EgressDenied('Fonte de arquivo deve ser um caminho local.')
    p = Path(path)
    from core.chat_tools import _SECRET_FILE, DENIED_DIRS
    if _SECRET_FILE.match(p.name) or any(part.lower() in DENIED_DIRS - {'appdata'} for part in p.parts):
        raise EgressDenied('Fonte protegida não pode ser transmitida.')
    if not p.is_absolute() or not _plain_source(p):
        raise EgressDenied('Fonte de arquivo indisponível ou redirecionada.')
    identity = file_identity(str(p))
    if identity is None:
        raise EgressDenied('Fonte de arquivo indisponível.')
    from core.memory_retrieval import read_memory_file
    raw = read_memory_file(p, max_bytes=16 * 1024 * 1024)
    if raw is None or file_identity(str(p)) != identity:
        raise EgressDenied('Não foi possível confirmar os bytes estáveis da fonte.')
    return identity, raw


def _identity(path):
    identity, raw = _file_state(path)
    return hashlib.sha256(json.dumps([identity, hashlib.sha256(raw).hexdigest()]).encode()).hexdigest()


def track(path, *, identity=None, content_digest=None, expected_text=None):
    bound = _scope.get()
    if not bound or bound[0] is None:
        return
    session = bound[0]
    path = os.path.normcase(os.path.abspath(path))
    observed, raw = _file_state(path)
    body_hash = hashlib.sha256(raw).hexdigest()
    current = hashlib.sha256(json.dumps([observed, body_hash]).encode()).hexdigest()
    if identity is not None and tuple(observed) != tuple(identity):
        raise EgressDenied('Arquivo mudou depois da leitura; não será transmitido.')
    if content_digest is not None and content_digest != body_hash:
        raise EgressDenied('Os bytes da fonte mudaram; não serão transmitidos.')
    if expected_text is not None:
        try:
            actual = raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
        except UnicodeDecodeError:
            raise EgressDenied('A fonte não corresponde ao texto lido.') from None
        if actual != expected_text:
            raise EgressDenied('A fonte não corresponde ao texto lido.')
    with _lock:
        sources = getattr(session, 'local_file_sources', None)
        if not isinstance(sources, dict):
            sources = session.local_file_sources = {}
        if path not in sources and len(sources) >= MAX_SOURCES:
            raise EgressDenied('Limite de fontes privadas da conversa atingido.')
        versions = sources.setdefault(path, [])
        if current not in versions:
            if len(versions) >= 20:
                raise EgressDenied('Limite de versões privadas atingido; inicie outra conversa.')
            versions.append(current)


def grant(session, path, model, *, approved=False):
    from core.provider_registry import provider_of
    if approved is not True:
        return False
    path = os.path.normcase(os.path.abspath(path))
    identity = _identity(path)
    provider = provider_of(model)
    with _lock:
        _grants[(session.id, provider.name, provider.base_url, path, identity)] = monotonic() + TTL
    return True


def revoke(session, path=None):
    path = os.path.normcase(os.path.abspath(path)) if path else None
    with _lock:
        for key in list(_grants):
            if key[0] == session.id and (path is None or key[3] == path):
                del _grants[key]


def require_permission(model):
    from core.provider_registry import provider_of
    bound = _scope.get()
    provider = provider_of(model)
    if not bound or bound[0] is None or provider.local:
        return
    session, confirmer = bound
    if getattr(session, 'legacy_file_history', False):
        raise EgressDenied('Esta conversa antiga não registra versões dos arquivos lidos. Inicie uma nova conversa para usar modelos externos com consentimento por arquivo.')
    sources = getattr(session, 'local_file_sources', {})
    if (not isinstance(sources, dict) or len(sources) > MAX_SOURCES or any(
            not isinstance(path, str) or not isinstance(versions, list) or not 1 <= len(versions) <= 20
            or any(not isinstance(v, str) or len(v) != 64 or any(c not in '0123456789abcdef' for c in v)
                   for v in versions) for path, versions in sources.items())):
        raise EgressDenied('Inventário de fontes privadas inválido.')
    with _lock:
        rows = [(path, version) for path, versions in sources.items() for version in versions]
    for path, version in rows:
        key = (session.id, provider.name, provider.base_url, path, version)
        with _lock:
            permitted = _grants.get(key, 0) > monotonic()
        if permitted:
            continue
        if version != _identity(path):
            raise EgressDenied('Uma fonte privada mudou. Abra outra conversa e releia antes de enviar.')
        question = (f'Permitir enviar conteúdo do arquivo "{path}" para {provider.label} nesta conversa? '
                    f'Versão {version[:12]}; autorização por até uma hora. Leitura local não autoriza envio.')
        if not callable(confirmer) or confirmer(question) is not True:
            raise EgressDenied('Envio de conteúdo de arquivo não autorizado para este provedor.')
        if version != _identity(path):
            raise EgressDenied('Arquivo mudou durante a autorização; envio recusado.')
        grant(session, path, model, approved=True)


def status(session, model):
    from core.provider_registry import provider_of
    provider = provider_of(model)
    sources = getattr(session, 'local_file_sources', {})
    with _lock:
        return [{'path': path, 'versions': len(versions), 'provider': provider.name,
                 'authorized': all(_grants.get((session.id, provider.name, provider.base_url, path, v), 0)
                                   > monotonic() for v in versions)} for path, versions in sources.items()]
