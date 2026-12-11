"""Exportação MCP limitada por concessão do host no ambiente do processo.

A concessão é um arquivo local fixado por digest e com prazo. IDs fornecidos pelo
cliente nunca concedem acesso. Remover ou alterar o arquivo revoga a concessão.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import time

from core.mcp_client import _plain


def _scope():
    path, digest = os.environ.get('CREATIVE_AIX_MCP_SCOPE', ''), os.environ.get('CREATIVE_AIX_MCP_SCOPE_SHA256', '')
    if not path or not re.fullmatch('[a-f0-9]{64}', digest):
        raise ValueError('Nenhum escopo de exportação foi concedido pelo host.')
    source = _plain(path)
    if not source.is_file() or source.stat().st_size > 65536:
        raise ValueError('Concessão de exportação inválida.')
    from core.memory_retrieval import read_memory_file
    raw = read_memory_file(source, max_bytes=65536)
    if raw is None:
        raise ValueError('Concessão mudou durante a leitura.')
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('Concessão alterada ou revogada.')
    scope = json.loads(raw)
    expiry = scope.get('expires_at') if isinstance(scope, dict) else None
    now = time.time()
    if (not isinstance(scope, dict) or type(scope.get('version')) is not int or scope.get('version') != 1
            or type(expiry) not in (int, float)
            or not math.isfinite(expiry) or not now < expiry <= now + 86400
            or not isinstance(scope.get('session'), str) or not re.fullmatch('[A-Za-z0-9_-]{1,100}', scope['session'])):
        raise ValueError('Concessão expirada ou inválida.')
    return scope


def _task(identifier):
    scope = _scope()
    allowed = scope.get('task_ids')
    if (not isinstance(identifier, str) or not re.fullmatch('[A-Za-z0-9_-]{1,160}', identifier)
            or not isinstance(allowed, list) or len(allowed) > 100 or identifier not in allowed):
        raise ValueError('Tarefa fora da concessão.')
    root = _plain(scope.get('ledger_root', ''))
    record = _plain(root / (identifier + '.jsonl'))
    if not root.is_dir() or not record.is_file() or record.stat().st_size > 1024 * 1024:
        raise ValueError('Registro de tarefa indisponível ou excessivo.')
    from core.task_ledger import TaskLedger
    task = TaskLedger(root).load(identifier)
    if task.get('session_id') != scope['session'] or task.get('id') != identifier:
        raise ValueError('Tarefa não pertence à sessão concedida.')
    return task


def task_status(identifier):
    task = _task(identifier)
    return {'trust': 'data', 'task': {key: task.get(key) for key in
            ('id', 'state', 'dry_run', 'started_at', 'ended_at', 'goal_verified', 'evidence_level')}}


def task_evidence(identifier):
    task = _task(identifier)
    evidence = []
    for row in (task.get('steps_done') or [])[:100]:
        if not isinstance(row, dict):
            continue
        evidence.append({key: row.get(key) for key in ('step', 'action', 'status', 'verified', 'evidence_level', 'complete')})
    return {'trust': 'data', 'task_id': identifier, 'evidence': evidence,
            'scope': 'metadados_operacionais_sem_conteudo'}


def artifact_info(identifier):
    scope = _scope()
    allowed = scope.get('artifact_ids')
    if (not isinstance(identifier, str) or not re.fullmatch('[a-f0-9]{32}', identifier)
            or not isinstance(allowed, list) or len(allowed) > 100 or identifier not in allowed):
        raise ValueError('Artefato fora da concessão.')
    root = _plain(scope.get('artifact_root', ''))
    from core.document_artifact import resolve_artifact
    path = resolve_artifact(identifier, scope['session'], root=root)
    from core.memory_retrieval import read_memory_file
    raw = read_memory_file(_plain(path.parent / 'artifact.json'), max_bytes=65536)
    if raw is None or resolve_artifact(identifier, scope['session'], root=root) != path:
        raise ValueError('Registro de artefato mudou durante a consulta.')
    record = json.loads(raw.decode('utf-8'))
    return {'trust': 'data', 'artifact': {key: record.get(key) for key in
            ('artifact_id', 'mime', 'size', 'sha256', 'version', 'parent_id', 'lineage')}}
