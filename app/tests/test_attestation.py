"""G9/G10: atestação offline encadeada e promoção/rollback do RSI como transação recuperável.

Chaves HMAC aqui são EFÊMERAS (os.urandom no próprio teste); nada é gravado fora de pastas temporárias.
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import attestation as att  # noqa: E402
from core.lab import Lab  # noqa: E402
from core.rsi import decide  # noqa: E402
from tests.test_lab import run_with_observed_fixture, sloppy_planner  # noqa: E402
from tests.test_rsi_lab import GOOD, by_instructions  # noqa: E402


class ChainTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="att-"))
        self.log = self.dir / "a.jsonl"
        self.key = os.urandom(32)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def fill(self, n=3, key=None):
        for i in range(n):
            att.append(self.log, "promocao", f"file-v{i}", {"execucao": f"r{i}", "n": i}, key=key)

    def rewrite(self, rows):
        self.log.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8")

    def test_valid_chain_and_head(self):
        self.fill(key=self.key)
        result = att.verify(self.log, key=self.key)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["registros"], 3)
        self.assertEqual(result["cabeca"], att.head(self.log))
        self.assertTrue(att.verify(self.log)["ok"])               # sem chave: ainda confere a cadeia

    def test_missing_empty_and_pending_chain_are_not_success(self):
        self.assertFalse(att.verify(self.log)['ok'])
        self.log.touch()
        self.assertFalse(att.verify(self.log)['ok'])
        att.begin(self.log, 'promocao', 'fixture')
        self.assertFalse(att.verify(self.log)['ok'])
        att.append(self.log, 'promocao', 'fixture', {'run': 'synthetic'})
        self.assertFalse(att.verify(self.log)['ok'])
        att.finish(self.log, 'promocao', 'fixture')
        self.assertTrue(att.verify(self.log)['ok'])

    def test_corrupt_chain_is_not_extended(self):
        self.fill()
        with self.log.open('a') as stream:
            stream.write('[]\n')
        before = self.log.read_bytes()
        self.assertFalse(att.verify(self.log)['ok'])
        with self.assertRaises(ValueError):
            att.append(self.log, 'rollback', 'fixture', {})
        self.assertEqual(self.log.read_bytes(), before)

    def test_edit_delete_reorder_and_truncate_are_detected(self):
        self.fill()
        rows = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]
        head = rows[-1]["hash"]
        edited = [dict(r) for r in rows]
        edited[1]["facts"] = {**edited[1]["facts"], "execucao": "outra"}
        self.rewrite(edited)
        self.assertIn("#1: conteúdo alterado", att.verify(self.log)["problemas"])
        self.rewrite([rows[0], rows[2]])
        self.assertFalse(att.verify(self.log)["ok"])
        self.rewrite([rows[1], rows[0], rows[2]])
        self.assertFalse(att.verify(self.log)["ok"])
        self.rewrite(rows[:2])                                     # remover o fim só aparece contra a cabeça anotada
        self.assertTrue(att.verify(self.log)["ok"])
        self.assertFalse(att.verify(self.log, expected_head=head)["ok"])

    def test_wrong_or_missing_key_fails(self):
        self.fill(key=self.key)
        self.assertFalse(att.verify(self.log, key=os.urandom(32))["ok"])
        att.append(self.log, "rollback", "x", {"n": 1})            # registro sem MAC no meio de uma cadeia com chave
        self.assertIn("#3: MAC inválido ou ausente", att.verify(self.log, key=self.key)["problemas"])

    def test_refuses_content_and_unknown_kinds(self):
        with self.assertRaises(ValueError):
            att.append(self.log, "promocao", "x", {"instrucoes": "a" * 500})
        with self.assertRaises(ValueError):
            att.append(self.log, "promocao", "x", {"lista": [1, 2]})
        with self.assertRaises(ValueError):
            att.append(self.log, "publicar_sozinho", "x", {})
        self.assertFalse(self.log.exists())


class RsiTransactionTests(unittest.TestCase):
    def setUp(self):
        from core.harness import Harness
        self.dir = Path(tempfile.mkdtemp(prefix="rsi-att-"))
        self.lab, self.h = Lab(self.dir), Harness(self.dir)
        self.base = self.lab.versions("FILE", self.h)[0]
        run_with_observed_fixture(self.lab, [self.base["id"]], sloppy_planner)
        self.candidate = self.lab.create_variant("FILE", self.base["id"], GOOD)["id"]
        run_with_observed_fixture(self.lab, [self.base["id"], self.candidate], by_instructions)
        # Esta suíte injeta falhas da transação; admissão criptográfica tem suíte própria.
        authority = mock.patch('core.independent_evaluation.promotion_attestation',
                               return_value={'sha256': 'f' * 64})
        authority.start()
        self.addCleanup(authority.stop)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def published(self):
        return next(v for v in self.lab.versions("FILE", self.h) if v.get("published"))["id"]

    def test_promotion_and_rollback_are_attested_without_content(self):
        decide(self.lab, self.h, self.candidate, "promover", "operador local")
        self.lab.rollback("FILE", self.h, expected=self.candidate)
        log = self.lab.folder / "attestations.jsonl"
        result = att.verify(log)
        self.assertTrue(result["ok"], result)
        rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["kind"] for r in rows], ["promocao", "rollback"])
        self.assertEqual(rows[0]["facts"]["anterior"], self.base["id"])
        self.assertEqual(rows[1]["facts"]["restaurada"], self.base["id"])
        text = log.read_text(encoding="utf-8")
        self.assertNotIn(GOOD, text)                                # instrução nunca vai para a atestação
        self.assertNotIn("operador local", text)                    # operador só como hash

    def test_audit_admission_failure_blocks_activation(self):
        with mock.patch('core.attestation.begin', side_effect=OSError('fixture persistence failure')):
            with self.assertRaises(OSError):
                decide(self.lab, self.h, self.candidate, 'promover', 'operador local')
        self.assertEqual(self.published(), self.base['id'])

    def test_final_audit_failure_is_visible_and_explicit_rollback_recovers(self):
        with mock.patch('core.attestation.append', side_effect=OSError('fixture final write failure')):
            with self.assertRaises(OSError):
                decide(self.lab, self.h, self.candidate, 'promover', 'operador local')
        self.assertEqual(self.published(), self.candidate)
        audit = self.lab.folder / 'attestations.jsonl'
        self.assertFalse(att.verify(audit)['ok'])
        self.assertTrue(att.pending_path(audit).exists())
        self.lab.rollback('FILE', self.h, expected=self.candidate)
        self.assertEqual(self.published(), self.base['id'])
        self.assertTrue(att.verify(audit)['ok'])
        self.assertFalse(att.pending_path(audit).exists())

    def test_crash_between_harness_and_version_index_recovers_from_harness(self):
        real_write = Lab._write

        def crash(lab, name, data):
            if name == "versions.json" and any(
                    v.get("published") and v["id"] == self.candidate for v in data.get("FILE", [])):
                raise OSError("queda simulada depois de gravar o Harness")
            return real_write(lab, name, data)

        with mock.patch.object(Lab, "_write", crash):
            with self.assertRaises(OSError):
                decide(self.lab, self.h, self.candidate, "promover", "operador local")
        # Harness já tem a instrução nova; o índice é reconciliado a partir dele na próxima leitura
        self.assertEqual(self.h.load()["agents"]["FILE"]["instructions"], GOOD)
        self.assertEqual(self.published(), self.candidate)
        restored = self.lab.rollback("FILE", self.h, expected=self.candidate)  # o caminho de volta foi gravado antes
        self.assertEqual(restored["id"], self.base["id"])
        self.assertTrue(att.verify(self.lab.folder / "attestations.jsonl")["ok"])


if __name__ == "__main__":
    unittest.main()
