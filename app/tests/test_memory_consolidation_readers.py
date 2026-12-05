"""Leitores de sessão, planos e ciência com estado sintético; nenhum modelo ou perfil pessoal."""
from contextlib import ExitStack
from pathlib import Path
import json
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import learned_plans as learned
from core.memory_types import access_scope, access_is_bound
from core.session import Session, Turn
from core.rsi import ScientificMemory


class MemoryReaders(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(patch('core.config.get_config', return_value=SimpleNamespace(
            get=lambda key, default=None: default)))
        self.stack.enter_context(patch('core.panorama.activity'))

    def session(self):
        session = Session()
        session.add_turn('pedido próprio', 'pedido próprio', 'new', ['FILE'], True, 'sucesso declarado')
        session.remember_folder('C:/fixture/pasta')
        session.set_pending('Qual arquivo?', 'ler o arquivo')
        return session

    def test_session_without_scope_preserves_active_object_but_explicit_none_denies(self):
        session = self.session()
        self.assertFalse(access_is_bound())
        self.assertIn('pedido próprio', session.context_block())
        for active in (None, 'outra'):
            with access_scope(active, allow_personal=True):
                self.assertEqual(session.context_block(), '')
                self.assertEqual(session.done_log(skip_last=0), '')
                self.assertEqual(session.prompt_turns(), [])
        with access_scope(session.id):
            self.assertIn('pedido próprio', session.context_block())
            with access_scope(None):
                self.assertEqual(session.context_block(), '')
            self.assertIn('pedido próprio', session.context_block())
        self.assertFalse(access_is_bound())

    def test_session_masks_all_prompt_fields_without_mutating_saved_data(self):
        session = self.session()
        secret = 'sk-' + 's' * 24
        turn = session.turns[0]
        turn.said = turn.resolved = turn.reply = turn.content = turn.summary = secret
        session.remember_web(0, 'https://fixture.invalid/' + secret, secret, [secret])
        session.pending['question'] = session.pending['task'] = secret
        original = session.to_dict()
        with access_scope(session.id):
            for output in (session.context_block(), session.done_log(skip_last=0), str(session.prompt_turns())):
                self.assertNotIn(secret, output)
                self.assertIn('[omitido]', output)
        self.assertEqual(session.turns[0].said, original['turns'][0]['said'])
        self.assertEqual(session.pending['question'], secret)
        self.assertEqual(session.prompt_turns()[0].success, True)
        self.assertFalse(hasattr(session.prompt_turns()[0], 'verified'))
        self.assertIn('não prova verificada', session.context_block())

    def test_session_eligibility_before_recent_limit_and_done_log(self):
        session = self.session()
        foreign = self.session().turns[0]
        for n in range(8):
            session.turns.append(Turn(f'vencido {n}', 'vencido', 'new', ['FILE'], True,
                                      session_id=session.id, valid_until='2000-01-01'))
        session.turns += [foreign, Turn('substituído', '', 'new', superseded_by='atual')]
        with access_scope(session.id):
            self.assertEqual([t.said for t in session.prompt_turns()], ['pedido próprio'])
            self.assertIn('pedido próprio', session.context_block())
            self.assertNotIn('vencido', session.done_log(skip_last=0))
        self.assertEqual(len(session.turns), 11)

    def test_legacy_session_roundtrip_stays_usable_without_claiming_verification(self):
        session = self.session()
        data = session.to_dict()
        for turn in data['turns']:
            for key in ('session_id', 'valid_until', 'superseded_by'):
                turn.pop(key, None)
        restored = Session()
        restored.load(data)
        with access_scope(session.id):
            self.assertEqual(len(restored.prompt_turns()), 1)
            self.assertIn('não prova verificada', restored.done_log(skip_last=0))
        self.assertEqual(restored.context_block(0), '')
        self.assertEqual(restored.context_block(-1), '')

    def plan_store(self):
        store = learned.LearnedPlans(self.root / 'learned.json')
        task = 'pesquisa orçamento mensal no google'
        plan = {'subtasks': [{'agent': 'WEB', 'task': 'pesquisar orçamento mensal no google',
                             'params': {'query': 'orçamento mensal'}}]}
        for n in range(3):
            store._observe(task, plan, True, run_id=f'fixture-{n}')
        template, _ = learned.extract(task)
        return store, task, learned._key(template)

    def change_entry(self, store, key, **changes):
        data = json.loads(store.path.read_text(encoding='utf-8'))
        data['entries'][key].update(changes)
        store.path.write_text(json.dumps(data), encoding='utf-8')

    def test_promoted_plan_keeps_validation_and_cross_session_reuse(self):
        store, task, key = self.plan_store()
        for session in ('A', 'B', None):
            with access_scope(session):
                plan = store.plan_for(task)
                self.assertEqual(plan['fast_path'], 'aprendido')
                self.assertTrue(plan['validation']['approved'])
                self.assertNotIn('verified', plan)
                self.assertIn('ainda requer verificação', plan['analysis'])
        self.assertEqual(json.loads(store.path.read_text(encoding='utf-8'))['entries'][key]['status'], 'promoted')

    def test_learned_validity_and_supersession_before_filling_plan(self):
        store, task, key = self.plan_store()
        for changes in ({'valid_until': '2000-01-01'}, {'valid_until': []}, {'superseded_by': 'novo'}):
            original = store.path.read_text(encoding='utf-8')
            self.change_entry(store, key, **changes)
            with patch('core.learned_plans._fill', side_effect=AssertionError('não preencher inelegível')):
                self.assertIsNone(store.plan_for(task))
            self.assertEqual(store.entries(), [])
            store.path.write_text(original, encoding='utf-8')

    def test_learned_session_declaration_only_restricts(self):
        store, task, key = self.plan_store()
        self.change_entry(store, key, session_id='A')
        with access_scope('B', allow_personal=True):
            self.assertIsNone(store.plan_for(task))
        with access_scope('A'):
            self.assertIsNotNone(store.plan_for(task))

    def test_altered_learned_plan_signature_is_refused(self):
        store, task, key = self.plan_store()
        data = json.loads(store.path.read_text(encoding='utf-8'))
        data['entries'][key]['plan']['subtasks'][0]['params']['query'] = 'conteúdo alheio'
        store.path.write_text(json.dumps(data), encoding='utf-8')
        self.assertIsNone(store.plan_for(task))

    def test_learned_secrets_are_refused_without_silent_parameter_rewrite(self):
        store, task, key = self.plan_store()
        secret = 'sk-' + 't' * 24
        request = f'pesquisa {secret} no google'
        original = store.path.read_text(encoding='utf-8')
        self.assertIsNone(store.plan_for(request))
        self.assertEqual(store.path.read_text(encoding='utf-8'), original)
        data = json.loads(original)
        entry = data['entries'][key]
        entry['plan']['subtasks'][0]['task'] += ' ' + secret
        entry['signature'] = learned._signature(entry['plan'])
        entry['template'] += ' ' + secret
        store.path.write_text(json.dumps(data), encoding='utf-8')
        self.assertIsNone(store.plan_for(task))
        self.assertNotIn(secret, str(store.entries()))

    def test_declared_success_does_not_teach_learned_plan(self):
        store = learned.LearnedPlans(self.root / 'new.json')
        task = 'pesquisa orçamento mensal no google'
        plan = {'subtasks': [{'agent': 'WEB', 'task': task, 'params': {'query': 'orçamento mensal'}}]}
        for n in range(4):
            self.assertIsNone(store.observe_execution(task, plan, True, records=[{'success': True}], run_id=str(n)))
        self.assertIsNone(store.plan_for(task))

    def test_independently_verified_file_execution_still_teaches_and_replays(self):
        from core.automation_files import FileActions
        from core.run_context import RunContext
        store = learned.LearnedPlans(self.root / 'verified.json')
        path = self.root / 'origem.txt'
        path.write_text('conteúdo da fixture', encoding='utf-8')
        task = f'Leia o arquivo "{path}"'
        plan = {'subtasks': [{'agent': 'FILE', 'task': task, 'params': {'path': str(path)}}]}
        actions = FileActions()
        for n, expected in enumerate(('candidate', 'candidate', 'promoted')):
            run = RunContext(task, lambda: False, task_id=f'verified-{n}')
            schedule = run.make_schedule(plan['subtasks'], set())
            row = run.execute_step('FILE', 'read_file', {'path': str(path)}, actions._read_file,
                                   authorize_patch=lambda _: False, allow_directory=lambda _: False)
            self.assertTrue(row['verified'])
            self.assertEqual(row['evidence_level'], 3)
            run.evidence.append(row)
            schedule.finish(schedule.nodes[0], row['success'])
            self.assertEqual(store.observe_execution(task, plan, True, records=run.evidence,
                             run_id=run.task_id, run=run), expected)
        replay = store.plan_for(task)
        self.assertEqual(replay['fast_path'], 'aprendido')
        self.assertTrue(replay['validation']['approved'])
        self.assertNotIn('verified', replay)

    def science(self):
        self.root.mkdir(exist_ok=True)
        return ScientificMemory(SimpleNamespace(_need=lambda: self.root))

    def test_scientific_filter_precedes_search_limit_and_refutation(self):
        science = self.science()
        science.add({'agent': 'FILE', 'objective': 'destino vigente', 'result': 'refutada',
                     'hypothesis_fp': 'h', 'dataset_hash': 'd'})
        science.add({'agent': 'FILE', 'objective': 'destino vencido', 'result': 'rejeitada',
                     'valid_until': '2000-01-01', 'hypothesis_fp': 'h', 'dataset_hash': 'd'})
        science.add({'agent': 'FILE', 'objective': 'destino substituído', 'superseded_by': 'outro', 'result': 'refutada'})
        self.assertEqual(science.search('destino', limit=1)[0]['objective'], 'destino vigente')
        self.assertEqual(science.refuted('FILE', 'd', 'h')['result'], 'refutada')
        self.assertEqual(len(science.entries()), 3)  # auditoria não perde o histórico
        self.assertEqual(len(science.entries(for_prompt=True)), 1)
        self.assertEqual(science.search(limit=0), [])
        self.assertEqual(science.search(limit=-1), [])

    def test_scientific_session_binding_and_egress_do_not_change_raw_audit(self):
        science = self.science()
        secret = 'sk-' + 'u' * 24
        with access_scope('A'):
            science.add({'session_id': 'A', 'agent': 'FILE', 'objective': secret, 'result': 'refutada'})
            self.assertIn('[omitido]', str(science.search()))
        with access_scope('B', allow_personal=True):
            self.assertEqual(science.search(), [])
            with self.assertRaises(ValueError):
                science.add({'session_id': 'A'})
        self.assertIn(secret, str(science.entries()))
        self.assertNotIn(secret, str(science.entries(for_prompt=True)))

    def test_scientific_legacy_global_research_and_unproven_session(self):
        science = self.science()
        legacy = {'agent': 'FILE', 'result': 'refutada', 'dataset_hash': 'd', 'hypothesis_fp': 'h'}
        science.path.write_text(json.dumps(legacy) + '\n' + json.dumps({**legacy, 'session_id': 'A'}), encoding='utf-8')
        with access_scope('A'):
            self.assertEqual(len(science.search()), 1)
            self.assertIsNotNone(science.refuted('FILE', 'd', 'h'))

    def test_redirected_record_files_are_not_read(self):
        store, task, _ = self.plan_store()
        science = self.science()
        science.add({'objective': 'destino'})
        with patch('core.resumable_reads._plain_source', return_value=False), \
             patch.object(Path, 'open', side_effect=AssertionError('não abrir redirecionamento')):
            self.assertIsNone(store.plan_for(task))
            self.assertEqual(science.entries(for_prompt=True), [])


if __name__ == '__main__':
    unittest.main()
