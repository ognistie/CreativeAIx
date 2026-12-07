"""Dependência de ambiente separada de defeito: pula com marca local, falha em CI, e o gate lista o que não provou."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import host_tools  # noqa: E402


class HostToolsTests(unittest.TestCase):
    def test_missing_tool_skips_locally_and_fails_in_strict_environment(self):
        clean = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS", "CREATIVE_AIX_REQUIRE_ENV")}
        with patch.dict(os.environ, clean, clear=True):
            with self.assertRaises(unittest.SkipTest) as skipped:
                host_tools.require("pwsh", None)
            self.assertTrue(str(skipped.exception).startswith(host_tools.ENVIRONMENT_MARK))
            self.assertEqual(host_tools.require("pwsh", "C:/pwsh.exe"), "C:/pwsh.exe")
        for flag in ({"CI": "true"}, {"GITHUB_ACTIONS": "true"}, {"CREATIVE_AIX_REQUIRE_ENV": "1"}):
            with self.subTest(flag=flag), patch.dict(os.environ, {**clean, **flag}, clear=True), \
                    self.assertRaises(RuntimeError):
                host_tools.require("pwsh", None)

    def test_old_powershell_is_not_accepted(self):
        host_tools.powershell7.cache_clear()
        self.addCleanup(host_tools.powershell7.cache_clear)
        run = lambda version: patch("core.host_tools.subprocess.run",
                                    return_value=type("R", (), {"stdout": version + "\n"})())
        with patch("core.host_tools.shutil.which", return_value="C:/pwsh.exe"):
            for version, ok in (("7.3.9", False), ("7.4.0", True), ("7.10.1", True), ("", False)):
                host_tools.powershell7.cache_clear()
                with self.subTest(version=version), run(version):
                    self.assertEqual(host_tools.powershell7() == "C:/pwsh.exe", ok)
        host_tools.powershell7.cache_clear()
        with patch("core.host_tools.shutil.which", return_value=None):
            self.assertIsNone(host_tools.powershell7())

    def test_gate_lists_environment_skips_and_not_ordinary_skips(self):
        from scripts.check_release import environment_skips
        log = ("setUpClass (test_x.A) ... skipped 'AMBIENTE AUSENTE: PowerShell 7.4+ (pwsh)'\n"
               "test_y (test_y.B.test_y) ... skipped 'sem Qt neste teste'\n"
               "test_z (test_z.C.test_z) ... ok\n")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "regressions.txt"
            path.write_text(log, encoding="utf-8")
            self.assertEqual(environment_skips(path), ["setUpClass (test_x.A): PowerShell 7.4+ (pwsh)"])
            self.assertEqual(environment_skips(Path(folder) / "faltando.txt"), [])


if __name__ == "__main__":
    unittest.main()
