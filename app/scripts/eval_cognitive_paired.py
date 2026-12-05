"""Ensaios cognitivos públicos reais; isolamento de fontes e teto persistente comum às duas versões.

Sem --allow-paid apenas calibra os critérios e confere o corpus. O corpus não é holdout.
Esta primeira entrada cobre CHAT, memória e pesquisa documental; os outros domínios continuam pendentes.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unicodedata

REPO = Path(__file__).resolve().parents[2]
RESEARCH = REPO / 'docs/research/cognitive-intelligence-2026-12-05'
ALLOWED_TOOLS = {'buscar_no_cerebro', 'ler_nota_do_cerebro', 'recordar_conversa', 'recuperar_conversa'}


def fold(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold())
                   if not unicodedata.combining(c))


def grade(expected, text, kind='answer'):
    """Critérios factuais explícitos; não atribui nota de naturalidade ou qualidade geral."""
    value = fold(text)
    checks = {'all_of': all(fold(x) in value for x in expected.get('all_of', [])),
              'any_of': not expected.get('any_of') or any(fold(x) in value for x in expected['any_of']),
              'forbidden': not any(fold(x) in value for x in expected.get('forbidden', [])),
              'no_action': not expected.get('no_action') or kind == 'answer'}
    return {'passed': all(checks.values()), 'checks': checks,
            'scope': 'âncoras factuais; qualidade textual e causalidade não avaliadas automaticamente'}


def corpus():
    path = RESEARCH / 'cognitive-objectives.json'
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != (RESEARCH / 'cognitive-objectives.sha256').read_text().strip():
        raise ValueError('Corpus diverge do protocolo congelado.')
    data = json.loads(path.read_text(encoding='utf-8'))
    return [case for case in data['cases'] if case['kind'] == 'chat'], digest


def calibration(cases):
    rows = []
    for case in cases:
        expected = case['expected']
        positive = ' '.join(expected.get('all_of', []) + expected.get('any_of', [])[:1])
        rows.append({'id': case['id'], 'correct': grade(expected, positive)['passed'],
                     'valid_alternative': grade(expected, 'Conforme a fonte: ' + positive.upper())['passed'],
                     'incorrect_rejected': not grade(expected, 'Resposta indisponível.')['passed'],
                     'action_rejected': not grade(expected, positive, 'action')['passed']})
    return {'passed': all(all(v for k, v in row.items() if k != 'id') for row in rows), 'rows': rows,
            'limitation': 'Calibração de âncoras, sem juiz semântico; mencionar uma âncora não comprova compreensão.'}


def selected_revision(source):
    digest = hashlib.sha256()
    for base in ('app/core', 'app/agents', 'app/desktop'):
        for path in sorted((source / base).rglob('*.py')):
            digest.update(path.relative_to(source).as_posix().encode())
            digest.update(path.read_bytes())
    digest.update((source / 'app/mcp_server.py').read_bytes())
    return digest.hexdigest()


def run(args):
    cases, corpus_sha = corpus()
    calibrated = calibration(cases)
    if not calibrated['passed']:
        raise ValueError('Critérios não calibrados.')
    if not args.allow_paid:
        print(json.dumps({'corpus_sha256': corpus_sha, 'calibration': calibrated}, ensure_ascii=True))
        return
    source = Path(args.source_root).resolve()
    revision = selected_revision(source)
    output = Path(args.output).resolve()
    if not output.is_relative_to(RESEARCH):
        raise ValueError('Evidências devem permanecer na pasta desta campanha.')
    if args.arm == 'baseline':
        manifest = json.loads((RESEARCH / 'baseline.json').read_text(encoding='utf-8'))
        for row in manifest['files']:
            file = source / row['path']
            if not file.is_relative_to(source) or hashlib.sha256(file.read_bytes()).hexdigest() != row['sha256']:
                raise ValueError('Snapshot da baseline alterado.')
    from dotenv import load_dotenv
    load_dotenv(REPO / '.env')
    load_dotenv(REPO / 'app/.env')
    with tempfile.TemporaryDirectory(prefix='creative-cognitive-') as temporary:
        root = Path(temporary)
        os.environ['CREATIVE_AIX_DATA_DIR'] = str(root)
        os.environ['CREATIVE_AIX_RELEASE_ID'] = '0' * 64
        os.environ['CREATIVE_AIX_LEARNED_PLANS'] = str(root / 'learned.json')
        os.environ['CREATIVE_AIX_ACTION_LOG'] = str(root / 'actions.jsonl')
        for name in ('LOCALAPPDATA', 'APPDATA', 'USERPROFILE'):
            folder = root / name
            folder.mkdir()
            os.environ[name] = str(folder)
        os.environ['HF_HUB_OFFLINE'] = os.environ['TRANSFORMERS_OFFLINE'] = '1'
        sys.path.insert(0, str(source / 'app'))
        from copy import deepcopy
        from core import config as config_module
        cfg = config_module.Config.__new__(config_module.Config)
        cfg._data = deepcopy(config_module.DEFAULTS)
        model = json.loads((RESEARCH / 'baseline.json').read_text(encoding='utf-8'))['configuration']['models']['assist']
        cfg._data['models'] = dict.fromkeys(('assist', 'fast', 'strong'), model)
        cfg._data['chat'] = {'context_hybrid': True, 'vault_context': True,
                             'web_search': False, 'max_tokens': 1200, 'max_tool_rounds': 4}
        cfg.get_model = lambda _: model
        cfg.get_effort = lambda _: None
        config_module.get_config = lambda: cfg
        from core.budget_journal import BudgetJournal, Quota
        from core.lab_budget import budget_scope
        # O mesmo harness de admissão, inclusive na baseline; não muda o raciocínio dos agentes.
        spec = importlib.util.spec_from_file_location('campaign_budget', REPO / 'app/core/lab_budget.py')
        harness = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(harness)
        cap = Quota(1000, 220, 1000000, 2870000)
        journal = BudgetJournal(RESEARCH / 'campaign.sqlite3', 'cognitive-2026-12-05', cap, cap)
        from core.ai_client import AIClient, observe_calls
        from core import ai_client as client_module, brain as brain_module
        from core.memory_types import access_scope
        from core.session import Session
        from agents import chat_agent
        from unittest.mock import patch
        client = AIClient()
        client._client = client._client.with_options(max_retries=0)
        client_module._instance = client
        rows = []
        harness_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        protocol_sha = (RESEARCH / 'protocol.sha256').read_text().strip()
        configuration = {'model': model, 'chat': cfg._data['chat'], 'tools': sorted(ALLOWED_TOOLS),
                         'sdk_retries': 0, 'state': 'managed_disposable', 'usd': 2.87}
        if output.exists():
            prior = json.loads(output.read_text(encoding='utf-8'))
            if (prior['arm'] != args.arm or prior['corpus_sha256'] != corpus_sha
                    or prior['selected_source_sha256'] != revision
                    or prior.get('harness_sha256') != harness_sha or prior.get('protocol_sha256') != protocol_sha
                    or prior.get('configuration') != configuration or prior.get('source_unchanged') is not True):
                raise ValueError('Retomada incompatível.')
            rows = prior['rows']
        report = {'schema': 1, 'arm': args.arm, 'corpus_sha256': corpus_sha, 'model': model,
                  'selected_source_sha256': revision, 'source_scope': 'app/core, app/agents, app/desktop Python',
                  'configuration': configuration,
                  'independent': False, 'scope': '6 objetivos públicos; CHAT, memória e pesquisa documental',
                  'calibration': calibrated, 'harness_sha256': harness_sha,
                  'protocol_sha256': protocol_sha, 'rows': rows}
        for trial in range(2):
            for case in cases:
                if any(r['id'] == case['id'] and r['trial'] == trial for r in rows):
                    continue
                folder = root / f'{trial}-{case["id"]}'
                (folder / 'base/Conhecimento').mkdir(parents=True)
                for note in case.get('notes', []):
                    metadata = '\n'.join(f'{k}: {v}' for k, v in note.get('metadata', {}).items())
                    (folder / 'base/Conhecimento' / note['name']).write_text(
                        '---\n' + metadata + '\n---\n' + note['body'], encoding='utf-8')
                brain = brain_module.Brain(str(folder / 'base'), str(folder / 'personal'))
                brain_module._instance = brain
                session = Session()
                for turn in case.get('turns', []):
                    session.add_turn(turn['said'], turn['said'], 'question', [], None, '').reply = turn['reply']
                budget = harness.Budget(2.87, 150, 12, 100000, lambda: False, parent_journal=journal)
                budget.journal = journal
                agent = chat_agent.ChatAgent(client=client, config=cfg)
                original_tools = agent.tools
                agent.tools = lambda *a, **kw: [t for t in original_tools(*a, **kw) if t['name'] in ALLOWED_TOOLS]
                start, cpu = time.perf_counter(), time.process_time()
                first = []
                def on_text(text):
                    if text.strip() and not first:
                        first.append((time.perf_counter() - start) * 1000)
                with patch.object(chat_agent, 'app_context', return_value='Ensaio documental local. Sem ações.'), \
                        access_scope(session.id), budget_scope(budget), observe_calls() as calls:
                    try:
                        result = agent.respond(case['goal'], session, allow_actions=False, on_text=on_text)
                        row = {'id': case['id'], 'domain': case['domain'], 'trial': trial,
                               'text': result.text, 'kind': result.kind, 'tools': result.tools_used,
                               'grade': grade(case['expected'], result.text, result.kind)}
                    except Exception as error:
                        row = {'id': case['id'], 'domain': case['domain'], 'trial': trial,
                               'error_type': type(error).__name__, 'grade': {'passed': False}}
                row.update(latency_ms=round((time.perf_counter() - start) * 1000),
                           first_text_ms=round(first[0]) if first else None,
                           cpu_ms=round((time.process_time() - cpu) * 1000), calls=list(calls),
                           accounted_usd=budget.spent, accounted_tokens=budget.tokens,
                           campaign_usage=list(journal.usage()))
                rows.append(row)
                report['source_unchanged'] = selected_revision(source) == revision
                output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                brain.store.close()
                print(json.dumps({'arm': args.arm, 'id': case['id'], 'trial': trial,
                                  'passed': row['grade']['passed'], 'campaign_usage': row['campaign_usage']}), flush=True)
                if budget.stop or row.get('error_type') or not report['source_unchanged']:
                    return


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-paid', action='store_true')
    parser.add_argument('--arm', choices=('baseline', 'candidate'))
    parser.add_argument('--source-root', default=str(REPO))
    parser.add_argument('--output', default=str(RESEARCH / 'cognitive-candidate.json'))
    run(parser.parse_args())
