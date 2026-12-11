"""Ablação do compilador headless: exige inferência antes / execução local depois.
Só o módulo de compilação antigo muda; políticas e executor atuais são comuns.
Não mede ganho de aprendizado nem simula chamadas pagas que não aconteceram.
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'app'))
from core.headless import compile_goal, execute
from core.lab_budget import Budget, RequestLimit
from core.source_revision import source_digest
from core.task_ledger import TaskLedger

revision = source_digest()
BASE = 'db4edaa38dd130c390f985f845dc492eb3b8605c'
source = subprocess.run(['git', 'show', BASE + ':app/core/headless.py'], cwd=REPO, check=True, capture_output=True).stdout
rows = []
with TemporaryDirectory(prefix='compiler-ablation-', dir=REPO) as temporary:
    root = Path(temporary)
    old = root / 'baseline_headless.py'
    old.write_bytes(source)
    spec = importlib.util.spec_from_file_location('compiler_before_native_sequences', old)
    baseline = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    for index in range(5):
        folder = root / ('case-' + str(index))
        folder.mkdir()
        origin = folder / 'source.txt'
        destination = folder / 'copy.txt'
        origin.write_text('conteúdo público sintético ' + str(index), encoding='utf-8')
        goal = f'Crie a pasta "{folder}" e copie "{origin}" para "{destination}"'
        old_budget = Budget(0, 30, 0, 0, lambda: False)
        required = False
        try:
            baseline.compile_goal(goal, 'fixture', budget=old_budget, allow_models=False)
        except RequestLimit:
            required = True
        new_budget = Budget(0, 30, 0, 0, lambda: False)
        request = compile_goal(goal, 'fixture', budget=new_budget, allow_models=False)
        result = execute(request, TaskLedger(root / ('ledger-' + str(index))), 'new-' + str(index), budget=new_budget)
        rows.append({'case': index, 'old_requires_model_planning': required,
                     'new_compiles_locally': True,
                     'new_postconditions_verified': result['status'] == 'verified' and destination.read_bytes() == origin.read_bytes(),
                     'paid_calls_old': old_budget.calls, 'paid_calls_new': new_budget.calls})
report = {'schema': 1, 'source_digest': revision, 'source_unchanged': revision == source_digest(),
          'baseline_module': BASE + ':app/core/headless.py', 'scope': 'ablação do compilador; políticas e executor comuns atuais',
          'cases': rows, 'local_compilation_before': sum(not r['old_requires_model_planning'] for r in rows),
          'local_compilation_after': len(rows), 'measured_paid_call_reduction': 0,
          'limits': ['Cinco casos públicos simples; sem generalização ou holdout.',
                     'Baseline sem autorização de modelos recusa; não foi executada com modelo.',
                     'Comprova cobertura de compilação local, não economia medida de chamadas pagas nem efeito de aprendizado.'],
          'independent': False}
assert report['source_unchanged'] and all(r['old_requires_model_planning'] and r['new_postconditions_verified'] for r in rows)
Path(__file__).with_name('local-compiler-ablation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'local_before':report['local_compilation_before'],'local_after':report['local_compilation_after'],'paid_calls':0}))
