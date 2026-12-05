"""Três pedidos reais em dados descartáveis, com um único orçamento persistente."""
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--budget-usd', type=float, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if not 0 < args.budget_usd <= 3:
        raise ValueError('Esta qualificação admite somente teto explícito de até US$3.')
    # Mesmo carregador do app, sem inspecionar ou registrar valores de credenciais.
    from dotenv import load_dotenv
    repo = Path(__file__).resolve().parents[2]
    load_dotenv(repo / '.env')
    load_dotenv(repo / 'app' / '.env')
    args.output.mkdir(parents=True, exist_ok=False)
    from scripts.check_release import source_digest
    revision = source_digest()
    from core.headless import compile_goal, execute
    from core.lab_budget import Budget, budget_scope
    from core.run_context import RunContext
    from core.task_ledger import TaskLedger
    from core.cli_context import conversation_context
    from unittest.mock import patch
    budget = Budget(args.budget_usd, 300, 12, 160000, lambda: False)
    rows = []
    with TemporaryDirectory(prefix='caix-paid-runtime-') as temporary:
        root = Path(temporary)
        (root / 'origem.txt').write_text('Dados da fixture: café 3, chá 2.', encoding='utf-8')
        ledger = TaskLedger(root / 'ledger')
        # Uma única tarefa de orçamento limita a soma de planejamento e execução dos três pedidos.
        accounting = RunContext('Qualificação paga autorizada', lambda: False, budget=budget)
        accounting.task_id = 'paid-qualification'
        accounting.bind_budget_journal(ledger.root, persist_deadline=True)
        journal = budget.journal
        goals = [f'Crie a pasta "{root / "saida"}"',
                 f'Na pasta "{root}", copie origem.txt para copia.txt.',
                 'Crie uma planilha XLSX com as colunas Produto e Quantidade e uma linha com café e 3.']
        with patch.dict(os.environ, {'CREATIVE_AIX_ACTION_LOG': str(root / 'actions.jsonl'),
                                    'LOCALAPPDATA': str(root), 'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1'}), \
             patch('core.task_ledger.get_ledger', return_value=ledger):
            from core.brain import Brain
            empty = root / 'personal'
            empty.mkdir()
            with patch('core.brain.get_brain', return_value=Brain(
                    str(Path(__file__).resolve().parents[2] / 'vault'), str(empty))):
                for index, goal in enumerate(goals, 1):
                    start = monotonic()
                    try:
                        budget.journal = journal
                        request = compile_goal(goal, 'paid-fixture', budget=budget, allow_models=True,
                                               conversation=conversation_context(ledger, 'paid-fixture'))
                        with budget_scope(budget):
                            result = execute(request, ledger, f'paid-{index}', budget=budget)
                        if index == 1:
                            expected = (root / 'saida').is_dir()
                        elif index == 2:
                            expected = ((root / 'copia.txt').is_file() and
                                        (root / 'copia.txt').read_bytes() == (root / 'origem.txt').read_bytes())
                        else:
                            expected = any(row.get('files') for row in result['artifacts'])
                        rows.append({'case': index, 'verified': result['status'] == 'verified' and bool(expected),
                                     'error': None, 'seconds': round(monotonic() - start, 3)})
                    except Exception as error:
                        # Mensagens do provedor podem conter requisições; não persistir seu conteúdo.
                        rows.append({'case': index, 'verified': False, 'error': type(error).__name__,
                                     'seconds': round(monotonic() - start, 3)})
                    finally:
                        budget.journal = journal
                import sqlite3
                from contextlib import closing
                with closing(sqlite3.connect(ledger.root / 'reservas.sqlite3')) as source, \
                     closing(sqlite3.connect(args.output / 'budget.sqlite3')) as target:
                    source.backup(target)
    report = {'schema': 1, 'budget_usd': args.budget_usd, 'admitted_calls': budget.calls,
              'source_digest': revision, 'source_unchanged': revision == source_digest(),
              'tokens': budget.tokens, 'cost_usd': None if budget._pending else budget.spent,
              'unsettled_reservations': len(budget._pending), 'reserved_or_settled_usd': budget.spent,
              'results': rows, 'passed': all(row['verified'] for row in rows),
              'independent': False, 'production_ready': False}
    (args.output / 'results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))
    return 0 if report['passed'] and report['source_unchanged'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
