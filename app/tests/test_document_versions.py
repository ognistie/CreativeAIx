"""G7: versões de documento por continuação, ligadas ao artifact_id da conversa."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.document_artifact import build_document, load_manifest, resolve_artifact, revision_parent
from core.session import Session, Turn

MANIFEST = {"name": "resumo", "title": "Resumo", "blocks": [{"type": "paragraph", "text": "Primeira versão."}]}


def revised(text):
    return {**MANIFEST, "blocks": MANIFEST["blocks"] + [{"type": "paragraph", "text": text}]}


def record_of(result):
    return result["artifacts"]["documents"][0]


class VersionRegistryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def build(self, manifest, run, parent=None, session="conversa", fmt="docx"):
        return build_document(manifest, session=session, run=run, root=self.root, fmt=fmt, parent=parent)

    def test_versions_chain_to_the_first_document(self):
        first = record_of(self.build(MANIFEST, "run1"))
        second = record_of(self.build(revised("Conclusão."), "run2", first["artifact_id"]))
        third = record_of(self.build(revised("Conclusão revista."), "run3", second["artifact_id"]))
        self.assertEqual((first["version"], second["version"], third["version"]), (1, 2, 3))
        self.assertEqual(second["parent_id"], first["artifact_id"])
        self.assertEqual((second["lineage"], third["lineage"]), (first["artifact_id"], first["artifact_id"]))
        for record in (first, second, third):
            self.assertTrue(resolve_artifact(record["artifact_id"], "conversa", root=self.root).is_file())
        self.assertEqual(load_manifest(first["artifact_id"], "conversa", root=self.root)["blocks"], MANIFEST["blocks"])
        # A versão anterior continua intacta e acessível
        self.assertEqual(len(load_manifest(third["artifact_id"], "conversa", root=self.root)["blocks"]), 2)

    def test_retention_preserves_parent_of_a_published_revision(self):
        import os
        import time
        from core.document_artifact import cleanup
        first = record_of(self.build(MANIFEST, 'run1'))
        second = record_of(self.build(revised('Conclusão atual.'), 'run2', first['artifact_id']))
        parent = resolve_artifact(first['artifact_id'], 'conversa', root=self.root).parent
        old = time.time() - 40 * 86400
        os.utime(parent, (old, old))
        self.assertEqual(cleanup(self.root, retention_days=30)['expired'], 0)
        self.assertTrue(resolve_artifact(second['artifact_id'], 'conversa', root=self.root).is_file())

    def test_parent_from_other_session_or_tampered_is_refused(self):
        first = record_of(self.build(MANIFEST, "run1"))
        with self.assertRaises(ValueError):
            self.build(revised("x"), "run2", first["artifact_id"], session="outra")
        path = resolve_artifact(first["artifact_id"], "conversa", root=self.root)
        path.write_bytes(path.read_bytes() + b"alterado")
        with self.assertRaises(ValueError):
            self.build(revised("x"), "run3", first["artifact_id"])
        self.assertEqual(len(list((self.root / "conversa").glob("*/*/artifact.json"))), 1)

    def test_forged_version_record_is_rejected(self):
        first = record_of(self.build(MANIFEST, "run1"))
        record_path = resolve_artifact(first["artifact_id"], "conversa", root=self.root).parent / "artifact.json"
        record = json.loads(record_path.read_text(encoding="utf8"))
        record_path.write_text(json.dumps({**record, "version": 2}), encoding="utf8")    # versão sem pai
        with self.assertRaises(ValueError):
            resolve_artifact(first["artifact_id"], "conversa", root=self.root)


class RevisionRuleTests(unittest.TestCase):
    def session_with(self, *names):
        session = Session()
        for i, name in enumerate(names):
            turn = Turn(said="gere", resolved="gere", kind="new")
            turn.artifacts = {"documents": [{"artifact_id": f"{i:x}" * 32, "name": name}]}
            session.turns.append(turn)
        return session

    def test_follow_up_revision_picks_last_document_of_same_format(self):
        session = self.session_with("a.docx", "b.pdf", "c.docx")
        self.assertEqual(revision_parent("Ajuste o documento Word e acrescente a conclusão", session, "docx"),
                         "2" * 32)
        self.assertEqual(revision_parent("corrija o relatório PDF", session, "pdf"), "1" * 32)

    def test_new_request_or_missing_document_is_a_new_document(self):
        session = self.session_with("a.docx")
        self.assertIsNone(revision_parent("Gere um documento Word sobre vendas", session, "docx"))
        self.assertIsNone(revision_parent("ajuste o relatório PDF", session, "pdf"))
        self.assertIsNone(revision_parent("ajuste o documento", Session(), "docx"))


class ControllerRevisionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_controller_passes_previous_version_as_data_and_binds_parent(self):
        from core.context_manager import ContextManager
        from core.task_ledger import TaskLedger
        from tests.test_task_ledger import ControllerIntegration
        output = self.root / "managed"
        first = record_of(build_document(MANIFEST, session="fixture", run="run1", root=output, fmt="docx"))
        ledger = TaskLedger(self.root / "ledger")
        seeded = Session()
        turn = Turn(said="gere", resolved="gere", kind="new")
        turn.artifacts = {"documents": [first]}

        class SeededSession(Session):
            def reset(self):
                super().reset()
                self.turns.append(turn)

        harness = ControllerIntegration("test_conventional_requests_run_three_graphs_through_shared_coordinator")
        built = []

        def execute(action, params):
            result = build_document(params["manifest"], session="fixture", run=ledger.task_ids()[0], root=output,
                                    fmt=params["format"], parent=first["artifact_id"])
            built.append(record_of(result))
            return result
        with patch("core.document_artifact.artifact_root", return_value=output), \
                patch("core.session.Session", SeededSession):
            controller = harness.run_task([], ledger, goal="Ajuste o documento Word e acrescente a conclusão",
                                          domain="CODE", session_id="fixture",
                                          steps=[{"action": "create_document",
                                                  "params": {"manifest": revised("Conclusão."), "format": "docx"}}],
                                          execute_step=execute, context_factory=ContextManager)
        agent = controller.agents["CODE"]
        context = agent.plan.call_args.kwargs["context"]
        self.assertEqual(context["documento_anterior"]["blocks"], MANIFEST["blocks"])
        self.assertEqual(controller.engine.document_parent, first["artifact_id"])
        self.assertEqual(built[0]["version"], 2)
        entry = controller._after_turn.call_args.args[3]
        self.assertEqual(entry["document_parent"], first["artifact_id"])
        self.assertTrue(entry["success"], entry.get("error"))
        del seeded


if __name__ == "__main__":
    unittest.main()
