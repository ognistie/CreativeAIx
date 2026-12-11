import json
import os
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
from core.task_ledger import TaskLedger

ENV = {**os.environ, "PYTHONPATH": str(APP), "PYTHONIOENCODING": "utf-8"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = TaskLedger(Path(self.tmp.name))


class Recording(Base):
    def test_full_task_produces_every_required_field(self):
        ledger = self.ledger
        ledger.begin("t1", "abrir o bloco de notas", source="voz")
        ledger.plan("t1", ["abrir", "digitar"])
        ledger.step_started("t1", 1, "DESKTOP", "app_search", {"name": "x"}, "Abrir")
        ledger.step_finished("t1", 1, "app_search", {"success": True, "status": "succeeded", "verified": True, "result": "ok"})
        ledger.finish("t1", "completed", verified=True)
        task = ledger.load("t1")
        self.assertEqual((task["id"], task["state"], task["goal"]), ("t1", "completed", "abrir o bloco de notas"))
        self.assertEqual(task["steps_done"][0]["action"], "app_search")
        self.assertEqual(task["evidence"][0]["result"], "ok")
        self.assertFalse(task["verified"])
        self.assertEqual(task["steps_uncertain"], [])

    def test_failed_step_is_kept_apart_from_done(self):
        self.ledger.begin("t", "x")
        self.ledger.step_started("t", 1, "WEB", "open_url", {})
        self.ledger.step_finished("t", 1, "open_url", {"success": False, "result": "erro"})
        self.ledger.finish("t", "failed", error="erro")
        task = self.ledger.load("t")
        self.assertEqual(task["steps_done"], [])
        self.assertEqual(task["steps_failed"][0]["action"], "open_url")

    def test_parameter_values_never_reach_the_disk(self):
        self.ledger.begin("t", "x")
        self.ledger.step_started("t", 1, "DESKTOP", "type_text", {"text": "senha-secreta-123"}, "Digitar")
        raw = (Path(self.tmp.name) / "t.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("senha-secreta-123", raw)
        self.assertIn('"text"', raw)

    def test_step_is_on_disk_before_the_action_runs(self):
        self.ledger.begin("t", "x")
        self.ledger.step_started("t", 1, "DESKTOP", "hotkey", {})
        self.assertEqual(self.ledger.load("t")["steps_uncertain"][0]["action"], "hotkey")

    def test_results_are_bounded(self):
        self.ledger.begin("t", "x")
        self.ledger.step_started("t", 1, "WEB", "browser_read", {})
        self.ledger.step_finished("t", 1, "browser_read", {"success": True, "result": "y" * 5000})
        self.assertLessEqual(len(self.ledger.load("t")["evidence"][0]["result"]), 240)

    def test_interruptions_are_recorded_without_ending_the_task(self):
        self.ledger.begin("t", "x")
        self.ledger.note("t", "interruption", reason="pessoa falou por cima")
        task = self.ledger.load("t")
        self.assertEqual(task["state"], "running")
        self.assertEqual(task["interruptions"][0]["reason"], "pessoa falou por cima")

    def test_ledger_failure_never_breaks_the_task(self):
        blocker = Path(self.tmp.name) / "arquivo"
        blocker.write_text("x")
        broken = TaskLedger(blocker / "sub")
        broken.begin("t", "x")
        broken.step_started("t", 1, "WEB", "wait", {})
        broken.finish("t", "failed")
        self.assertEqual(broken.events("t"), [])

    def test_disabled_ledger_writes_nothing(self):
        off = TaskLedger(Path(self.tmp.name) / "off", enabled=False)
        off.begin("t", "x")
        self.assertFalse((Path(self.tmp.name) / "off").exists())
        self.assertEqual(off.recover(), [])

    def test_concurrent_writes_keep_every_event_whole(self):
        self.ledger.begin("t", "x")
        threads = [threading.Thread(target=lambda n=n: self.ledger.progress("t", 1, f"m{n}")) for n in range(30)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        events = self.ledger.events("t")
        self.assertEqual(len(events), 31)
        self.assertEqual(sorted(e["seq"] for e in events), list(range(1, 32)))


class Recovery(Base):
    def test_cut_last_line_does_not_lose_the_earlier_events(self):
        self.ledger.begin("t", "x")
        self.ledger.step_started("t", 1, "DESKTOP", "hotkey", {})
        with (Path(self.tmp.name) / "t.jsonl").open("a", encoding="utf-8") as stream:
            stream.write('{"seq": 3, "type": "step_fin')
        task = self.ledger.load("t")
        self.assertEqual(task["goal"], "x")
        self.assertEqual(task["steps_uncertain"][0]["action"], "hotkey")

    def test_dead_process_task_becomes_interrupted_with_uncertain_step(self):
        self.ledger.begin("t", "enviar relatorio")
        self.ledger.plan("t", ["abrir", "enviar", "fechar"])
        self.ledger.step_started("t", 1, "DESKTOP", "app_task", {"goal": "x"}, "Enviar")
        lines = (Path(self.tmp.name) / "t.jsonl").read_text(encoding="utf-8").splitlines()
        first = json.loads(lines[0])
        first["pid"] = 999999
        lines[0] = json.dumps(first)
        (Path(self.tmp.name) / "t.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        with patch("core.task_ledger._pid_alive", return_value=False):
            found = TaskLedger(Path(self.tmp.name)).recover()
        self.assertEqual(len(found), 1)
        task = found[0]
        self.assertEqual(task["state"], "interrupted")
        self.assertEqual(task["steps_uncertain"][0]["action"], "app_task")
        self.assertEqual(task["steps_pending"], ["enviar", "fechar"])
        self.assertTrue(task["interruptions"])

    def test_recovery_marks_once(self):
        self.ledger.begin("t", "x")
        with patch("core.task_ledger.os.getpid", return_value=1), patch("core.task_ledger._pid_alive", return_value=False):
            self.assertEqual(len(self.ledger.recover()), 1)
            self.assertEqual(self.ledger.recover(), [])

    def test_task_of_a_living_process_is_left_alone(self):
        self.ledger.begin("t", "x")
        with patch("core.task_ledger.os.getpid", return_value=1), patch("core.task_ledger._pid_alive", return_value=True):
            self.assertEqual(self.ledger.recover(), [])
        self.assertEqual(self.ledger.load("t")["state"], "running")

    def test_finished_tasks_are_not_touched(self):
        self.ledger.begin("t", "x")
        self.ledger.finish("t", "completed")
        self.assertEqual(self.ledger.recover(), [])

    def test_old_tasks_are_pruned(self):
        for n in range(5):
            self.ledger.begin(f"t{n}", "x")
            self.ledger.finish(f"t{n}", "completed")
            os.utime(Path(self.tmp.name) / f"t{n}.jsonl", (n + 1, n + 1))
        self.assertEqual(self.ledger.prune(keep=2), 3)
        self.assertEqual(self.ledger.task_ids(), ["t3", "t4"])

    def test_real_process_killed_mid_action_leaves_a_recoverable_task(self):
        # O caso real: o processo morre com o passo em andamento, e nada e repetido
        script = textwrap.dedent("""
            import sys, time
            from pathlib import Path
            from core.task_ledger import TaskLedger
            ledger = TaskLedger(Path(sys.argv[1]))
            ledger.begin('real', 'enviar mensagem')
            ledger.plan('real', ['abrir', 'enviar'])
            ledger.step_started('real', 1, 'DESKTOP', 'app_search', {}, 'abrir')
            ledger.step_finished('real', 1, 'app_search', {'success': True, 'verified': True, 'result': 'ok'})
            ledger.step_started('real', 2, 'DESKTOP', 'app_task', {'goal': 'x'}, 'enviar')
            print('pronto', flush=True)
            time.sleep(60)
        """)
        process = subprocess.Popen([sys.executable, "-c", script, self.tmp.name], stdout=subprocess.PIPE, text=True, env=ENV, cwd=APP)
        self.assertEqual(process.stdout.readline().strip(), "pronto")
        process.kill()
        process.wait(5)
        process.stdout.close()
        # O python.exe do venv e um lancador: o processo que grava morre um instante depois dele
        found, end = [], time.monotonic() + 8
        while not found and time.monotonic() < end:
            found = TaskLedger(Path(self.tmp.name)).recover()
            time.sleep(0.05)
        self.assertEqual([t["id"] for t in found], ["real"])
        task = found[0]
        self.assertEqual([s["action"] for s in task["steps_done"]], ["app_search"])
        self.assertEqual([s["action"] for s in task["steps_uncertain"]], ["app_task"])


class ControllerIntegration(unittest.TestCase):
    """O _run de verdade com agentes falsos: os eventos saem nos pontos certos, sem mudar a execucao."""

    def run_task(self, results, ledger, cancel_at=None, retryable=False, action="wait", *,
                 goal="fazer", domain="DESKTOP", steps=None, execute_step=None, agent_plan=None,
                 subtasks=None, agents=None, context_factory=None, session_id=None, config=None, voice=False,
                 learned=None):
        from desktop.controller import Controller
        from core.learned_plans import LearnedPlans
        # Casos negativos não podem herdar workflows ensinados por outro teste ou pelo perfil pessoal.
        learned = learned if learned is not None else LearnedPlans(ledger.root / 'learned-test.json')
        c = Controller.__new__(Controller)
        c.state = {"running": True}
        c._lock = threading.Lock()
        c._run_id = 1
        c._tls = threading.local()
        c._tls.voice = voice
        c._cancel_event = threading.Event()
        c._plan_gate = threading.Event()
        c._plan_ok, c._plan_token = False, ""
        c._voice_hints = {}
        c._start_watchdog = Mock()
        c._ai_client = Mock(metrics={})
        c._config = config or Mock(get=lambda key, default=None: default)
        c._brain = Mock(last_skills={}, write_plan=Mock(return_value=None), context_for=Mock(return_value=""))
        c.capture = Mock()
        c.memory = Mock()
        c.narrator = Mock()
        from core.session import Session
        c.session = Session()
        if session_id:
            c.session.id = session_id
        c.session.save = lambda *a, **k: None
        c._ContextManager = lambda: Mock(prepare_subtask=lambda s, i: s, extract=Mock(return_value={}), extract_from_results=Mock(return_value={}),
                                         after_subtask=Mock(), has_folder=False)
        if context_factory:
            c._ContextManager = context_factory
        action = "vision_click" if retryable else action
        agent = Mock(spec=["plan"])
        agent.plan.return_value = {"steps": steps if steps is not None else [
            {"action": action, "params": {"seconds": 0}, "description": f"passo {i}"}
            for i in range(len(results))]}
        if agent_plan is not None:
            agent.plan.return_value = agent_plan
        c.agents = agents or {domain: agent}
        c.maestro = Mock(analyze=Mock(return_value={"analysis": "a", "skills": [], "subtasks": subtasks or [
            {"agent": domain, "task": goal, "params": {}, "original_task": goal}]}))
        sequence = iter(results)

        def execute(a, p, dry_run=False):
            result = execute_step(a, p) if execute_step else next(sequence)
            if cancel_at == "during":
                c._cancel_event.set()
            record = {"action": a, "params": p, **result}
            c.engine.workspace[f"step_{len(c.engine.workspace) + 1}"] = record
            return record
        c.engine = Mock(execute=Mock(side_effect=execute), workspace={}, last_say="")
        c.engine.vision = Mock()
        c._after_turn = Mock()
        c._metrics_delta = lambda before, after: {}
        c._emit_usage = lambda: None
        with patch("core.learned_plans.get_learned", return_value=learned), \
                patch("core.task_ledger.get_ledger", return_value=ledger), patch("desktop.controller.history_store.append"), \
                patch("core.observer.observe", return_value=None), \
                patch("core.plan_validator.validate_steps", return_value=Mock(approved=True)), \
                patch("core.followup.resolve", return_value={"task": goal, "kind": "new", "target": None}), \
                patch("core.followup.from_hint", return_value=None), \
                patch("agents.maestro.vault_plan", return_value=None), patch("agents.maestro.continue_plan", return_value=None), \
                patch("core.user_settings.load", return_value={"plan_review": False}), patch("time.sleep"),                 patch("core.action_logger.log_action"):
            c._run(goal, False, False, 1)
        return c

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = TaskLedger(Path(self.tmp.name))

    def only_task(self):
        ids = self.ledger.task_ids()
        self.assertEqual(len(ids), 1)
        return self.ledger.load(ids[0])

    def test_conventional_requests_run_three_graphs_through_shared_coordinator(self):
        from core.artifact_builder import build_workbook
        from core.automation_files import FileActions
        from core.composed_runtime import execute_graph
        from core.context_manager import ContextManager
        from openpyxl import load_workbook

        root = Path(self.tmp.name)
        sources = [root / "primeira.txt", root / "segunda.txt"]
        sources[0].write_text("12", encoding="utf-8")
        sources[1].write_text("30", encoding="utf-8")
        file_agent, data_agent = Mock(spec=["plan"]), Mock(spec=["plan"])
        file_agent.plan.side_effect = lambda payload, **_: {"steps": [
            {"action": "read_file", "params": {"path": payload["params"]["path"]}}]}

        def plan_data(payload, **_):
            total = sum(map(int, payload["params"]["values"].split(",")))
            return {"steps": [{"action": "create_workbook", "params": {"manifest": {
                "name": "Soma", "sheets": [{"title": "Resultado", "rows": [["Total"], [total]]}]}}}]}

        data_agent.plan.side_effect = plan_data
        agents = {"FILE": file_agent, "DATA": data_agent}
        files = FileActions()
        def dispatch(action, params):
            if action == "read_file":
                return files._read_file(params)
            return build_workbook(params["manifest"], root=root)

        for count in (0, 1, 2):
            with self.subTest(predecessors=count):
                plan = [{"agent": "FILE", "task": "Ler a quantidade",
                         "params": {"path": str(source)}} for source in sources[:max(1, count)]]
                if count:
                    node = {"agent": "DATA", "task": "Somar quantidades", "depends_on": 1,
                            "params": {"values": ",".join(f"{{output_text_{i+1}}}" for i in range(count))}}
                    if count > 1:
                        node["requires"] = [2]
                    plan.append(node)
                ledger = TaskLedger(root / f"ledger-{count}")
                previous = set(root.glob("Soma-*/Soma.xlsx"))
                with patch("core.composed_runtime.execute_graph", wraps=execute_graph) as shared, \
                     patch("core.observer.observe", return_value=None):
                    self.run_task([], ledger, goal=f'Leia "{sources[0]}"' if not count else
                                  "Some os valores dos arquivos indicados e monte uma planilha",
                                  subtasks=plan, agents=agents, context_factory=ContextManager,
                                  execute_step=dispatch)
                shared.assert_called_once()
                task = ledger.load(ledger.task_ids()[0])
                self.assertEqual(task["state"], "completed", task.get("error"))
                self.assertTrue(task["verified"])
                self.assertEqual([row["node"] for row in task["steps_done"]], list(range(1, len(plan) + 1)))
                self.assertEqual(task["goal_verified"], count == 0)
                if count:
                    output_path, = set(root.glob("Soma-*/Soma.xlsx")) - previous
                    book = load_workbook(output_path, read_only=True)
                    try:
                        self.assertEqual(book.active["A2"].value, sum((12, 30)[:count]))
                    finally:
                        book.close()

    def test_chat_command_resumes_durable_read_under_same_session(self):
        from core.automation_files import FileActions

        base = Path(self.tmp.name).resolve()
        first, second = base / "a.txt", base / "b.txt"
        second.write_text("curto", encoding="utf-8")
        goal = f'Leia "{first}" e "{second}"'
        controller = self.run_task([], self.ledger, goal=goal, session_id="sessao-fixture")
        controller.maestro.analyze.assert_not_called()
        token, = [key for key in self.ledger.task_ids() if key.startswith("read-")]
        first.write_text("anterior", encoding="utf-8")
        calls = []
        original = FileActions._read_file

        def observed(engine, params):
            calls.append(params["path"])
            return original(engine, params)

        with patch.object(FileActions, "_read_file", observed):
            self.run_task([], TaskLedger(self.ledger.root), goal=f"/retomar-leitura {token} {goal}",
                          session_id="sessao-fixture")
        self.assertEqual(calls, [str(first)])
        finished = [e for key in self.ledger.task_ids() if not key.startswith("read-")
                    for e in self.ledger.events(key) if e["type"] == "finished"]
        self.assertEqual(sum(e.get("goal_verified") is True for e in finished), 1)

    def test_explicit_read_refuses_wrong_target_before_dispatch(self):
        source = Path(self.tmp.name) / "original.txt"
        other = source.with_name("errado.txt")
        source.write_text("original", encoding="utf-8")
        other.write_text("errado", encoding="utf-8")
        for index, step in enumerate((
            {"action": "read_file", "params": {"path": str(other)}},
            {"action": "list_files", "params": {"path": str(source.parent)}},
        )):
            ledger = TaskLedger(Path(self.tmp.name) / f"reject-{index}")
            controller = self.run_task([], ledger, goal=f'Leia "{source}"', domain="FILE", steps=[step])
            controller.engine.execute.assert_not_called()
            task = ledger.load(ledger.task_ids()[0])
            self.assertFalse(task["goal_verified"])
            self.assertIn("não cobre", task["error"])

    def test_original_incident_manifest_cannot_fulfil_pdf_goal(self):
        fixture = Path(__file__).parent / 'fixtures' / 'artifact_incident'
        manifest = {'name': 'relatorio', 'files': [{'path': p.name, 'content': p.read_text(encoding='utf8')}
                                                for p in sorted(fixture.glob('*.md'))]}
        from core.artifact_builder import build_project
        baseline = TaskLedger(Path(self.tmp.name) / 'baseline')
        with patch('core.document_artifact.requested_format', return_value=''), \
                patch('core.artifact_builder._default_root', return_value=Path(self.tmp.name).resolve() / 'old-output'):
            self.run_task([], baseline, goal='Gere um relatório PDF e entregue na conversa', domain='CODE',
                          steps=[{'action': 'create_project', 'params': {'manifest': manifest}}],
                          execute_step=lambda _, params: build_project(params['manifest'], root=Path(self.tmp.name).resolve() / 'old-output'))
        self.assertEqual(baseline.load(baseline.task_ids()[0])['state'], 'completed')
        self.assertFalse(list((Path(self.tmp.name) / 'old-output').rglob('*.pdf')))
        controller = self.run_task([], self.ledger, goal='Gere um relatório PDF e entregue na conversa',
                                   domain='CODE', steps=[{'action': 'create_project', 'params': {'manifest': manifest}}])
        controller.engine.execute.assert_not_called()
        task = self.only_task()
        self.assertEqual(task['state'], 'failed')
        self.assertFalse(task['goal_verified'])
        self.assertIn('formato solicitado', task['error'])

    def test_pdf_source_report_is_delivered_as_partial_with_real_registry(self):
        from core.source_report import build_source_report
        from core.document_artifact import resolve_artifact
        from core.context_manager import ContextManager
        root = Path(self.tmp.name).resolve()
        source = root / 'source'
        source.mkdir()
        (source / 'agent.py').write_text('def execute():\n    return 42\n', encoding='utf8')
        output = root / 'output'
        goal = f'Analise o código da pasta "{source}" e gere um PDF na conversa'
        def execute(action, params):
            return build_source_report(params['source'], session='fixture', run=self.ledger.task_ids()[0], root=output,
                                       request=goal)
        controller = self.run_task([], self.ledger, goal=goal, domain='CODE', session_id='fixture',
                                   steps=[{'action': 'create_source_report', 'params': {'source': str(source)}}],
                                   execute_step=execute, context_factory=ContextManager)
        entry = controller._after_turn.call_args.args[3]
        record, = entry['artifacts']['documents']
        path = resolve_artifact(record['artifact_id'], 'fixture', root=output)
        self.assertTrue(path.is_file())
        self.assertFalse(entry['success'])
        self.assertEqual(entry['outcome'], 'partial')
        self.assertIn('PDF', entry['artifact_delivery_error'])

    def test_docx_request_is_rendered_verified_and_delivered_through_controller(self):
        # Entrega A: pedido convencional de DOCX -> plano create_document(format=docx) -> arquivo real gerenciado
        # -> verificação em camadas -> cartão na conversa (registro por sessão), sem chamada a modelo
        from core.document_artifact import build_document, resolve_artifact
        from core.document_model import read_docx
        from core.context_manager import ContextManager
        output = Path(self.tmp.name).resolve() / 'managed'
        manifest = {'name': 'resumo', 'title': 'Resumo do projeto', 'toc': True,
                    'blocks': [{'type': 'heading', 'level': 1, 'text': 'Contexto'},
                               {'type': 'paragraph', 'text': 'O projeto tem dois módulos.'},
                               {'type': 'table', 'header': ['Módulo', 'Função'], 'rows': [['a.py', 'leitura']]}]}
        goal = 'Gere um documento Word com o resumo do projeto e entregue na conversa'

        def execute(action, params):
            return build_document(params['manifest'], session='fixture', run=self.ledger.task_ids()[0],
                                  root=output, fmt=params['format'])
        controller = self.run_task([], self.ledger, goal=goal, domain='CODE', session_id='fixture',
                                   steps=[{'action': 'create_document',
                                           'params': {'manifest': manifest, 'format': 'docx'}}],
                                   execute_step=execute, context_factory=ContextManager)
        entry = controller._after_turn.call_args.args[3]
        record, = entry['artifacts']['documents']
        path = resolve_artifact(record['artifact_id'], 'fixture', root=output)
        self.assertEqual(path.suffix, '.docx')
        self.assertIn('O projeto tem dois módulos.', read_docx(path))
        task = self.only_task()
        self.assertTrue(task['verified'], task.get('error'))
        with self.assertRaises(ValueError):
            resolve_artifact(record['artifact_id'], 'outra-sessao', root=output)

    def test_source_analysis_beyond_limit_is_delivered_as_partial_docx(self):
        # Entrega B, cenários 1/2/15: análise real de fontes pelo Controller, mais arquivos que o limite,
        # DOCX entregue e verificado, objetivo NÃO declarado integral
        from core.source_report import build_source_report
        from core.document_artifact import resolve_artifact
        from core.document_model import read_docx
        from core.context_manager import ContextManager
        root = Path(self.tmp.name).resolve()
        source = root / 'repo'
        source.mkdir()
        for i in range(6):
            (source / f'mod_{i}.py').write_text(f'"""Módulo {i}."""\ndef f{i}():\n    return {i}\n', encoding='utf8')
        output = root / 'output'
        goal = f'Analise o código da pasta "{source}" e gere um documento Word na conversa'

        def execute(action, params):
            with patch('core.source_analysis.MAX_FILES', 4):
                return build_source_report(params['source'], session='fixture', run=self.ledger.task_ids()[0],
                                           root=output, fmt=params['format'], request=goal)
        controller = self.run_task([], self.ledger, goal=goal, domain='CODE', session_id='fixture',
                                   steps=[{'action': 'create_source_report',
                                           'params': {'source': str(source), 'format': 'docx'}}],
                                   execute_step=execute, context_factory=ContextManager)
        entry = controller._after_turn.call_args.args[3]
        record, = entry['artifacts']['documents']
        path = resolve_artifact(record['artifact_id'], 'fixture', root=output)
        self.assertEqual(path.suffix, '.docx')
        self.assertIn('Cobertura PARCIAL', read_docx(path))
        self.assertFalse(entry['success'])
        self.assertEqual(entry['outcome'], 'partial')

    def test_missing_agent_reports_the_reason(self):
        controller = self.run_task([], self.ledger, goal='Gere um documento Word com o resumo', domain='DATA')
        controller.engine.execute.assert_not_called()
        self.assertIn('CODE', controller._after_turn.call_args.args[3]['error'])

    # Caracterização do execute_subtask antes da decomposição: plano vazio, contexto extraído e parada no passo falho.
    def test_empty_agent_plan_fails_with_the_reason_before_dispatch(self):
        controller = self.run_task([], self.ledger, agent_plan={"steps": [], "error": "sem caminho"})
        controller.engine.execute.assert_not_called()
        entry = controller._after_turn.call_args.args[3]
        self.assertIn("não montou o plano: sem caminho", entry["error"])

    def test_extracted_context_reaches_history_entry_and_turn_summary(self):
        extracted = {"folder": "C:/saida", "files": ["C:/saida/a.txt"], "url": "https://exemplo.test/",
                     "summary": "resumo do passo"}
        context = lambda: Mock(prepare_subtask=lambda s, i: s, extract=Mock(return_value=extracted),
                               extract_from_results=Mock(return_value={}), after_subtask=Mock(), has_folder=False)
        controller = self.run_task([{"success": True, "verified": True, "status": "succeeded", "result": "ok"}],
                                   self.ledger, context_factory=context)
        turn, entry = controller._after_turn.call_args.args[2:4]
        self.assertEqual(entry["artifacts"]["folder"], "C:/saida")
        self.assertEqual(entry["artifacts"]["files"], ["C:/saida/a.txt"])
        self.assertEqual(entry["artifacts"]["url"], "https://exemplo.test/")
        self.assertEqual(turn["summary"], "resumo do passo")

    def test_failed_step_stops_the_remaining_steps_of_the_node(self):
        controller = self.run_task([{"success": False, "status": "failed", "result": "falhou"},
                                    {"success": True, "verified": True, "result": "não deveria rodar"}], self.ledger)
        self.assertEqual(controller.engine.execute.call_count, 1)
        self.assertEqual(self.only_task()["state"], "failed")

    def test_history_entry_records_duration_and_failures_per_tool(self):
        controller = self.run_task([{"success": True, "verified": True, "result": "ok"},
                                    {"success": False, "status": "failed", "result": "falhou"}], self.ledger,
                                   steps=[{"action": "wait", "params": {"seconds": 0}},
                                          {"action": "open_app", "params": {"app": "notepad"}}])
        tools = controller._after_turn.call_args.args[3]["tools"]
        self.assertEqual({name: (row["calls"], row["failures"]) for name, row in tools.items()},
                         {"wait": (1, 0), "open_app": (1, 1)})
        self.assertTrue(all(row["ms"] >= 0 for row in tools.values()))

    def test_run_metrics_are_the_delta_per_model(self):
        from desktop.controller_telemetry import TelemetryMixin
        before = {"calls_by_model": {"sonnet": {"calls": 2, "in_tokens": 10, "out_tokens": 5, "cost_usd": 0.01, "ms": 300}}}
        after = {"calls_by_model": {"sonnet": {"calls": 3, "in_tokens": 25, "out_tokens": 9, "cost_usd": 0.015, "ms": 420},
                                    "haiku": {"calls": 1, "in_tokens": 4, "out_tokens": 2, "cost_usd": 0.0001, "ms": 50}}}
        self.assertEqual(TelemetryMixin._metrics_delta(before, after)["by_model"], {
            "sonnet": {"calls": 1, "in_tokens": 15, "out_tokens": 4, "cost_usd": 0.005, "ms": 120},
            "haiku": {"calls": 1, "in_tokens": 4, "out_tokens": 2, "cost_usd": 0.0001, "ms": 50}})

    def test_pdf_goal_refuses_docx_plan_before_dispatch(self):
        manifest = {'name': 'r', 'title': 'T', 'blocks': [{'type': 'paragraph', 'text': 'x'}]}
        controller = self.run_task([], self.ledger, goal='Gere um relatório PDF e entregue na conversa', domain='CODE',
                                   steps=[{'action': 'create_document', 'params': {'manifest': manifest, 'format': 'docx'}}])
        controller.engine.execute.assert_not_called()
        self.assertIn('formato solicitado', self.only_task()['error'])

    def test_successful_task_is_recorded_from_start_to_end(self):
        self.run_task([{"success": True, "verified": True, "status": "succeeded", "result": "ok"}],
                      self.ledger, action="vision_verify")
        task = self.only_task()
        self.assertEqual((task["state"], task["goal"]), ("completed", "fazer"))
        self.assertEqual(len(task["steps_done"]), 1)
        self.assertFalse(task["verified"])

    def test_confirmed_web_step_stays_observed_in_ledger(self):
        with patch("core.observer.observe", return_value=None):
            self.run_task([{"success": True, "verified": True, "result": "trecho"}],
                          self.ledger, domain="WEB", action="browser_read")
        task = self.only_task()
        self.assertEqual((task["state"], task["outcome"], task["evidence_level"]), ("completed", "observed", 2))
        self.assertFalse(task["verified"])

    def test_partial_document_preserves_evidence_without_uncertain_effect(self):
        from core.automation_files import FileActions

        path = Path(self.tmp.name) / "texto.txt"
        path.write_text("a" * 5001, encoding="utf-8")
        steps = [{"action": "read_file", "params": {"path": str(path)}, "description": "ler"}]
        self.run_task([], self.ledger, goal=f'Leia "{path}"', domain="FILE", steps=steps,
                      execute_step=lambda _, params: FileActions()._read_file(params))
        task = self.only_task()
        self.assertEqual((task["state"], task["outcome"]), ("failed", "partial"))
        self.assertFalse(task["verified"])
        self.assertFalse(task["steps_failed"][0]["complete"])
        self.assertEqual(task["steps_failed"][0]["evidence_level"], 3)
        self.assertEqual(task["steps_uncertain"], [])

    def test_decode_failure_recovers_exact_read_through_controller(self):
        from core.automation_files import FileActions

        path = Path(self.tmp.name) / "objetivo.txt"
        path.write_text("leitura verificável", encoding="utf-8")
        request = f'Leia "{path}"'
        bad_plan = {"steps": [], "error": "JSON inválido", "planning_failure": "decode"}
        self.run_task([], self.ledger, goal=request, domain="FILE", agent_plan=bad_plan,
                      execute_step=lambda _, params: FileActions()._read_file(params))
        task = self.only_task()
        self.assertTrue(task["goal_verified"])
        self.assertEqual((task["state"], task["outcome"]), ("completed", "objective"))
        events = self.ledger.events(task["id"])
        self.assertEqual(sum(event.get("kind") == "planning_recovery" for event in events), 1)

    def test_semantic_replanning_uses_same_agent_before_effect(self):
        agent = Mock(spec=["plan"])
        agent.plan.side_effect = [
            {"steps": [], "planning_failure": "decode", "error": "formato inválido"},
            {"steps": [{"action": "wait", "params": {"seconds": 0}, "description": "aguardar"}]}]
        self.run_task([{"success": True, "result": "ok"}], self.ledger,
                      goal="aguarde", domain="CODE", agents={"CODE": agent})
        self.assertEqual(agent.plan.call_count, 2)
        first, second = agent.plan.call_args_list
        self.assertEqual(first.args[0], second.args[0])
        self.assertFalse(second.kwargs["context"]["planning_observation"]["effect_started"])
        events = self.ledger.events(self.only_task()["id"])
        self.assertEqual(sum(e.get("kind") == "planning_recovery" for e in events), 1)

    def test_pending_subtask_replacement_preserves_original_request(self):
        from core.run_context import RunContext
        initialize = RunContext.__post_init__
        proposed = Mock(return_value={"node": 1, "task": "aguarde um instante"})
        def configure(run):
            initialize(run)
            run.pending_replanner = proposed
        agent = Mock(spec=["plan"])
        agent.plan.side_effect = [
            {"steps": [], "planning_failure": "decode"},
            {"steps": [{"action": "wait", "params": {"seconds": 0}, "description": "aguardar"}]}]
        with patch.object(RunContext, "__post_init__", configure):
            self.run_task([{"success": True, "result": "ok"}], self.ledger,
                          goal="aguarde", domain="CODE", agents={"CODE": agent})
        proposed.assert_called_once_with(1, "aguarde")
        payload = agent.plan.call_args.args[0]
        self.assertEqual(payload["task"], "aguarde um instante")
        self.assertEqual(payload["original_task"], "aguarde")

    def test_wait_only_is_completed_without_outcome_evidence(self):
        self.run_task([{"success": True, "verified": True, "status": "succeeded", "result": "ok"}], self.ledger)
        task = self.only_task()
        self.assertEqual(task["state"], "completed")
        self.assertFalse(task["verified"])

    def test_controller_preserves_finished_step_and_records_alternative_copy(self):
        from core.automation_files import FileActions
        root = Path(self.tmp.name)
        (root / "recebidos").mkdir()
        (root / "recebidos" / "relatorio.txt").write_text("conteúdo", encoding="utf-8")
        dest = root / "saida" / "copia.txt"
        actions = FileActions()
        steps = [
            {"action": "create_folder", "params": {"path": str(dest.parent)}, "description": "preparar"},
            {"action": "copy_file", "params": {"source": str(root / "relatorio.txt"), "destination": str(dest)},
             "description": "copiar"},
        ]
        with patch("core.action_policy.authorize", return_value=""):
            self.run_task([], self.ledger, goal=f"Copie relatorio.txt dentro de {root}", domain="FILE", steps=steps,
                          execute_step=lambda name, params: getattr(actions, f"_{name}")(params))
        task = self.only_task()
        self.assertTrue(task["verified"])
        self.assertEqual(dest.read_text(encoding="utf-8"), "conteúdo")
        self.assertEqual([row["action"] for row in task["steps_done"]], ["create_folder", "copy_file"])
        transitions = [e for e in self.ledger.events(task["id"]) if e.get("kind") == "replan"]
        self.assertEqual([row["step"] for row in transitions], [2])

    def test_voice_runs_the_same_runtime_permissions_and_context_as_text(self):
        """Item 09: o mesmo pedido falado e digitado passa pelo mesmo _run, agente, escopo e política;
        só a origem registrada e o canal da confirmação mudam (a confirmação continua exigida)."""
        from core.action_policy import authorize
        from core.automation_files import FileActions
        root = Path(self.tmp.name)
        seen = {}
        for voice in (False, True):
            target = root / ("voz" if voice else "texto") / "nova"
            goal = f'Crie a pasta "{target}"'
            ledger = TaskLedger(root / ("ledger-voz" if voice else "ledger-texto"))
            agent = Mock(spec=["plan"])
            agent.plan.return_value = {"steps": [{"action": "create_folder", "params": {"path": str(target)}}]}
            c = self.run_task([], ledger, goal=goal, domain="FILE", agents={"FILE": agent}, voice=voice,
                              execute_step=lambda name, params: getattr(FileActions(), f"_{name}")(params))
            task = ledger.load(ledger.task_ids()[0])
            payload = {k: v for k, v in agent.plan.call_args.args[0].items()}
            c._wait_effect = Mock(return_value=False)
            c.engine.confirm_effect("Confirmar?")
            seen[voice] = {
                "agent": c.engine.current_agent, "authorized": c.engine.authorized_task.replace(str(target), "<alvo>"),
                "session": c.engine.effect_session == c.session.id, "scope": c.engine.effect_scope == task["id"],
                "payload": {k: (v.replace(str(target), "<alvo>") if isinstance(v, str) else v) for k, v in payload.items()},
                "verdicts": [bool(authorize(c.engine.current_agent, c.engine.authorized_task, action, params))
                             for action, params in (("create_folder", {"path": str(target)}),
                                                    ("run_command", {"command": "dir"}),
                                                    ("delete_file", {"path": str(target)}))],
                "done": [row["action"] for row in task["steps_done"]], "created": target.is_dir(),
                "confirm": c._wait_effect.call_args.args, "source": task.get("source")}
        text, spoken = seen[False], seen[True]
        self.assertEqual(text["confirm"], ("Confirmar?", False))
        self.assertEqual(spoken["confirm"], ("Confirmar?", True))
        self.assertEqual((text["source"], spoken["source"]), ("texto", "voz"))
        for row in (text, spoken):
            del row["confirm"], row["source"]
        self.assertEqual(text, spoken)
        self.assertEqual(text["done"], ["create_folder"])
        self.assertTrue(text["created"] and text["session"] and text["scope"])
        # authorize devolve '' quando permite: criar a pasta pedida passa; shell e exclusão negados nos dois canais
        self.assertEqual(text["verdicts"], [False, True, True])

    def test_internal_failure_reaches_the_screen_as_a_sentence_without_traceback(self):
        """Item 15: exceção interna não vai crua (nome da classe, caminhos, traceback) para a interface."""
        from desktop.controller import Controller, user_error
        self.assertEqual(user_error(ValueError("Informe a pasta.")), "Informe a pasta.")
        for raw in (KeyError("subtasks"), FileNotFoundError(2, "x"), ValueError(""), RuntimeError("a\nTraceback")):
            self.assertNotIn(type(raw).__name__, user_error(raw))
            self.assertTrue(user_error(raw).startswith("Algo deu errado"))
        agent = Mock(spec=["plan"])
        agent.plan.side_effect = KeyError("steps")
        with patch.object(Controller, "_emit") as emit:
            self.run_task([], self.ledger, domain="FILE", agents={"FILE": agent})
        errors = [call.args[1] for call in emit.call_args_list if call.args[0] == "error"]
        self.assertTrue(errors)
        for payload in errors:
            self.assertEqual(set(payload), {"msg"})
            self.assertNotIn("KeyError", payload["msg"])
            self.assertNotIn("Traceback", payload["msg"])

    def test_unverified_success_stays_visible_as_unverified(self):
        self.run_task([{"success": True, "verified": False, "status": "succeeded", "result": "ok"}], self.ledger)
        task = self.only_task()
        self.assertEqual(task["state"], "completed")
        self.assertFalse(task["verified"])

    def test_failed_step_ends_as_failed_with_the_reason(self):
        self.run_task([{"success": False, "status": "failed", "result": "❌ sem janela"}], self.ledger)
        task = self.only_task()
        self.assertEqual(task["state"], "failed")
        self.assertEqual(len(task["steps_failed"]), 1)

    def test_cancelled_task_is_recorded_as_cancelled(self):
        self.run_task([{"success": True, "verified": True, "status": "succeeded", "result": "ok"},
                       {"success": True, "verified": True, "status": "succeeded", "result": "ok"}], self.ledger, cancel_at="during")
        self.assertEqual(self.only_task()["state"], "cancelled")

    def test_automatic_retry_is_visible(self):
        self.run_task([{"success": False, "status": "failed", "effect_started": False, "result": "❌ nao achei"},
                       {"success": True, "verified": False, "status": "succeeded", "result": "ok"}], self.ledger, retryable=True)
        kinds = [e["type"] for e in self.ledger.events(self.ledger.task_ids()[0])]
        self.assertIn("step_retry", kinds)

    def test_history_entry_points_to_the_same_task(self):
        with patch("desktop.controller.history_store.new_execution", wraps=__import__("desktop.history_store", fromlist=["x"]).new_execution) as new:
            self.run_task([{"success": True, "verified": True, "status": "succeeded", "result": "ok"}], self.ledger)
        self.assertTrue(new.called)
        self.assertEqual(self.ledger.load(self.ledger.task_ids()[0])["id"], self.ledger.task_ids()[0])

    def test_broken_ledger_does_not_change_the_result(self):
        class Broken(TaskLedger):
            def _write(self, task_id, event):
                raise RuntimeError("disco cheio")
        c = self.run_task([{"success": True, "verified": True, "status": "succeeded", "result": "ok"}], Broken(Path(self.tmp.name)))
        c.engine.execute.assert_called_once()
        c._after_turn.assert_called_once()


if __name__ == "__main__":
    unittest.main()
