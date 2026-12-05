"""G10: distribuição em slots A/B com chave EFÊMERA de fixture (os.urandom), em pastas temporárias."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import attestation  # noqa: E402
from core.release_slots import InstallError, Installer, build_manifest, sign, verify_bundle  # noqa: E402


def add_field(data: Path):
    rows = json.loads((data / "prefs.json").read_text(encoding="utf-8"))
    rows["tema"] = rows.get("tema", "escuro")
    (data / "prefs.json").write_text(json.dumps(rows), encoding="utf-8")


def broken(data: Path):
    (data / "prefs.json").write_text("{corrompido", encoding="utf-8")
    raise RuntimeError("migração quebrou")


class SlotTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="slots-"))
        self.key, self.attest_key = os.urandom(32), os.urandom(32)
        self.root = self.dir / "install"
        self.inst = Installer(self.root, self.key, attest_key=self.attest_key)
        (self.root / "data" / "prefs.json").write_text('{"voz": "ana"}', encoding="utf-8")
        self.sbom = self.dir / "sbom.json"
        self.sbom.write_text('{"bomFormat": "CycloneDX"}', encoding="utf-8")
        self.v1 = self.bundle("1.0.0", "um")
        m1 = build_manifest(self.v1, "1.0.0", 0, self.sbom)
        self.inst.install(self.v1, m1, sign(m1, self.key), sbom=self.sbom)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def bundle(self, version, text):
        folder = self.dir / ("pkg-" + version)
        (folder / "app").mkdir(parents=True)
        (folder / "app" / "main.py").write_text(f"VERSION = '{version}'  # {text}", encoding="utf-8")
        (folder / "ui.html").write_text("<html></html>", encoding="utf-8")
        return folder

    def v2(self):
        folder = self.bundle("2.0.0", "dois")
        manifest = build_manifest(folder, "2.0.0", 1, self.sbom)
        return folder, manifest, sign(manifest, self.key)

    def prefs(self):
        return (self.root / "data" / "prefs.json").read_text(encoding="utf-8")

    def test_upgrade_switches_slot_and_migrates(self):
        folder, manifest, sig = self.v2()
        to = self.inst.install(folder, manifest, sig, sbom=self.sbom, migrations={1: add_field},
                               health=lambda slot, data: (slot / "app" / "main.py").is_file())
        self.assertEqual((to["slot"], self.inst.current()["version"]), ("B", "2.0.0"))
        self.assertIn("tema", self.prefs())
        self.assertEqual(self.inst.data_schema(), 1)
        self.assertTrue(attestation.verify(self.root / "attestations.jsonl", key=self.attest_key)["ok"])

    def test_tampered_unsigned_or_unsafe_packages_are_refused_before_any_change(self):
        folder, manifest, sig = self.v2()
        (folder / "ui.html").write_text("<script>mal</script>", encoding="utf-8")
        with self.assertRaisesRegex(InstallError, "hash diferente"):
            self.inst.install(folder, manifest, sig, sbom=self.sbom, migrations={1: add_field})
        shutil.rmtree(self.dir / "pkg-2.0.0")
        folder, manifest, sig = self.v2()
        with self.assertRaisesRegex(InstallError, "assinatura"):
            self.inst.install(folder, manifest, sign(manifest, os.urandom(32)), sbom=self.sbom, migrations={1: add_field})
        (folder / "extra.dll").write_bytes(b"x")
        self.assertIn("arquivo fora do manifesto: extra.dll", verify_bundle(folder, manifest, sig, self.key, self.sbom))
        evil = {**manifest, "files": {**manifest["files"], "../fora.txt": "0" * 64}}
        self.assertTrue(any("inseguro" in p for p in verify_bundle(folder, evil, sign(evil, self.key), self.key,
                                                                    self.sbom)))
        other_sbom = self.dir / "outro.json"
        other_sbom.write_text("{}", encoding="utf-8")
        self.assertIn("SBOM não corresponde ao manifesto", verify_bundle(folder, manifest, sig, self.key, other_sbom))
        self.assertEqual(self.inst.current()["version"], "1.0.0")
        self.assertEqual(self.prefs(), '{"voz": "ana"}')

    def test_failed_migration_restores_data_and_slot(self):
        folder, manifest, sig = self.v2()
        with self.assertRaisesRegex(InstallError, "desfeita"):
            self.inst.install(folder, manifest, sig, sbom=self.sbom, migrations={1: broken})
        self.assertEqual(self.prefs(), '{"voz": "ana"}')
        self.assertEqual((self.inst.current()["slot"], self.inst.data_schema()), ("A", 0))

    def test_failed_health_check_rolls_back(self):
        folder, manifest, sig = self.v2()
        with self.assertRaisesRegex(InstallError, "saúde"):
            self.inst.install(folder, manifest, sig, sbom=self.sbom, migrations={1: add_field},
                              health=lambda slot, data: False)
        self.assertEqual(self.inst.current()["version"], "1.0.0")
        self.assertNotIn("tema", self.prefs())

    def test_crash_at_each_phase_is_recovered(self):
        for phase in ("backed_up", "migrated", "switched"):
            with self.subTest(phase=phase):
                folder, manifest, sig = self.v2()
                with self.assertRaises(SystemExit):
                    self.inst.install(folder, manifest, sig, sbom=self.sbom, migrations={1: add_field},
                                      crash_after=phase)
                with self.assertRaisesRegex(InstallError, "interrompida"):
                    self.inst.install(folder, manifest, sig, sbom=self.sbom, migrations={1: add_field})
                self.assertEqual(self.inst.recover(), "instalação interrompida desfeita")
                self.assertEqual((self.inst.current()["version"], self.prefs()), ("1.0.0", '{"voz": "ana"}'))
                self.assertEqual(self.inst.recover(), "nada a recuperar")
                shutil.rmtree(folder)

    def test_explicit_rollback_and_downgrade_rules(self):
        folder, manifest, sig = self.v2()
        self.inst.install(folder, manifest, sig, sbom=self.sbom, migrations={1: add_field})
        with self.assertRaisesRegex(InstallError, "anterior"):
            m1 = build_manifest(self.v1, "1.0.0", 0, self.sbom)
            self.inst.install(self.v1, m1, sign(m1, self.key), sbom=self.sbom)
        restored = self.inst.rollback()
        self.assertEqual((restored["slot"], restored["version"]), ("A", "1.0.0"))
        self.assertEqual(self.prefs(), '{"voz": "ana"}')
        with self.assertRaises(InstallError):
            self.inst.rollback()
        kinds = [json.loads(l)["kind"] for l in (self.root / "attestations.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(kinds, ["instalacao", "instalacao", "reversao_instalacao"])

    def test_missing_migration_and_newer_data_are_refused(self):
        folder, manifest, sig = self.v2()
        with self.assertRaisesRegex(InstallError, "Falta migração"):
            self.inst.install(folder, manifest, sig, sbom=self.sbom)
        (self.root / "data" / "schema.json").write_text('{"schema": 5}', encoding="utf-8")
        with self.assertRaisesRegex(InstallError, "mais novo"):
            self.inst.install(folder, manifest, sig, sbom=self.sbom, migrations={1: add_field})


if __name__ == "__main__":
    unittest.main()
