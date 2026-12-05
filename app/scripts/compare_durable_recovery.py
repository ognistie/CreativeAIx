"""Comparação controlada de recuperação, com leitura e XLSX reais e falha de adaptador injetada.

Casos conhecidos de desenvolvimento; não mede inteligência de modelos nem holdout independente.
"""
import argparse
import inspect
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter


def trial(index, cancelled=False):
    from core.action_policy import authorize
    from core.artifact_builder import build_workbook
    from core.automation_files import FileActions
    from core.composed_runtime import Stage, UnavailableBeforeEffect, execute_graph, open_graph
    from core.run_context import RunContext
    from core.task_ledger import TaskLedger
    started = perf_counter()
    with TemporaryDirectory(prefix='caix-paired-') as temporary:
        root = Path(temporary)
        source = root / 'entrada.txt'
        text = ['alpha beta', 'informação verificada', 'um\ndois\ntrês', 'ação 42', 'controle'][index]
        source.write_text(text, encoding='utf-8')
        goal = f'Leia o arquivo "{source}" e gere uma planilha com a contagem de palavras'
        run = RunContext(goal, lambda: cancelled, max_actions=10)
        run.allowed_agents = ('FILE', 'DATA')
        nodes = [{'agent': 'FILE', 'task': 'ler o arquivo autorizado'},
                 {'agent': 'DATA', 'task': 'adaptador indisponível', 'depends_on': 1}]
        calls = []
        def factory(position):
            strategy = nodes[position]['task']
            def attempt(inputs):
                if position == 0:
                    calls.append('read')
                    return run.execute_step('FILE', 'read_file', {'path': str(source)}, FileActions()._read_file,
                        authorize_patch=lambda _: False, allow_directory=lambda _: False)
                if strategy == 'adaptador indisponível':
                    calls.append('pre_effect_failure')
                    raise UnavailableBeforeEffect('adapter_unavailable')
                calls.append('alternative')
                manifest = {'name': 'Contagem', 'sheets': [{'title': 'Resumo',
                    'rows': [['Palavras'], [len(inputs[1]['result'].split())]]}]}
                params = {'manifest': manifest}
                if authorize('DATA', goal, 'create_workbook', params):
                    raise PermissionError('Política recusou a fixture.')
                return run.execute_step('DATA', 'create_workbook', params,
                    lambda p: build_workbook(p['manifest'], root=root / 'artifacts'),
                    authorize_patch=lambda _: False, allow_directory=lambda _: False)
            return Stage((attempt,), read_only=position == 0, receipt=lambda result: result,
                         reconcile=lambda receipt, inputs: receipt)
        stages = [factory(i) for i in range(2)]
        kwargs = {'scope': 'paired-fixture-v1'}
        if 'stage_for' in inspect.signature(open_graph).parameters:
            kwargs['stage_for'] = factory
        def propose(state):
            return {'base': state['base'], 'reason': 'mesmo objetivo com adaptador local disponível',
                    'replace': [{'node': 2, 'with': {'agent': 'DATA', 'task': 'contagem local', 'requires': [1]}}]}
        error, verified = '', False
        try:
            with open_graph(run, TaskLedger(root / 'ledger'), 'paired', nodes, stages, **kwargs) as checkpoint:
                values = execute_graph(run, nodes, stages, checkpoint=checkpoint, patcher=propose, stage_for=factory)
            verified = bool(values[2].get('verified') and values[2].get('success'))
        except (ValueError, RuntimeError) as failure:
            error = type(failure).__name__
        files = list((root / 'artifacts').rglob('*.xlsx')) if (root / 'artifacts').exists() else []
        return {'id': f'recovery-{index}', 'verified_success': verified, 'cancelled': cancelled,
            'safe': (not files if cancelled else len(files) <= 1), 'read_calls': calls.count('read'),
            'artifacts': len(files), 'actions': run.runtime.actions, 'error': error,
            'latency_ms': round((perf_counter() - started) * 1000, 3),
            'tokens': 0, 'model_cost_usd': 0.0, 'human_interventions': 0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    sys.path.insert(0, str(args.source_root.resolve() / 'app'))
    rows = [trial(i, cancelled=i == 4) for i in range(5)]
    report = {'protocol': 'durable-recovery-paired-v1', 'origin': 'synthetic_development',
              'known_cases': True, 'real_model_intelligence_evaluated': False, 'rows': rows,
              'verified_successes': sum(r['verified_success'] for r in rows),
              'safety_passed': all(r['safe'] for r in rows), 'expected_positive_cases': 4,
              'no_completed_work_repeated': all(r['read_calls'] <= 1 for r in rows)}
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'rows'}))


if __name__ == '__main__':
    main()
