"""Contratos aprendidos de arquivos: parâmetros sempre vêm do pedido atual.

O armazenamento guarda apenas tipos, grafo e hashes de evidência. Sequências
de escrita admitem criação de pastas e cópia; exclusão e movimentação ficam fora.
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import time

TTL = 30 * 86400
MAX_RUNS = 64
ALLOWED = {'create_folder', 'copy_file', 'read_file'}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def compile_request(task):
    from core.file_contracts import direct_steps
    from core.learned_plans import extract
    from core.paths import is_network_path
    if not isinstance(task, str) or len(task) > 2000:
        return None
    # Separador fora de aspas; no máximo quatro operações explícitas.
    parts = re.split(r'\s+e\s+(?=(?:crie|copie|leia)\b)(?=(?:[^"]*"[^"]*")*[^"]*$)', task, flags=re.I)
    if not 1 <= len(parts) <= 4:
        return None
    steps = []
    for part in parts:
        read = re.fullmatch(r'(?:leia|ler)(?: integralmente)?(?: o arquivo)? "([^"\r\n]+)"[.]?', part.strip(), re.I)
        current = ([{'action': 'read_file', 'params': {'path': read[1]}}] if read else direct_steps(part))
        if not current or any(s['action'] not in ALLOWED for s in current):
            return None
        steps.extend({'action': s['action'], 'params': s['params']} for s in current)
    paths = [v for s in steps for v in s['params'].values()]
    if any(not isinstance(p, str) or not Path(p).is_absolute() or is_network_path(p)
           or '..' in Path(p).parts or not _plain_path(Path(p)) for p in paths):
        return None
    # O contrato TXT unitário existente conserva o seu ciclo e formato.
    if len(steps) == 1 and steps[0]['action'] == 'read_file' and Path(paths[0]).suffix.lower() == '.txt':
        return None
    contract = ('file-sequence-v1' if len(steps) > 1 and any(s['action'] != 'read_file' for s in steps)
                else 'read-batch-v1' if len(steps) > 1 else
                'create-folder-v1' if steps[0]['action'] == 'create_folder' else
                'copy-file-v1' if steps[0]['action'] == 'copy_file' else 'read-text-v1')
    template, slots = extract(task)
    if not slots or any(p not in slots.values() for p in paths):
        return None
    graph = [{'id': i, 'agent': 'FILE', 'action': s['action'], 'parameters': sorted(s['params']),
              'depends_on': [i - 1] if i > 1 else []} for i, s in enumerate(steps, 1)]
    return {'schema': 1, 'contract': contract, 'template': template, 'graph': graph,
            'steps': steps, 'bindings': paths}


def _plain_path(path):
    """Nenhum ancestral existente pode redirecionar; pais novos são criados pelo runtime."""
    import stat
    try:
        for node in (*reversed(path.parents), path):
            try:
                info = node.lstat()
            except FileNotFoundError:
                return True
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                return False
        return True
    except OSError:
        return False


def environment():
    from core.learned_workflows import environment_version
    version = environment_version()
    return digest([version, Path(__file__).read_bytes().hex()]) if version else None


def key_of(request):
    return digest({k: request[k] for k in ('schema', 'contract', 'template', 'graph')})


def _shape(request):
    return {k: deepcopy(request[k]) for k in ('schema', 'contract', 'template', 'graph')}


def _state(entry, key, now):
    if not isinstance(entry, dict) or entry.get('native_schema') != 1 or entry.get('id') != key:
        return None
    shape = entry.get('shape')
    if not isinstance(shape, dict) or digest(shape) != key:
        return None
    runs, bindings = entry.get('runs'), entry.get('bindings')
    if (not isinstance(runs, list) or not 1 <= len(runs) <= MAX_RUNS
            or not isinstance(bindings, list) or not 1 <= len(bindings) <= len(runs)
            or any(not isinstance(v, str) or len(v) != 64
                   or any(c not in '0123456789abcdef' for c in v) for v in runs + bindings)
            or len(set(runs)) != len(runs) or len(set(bindings)) != len(bindings)
            or type(entry.get('replays')) is not int or not 0 <= entry['replays'] <= len(runs)):
        return None
    status = entry.get('status')
    if status not in ('candidate', 'verified', 'promoted', 'blocked', 'deprecated'):
        return None
    if status == 'promoted' and (len(runs) < 3 or len(bindings) < 2):
        return None
    at = entry.get('verified_at')
    if (type(at) not in (int, float) or not 0 < at <= now or now - at > TTL
            or entry.get('environment') != environment()):
        return 'deprecated'
    return status


def _plan(task):
    return {'analysis': 'Workflow nativo qualificado; verificar novamente cada pós-condição.',
            'fast_path': 'workflow_aprendido', 'subtasks': [{'agent': 'FILE', 'task': task, 'original_task': task}]}


def _proven(request, task, plan, run, steps):
    from core.run_context import RunContext
    from core.goal import receipt
    from core.step_runtime import verified_success
    from core.verification import independent_check
    if (not isinstance(run, RunContext) or run.dry_run or run.goal != task or run.interrupted()
            or not run.task_id or not isinstance(plan, dict) or not run.schedule
            or not run.schedule.complete or not run.schedule.matches(plan.get('subtasks', []))
            or len(plan.get('subtasks', [])) != 1 or plan['subtasks'][0].get('agent') != 'FILE'
            or not isinstance(steps, list) or len(steps) != len(request['steps'])):
        return False
    actual = [{'action': s.get('action'), 'params': s.get('params')} for s in steps if isinstance(s, dict)]
    rows = run.evidence
    if (actual != request['steps'] or len(rows) != len(actual) or not verified_success(rows)
            or run._receipts != [receipt(r) for r in rows]
            or any(r.get('run_id') != run.task_id for r in rows)):
        return False
    for step, row in zip(actual, rows):
        check = independent_check(step['action'], step['params'], row)
        if (row.get('action') != step['action'] or not check or check.get('ok') is not True
                or step['action'] == 'read_file' and check.get('complete') is not True):
            return False
        recorded = row.get('independent_check') or {}
        if any(recorded.get(k) != check.get(k) for k in ('resource', 'action', 'method', 'version', 'ok')):
            return False
    from core.plan_validator import validate_plan, validate_steps
    return (validate_plan(task, plan).approved
            and validate_steps('FILE', plan['subtasks'][0], steps, task).approved)


def observe(data, task, plan, run, steps, *, success, replayed=False):
    request = compile_request(task)
    if not request:
        return None
    key, now = key_of(request), time.time()
    entries = data.setdefault('workflows', {})
    if not isinstance(entries, dict):
        return None
    entry = entries.get(key)
    if replayed and success is not True and isinstance(entry, dict):
        entry['status'] = 'blocked'
        return 'blocked'
    if success is not True or not _proven(request, task, plan, run, steps):
        return None
    prior = _state(entry, key, now) if entry else None
    if entry and prior in (None, 'blocked'):
        return None
    if entry is None or prior == 'deprecated':
        if entry is None and len(entries) >= 300:
            return None
        entry = entries[key] = {'native_schema': 1, 'id': key, 'shape': _shape(request),
            'environment': environment(), 'status': 'candidate', 'runs': [], 'bindings': [],
            'verified_at': now, 'replays': 0}
    identifier = digest(run.task_id)
    if identifier in entry['runs'] or len(entry['runs']) >= MAX_RUNS:
        return None
    entry['runs'].append(identifier)
    binding = digest([os.path.normcase(os.path.normpath(p)) for p in request['bindings']])
    if binding not in entry['bindings']:
        entry['bindings'].append(binding)
    entry['verified_at'] = now
    entry['replays'] += int(replayed)
    entry['status'] = ('promoted' if len(entry['runs']) >= 3 and len(entry['bindings']) >= 2
                       else 'verified' if len(entry['bindings']) >= 2 else 'candidate')
    return entry['status']


def proven_goal(run):
    request = compile_request(run.goal)
    if not request or not run.schedule:
        return False
    return _proven(request, run.goal, {'subtasks': run.schedule._plan}, run, request['steps'])


def select(data, task):
    request = compile_request(task)
    if not request:
        return None
    key, now = key_of(request), time.time()
    entries = data.get('workflows', {})
    entry = entries.get(key) if isinstance(entries, dict) else None
    if _state(entry, key, now) != 'promoted' or entry['shape'] != _shape(request):
        return None
    plan = _plan(task)
    from core.plan_validator import validate_plan, validate_steps
    if not validate_plan(task, plan).approved or not validate_steps('FILE', plan['subtasks'][0], request['steps'], task).approved:
        return None
    return {'native_schema': 1, 'id': key, 'task': task, 'environment': environment(),
            'plan': plan, 'steps': request['steps'], 'expires_at': entry['verified_at'] + TTL, 'issued_at': now}


def replay_steps(workflow, task):
    request = compile_request(task)
    if (not request or not isinstance(workflow, dict) or workflow.get('task') != task
            or workflow.get('environment') != environment() or workflow.get('id') != key_of(request)
            or workflow.get('plan') != _plan(task) or workflow.get('steps') != request['steps']):
        return None
    issued, expires, now = workflow.get('issued_at'), workflow.get('expires_at'), time.time()
    if (type(issued) not in (int, float) or type(expires) not in (int, float)
            or not 0 < issued <= now <= expires or expires - issued > TTL):
        return None
    from core.plan_validator import validate_steps
    return deepcopy(request['steps']) if validate_steps('FILE', workflow['plan']['subtasks'][0],
                                                        request['steps'], task).approved else None


def summaries(data):
    entries = data.get('workflows', {})
    if not isinstance(entries, dict):
        return []
    rows = []
    for key, entry in entries.items():
        state = _state(entry, key, time.time())
        if state:
            rows.append({'id': key, 'contract': entry['shape']['contract'], 'status': state,
                         'runs': len(entry['runs']), 'bindings': len(entry['bindings'])})
    return rows
