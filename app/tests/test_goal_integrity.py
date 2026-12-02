"""Sondagens reproduzíveis do diagnóstico e critérios do pedido."""
import tempfile
import unittest
from pathlib import Path

from core.automation_files import FileActions
from core.goal import admit, assess
from core.run_context import RunContext
from core.task_schedule import Availability, TaskSchedule


def execute(run, agent, action, params, dispatch):
    record = run.execute_step(agent, action, params, dispatch, authorize_patch=lambda _: False,
                              allow_directory=lambda _: False)
    run.evidence.append(record)
    return record


class GoalIntegrityTests(unittest.TestCase):
    def test_browser_confirmation_is_not_independent(self):
        run = RunContext("Leia a página", lambda: False)
        row = execute(run, "WEB", "browser_read", {},
                      lambda _: {"success": True, "verified": True, "result": "trecho"})
        self.assertEqual((row["outcome"], row["evidence_level"], row["verified"]), ("observed", 2, False))
        self.assertFalse(assess(run, True).goal_verified)

    def test_read_fidelity_and_objective_are_distinct(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "documento.txt"
            args = {"path": str(path)}
            actions = FileActions()
            for length, expected in ((5000, "objective"), (5001, "partial")):
                with self.subTest(length=length):
                    path.write_text("a" * length, encoding="utf-8")
                    run = RunContext(f'Leia "{path}"', lambda: False, task_id="run")
                    plan = [{"agent": "FILE", "task": "ler"}]
                    schedule = run.make_schedule(plan, set())
                    row = execute(run, "FILE", "read_file", args, actions._read_file)
                    schedule.finish(schedule.nodes[0], row["success"])
                    result = assess(run, row["success"])
                    self.assertEqual(row["evidence_level"], 3)
                    self.assertEqual(result.outcome, expected)
                    self.assertEqual(admit(run.goal, plan, run), length == 5000)
                    self.assertFalse(admit(run.goal, [{**plan[0], "task": "outro"}], run))
                    row["result"] = "substituído"
                    self.assertFalse(admit(run.goal, plan, run))

    def test_join_context_only_expands_declared_references_once(self):
        from core.context_manager import ContextManager
        from core.plan_validator import validate_plan

        ctx = ContextManager()
        ctx._store.update({1: {"text": "literal {output_text_2}"}, 2: {"text": "segundo"}})
        sub = {"agent": "DATA", "task": "{output_text_1} / {output_text_2}",
               "depends_on": 1, "requires": [2]}
        self.assertEqual(ctx.prepare_subtask(sub, 3)["task"], "literal {output_text_2} / segundo")
        sub["task"] = "{output_text_3}"
        result = validate_plan("compare", {"subtasks": [{"agent": "FILE"}, {"agent": "FILE"}, sub]})
        self.assertTrue(any(v["policy"] == "POL-004" for v in result.violations))

    def test_planning_recovery_refuses_policy_failure_and_scope_change(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "target.txt"
            run = RunContext(f'Leia "{path}"', lambda: False)
            node, = run.make_schedule([{"agent": "FILE"}], set()).nodes
            self.assertIsNone(run.recover_pending_plan(node, "FILE", {"error": "negado"}))
            with patch("core.action_policy.authorize", return_value="negado"):
                self.assertIsNone(run.recover_pending_plan(node, "FILE", {"planning_failure": "decode"}))
            self.assertIsNone(run.recover_pending_plan(node, "CODE", {"planning_failure": "decode"}))

    def test_web_planning_recovery_requires_already_open_requested_url(self):
        url = "https://fixture.invalid/a"
        run = RunContext(f'Leia a página "{url}"', lambda: False)
        node, = run.make_schedule([{"agent": "WEB"}], set()).nodes
        plan = run.recover_pending_plan(node, "WEB", {"planning_failure": "decode"})
        step, = plan["steps"]
        seen = []
        def dispatch(params):
            seen.append(params["_expected_url"])
            return {"success": True, "verified": True, "result": "texto"}
        result = execute(run, "WEB", step["action"], step["params"], dispatch)
        self.assertEqual(seen, [url])
        self.assertEqual(result["evidence_level"], 2)
        self.assertFalse(result["verified"])

    def test_join_and_selective_invalidation(self):
        schedule = TaskSchedule([{}, {}, {"depends_on": 1, "requires": [2]}, {}], set())
        first, second, join, separate = schedule.nodes
        schedule.finish(first, True)
        self.assertEqual(schedule.availability(join), Availability.BLOCKED)
        schedule.finish(second, True)
        self.assertEqual(schedule.availability(join), Availability.READY)
        schedule.invalidate(first)
        self.assertEqual(schedule.availability(join), Availability.BLOCKED)
        self.assertEqual(schedule.availability(first), Availability.BLOCKED)
        self.assertEqual(schedule.availability(separate), Availability.READY)
        for dependencies in ([1, 1], [True], [3], [0]):
            with self.assertRaises(ValueError):
                TaskSchedule([{}, {}, {"requires": dependencies}], set())
