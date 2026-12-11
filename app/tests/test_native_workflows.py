"""Contratos nativos qualificados a partir de efeitos reais em arquivos descartáveis."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from core.automation_files import FileActions
from core.learned_plans import LearnedPlans
from core.native_workflows import compile_request, replay_steps, TTL
from core.run_context import RunContext


class NativeWorkflowTests(TestCase):
    def setUp(self):
        # Caminho sem marcadores do sandbox; nunca opera em arquivo preexistente.
        self.temp = TemporaryDirectory(prefix='nativewf-', dir=Path.cwd())
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = LearnedPlans(self.root / 'learned.json')
        self.files = FileActions()

    def execution(self, task, identifier):
        request = compile_request(task)
        self.assertIsNotNone(request)
        steps = request['steps']
        plan = {'subtasks': [{'agent': 'FILE', 'task': task, 'original_task': task}]}
        run = RunContext(task, lambda: False, task_id=identifier)
        schedule = run.make_schedule(plan['subtasks'], set())
        for step in steps:
            handler = getattr(self.files, '_' + step['action'])
            row = run.execute_step('FILE', step['action'], step['params'], handler,
                                   authorize_patch=lambda _: False, allow_directory=lambda _: False,
                                   adaptive=False)
            run.evidence.append(row)
            self.assertTrue(row['verified'], row)
        schedule.finish(schedule.nodes[0], True)
        from core.goal import assess
        self.assertTrue(assess(run, True).goal_verified)
        return plan, run, steps

    def teach(self, kind):
        for index in range(3):
            source = self.root / f'source-{index}.txt'
            source.write_text('dados públicos sintéticos', encoding='utf-8')
            target = self.root / f'dest-{index}.txt'
            task = (f'Crie a pasta "{self.root / f"folder-{index}"}"' if kind == 'folder' else
                    f'Copie "{source}" para "{target}"')
            plan, run, steps = self.execution(task, f'{kind}-{index}')
            state = self.store.observe_workflow(task, plan, run, steps, success=True)
            self.assertEqual(state, ('candidate', 'verified', 'promoted')[index])
        return task, plan, run, steps

    def test_folder_and_copy_promote_and_execute_new_parameters_without_model(self):
        from desktop.controller import Controller
        for kind in ('folder', 'copy'):
            with self.subTest(kind=kind):
                self.teach(kind)
                source = self.root / 'unseen-source.txt'
                source.write_text('novo conteúdo sintético', encoding='utf-8')
                target = self.root / 'unseen-copy.txt'
                task = (f'Crie a pasta "{self.root / "unseen-folder"}"' if kind == 'folder' else
                        f'Copie "{source}" para "{target}"')
                workflow = self.store.workflow_for(task)
                self.assertIsNotNone(workflow)
                forbidden = Mock()
                forbidden.plan.side_effect = AssertionError('modelo não necessário')
                planned = Controller._agent_plan(forbidden, 'FILE', task, task, {}, None, workflow=workflow)
                forbidden.plan.assert_not_called()
                self.assertEqual(planned['steps'], compile_request(task)['steps'])
                self.execution(task, 'new-' + kind)
                if kind == 'copy':
                    self.assertEqual(source.read_bytes(), target.read_bytes())
        stored = self.store.path.read_text(encoding='utf-8')
        self.assertNotIn(str(self.root), stored)
        self.assertNotIn('dados públicos', stored)

    def test_sequence_has_dependencies_and_real_postconditions(self):
        for index in range(3):
            source = self.root / f'input-{index}.txt'
            source.write_text('abc', encoding='utf-8')
            folder = self.root / f'output-{index}'
            task = f'Crie a pasta "{folder}" e copie "{source}" para "{folder / "copy.txt"}"'
            plan, run, steps = self.execution(task, f'seq-{index}')
            self.assertEqual(self.store.observe_workflow(task, plan, run, steps, success=True),
                             ('candidate', 'verified', 'promoted')[index])
        workflow = self.store.workflow_for(task)
        self.assertEqual(len(workflow['steps']), 2)
        self.assertEqual(self.store.workflow_entries()[-1]['contract'], 'file-sequence-v1')

    def test_declared_success_wrong_step_or_modified_receipt_do_not_teach(self):
        task = f'Crie a pasta "{self.root / "created"}"'
        plan, run, steps = self.execution(task, 'once')
        self.assertIsNone(self.store.observe_workflow(task, plan, None, steps, success=True))
        self.assertIsNone(self.store.observe_workflow(task, plan, run, [], success=True))
        run.evidence[0]['result'] = 'resultado adulterado'
        self.assertIsNone(self.store.observe_workflow(task, plan, run, steps, success=True))

    def test_expiry_tampering_and_replay_failure_suspend(self):
        task, plan, run, steps = self.teach('folder')
        workflow = self.store.workflow_for(task)
        self.assertIsNotNone(replay_steps(workflow, task))
        bad = deepcopy(workflow)
        bad['steps'][0]['params']['path'] = str(self.root / 'wrong')
        self.assertIsNone(replay_steps(bad, task))
        with patch('core.native_workflows.time.time', return_value=workflow['expires_at'] + 1):
            self.assertIsNone(self.store.workflow_for(task))
        self.assertEqual(self.store.observe_workflow(task, plan, run, steps, success=False, replayed=True), 'blocked')
        self.assertIsNone(self.store.workflow_for(task))

    def test_delete_move_relative_network_and_commands_not_learnable(self):
        for task in ('Apague "C:\\x.txt"', 'Mova "C:\\a.txt" para "C:\\b.txt"',
                     'Crie a pasta "relative"', 'Crie a pasta "\\\\server\\x"',
                     'Execute powershell para copiar tudo'):
            self.assertIsNone(compile_request(task), task)
