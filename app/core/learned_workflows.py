"""Workflows locais qualificados: contratos fixos, nunca comandos vindos de notas.

V1 admite somente uma leitura TXT integral comprovada pelo host. O armazenamento é
o mesmo dos planos aprendidos; não contém texto de arquivos nem caminhos concretos.
"""
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import sys
import time


MAX_AGE_SECONDS = 30 * 24 * 60 * 60
CONTRACT = {
    'version': 1, 'contract': 'read-file-v1',
    'ttl_seconds': MAX_AGE_SECONDS,
    'parameters': {'path': {'type': 'local_txt_path', 'source': 'request.resource'}},
    'graph': [{'id': 1, 'agent': 'FILE', 'action': 'read_file', 'depends_on': []}],
    'verifier': 'host_complete_stable_text',
}
MAX_RUNS = 64


def _now():
    return time.time()


def _timestamp(value):
    try:
        return type(value) in (int, float) and math.isfinite(value) and value > 0
    except OverflowError:
        return False


def _hash(value):
    return (isinstance(value, str) and len(value) == 64
            and all(char in '0123456789abcdef' for char in value))


def _entry_state(entry, key, version, now):
    """Mesma admissão para seleção e inventário; corrupção nunca anuncia aprovação."""
    if (not _hash(key) or not isinstance(entry, dict) or entry.get('id') != key
            or not isinstance(entry.get('template'), str) or _digest(entry['template']) != key
            or type(entry.get('version')) is not int or type(entry.get('ttl_seconds')) is not int
            or any(entry.get(field) != value for field, value in CONTRACT.items())):
        return None
    runs, bindings = entry.get('runs'), entry.get('bindings')
    if (not isinstance(runs, list) or not isinstance(bindings, list)
            or len(runs) > MAX_RUNS or len(bindings) > len(runs)
            or any(not _hash(value) for value in runs + bindings)
            or len(set(runs)) != len(runs) or len(set(bindings)) != len(bindings)
            or type(entry.get('replays')) is not int or not 0 <= entry['replays'] <= len(runs)
            or type(entry.get('failures')) is not int or entry['failures'] < 0):
        return None
    state = entry.get('status')
    if (state not in ('observed', 'candidate', 'verified', 'promoted', 'deprecated', 'blocked')
            or (state == 'promoted' and (len(runs) < 3 or len(bindings) < 2))
            or (state == 'verified' and len(bindings) < 2)
            or (state in ('candidate', 'verified', 'promoted') and not runs)):
        return None
    created, verified = entry.get('created_at'), entry.get('verified_at')
    if (not _timestamp(now) or not _timestamp(created) or not _timestamp(verified)
            or not created <= verified <= now or now - verified > MAX_AGE_SECONDS
            or version is None or entry.get('environment') != version):
        return 'deprecated'
    return state


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def environment_version():
    """Falha fechada: fonte ausente não produz uma versão reutilizável."""
    core = Path(__file__).resolve().parent
    names = ('learned_workflows.py', 'learned_plans.py', 'plan_schema.py', 'plan_validator.py',
             'action_policy.py', 'action_risk.py', 'file_contracts.py', 'automation_files.py',
             'automation.py', 'verification.py', 'goal.py', 'run_context.py', 'step_runtime.py',
             'task_schedule.py', 'paths.py', 'resumable_reads.py', 'file_egress.py',
             'cognitive_runtime.py', '../desktop/controller.py')
    try:
        sources = [(name, hashlib.sha256((core / name).read_bytes()).hexdigest()) for name in names]
    except OSError:
        return None
    return _digest([CONTRACT, os.name, platform.system(), platform.release(),
                    list(sys.version_info[:2]), sources])


def _request(task):
    from core.goal import Goal
    from core.learned_plans import extract
    from core.paths import is_network_path
    if not isinstance(task, str):
        return None
    goal = Goal.parse(task)
    if (goal.intent != 'read_file' or Path(goal.resource).suffix.lower() != '.txt'
            or is_network_path(goal.resource)):
        return None
    template, slots = extract(task)
    if len(slots) != 1 or next(iter(slots.values())) != goal.resource:
        return None
    return template, goal.resource


def _plan(task, path):
    return {'analysis': 'Workflow de leitura aprendido; o resultado atual ainda será verificado.',
            'fast_path': 'workflow_aprendido',
            'subtasks': [{'agent': 'FILE', 'task': task, 'original_task': task, 'params': {'path': path}}]}


def _steps(path):
    return [{'step': 1, 'action': 'read_file', 'params': {'path': path},
             'description': 'Ler integralmente o arquivo indicado no pedido.'}]


def _valid_steps(steps, path):
    return (isinstance(steps, list) and len(steps) == 1 and isinstance(steps[0], dict)
            and steps[0].get('action') == 'read_file' and steps[0].get('params') == {'path': path})


def observe(data, task, plan, run, steps, *, success, replayed=False):
    """Só recibos atuais e objetivo comprovado ensinam; falha de replay suspende."""
    from core.goal import admit
    request = _request(task)
    if request is None:
        from core.native_workflows import observe as native_observe
        return native_observe(data, task, plan, run, steps, success=success, replayed=replayed)
    if request is None or run is None or not isinstance(getattr(run, 'task_id', None), str) or not run.task_id:
        return None
    template, path = request
    key, version, now = _digest(template), environment_version(), _now()
    if version is None or not _timestamp(now):
        return None
    workflows = data.setdefault('workflows', {})
    if not isinstance(workflows, dict):
        return None
    entry = workflows.get(key)
    if success is not True:
        if replayed and isinstance(entry, dict):
            entry['status'] = 'blocked'
            entry['failures'] = 1
            return 'blocked'
        return None
    if (not isinstance(plan, dict) or not _valid_steps(steps, path) or run.dry_run
            or not admit(task, plan.get('subtasks', []), run)):
        return None
    if len(plan['subtasks']) != 1 or plan['subtasks'][0].get('agent') != 'FILE':
        return None
    if isinstance(entry, dict) and entry.get('status') == 'blocked':
        return None
    prior_state = _entry_state(entry, key, version, now) if entry is not None else None
    if entry is not None and prior_state is None:
        return None
    if entry is None or prior_state == 'deprecated':
        if entry is None and len(workflows) >= 300:
            return None
        entry = workflows[key] = {**deepcopy(CONTRACT), 'id': key, 'template': template,
                                  'environment': version, 'status': 'observed',
                                  'runs': [], 'bindings': [], 'failures': 0, 'replays': 0,
                                  'created_at': now, 'verified_at': now}
    if (any(entry.get(field) != value for field, value in CONTRACT.items())
            or not isinstance(entry.get('runs'), list) or not isinstance(entry.get('bindings'), list)
            or type(entry.get('replays')) is not int):
        return None
    run_key = _digest(run.task_id)
    if run_key in entry['runs'] or len(entry['runs']) >= MAX_RUNS:
        return None
    entry['runs'].append(run_key)
    binding = _digest(os.path.normcase(os.path.normpath(path)))
    if binding not in entry['bindings']:
        entry['bindings'].append(binding)
    if replayed:
        entry['replays'] += 1
    entry['verified_at'] = now
    entry['status'] = ('promoted' if len(entry['runs']) >= 3 and len(entry['bindings']) >= 2
                       else 'verified' if len(entry['bindings']) >= 2 else 'candidate')
    return entry['status']


def select(data, task):
    request = _request(task)
    if request is None:
        from core.native_workflows import select as native_select
        return native_select(data, task)
    template, path = request
    version, now = environment_version(), _now()
    entries = data.get('workflows')
    entry = entries.get(_digest(template)) if isinstance(entries, dict) else None
    if _entry_state(entry, _digest(template), version, now) != 'promoted':
        return None
    plan, steps = _plan(task, path), _steps(path)
    from core.plan_validator import validate_plan, validate_steps
    if not validate_plan(task, plan).approved or not validate_steps('FILE', plan['subtasks'][0], steps, task).approved:
        return None
    return {'id': entry['id'], 'environment': version, 'task': task, 'plan': plan, 'steps': steps,
            'issued_at': now, 'expires_at': entry['verified_at'] + MAX_AGE_SECONDS}


def replay_steps(workflow, task):
    """Reconfere o contrato do objeto do host antes de entregar passos ao executor."""
    if isinstance(workflow, dict) and workflow.get('native_schema') == 1:
        from core.native_workflows import replay_steps as native_replay
        return native_replay(workflow, task)
    if not isinstance(workflow, dict) or workflow.get('task') != task:
        return None
    request = _request(task)
    version, now = environment_version(), _now()
    if request is None or version is None or workflow.get('environment') != version:
        return None
    issued, expires = workflow.get('issued_at'), workflow.get('expires_at')
    if (not _timestamp(now) or not _timestamp(issued) or not _timestamp(expires)
            or not issued <= now <= expires or expires - issued > MAX_AGE_SECONDS):
        return None
    template, path = request
    if workflow.get('id') != _digest(template) or workflow.get('plan') != _plan(task, path):
        return None
    if workflow.get('steps') != _steps(path):
        return None
    from core.plan_validator import validate_steps
    if not validate_steps('FILE', workflow['plan']['subtasks'][0], workflow['steps'], task).approved:
        return None
    return deepcopy(workflow['steps'])


def summaries(data):
    """Inventário sem parâmetros concretos; versão incompatível aparece como retirada."""
    version, now = environment_version(), _now()
    entries = data.get('workflows')
    if not isinstance(entries, dict):
        return []
    out = []
    for key, entry in entries.items():
        state = _entry_state(entry, key, version, now)
        if state is None:
            continue
        out.append({'id': key, 'contract': 'read-file-v1', 'status': state,
                    'runs': len(entry['runs']), 'bindings': len(entry['bindings'])})
    from core.native_workflows import summaries as native_summaries
    return out + native_summaries(data)
