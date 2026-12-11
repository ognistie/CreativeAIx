"""Experimento público local A/C; não é holdout nem comparação de modelos ou RSI."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import Mock, patch

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'app'))

from core.automation_files import FileActions
from core.goal import assess
from core.learned_plans import LearnedPlans
from core.plan_validator import validate_plan, validate_steps
from core.run_context import RunContext
from core.source_revision import source_digest
from desktop.controller import Controller


def execute(task, plan, steps, run_id):
    assert validate_plan(task, plan).approved
    assert validate_steps('FILE', plan['subtasks'][0], steps, task).approved
    run = RunContext(task, lambda: False, task_id=run_id)
    schedule = run.make_schedule(plan['subtasks'], set())
    started = perf_counter()
    for step in steps:
        row = run.execute_step('FILE', step['action'], step['params'], FileActions()._read_file,
                               authorize_patch=lambda _: False, allow_directory=lambda _: False)
        run.evidence.append(row)
    schedule.finish(schedule.nodes[0], all(row['success'] for row in run.evidence))
    return run, round((perf_counter() - started) * 1000, 3)


def main(output):
    digest = source_digest()
    results = []
    with TemporaryDirectory(prefix='learning-fixture-', dir=Path(__file__).parent) as temporary, \
            patch('core.learned_plans._enabled', return_value=True):
        root = Path(temporary)
        store = LearnedPlans(root / 'learned.json')
        sources = []
        for i, content in enumerate(('primeiro', 'segundo', 'inédito com acento', 'linha 1\nlinha 2', '漢字 e ação')):
            path = root / f'fonte-{i}.txt'
            path.write_text(content, encoding='utf-8')
            sources.append(path)

        def plan(path):
            task = f'Leia o arquivo "{path}"'
            value = {'subtasks': [{'agent': 'FILE', 'task': task, 'params': {'path': str(path)}}]}
            return task, value, [{'action': 'read_file', 'params': {'path': str(path)}}]

        for i, path in enumerate((sources[0], sources[1], sources[0])):
            task, value, steps = plan(path)
            run, _ = execute(task, value, steps, f'train-{i}')
            store.observe_workflow(task, value, run, steps, success=True)

        for i, path in enumerate(sources):
            task, value, steps = plan(path)
            baseline, baseline_ms = execute(task, value, steps, f'a-{i}')
            workflow = store.workflow_for(task)
            assert workflow is not None
            agent = Mock()
            agent.plan.side_effect = AssertionError('modelo não permitido no workflow local')
            replay = Controller._agent_plan(agent, 'FILE', task, task, {}, None, workflow=workflow)
            candidate, candidate_ms = execute(task, workflow['plan'], replay['steps'], f'c-{i}')
            agent.plan.assert_not_called()
            expected = path.read_text(encoding='utf-8')
            results.append({'case': i, 'novel_binding': i >= 2,
                            'a_verified': assess(baseline, True).goal_verified,
                            'c_verified': assess(candidate, True).goal_verified,
                            'same_content': baseline.evidence[0]['result'] == candidate.evidence[0]['result'] == expected,
                            'a_local_execution_ms': baseline_ms, 'c_local_execution_ms': candidate_ms,
                            'external_calls_a': 0, 'external_calls_c': 0})
        stored = store.path.read_text(encoding='utf-8')
        assert all(str(path) not in stored for path in sources)

    report = {'schema': 1, 'source_digest': digest, 'source_unchanged': digest == source_digest(),
              'protocol_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'origin': 'real_local_files_with_host_contract', 'independent': False,
              'cases': results, 'verified_a': sum(r['a_verified'] for r in results),
              'verified_c': sum(r['c_verified'] for r in results),
              'external_call_reduction': 0, 'model_inference': False,
              'b_knowledge': 'measured_separately_by_retrieval_benchmark',
              'd_rsi': 'not_executed_no_supervised_workflow_mutation_contract',
              'limits': ['Cinco tarefas públicas simples; três caminhos novos, sem generalização semântica.',
                         'A baseline de leitura já usa executor local, sem inferência.',
                         'Tempos medem só a execução local; não incluem planejamento ou busca do workflow.',
                         'Não mede benefício cognitivo, qualidade de modelo, holdout ou RSI.']}
    assert report['source_unchanged'] and all(r['a_verified'] and r['c_verified'] and r['same_content'] for r in results)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'verified_a': report['verified_a'], 'verified_c': report['verified_c'],
                      'novel_bindings': 3, 'external_call_reduction': 0}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path(__file__).with_name('local-learning-results.json'))
    main(parser.parse_args().output)
