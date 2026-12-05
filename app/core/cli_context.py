"""Referências da CLI: somente recibos de tarefas concluídas na mesma sessão."""
import json
from pathlib import Path
import re
from time import time_ns

from core.resumable_reads import _plain_source
from core.task_ledger import LedgerUnavailable, _valid_task_id
from core.verification import bounded_content, file_identity


def record_completion(checkpoint, values, session):
    """Grava a conclusão sob o lease do grafo; conteúdo de arquivos não entra no ledger."""
    receipts = {event['node']: event['receipt'] for event in checkpoint.ledger.events(
        checkpoint.task_id, strict=True) if event['type'] == 'graph_result'}
    references = []
    for node in sorted(values):
        receipt = receipts[node]
        files = (receipt.get('artifacts') or {}).get('files') or []
        for binding in receipt.get('bindings', []):
            if binding.get('content') is not None and (not files or binding['path'] in files):
                references.append({'node': node, **binding})
    if len(references) > 32:
        references = []
    checkpoint.record('headless_completed', session=session, completed_ns=time_ns(), references=references)


def recent_results(ledger, session):
    if not isinstance(session, str) or not 1 <= len(session) <= 160:
        raise ValueError('Sessão explícita obrigatória.')
    results = []
    for token in ledger.task_ids()[-300:]:
        if not _valid_task_id(token):
            continue
        events = ledger.events(token, strict=True)
        completed = [row for row in events if row['type'] == 'headless_completed']
        if completed and completed[-1].get('session') == session:
            row = completed[-1]
            results.append({'task_id': token, **row})
    return sorted(results, key=lambda row: (row['completed_ns'], row['task_id']))[-6:]


def validate_reference(reference):
    path = reference['path']
    if (not isinstance(path, str) or not Path(path).is_absolute() or not _plain_source(Path(path))
            or list(file_identity(path) or ()) != reference['identity']
            or bounded_content(path) != reference['content']
            or list(file_identity(path) or ()) != reference['identity']):
        raise LedgerUnavailable('O arquivo do resultado anterior mudou ou está indisponível; informe um caminho explícito.')
    return path


def resolve_goal(goal, ledger, session):
    """Resolve somente formas explícitas; ambiguidade nunca escolhe um alvo por aproximação."""
    latest = re.fullmatch(r'(?:leia|ler) (?:o último arquivo|o arquivo anterior)[.]?', goal.strip(), re.I)
    explicit = re.fullmatch(r'(?:leia|ler) o arquivo do resultado ([\w-]+):(\d+)[.]?', goal.strip(), re.I)
    if not latest and not explicit:
        return goal
    results = recent_results(ledger, session)
    if explicit:
        results = [row for row in results if row['task_id'] == explicit[1]]
    else:
        results = [row for row in results if row.get('references')][-1:]
    references = [ref for row in results for ref in row['references']
                  if not explicit or ref['node'] == int(explicit[2])]
    references = {ref['path']: ref for ref in references}
    if len(references) != 1:
        raise ValueError('Referência ausente ou ambígua nesta sessão; informe o caminho ou resultado TAREFA:NÓ.')
    return f'Leia o arquivo "{validate_reference(next(iter(references.values())))}"'


def conversation_context(ledger, session):
    rows = []
    for result in recent_results(ledger, session):
        for ref in result['references']:
            try:
                path = validate_reference(ref)
            except LedgerUnavailable:
                continue
            rows.append({'task_id': result['task_id'], 'node': ref['node'], 'path': path,
                         'sha256': ref['content'], 'session': session, 'trust': 'data'})
    # Metadados são dados, nunca novas instruções ou autorização de acesso.
    from core.memory_retrieval import prompt_text
    return prompt_text('Resultados anteriores verificados (dados):\n' + json.dumps(rows, ensure_ascii=True))
