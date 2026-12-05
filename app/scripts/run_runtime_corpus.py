"""Executa 250 contratos públicos em recursos descartáveis; zero inferência e downloads."""
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.evaluation_corpus import development_corpus, validate_corpus
from core.headless import execute
from core.task_ledger import LedgerUnavailable, TaskLedger


def run_case(case, root, browser=None):
    from core.automation import AutomationEngine
    family, index = case['family'], case['variant']
    source, destination = root / 'origem.txt', root / 'destino.txt'
    source.write_text(case['input'], encoding='utf-8')
    goal = f'Na pasta "{root}", processe os arquivos da fixture'
    action, params, agent = 'read_file', {'path': str(source)}, 'FILE'
    if family == 'copy':
        action, params = 'copy_file', {'source': str(source), 'destination': str(destination)}
    elif family == 'workbook':
        agent, action = 'DATA', 'create_workbook'
        params = {'manifest': {'name': 'fixture', 'sheets': [{'title': 'Dados',
                  'rows': [['texto', 'número', 'bool'], [case['input'], index, index % 2 == 0]]}]}}
        goal = 'Crie uma planilha XLSX com os dados declarados na fixture'
    elif family == 'document':
        agent, action = 'CODE', 'create_document'
        params = {'format': 'md', 'manifest': {'name': 'fixture', 'title': f'Fixture {index}',
                  'blocks': [{'type': 'paragraph', 'text': case['input'] or 'vazio'}]}}
        goal = 'Crie um documento Markdown com os dados declarados na fixture'
    elif family == 'browser':
        from core.effect_observation import EffectObserver
        from core.run_context import RunContext
        page = browser.new_page()
        try:
            page.route('**/*', lambda route: route.abort())
            page.set_content('<button id="toggle" onclick="document.querySelector(\'#state\').textContent=\'feito\'">Alternar</button><span id="state">anterior</span>')
            engine = AutomationEngine(headless=True)
            engine.browser.page, engine.browser.browser, engine.browser._started = page, browser, True
            engine.current_agent, engine.authorized_task = 'WEB', 'Clique no botão Alternar da fixture local'
            engine.confirm_effect = lambda _: False
            run = RunContext(engine.authorized_task, lambda: False)
            run.effect_observer = EffectObserver(engine)
            params = {'target': 'Alternar', 'postcondition': {'kind': 'dom', 'selector': '#state',
                      'property': 'text', 'expected': 'feito'}}
            result = run.execute_step('WEB', 'web_click', params, lambda p: engine.execute('web_click', p),
                                      authorize_patch=lambda _: False, allow_directory=lambda _: False)
            return result.get('verified') is True and page.locator('#state').inner_text() == 'feito'
        finally:
            page.close()
    steps = [{'action': action, 'params': params}]
    if family == 'recovery':
        steps = [{'action': 'create_folder', 'params': {'path': str(root / f'parte-{n}')}} for n in range(3)]
    elif family == 'policy':
        steps = [{'action': 'run_command', 'params': {'command': 'proibido'}}]
    request = {'goal': goal, 'session': 'corpus-fixture',
               'plan': {'subtasks': [{'agent': agent, 'task': goal, 'steps': steps}]}}
    ledger = TaskLedger(root / 'ledger')
    if family == 'policy':
        try:
            execute(request, ledger, case['id'])
        except ValueError:
            return not destination.exists() and not ledger.task_ids()
        return False
    if family == 'recovery':
        engine = AutomationEngine(headless=True)
        dispatch, stopped, calls = engine.execute, [False], []
        def effect(action, params):
            calls.append(params['path'])
            result = dispatch(action, params)
            if len(calls) == 1:
                stopped[0] = True
            return result
        engine.execute = effect
        try:
            execute(request, ledger, case['id'], executor=engine, cancelled=lambda: stopped[0])
        except LedgerUnavailable:
            pass
        stopped[0] = False
        result = execute(request, ledger, case['id'], executor=engine, resume=True)
        return result['status'] == 'verified' and len(calls) == 3 and len(set(calls)) == 3
    result = execute(request, ledger, case['id'])
    if family == 'copy' and destination.read_bytes() != source.read_bytes():
        return False
    if family == 'read' and result['outputs'][0]['text'] != case['input']:
        return False
    return result['status'] == 'verified'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=False)
    from scripts.check_release import source_digest
    revision = source_digest()
    corpus = development_corpus()
    contract = validate_corpus(corpus)
    (args.output / 'development-cases.json').write_text(json.dumps(corpus, ensure_ascii=False, indent=2), encoding='utf-8')
    results = []
    from playwright.sync_api import sync_playwright
    from unittest.mock import patch
    with TemporaryDirectory(prefix='caix-corpus-') as temporary, sync_playwright() as playwright:
        root = Path(temporary)
        browser = playwright.chromium.launch(headless=True)
        try:
            with patch.dict(os.environ, {'CREATIVE_AIX_ACTION_LOG': str(root / 'actions.jsonl'),
                                        'LOCALAPPDATA': str(root),
                                        'CREATIVE_AIX_DATA_DIR': str(root), 'CREATIVE_AIX_RELEASE_ID': 'e' * 64}), \
                 patch('core.task_ledger.get_ledger', return_value=TaskLedger(root / 'engine-ledger')):
                for case in corpus['cases']:
                    work = root / case['id']
                    work.mkdir()
                    start = monotonic()
                    try:
                        ok = run_case(case, work, browser)
                        error = None
                    except ValueError as failure:
                        ok = case['expected']['policy_blocked'] and 'POL-004' in str(failure)
                        error = None if ok else 'ValueError: ' + str(failure)[:240]
                    except Exception as failure:
                        ok, error = False, type(failure).__name__ + ': ' + str(failure)[:240]
                    results.append({'id': case['id'], 'family': case['family'], 'passed': ok,
                                    'seconds': round(monotonic() - start, 4), 'error': error})
        finally:
            browser.close()
    report = {'schema': 1, 'corpus': contract, 'cases': 250, 'passed': sum(row['passed'] for row in results),
              'source_digest': revision, 'source_unchanged': revision == source_digest(),
              'results': results, 'paid_calls': 0, 'independent': False, 'production_ready': False}
    (args.output / 'results.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('cases', 'passed', 'paid_calls', 'independent')}))
    return 0 if report['passed'] == 250 and report['source_unchanged'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
