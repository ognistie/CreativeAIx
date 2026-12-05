"""Progresso de passos convencionais: contrato imutável e recibos conferidos pelo host."""
import hashlib
import json
from pathlib import Path

from core.task_ledger import LedgerUnavailable
from core.verification import bounded_content, file_identity


def steps_digest(steps):
    return hashlib.sha256(json.dumps(steps, ensure_ascii=True, sort_keys=True, allow_nan=False).encode()).hexdigest()


def record_contract(ledger, task_id, node, steps, session, agent):
    from core.learned_plans import planner_version
    ledger._write(task_id, {'type': 'note', 'kind': 'node_step_contract', 'node': node,
        'digest': steps_digest(steps), 'actions': [step['action'] for step in steps],
        'session': session, 'agent': agent, 'policy': planner_version()}, required=True)


def record_receipt(ledger, task_id, node, ordinal, step_number, steps, result):
    """Sem evidência independente, não há cursor que autorize pular o efeito."""
    if (result.get('success') is not True or result.get('verified') is not True
            or result.get('evidence_level') not in (3, 4) or result.get('complete') is False):
        return
    action, params = steps[ordinal - 1]['action'], steps[ordinal - 1]['params']
    # Recibos de prefixo têm escopo deliberadamente estreito. Não ler caminhos extras alegados pelo handler.
    if action not in ('read_file', 'create_folder', 'copy_file', 'move_file'):
        return
    artifacts, paths = {}, []
    if action in ('read_file', 'create_folder'):
        paths.append(params['path'])
    elif action in ('copy_file', 'move_file'):
        paths.append(params['destination'])
    bindings = []
    from core.automation_files import expand
    from core.resumable_reads import _plain_source
    for path in sorted({expand(path) for path in paths}):
        if not _plain_source(Path(path)):
            return
        identity = file_identity(path)
        if identity is None:
            return
        directory = Path(path).is_dir()
        if directory and action != 'create_folder':
            continue
        content = None if directory else bounded_content(path)
        if (not directory and content is None) or identity != file_identity(path):
            return
        bindings.append({'path': path, 'identity': list(identity[:4] if directory else identity), 'content': content})
    if not bindings or len(bindings) > 32:
        return
    artifacts = ({'folder': bindings[0]['path']} if action == 'create_folder'
                 else {'files': [binding['path'] for binding in bindings]})
    absent = [expand(params['source'])] if action == 'move_file' else []
    if any(Path(path).exists() for path in absent):
        return
    payload = {'type': 'note', 'kind': 'node_step_receipt', 'node': node, 'ordinal': ordinal,
        'step': step_number, 'action': action, 'digest': steps_digest(steps), 'bindings': bindings,
        'absent': absent, 'artifacts': {key: artifacts[key] for key in ('files', 'folder') if key in artifacts}}
    if len(json.dumps(payload, ensure_ascii=True).encode()) > 65536:
        return
    ledger._write(task_id, payload, required=True)


def validate_receipt(receipt):
    from core.resumable_reads import _plain_source
    for binding in receipt['bindings']:
        path = binding['path']
        current = file_identity(path)
        original = binding['identity']
        if (not _plain_source(Path(path)) or current is None or list(current[:len(original)]) != original
                or binding['content'] is not None and bounded_content(path) != binding['content']
                or current != file_identity(path)):
            raise LedgerUnavailable('Um efeito anterior mudou; o prefixo exige reconciliação.')
    if any(Path(path).exists() for path in receipt.get('absent', [])):
        raise LedgerUnavailable('A origem de um movimento anterior reapareceu.')


def recover_prefix(events, node, session):
    """Somente nós incompletos com sequência contígua e política atual."""
    from core.learned_plans import planner_version
    contracts = [row for row in events if row.get('kind') == 'node_step_contract' and row.get('node') == node]
    receipts = [row for row in events if row.get('kind') == 'node_step_receipt' and row.get('node') == node]
    if len(contracts) != 1 or not receipts:
        return None
    contract = contracts[0]
    if contract.get('session') != session or contract.get('policy') != planner_version():
        return None
    for index, receipt in enumerate(receipts, 1):
        if (receipt.get('ordinal') != index or receipt.get('digest') != contract['digest']
                or index > len(contract['actions']) or receipt['action'] != contract['actions'][index - 1]):
            return None
        validate_receipt(receipt)
    started = [row for row in events if row['type'] == 'step_started' and row.get('node') == node]
    completed_steps = {row['step'] for row in receipts}
    if any(row['step'] not in completed_steps for row in started):
        return None
    return {'digest': contract['digest'], 'receipts': receipts}


def restore_step(prefix, steps, ordinal):
    if steps_digest(steps) != prefix['digest']:
        raise LedgerUnavailable('O plano do agente mudou; não é seguro retomar o trecho pendente.')
    receipt = prefix['receipts'][ordinal - 1]
    validate_receipt(receipt)
    text = 'Efeito anterior conferido; não repetido.'
    if receipt['action'] == 'read_file':
        path = steps[ordinal - 1]['params']['path']
        with open(path, encoding='utf-8') as stream:
            text = stream.read(5000)
            if stream.read(1):
                raise LedgerUnavailable('Leitura anterior excedeu o contrato.')
        validate_receipt(receipt)
    return {'success': True, 'verified': True, 'evidence_level': 3, 'complete': True,
            'status': 'verified', 'outcome': 'verified', 'artifacts': receipt['artifacts'],
            'result': text,
            'independent_check': {'ok': True, 'complete': True, 'method': 'durable_node_prefix'}}
