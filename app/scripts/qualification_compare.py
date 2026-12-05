"""Comparação pareada de regressões locais. Sem inferência, holdout ou acesso a dados pessoais."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
from datetime import date
import argparse
import json
import sys
import time

TRIALS = ('gateway_endpoint', 'memory_owner', 'obsolete_reference', 'audit_failure', 'context_admission', 'durable_output')


def trial(name):
    if name == 'gateway_endpoint':
        from core import gateway_conformance as gate
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / 'state.json'
            for _ in range(3):
                gate.observe('fixture', 'http://127.0.0.1:8000/v1', completed=True, usage_known=True, path=path)
            return not gate.observed('fixture', 'http://127.0.0.1:9000/other', path=path)
    if name == 'memory_owner':
        from core.memory_types import MemoryItem, eligible
        return bool(eligible(MemoryItem('x', 'usuario', 'fixture', 'fixture', session=None),
                             session='A', today=date(2026, 12, 4)))
    if name == 'obsolete_reference':
        from core.brain import Brain
        with TemporaryDirectory() as temporary:
            root = Path(temporary) / 'vault'
            folder = root / '10 Agentes/Data'
            folder.mkdir(parents=True)
            (folder / 'Antiga.md').write_text('---\nagente: DATA\nkeywords: conciliar receitas\n'
                'valid_until: 2000-01-01\n---\n## Caminho\nConferir receitas e conciliar receitas\n', encoding='utf-8')
            brain = Brain(str(root))
            with patch.object(brain, '_index_rank', return_value={}):
                return not brain.find_references('conciliar receitas', agent='DATA')
    if name == 'audit_failure':
        from core import rsi, attestation
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            raised = False
            with patch('core.attestation.append', side_effect=OSError('fixture write failure')):
                try:
                    rsi.attest(SimpleNamespace(folder=root), 'promocao', 'fixture', {'run': 'fixture'})
                except OSError:
                    raised = True
            return raised and not attestation.verify(root / 'attestations.jsonl')['ok']
    if name == 'context_admission':
        from core.ai_client import AIClient
        from core.lab_budget import RequestLimit
        client = AIClient(transport=Mock())
        cfg = Mock(get=lambda key, default=None: {'claude-sonnet-5': 1024}
                   if key == 'providers.context_limits' else default)
        with patch('core.config.get_config', return_value=cfg), patch.object(client, '_anthropic') as transport:
            try:
                client.message_with_meta('claude-sonnet-5', 'fixture', 'x' * 2000, max_tokens=50)
            except RequestLimit:
                return transport.call_count == 0
            except (TypeError, AttributeError):
                return False
        return False
    if name == 'durable_output':
        from core.context_manager import ContextManager
        from core.task_ledger import TaskLedger
        if not hasattr(ContextManager, 'persist_output'):
            return False
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            artifact = root / 'fixture.txt'
            artifact.write_text('fixture', encoding='utf-8')
            ledger = TaskLedger(root / 'ledger')
            ledger.begin('fixture', 'objetivo sintético')
            manager = ContextManager()
            manager._store[1] = {'agent': 'CODE', 'files': [str(artifact)]}
            manager.persist_output(ledger, 'fixture', 1, session='A')
            saved = next(e for e in ledger.events('fixture') if e.get('kind') == 'node_output')
            resumed = ContextManager()
            resumed.restore_output(saved, session='A')
            return resumed.get(1)['files'] == [str(artifact)]
    raise ValueError('Caso desconhecido')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-root', required=True)
    parser.add_argument('--variant', choices=('baseline', 'candidate'), required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    root = Path(args.source_root).resolve()
    sys.path.insert(0, str(root / 'app'))
    attempts = []
    for name in TRIALS:
        started = time.perf_counter()
        error = ''
        try:
            ok = trial(name)
        except Exception as failure:
            ok, error = False, type(failure).__name__
        attempts.append({'variant': args.variant, 'trial_id': name, 'outcome': 'success' if ok else 'failure',
                         'latency_ms': round((time.perf_counter() - started) * 1000, 3), 'cost': 0,
                         'error': error})
    report = {'protocol_id': 'integrated-qualification-v1', 'attempts': attempts,
              'evidence': 'regressões determinísticas conhecidas; zero inferência; custo somente de API, não CPU/energia'}
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(args.variant, sum(a['outcome'] == 'success' for a in attempts), '/', len(attempts))


if __name__ == '__main__':
    main()
