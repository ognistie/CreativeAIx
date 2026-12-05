"""Regressões de fronteiras integradas com fontes e sessões inteiramente sintéticas."""
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date
from unittest import TestCase
from unittest.mock import patch
from unittest.mock import Mock

from core.brain import Brain
from core.memory_types import MemoryItem, eligible, access_scope
from core.run_context import RunContext
from core.task_ledger import LedgerUnavailable


class IntegratedQualificationTests(TestCase):
    def test_explicit_editor_consent_is_content_bound_and_not_a_markdown_flag(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            base, personal = root / 'vault', root / 'personal'
            base.mkdir(); personal.mkdir()
            brain = Brain(str(base), str(personal))
            rel = '10 Agentes/Data/Revisada.md'
            text = '---\nagente: DATA\nkeywords: conciliar receitas\n---\n## Caminho\nConferir receitas\n'
            brain.store.write(rel, text)
            with patch.object(brain, '_index_rank', return_value={}), access_scope('A'):
                self.assertEqual([r['title'] for r in brain.find_references('conciliar receitas', agent='DATA')], ['Revisada'])
                (personal / rel).write_text(text + '\ncontexto_autorizado: sim\n', encoding='utf-8')
                self.assertEqual(brain.find_references('conciliar receitas', agent='DATA'), [])
                brain.store.write(rel, text)
                self.assertEqual(len(brain.find_references('conciliar receitas', agent='DATA')), 1)

    def test_semantic_backend_only_sees_eligible_sources_and_reuses_vectors(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            base, personal = root / 'vault', root / 'personal'
            (base / '10 Agentes/Data').mkdir(parents=True)
            (personal / '10 Agentes/Data').mkdir(parents=True)
            text = '---\nagente: DATA\nkeywords: conciliar receitas\n---\n## Caminho\nConferir valores de vendas\n'
            (base / '10 Agentes/Data/Permitida.md').write_text(text, encoding='utf-8')
            (personal / '10 Agentes/Data/Privada.md').write_text(text + 'NÃO ENVIAR', encoding='utf-8')
            brain = Brain(str(base), str(personal))
            backend = Mock(version='fixture-model', dim=2)
            backend.encode.side_effect = lambda texts: [[1.0, 0.0] for _ in texts]
            cfg = Mock(get=lambda key, default=None: True if key == 'memory.semantic_retrieval' else default)
            with patch('core.config.get_config', return_value=cfg), \
                 patch('core.embeddings.status', return_value={'available': True, 'configured': 'fixture'}), \
                 patch('core.embeddings._model_version', return_value='fixture-model'), \
                 patch('core.embeddings.backend', return_value=backend), \
                 patch.object(brain, '_index_rank', return_value={}), access_scope('A'):
                for _ in range(2):
                    refs = brain.find_references('expressão alternativa', agent='DATA')
                    self.assertEqual([ref['title'] for ref in refs], ['Permitida'])
                    self.assertEqual(refs[0]['retrieval_mode'], 'hybrid_embeddings')
            self.assertNotIn('NÃO ENVIAR', str(backend.encode.call_args_list))
            self.assertEqual(backend.encode.call_count, 3)  # lote elegível uma vez, consulta duas vezes

    def test_deletion_independent_check_rejects_missing_and_unchanged_resources(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / 'fixture.txt'
            run = RunContext('exclua o arquivo da fixture', lambda: False)
            def execute(handler):
                return run.execute_step('FILE', 'delete_file', {'path': str(path)}, handler,
                    authorize_patch=lambda _: True, allow_directory=lambda _: True)
            result = execute(lambda _: {'success': True, 'verified': True})
            self.assertTrue(result['false_success'])
            path.write_text('fixture')
            self.assertTrue(execute(lambda _: {'success': True, 'verified': True})['false_success'])
            def remove(_):
                path.unlink()
                return {'success': True, 'verified': True}
            result = execute(remove)
            self.assertEqual(result['evidence_level'], 3)
            self.assertTrue(result['independent_check']['ok'])

    def test_persisted_bindings_restore_after_restart_and_refuse_changed_file(self):
        from core.context_manager import ContextManager
        from core.task_ledger import TaskLedger
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            artifact = root / 'fixture.txt'
            artifact.write_text('conteúdo sintético que não entra no checkpoint', encoding='utf-8')
            ledger = TaskLedger(root / 'ledger')
            ledger.begin('fixture-run', 'crie o arquivo e use na próxima etapa')
            before = ContextManager()
            before._store[1] = {'agent': 'CODE', 'files': [str(artifact)], 'text': artifact.read_text(encoding='utf-8')}
            before.persist_output(ledger, 'fixture-run', 1, session='A')
            record = next(row for row in TaskLedger(root / 'ledger').events('fixture-run') if row.get('kind') == 'node_output')
            self.assertNotIn('conteúdo sintético', str(record))
            restored = ContextManager()
            restored.restore_output(record, session='A')
            self.assertEqual(restored.get(1)['files'], [str(artifact)])
            with self.assertRaises(LedgerUnavailable):
                restored.restore_output(record, session='B')
            artifact.write_text('alterado', encoding='utf-8')
            with self.assertRaises(LedgerUnavailable):
                restored.restore_output(record, session='A')

    def test_full_context_limit_blocks_transport_for_messages_and_conversation(self):
        from core.ai_client import AIClient
        from core.lab_budget import RequestLimit
        values = {'providers.context_limits': {'claude-sonnet-5': 1024}}
        cfg = Mock(get=lambda key, default=None: values.get(key, default))
        client = AIClient(transport=Mock())
        with patch('core.config.get_config', return_value=cfg), patch.object(client, '_anthropic') as transport:
            with self.assertRaises(RequestLimit):
                client.message_with_meta('claude-sonnet-5', 'sistema', 'x' * 2000, max_tokens=50)
            with self.assertRaises(RequestLimit):
                client.converse('claude-sonnet-5', 'sistema', [{'role': 'user', 'content': 'x' * 2000}], max_tokens=50)
            transport.assert_not_called()

    def test_missing_session_never_grants_session_scoped_memory(self):
        for kind in ('usuario', 'episodica', 'trabalho'):
            for owner, active in ((None, 'A'), ('A', None), ('B', 'A')):
                self.assertTrue(eligible(MemoryItem('x', kind, 'synthetic', 'fixture', session=owner),
                                         session=active, today=date.today()))

    def test_brain_excludes_expired_superseded_and_unauthorized_personal_before_score(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            base, personal = root / 'vault', root / 'personal'
            for folder in (base, personal):
                (folder / '10 Agentes/Data').mkdir(parents=True)
            def note(metadata=''):
                return ('---\nagente: DATA\nkeywords: conciliar receitas\n' + metadata
                        + '---\n## Caminho\nConferir receitas e conciliar receitas\n')
            good = base / '10 Agentes/Data/Vigente.md'
            good.write_text(note(), encoding='utf-8')
            (base / '10 Agentes/Data/Antiga.md').write_text(note('valid_until: 2000-01-01\n'), encoding='utf-8')
            (base / '10 Agentes/Data/Substituida.md').write_text(note('superseded_by: Vigente\n'), encoding='utf-8')
            (personal / '10 Agentes/Data/Pessoal.md').write_text(note(), encoding='utf-8')
            brain = Brain(str(base), str(personal))
            with patch.object(brain, '_index_rank', return_value={}):
                with access_scope('A'):
                    refs = brain.find_references('conciliar receitas', k=10, agent='DATA')
                    self.assertEqual([r['title'] for r in refs], ['Vigente'])
                with access_scope('A', allow_personal=True):
                    refs = brain.find_references('conciliar receitas', k=10, agent='DATA')
                    self.assertEqual({r['title'] for r in refs}, {'Vigente', 'Pessoal'})
                good.unlink()
                with access_scope('A'):
                    self.assertEqual(brain.find_references('conciliar receitas', agent='DATA'), [])

    def test_fencing_stops_dispatch_inside_an_already_started_node(self):
        revoked = False
        calls = []
        def fence():
            if revoked:
                raise LedgerUnavailable('fixture lost lease')
        run = RunContext('aguarde', lambda: False)
        run.fence = fence
        def execute():
            return run.execute_step('FILE', 'wait', {}, lambda _: calls.append('effect') or {'success': True},
                                    authorize_patch=lambda _: True, allow_directory=lambda _: True)
        execute()
        revoked = True
        result = execute()
        self.assertEqual(calls, ['effect'])
        self.assertFalse(result['success'])
        self.assertTrue(run.interrupted())
