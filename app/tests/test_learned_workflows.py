"""Workflows aprendidos com leitura real, recibos do host e modelo proibido."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from core.automation_files import FileActions
from core.learned_plans import LearnedPlans
from core.learned_workflows import MAX_AGE_SECONDS, environment_version, replay_steps
from core.run_context import RunContext


class LearnedWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = LearnedPlans(self.root / 'learned.json')
        self.first = self.root / 'primeiro.txt'
        self.second = self.root / 'segundo.txt'
        self.first.write_text('primeiro conteúdo privado', encoding='utf-8')
        self.second.write_text('segundo conteúdo privado', encoding='utf-8')

    def execution(self, path, run_id):
        task = f'Leia o arquivo "{path}"'
        plan = {'subtasks': [{'agent': 'FILE', 'task': task, 'original_task': task,
                              'params': {'path': str(path)}}]}
        steps = [{'action': 'read_file', 'params': {'path': str(path)}}]
        run = RunContext(task, lambda: False, task_id=run_id)
        schedule = run.make_schedule(plan['subtasks'], set())
        row = run.execute_step('FILE', 'read_file', steps[0]['params'], FileActions()._read_file,
                               authorize_patch=lambda _: False, allow_directory=lambda _: False,
                               adaptive=False)
        run.evidence.append(row)
        schedule.finish(schedule.nodes[0], row['success'])
        self.assertTrue(row['verified'])
        return task, plan, run, steps

    def teach(self):
        for index, source in enumerate((self.first, self.second, self.first)):
            task, plan, run, steps = self.execution(source, f'run-{index}')
            state = self.store.observe_workflow(task, plan, run, steps, success=True)
            self.assertEqual(state, ('candidate', 'verified', 'promoted')[index])
        return task

    def test_qualified_workflow_runs_through_controller_and_common_executor_without_model(self):
        from desktop.controller import Controller
        self.teach()
        task = f'Leia o arquivo "{self.second}"'
        workflow = self.store.workflow_for(task)
        self.assertIsNotNone(workflow)
        forbidden = Mock()
        forbidden.plan.side_effect = AssertionError('modelo chamado para workflow qualificado')
        planned = Controller._agent_plan(forbidden, 'FILE', task, task, {}, None, workflow=workflow)
        forbidden.plan.assert_not_called()
        from core.plan_validator import validate_plan, validate_steps
        plan = workflow['plan']
        self.assertTrue(validate_plan(task, plan).approved)
        self.assertTrue(validate_steps('FILE', plan['subtasks'][0], planned['steps'], task).approved)
        run = RunContext(task, lambda: False, task_id='replay')
        schedule = run.make_schedule(plan['subtasks'], set())
        step = planned['steps'][0]
        row = run.execute_step('FILE', step['action'], step['params'], FileActions()._read_file,
                               authorize_patch=lambda _: False, allow_directory=lambda _: False,
                               adaptive=False)
        run.evidence.append(row)
        schedule.finish(schedule.nodes[0], row['success'])
        self.assertEqual(row['result'], self.second.read_text(encoding='utf-8'))
        self.assertEqual(self.store.observe_workflow(task, plan, run, planned['steps'],
                         success=True, replayed=True), 'promoted')
        data = self.store.path.read_text(encoding='utf-8')
        self.assertNotIn(str(self.root), data)
        self.assertNotIn('conteúdo privado', data)

    def test_repeated_run_or_one_binding_cannot_promote(self):
        for index in range(4):
            task, plan, run, steps = self.execution(self.first, f'run-{index}')
            self.store.observe_workflow(task, plan, run, steps, success=True)
            self.assertIsNone(self.store.observe_workflow(task, plan, run, steps, success=True))
        self.assertIsNone(self.store.workflow_for(task))

    def test_full_controller_selects_and_records_the_workflow(self):
        from tests.test_task_ledger import ControllerIntegration
        from core.context_manager import ContextManager
        from core.task_ledger import TaskLedger
        self.teach()
        task = f'Leia o arquivo "{self.second}"'
        agent = Mock(spec=['plan'])
        agent.plan.side_effect = AssertionError('inferência proibida no replay')
        harness = ControllerIntegration()
        with patch('core.learned_plans.get_learned', return_value=self.store):
            controller = harness.run_task([], TaskLedger(self.root / 'ledger'), goal=task, domain='FILE',
                agents={'FILE': agent}, context_factory=ContextManager, learned=self.store,
                execute_step=lambda _action, params: FileActions()._read_file(params))
        agent.plan.assert_not_called()
        controller.maestro.analyze.assert_not_called()
        entry = controller._after_turn.call_args.args[3]
        self.assertTrue(entry['goal_verified'])
        self.assertEqual(entry['workflow_learning'], 'promoted')
        self.assertEqual(entry['workflow_id'], self.store.workflow_for(task)['id'])

    def test_declared_tampered_simulated_or_out_of_scope_success_cannot_teach(self):
        task, plan, run, steps = self.execution(self.first, 'run')
        run.dry_run = True
        self.assertIsNone(self.store.observe_workflow(task, plan, run, steps, success=True))
        run.dry_run = False
        for bad in ([], [{'action': 'delete_file', 'params': {'path': str(self.first)}}],
                    [{'action': 'read_file', 'params': {'path': str(self.second)}}]):
            self.assertIsNone(self.store.observe_workflow(task, plan, run, bad, success=True))
        run.evidence[0]['result'] = 'sucesso inventado'
        self.assertIsNone(self.store.observe_workflow(task, plan, run, steps, success=True))
        self.assertIsNone(self.store.workflow_for(task))

    def test_version_change_or_missing_sources_refuses_replay(self):
        task = self.teach()
        workflow = self.store.workflow_for(task)
        with patch('core.learned_workflows.environment_version', return_value='outra-versao'):
            self.assertIsNone(self.store.workflow_for(task))
            self.assertIsNone(replay_steps(workflow, task))
            self.assertEqual(self.store.workflow_entries()[0]['status'], 'deprecated')
        with patch('core.learned_workflows.Path.read_bytes', side_effect=OSError('ausente')):
            self.assertIsNone(environment_version())

    def test_failure_blocks_and_current_policy_can_refuse_promoted_workflow(self):
        task = self.teach()
        with patch('core.plan_validator.validate_steps', return_value=Mock(approved=False)):
            self.assertIsNone(self.store.workflow_for(task))
        task, plan, run, steps = self.execution(self.first, 'falha')
        self.assertEqual(self.store.observe_workflow(task, plan, run, steps,
                         success=False, replayed=True), 'blocked')
        self.assertIsNone(self.store.workflow_for(task))

    def test_inventory_forgetting_and_autopilot_switch(self):
        task = self.teach()
        inventory = self.store.workflow_entries()
        self.assertEqual((inventory[0]['status'], inventory[0]['runs'], inventory[0]['bindings']),
                         ('promoted', 3, 2))
        self.assertNotIn(str(self.root), str(inventory))
        with patch('core.learned_plans._enabled', return_value=False):
            self.assertIsNone(self.store.workflow_for(task))
        self.assertTrue(self.store.forget_workflow(inventory[0]['id']))
        self.assertFalse(self.store.forget_workflow(inventory[0]['id']))
        self.assertIsNone(self.store.workflow_for(task))

    def test_contract_tampering_and_foreign_goal_are_refused(self):
        task = self.teach()
        workflow = self.store.workflow_for(task)
        workflow['steps'][0]['params']['path'] = str(self.second)
        self.assertIsNone(replay_steps(workflow, task))
        self.assertIsNone(self.store.workflow_for('leia isso de novo'))
        self.assertIsNone(self.store.workflow_for(f'Copie "{self.first}" para "{self.second}"'))
        data = json.loads(self.store.path.read_text(encoding='utf-8'))
        next(iter(data['workflows'].values()))['graph'][0]['action'] = 'delete_file'
        self.store.path.write_text(json.dumps(data), encoding='utf-8')
        self.assertIsNone(self.store.workflow_for(task))

    def test_ttl_expires_without_renewal_by_query_or_duplicate_evidence(self):
        with patch('core.learned_workflows._now', return_value=1000):
            task = self.teach()
            workflow = self.store.workflow_for(task)
        before = self.store.path.read_bytes()
        with patch('core.learned_workflows._now', return_value=2000):
            self.assertIsNotNone(self.store.workflow_for(task))
            self.assertEqual(self.store.workflow_entries()[0]['status'], 'promoted')
            goal, plan, run, steps = self.execution(self.first, 'run-2')
            self.assertIsNone(self.store.observe_workflow(goal, plan, run, steps, success=True))
        self.assertEqual(self.store.path.read_bytes(), before)
        with patch('core.learned_workflows._now', return_value=1001 + MAX_AGE_SECONDS):
            self.assertIsNone(self.store.workflow_for(task))
            self.assertEqual(self.store.workflow_entries()[0]['status'], 'deprecated')
            self.assertIsNone(replay_steps(workflow, task))
            goal, plan, run, steps = self.execution(self.first, 'fresh-proof')
            self.assertEqual(self.store.observe_workflow(goal, plan, run, steps, success=True), 'candidate')
            self.assertIsNone(self.store.workflow_for(task))

    def test_future_invalid_metadata_or_clock_never_approves(self):
        with patch('core.learned_workflows._now', return_value=1000):
            task = self.teach()
            workflow = self.store.workflow_for(task)
        for now in (999, float('nan'), float('inf'), -1, True, 10 ** 1000):
            with self.subTest(now=str(now)), patch('core.learned_workflows._now', return_value=now):
                self.assertIsNone(self.store.workflow_for(task))
                self.assertIsNone(replay_steps(workflow, task))
                self.assertEqual(self.store.workflow_entries()[0]['status'], 'deprecated')
        original = json.loads(self.store.path.read_text(encoding='utf-8'))
        for timestamp in ('amanhã', float('nan'), True, None, 1001):
            data = json.loads(json.dumps(original))
            next(iter(data['workflows'].values()))['verified_at'] = timestamp
            self.store.path.write_text(json.dumps(data), encoding='utf-8')
            with self.subTest(timestamp=timestamp), patch('core.learned_workflows._now', return_value=1000):
                self.assertIsNone(self.store.workflow_for(task))
                self.assertEqual(self.store.workflow_entries()[0]['status'], 'deprecated')

    def test_inventory_and_selection_share_contract_and_counter_validation(self):
        task = self.teach()
        original = json.loads(self.store.path.read_text(encoding='utf-8'))
        for updates in ({'runs': ['a' * 64]}, {'bindings': ['b' * 64, 'b' * 64]},
                        {'runs': ['a' * 64] * 3}, {'bindings': ['z' * 64, 'c' * 64]},
                        {'parameters': {}}, {'contract': 'delete-file-v1'}, {'version': True},
                        {'template': 'conteúdo privado indevido'}, {'replays': True}, {'failures': -1}):
            data = json.loads(json.dumps(original))
            next(iter(data['workflows'].values())).update(updates)
            self.store.path.write_text(json.dumps(data), encoding='utf-8')
            with self.subTest(updates=updates):
                self.assertIsNone(self.store.workflow_for(task))
                self.assertEqual(self.store.workflow_entries(), [])


if __name__ == '__main__':
    unittest.main()
