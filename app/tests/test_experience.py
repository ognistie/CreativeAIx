"""Experiências exigem prova host e não persistem conteúdo dos arquivos."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from core.automation_files import FileActions
from core.brain import Brain
from core.experience import build_experience
from core.run_context import RunContext


class ExperienceTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "entrada.txt"
        self.source.write_text("CONTEUDO_PRIVADO_NAO_PERSISTIR", encoding="utf-8")
        self.task = f'Leia "{self.source}"'
        self.run = RunContext(self.task, lambda: False, task_id="run-1")
        subs = [{"agent": "FILE", "task": "Ler arquivo"}]
        schedule = self.run.make_schedule(subs, set())
        row = self.run.execute_step("FILE", "read_file", {"path": str(self.source)},
                                    FileActions()._read_file, authorize_patch=lambda _: False,
                                    allow_directory=lambda _: False)
        self.run.evidence.append(row)
        schedule.finish(schedule.nodes[0], row["success"])
        self.entry = {"id": "run-1", "session_id": "sessao-A", "task": self.task,
                      "started_at": "2026-12-10T10:00:00", "success": True,
                      "goal_verified": True, "evidence_level": 4, "subtasks": subs,
                      "metrics": {"api_calls": 0, "cost_usd": 0, "cost_known": True},
                      "duration_ms": 10}

    def test_real_file_receipt_proves_candidate_without_persisting_contents(self):
        item = build_experience(self.entry, self.run.evidence, run=self.run)
        self.assertTrue(item["objective_verified"])
        self.assertEqual(item["learning_state"], "CANDIDATE")
        self.assertFalse(item["executable"])
        self.assertEqual(item["usage"]["api_calls"], 0)
        self.assertEqual(len(item["evidence"][0]["receipt_sha256"]), 64)
        self.assertNotIn("CONTEUDO_PRIVADO_NAO_PERSISTIR", json.dumps(item))
        self.assertNotIn("params", item["evidence"][0])

    def test_historical_flags_copy_and_tampered_receipts_are_not_authority(self):
        self.assertFalse(build_experience(self.entry, self.run.evidence)["objective_verified"])
        copied = list(self.run.evidence)
        self.assertFalse(build_experience(self.entry, copied, run=self.run)["objective_verified"])
        self.run.evidence[0]["result"] = "resultado adulterado"
        item = build_experience(self.entry, self.run.evidence, run=self.run)
        self.assertFalse(item["receipt_integrity"])
        self.assertEqual(item["learning_state"], "OBSERVED")

    def test_changed_resource_failed_or_cancelled_run_never_teaches_success(self):
        self.source.write_text("alterado", encoding="utf-8")
        self.assertFalse(build_experience(self.entry, self.run.evidence, run=self.run)["objective_verified"])
        self.entry["success"] = False
        self.assertFalse(build_experience(self.entry, self.run.evidence, run=self.run)["objective_verified"])
        self.assertEqual(build_experience(self.entry, self.run.evidence)["usage"]["cost_usd"], 0)

    def test_unknown_usage_and_secrets_remain_unknown_and_masked(self):
        entry = {**self.entry, "task": "senha: segredo123", "metrics": {"cost_usd": 0}}
        item = build_experience(entry, self.run.evidence, run=self.run)
        self.assertIsNone(item["usage"]["cost_usd"])
        self.assertIsNone(item["usage"]["api_calls"])
        self.assertNotIn("segredo123", item["objective"])

    def test_note_filename_keywords_and_plan_never_persist_a_literal_password(self):
        base, personal = self.root / 'base', self.root / 'pessoal'
        base.mkdir()
        brain = Brain(str(base), str(personal))
        self.addCleanup(brain.store.close)
        entry = {**self.entry, 'task': 'Organize senha=segredo123', 'success': False}
        rel = brain.finish(None, entry, [])
        plan = brain.write_plan(entry['task'], {'subtasks': []})
        self.assertNotIn('segredo123', rel)
        self.assertNotIn('segredo123', plan)
        self.assertNotIn('segredo123', (personal / rel).read_text(encoding='utf-8'))
        self.assertNotIn('segredo123', (personal / plan).read_text(encoding='utf-8'))

    def test_brain_note_is_session_bound_and_distinguishes_operational_success(self):
        base, personal = self.root / "base", self.root / "pessoal"
        base.mkdir()
        brain = Brain(str(base), str(personal))
        self.addCleanup(brain.store.close)
        from core.memory_types import access_scope
        with access_scope('sessao-A'):
            rel = brain.finish(None, self.entry, self.run.evidence, run=self.run)
            self.assertIn('CANDIDATE', brain.store.read_memory(rel))
        with access_scope('sessao-B', allow_personal=True):
            self.assertEqual(brain.store.read_memory(rel), '')
        note = (personal / rel).read_text(encoding="utf-8")
        self.assertFalse((base / rel).exists())
        self.assertIn("objetivo_comprovado: true", note)
        self.assertIn('session_id: "sessao-A"', note)
        self.assertIn('"learning_state": "CANDIDATE"', note)
        self.assertNotIn("CONTEUDO_PRIVADO_NAO_PERSISTIR", note)
        other = {**self.entry, "id": "run-2", "started_at": "2026-12-11T10:00:00"}
        rel2 = brain.finish(None, other, [], run=None)
        self.assertNotEqual(rel, rel2)
        note2 = (personal / rel2).read_text(encoding="utf-8")
        self.assertIn("objetivo_comprovado: false", note2)
        self.assertIn("status: observado", note2)
        diary = (personal / '50 Diario/2026-12-11.md').read_text(encoding='utf-8')
        self.assertNotIn('✅', diary)
        self.assertIn('◦', diary)
        self.assertIsNone(Brain(str(base)).finish(None, self.entry, []))

