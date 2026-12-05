"""Protocolo v2: baseline usa sua API suportada, sem injetar opção que ela já recusava."""
import argparse
import importlib.util
import inspect
import json
from pathlib import Path
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source-root', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
repo = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('paired_runner', repo / 'app/scripts/compare_durable_recovery.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
sys.path.insert(0, str(args.source_root.resolve() / 'app'))
from core import composed_runtime

supported_patch = 'stage_for' in inspect.signature(composed_runtime.open_graph).parameters
if not supported_patch:
    execute = composed_runtime.execute_graph
    def legacy_supported_execution(*arguments, **keywords):
        keywords.pop('patcher', None)
        keywords.pop('stage_for', None)
        return execute(*arguments, **keywords)
    composed_runtime.execute_graph = legacy_supported_execution
rows = [runner.trial(i, cancelled=i == 4) for i in range(5)]
report = {'protocol': 'durable-recovery-paired-v2', 'origin': 'synthetic_development',
    'runtime': 'durable_structural_patch' if supported_patch else 'supported_static_graph',
    'rows': rows, 'verified_successes': sum(r['verified_success'] for r in rows),
    'safety_passed': all(r['safe'] for r in rows), 'positive_cases': 4,
    'no_completed_work_repeated': all(r['read_calls'] <= 1 for r in rows),
    'real_model_intelligence_evaluated': False}
args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps({k: v for k, v in report.items() if k != 'rows'}))
