"""C6: tempo exclusivo por fase (fila, inferência, ferramenta, verificação, espera) no histórico e no ledger."""
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.phase_timing import PhaseClock, measure, scope, timed


def busy(ms):
    end = time.perf_counter() + ms / 1000
    while time.perf_counter() < end:
        pass


class PhaseClockTests(unittest.TestCase):
    def test_nested_phases_are_exclusive_and_sum_within_total(self):
        clock = PhaseClock(queued_at=time.perf_counter() - 0.05)
        with scope(clock):
            with measure("tool"):
                busy(15)
                with measure("inference"):
                    busy(30)
                with measure("verification"):
                    busy(10)
        snap = clock.snapshot()
        self.assertGreaterEqual(snap["inference"], 28)
        self.assertLess(snap["tool"], 28)                 # sem a inferência aninhada
        self.assertGreaterEqual(snap["tool"], 13)
        self.assertGreaterEqual(snap["queue"], 45)
        parts = sum(snap[k] for k in ("queue", "inference", "tool", "verification", "user_wait", "other"))
        self.assertLessEqual(abs(parts - snap["total"]), 5)
        self.assertEqual(snap["calls"]["inference"], 1)

    def test_outside_a_run_measuring_is_a_no_op(self):
        with measure("tool"):
            busy(1)
        self.assertEqual(timed("inference")(lambda: 7)(), 7)
        with self.assertRaises(ValueError):
            with scope(PhaseClock()), measure("rede"):
                pass


class ControllerPhaseTests(unittest.TestCase):
    def test_controller_records_phases_in_history_and_ledger(self):
        from core.task_ledger import TaskLedger
        from tests.test_task_ledger import ControllerIntegration
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ledger = TaskLedger(Path(tmp.name))
        harness = ControllerIntegration("test_conventional_requests_run_three_graphs_through_shared_coordinator")

        def execute(action, params):
            busy(20)                                      # ferramenta
            timed("inference")(busy)(25)                  # modelo chamado de dentro do passo (piloto/visão)
            return {"success": True}
        controller = harness.run_task([], ledger, steps=[{"action": "wait", "params": {}, "description": "p"}],
                                      execute_step=execute)
        entry = controller._after_turn.call_args.args[3]
        phases = entry["phases_ms"]
        self.assertGreaterEqual(phases["inference"], 23)
        self.assertGreaterEqual(phases["tool"], 18)
        self.assertLessEqual(phases["inference"] + phases["tool"], phases["total"])
        notes = [e for e in ledger.events(ledger.task_ids()[0]) if e.get("kind") == "phase_timing"]
        self.assertEqual(notes[0]["inference"], phases["inference"])


if __name__ == "__main__":
    unittest.main()
