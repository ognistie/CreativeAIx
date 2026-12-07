"""Distribuição RSA-PSS real em fixtures locais; chave privada existe só no processo assinante."""
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.release_slots import AuthenticatedDistribution, InstallError

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('distribution_sbom', ROOT / 'app/scripts/export_sbom.py')
sbom_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sbom_module)


class DistributionIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from core.host_tools import require_powershell7
        cls.pwsh = require_powershell7()          # prova RSA-PSS real; sem pwsh 7.4+ é dependência de ambiente
        code = """
$rsa = [Security.Cryptography.RSA]::Create(2048)
try {
    [Console]::WriteLine([Convert]::ToBase64String($rsa.ExportParameters($false).Modulus))
    while ($null -ne ($line = [Console]::ReadLine())) {
        $body = [Convert]::FromBase64String($line)
        [Console]::WriteLine([Convert]::ToBase64String($rsa.SignData($body,
            [Security.Cryptography.HashAlgorithmName]::SHA256, [Security.Cryptography.RSASignaturePadding]::Pss)))
    }
} finally { $rsa.Dispose() }
"""
        cls.signer = subprocess.Popen([cls.pwsh, '-NoProfile', '-NonInteractive', '-Command', code],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        cls.modulus = base64.b64decode(cls.signer.stdout.readline().strip(), validate=True)
        cls.pin = hashlib.sha256(cls.modulus).hexdigest()

    @classmethod
    def tearDownClass(cls):
        cls.signer.stdin.close()
        cls.signer.wait(timeout=15)
        cls.signer.stdout.close()
        cls.signer.stderr.close()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='distribution-fixture-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = self.root / 'store'
        self.manager = AuthenticatedDistribution(self.store, self.modulus, self.pin, powershell=self.pwsh)
        (self.store / 'data/prefs.json').write_text('{"voz":"fixture"}', encoding='utf-8')
        self.number = 0

    def sign(self, body):
        self.signer.stdin.write(base64.b64encode(body).decode() + '\n')
        self.signer.stdin.flush()
        return base64.b64decode(self.signer.stdout.readline().strip(), validate=True)

    def package(self, sequence=1, schema=0, *, health='pass', manifest_changes=None, extra=None, runtime=False):
        self.number += 1
        source = self.root / f'payload-{self.number}'
        source.mkdir()
        (source / 'main.py').write_text("""import json, os
from pathlib import Path
p = Path(os.environ['CREATIVE_AIX_DATA_DIR'])
(p / 'launched.json').write_text(json.dumps({'release': os.environ['CREATIVE_AIX_RELEASE_ID'],
    'secret_inherited': 'DISTRIBUTION_FIXTURE_SECRET' in os.environ}))
""", encoding='utf-8')
        (source / 'health.py').write_text('raise SystemExit(1)' if health == 'fail' else
                                         'import os\nfrom pathlib import Path\nassert Path(os.environ["CREATIVE_AIX_DATA_DIR"]).is_dir()\n', encoding='utf-8')
        if runtime:
            (source / 'core').mkdir()
            (source / 'core/__init__.py').write_text('', encoding='utf-8')
            for module in ('runtime_paths.py', 'task_ledger.py'):
                shutil.copy2(ROOT / 'app/core' / module, source / 'core' / module)
            with (source / 'main.py').open('a', encoding='utf-8') as stream:
                stream.write('''\nfrom core.runtime_paths import configure_managed_environment
configure_managed_environment()
from core.task_ledger import TaskLedger, ROOT
TaskLedger(ROOT).begin('signed-app-fixture', 'fixture de módulo real')
''')
        package = self.root / f'package-{self.number}'
        package.mkdir()
        bom = sbom_module.package_inventory(source)
        (package / 'sbom.json').write_text(json.dumps(bom), encoding='utf-8')
        with zipfile.ZipFile(package / 'release.zip', 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for path in source.rglob('*'):
                if path.is_file():
                    archive.write(path, path.relative_to(source).as_posix())
            archive.write(package / 'sbom.json', 'sbom.json')
            if extra:
                name, value = extra
                archive.writestr(name, value)
        migrations = [{'from': n, 'to': n + 1, 'operations': [
            {'op': 'json_set_default', 'path': 'prefs.json', 'key': f'campo{n+1}', 'value': 'novo'}]}
            for n in range(schema)]
        manifest = {'product': 'Creative AIx', 'schema': 2, 'sequence': sequence, 'version': f'{sequence}.0.0',
                    'sha256': hashlib.sha256((package / 'release.zip').read_bytes()).hexdigest(),
                    'sbom_sha256': hashlib.sha256((package / 'sbom.json').read_bytes()).hexdigest(),
                    'entrypoint': 'main.py', 'health': {'entrypoint': 'health.py', 'timeout_seconds': 5},
                    'data_contract': 'signed-managed-directory-v1', 'data_schema': schema, 'migrations': migrations}
        manifest.update(manifest_changes or {})
        self.resign(package, manifest)
        return package

    def resign(self, package, manifest):
        body = json.dumps(manifest, ensure_ascii=False, separators=(',', ':')).encode()
        (package / 'manifest.json').write_bytes(body)
        (package / 'manifest.sig').write_bytes(self.sign(body))

    def baseline(self):
        return self.manager.install(self.package())

    def read_data(self, state):
        return self.store / 'generations' / state['active']['generation']

    def fresh(self):
        return AuthenticatedDistribution(self.store, self.modulus, self.pin, powershell=self.pwsh)

    def test_real_signed_install_launch_upgrade_and_code_data_rollback(self):
        first = self.baseline()
        original = (self.read_data(first) / 'prefs.json').read_bytes()
        second = self.manager.install(self.package(2, 1))
        self.assertNotEqual(first['active']['release'], second['active']['release'])
        self.assertNotEqual(first['active']['generation'], second['active']['generation'])
        self.assertIn('campo1', json.loads((self.read_data(second) / 'prefs.json').read_text()))
        self.assertEqual((self.read_data(first) / 'prefs.json').read_bytes(), original)
        with mock.patch.dict(os.environ, {'DISTRIBUTION_FIXTURE_SECRET': 'nao-herdar'}):
            self.assertEqual(self.manager.launch(), 0)
        launched = json.loads((self.read_data(second) / 'launched.json').read_text())
        self.assertEqual(launched['release'], second['active']['release'])
        self.assertFalse(launched['secret_inherited'])
        restored = self.fresh().rollback()
        self.assertEqual(restored['active'], first['active'])
        self.assertEqual(restored['highest'], 2)
        self.assertEqual((self.read_data(restored) / 'prefs.json').read_bytes(), original)
        with self.assertRaises(InstallError):
            self.manager.install(self.package(2, 1))

    def test_launcher_and_installer_scripts_execute_the_authenticated_path(self):
        package = self.package()
        common = ['-Store', str(self.store), '-PythonExecutable', sys.executable,
                  '-PublicModulusBase64', base64.b64encode(self.modulus).decode(), '-TrustSha256', self.pin]
        install = subprocess.run([self.pwsh, '-NoProfile', '-NonInteractive', '-File', str(ROOT / 'scripts/install_release.ps1'),
                                  *common, '-PackageDirectory', str(package)], capture_output=True, text=True, timeout=60)
        self.assertEqual(install.returncode, 0, install.stderr)
        launch = subprocess.run([self.pwsh, '-NoProfile', '-NonInteractive', '-File', str(ROOT / 'scripts/launch_release.ps1'),
                                 *common], capture_output=True, text=True, timeout=60)
        self.assertEqual(launch.returncode, 0, launch.stderr)
        state = self.manager.status()
        self.assertTrue((self.read_data(state) / 'launched.json').is_file())
        # O launcher revalida o código que será realmente executado, além do ZIP assinado.
        code = self.store / 'releases' / state['active']['release'] / 'content/main.py'
        code.write_text('raise SystemExit(0)', encoding='utf-8')
        refused = subprocess.run([self.pwsh, '-NoProfile', '-NonInteractive', '-File', str(ROOT / 'scripts/launch_release.ps1'),
                                  *common], capture_output=True, text=True, timeout=60)
        self.assertNotEqual(refused.returncode, 0)

    def test_crashes_at_staging_backup_migration_and_switch_restore_pair(self):
        first = self.baseline()
        for sequence, phase in enumerate(('staged', 'backed_up', 'migrated', 'switched'), start=2):
            with self.subTest(phase=phase):
                with self.assertRaises(SystemExit):
                    self.manager.install(self.package(sequence, 1), crash_after=phase)
                with self.assertRaises(InstallError):
                    self.manager.launch()
                restored = self.fresh().recover()
                self.assertEqual(restored['active'], first['active'])
                self.assertEqual(restored['highest'], sequence)
                self.assertNotIn('campo1', json.loads((self.read_data(restored) / 'prefs.json').read_text()))
                self.assertEqual(self.fresh().recover(), restored)

    def test_health_failure_restores_previous_and_consumes_sequence(self):
        first = self.baseline()
        with self.assertRaisesRegex(InstallError, 'saúde'):
            self.manager.install(self.package(2, 1, health='fail'))
        self.assertEqual(self.manager.status()['active'], first['active'])
        self.assertEqual(self.manager.status()['highest'], 2)

    def test_failure_between_selector_write_and_journal_phase_recovers(self):
        first = self.baseline()
        original = self.manager._phase

        def crash(journal, phase):
            if phase == 'switched':
                raise SystemExit('queda após troca do seletor')
            return original(journal, phase)

        with mock.patch.object(self.manager, '_phase', side_effect=crash):
            with self.assertRaises(SystemExit):
                self.manager.install(self.package(2, 1))
        self.assertNotEqual(self.manager._current()['active'], first['active'])
        self.assertEqual(self.fresh().recover()['active'], first['active'])

    def test_corrupt_selector_and_journal_fail_closed(self):
        self.manager.selector.write_text('{quebrado', encoding='utf-8')
        with self.assertRaises(InstallError):
            self.manager.status()
        self.manager.selector.unlink()
        self.manager.journal.write_text('{quebrado', encoding='utf-8')
        with self.assertRaises(InstallError):
            self.manager.install(self.package())

    def test_unsigned_tampered_payload_sbom_and_wrong_pin_are_rejected(self):
        with self.assertRaises(InstallError):
            AuthenticatedDistribution(self.store, self.modulus, '0' * 64)
        for target in ('manifest.json', 'manifest.sig', 'release.zip', 'sbom.json'):
            with self.subTest(target=target):
                package = self.package()
                with (package / target).open('ab') as stream:
                    stream.write(b'alterado')
                with self.assertRaises(InstallError):
                    self.manager.install(package)
                self.assertIsNone(self.manager._current()['active'])

    def test_zip_traversal_extra_case_collision_and_link_are_refused(self):
        for name in ('../outside.json', 'extra.py', 'MAIN.py', 'CON.txt'):
            with self.subTest(name=name):
                with self.assertRaises(InstallError):
                    self.manager.install(self.package(self.number + 1, extra=(name, 'x')))
        self.assertFalse((self.root / 'outside.json').exists())
        member = zipfile.ZipInfo('link')
        member.create_system = 3
        member.external_attr = (stat.S_IFLNK | 0o777) << 16
        with self.assertRaises(InstallError):
            self.manager.install(self.package(self.number + 1, extra=(member, 'main.py')))

    def test_declarative_migration_cannot_execute_code_or_skip_versions(self):
        for migrations in ([{'from': 0, 'to': 1, 'operations': [{'op': 'run_command', 'command': 'anything'}]}],
                           [{'from': 0, 'to': 2, 'operations': []}], []):
            with self.assertRaises(InstallError):
                self.manager.install(self.package(1, 1, manifest_changes={'migrations': migrations}))
        self.assertFalse(self.manager.selector.exists())

    def test_migration_failure_keeps_original_bytes(self):
        first = self.baseline()
        package = self.package(2, 1, manifest_changes={'migrations': [{'from': 0, 'to': 1, 'operations': [
            {'op': 'json_rename_key', 'path': 'prefs.json', 'key': 'ausente', 'to': 'novo'}]}]})
        with self.assertRaisesRegex(InstallError, 'Renomeação'):
            self.manager.install(package)
        self.assertEqual(self.manager.status()['active'], first['active'])
        self.assertEqual((self.read_data(first) / 'prefs.json').read_text(), '{"voz":"fixture"}')

    def test_changed_backup_prevents_false_successful_rollback(self):
        first = self.baseline()
        second = self.manager.install(self.package(2, 1))
        (self.read_data(first) / 'prefs.json').write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(InstallError, 'Backup'):
            self.manager.rollback()
        self.assertEqual(self.manager._current(), second)

    def test_exclusive_lease_prevents_install_and_launch_during_execution(self):
        with self.manager._lease():
            with self.assertRaises(InstallError):
                self.fresh().status()
            with self.assertRaises(InstallError):
                self.fresh().launch()

    def test_hardlinked_data_and_missing_previous_generation_block_mutation(self):
        path = self.store / 'data/prefs.json'
        os.link(path, self.root / 'linked-prefs.json')
        with self.assertRaises(InstallError):
            self.manager.install(self.package())
        self.assertFalse(self.manager.selector.exists())

    def test_final_sbom_covers_bytes_and_does_not_claim_dependency_discovery(self):
        source = self.root / 'sbom-payload'
        source.mkdir()
        (source / 'app.py').write_bytes(b'print(1)')
        bom = sbom_module.package_inventory(source)
        self.assertEqual(bom['metadata']['lifecycles'], [{'phase': 'post-build'}])
        self.assertEqual(bom['components'][0]['hashes'][0]['content'], hashlib.sha256(b'print(1)').hexdigest())
        output = self.root / 'final-sbom.json'
        self.assertEqual(sbom_module.main([str(output), '--bundle', str(source)]), 0)
        with self.assertRaises(ValueError):
            sbom_module.main([str(source / 'sbom.json'), '--bundle', str(source)])
        (source / '.env').write_text('fixture-sem-segredo', encoding='utf-8')
        with self.assertRaises(ValueError):
            sbom_module.package_inventory(source)

    def test_existing_setup_and_launcher_run_signed_runtime_with_managed_ledger(self):
        package = self.package(runtime=True)
        common = ['-PythonExecutable', str(Path(sys.executable).resolve()), '-DistributionStore', str(self.store),
                  '-TrustSha256', self.pin, '-PublicModulusBase64', base64.b64encode(self.modulus).decode()]
        installed = subprocess.run([self.pwsh, '-NoProfile', '-NonInteractive', '-File', str(ROOT / 'scripts/setup.ps1'),
                                    '-SignedPackageDirectory', str(package), *common],
                                   capture_output=True, text=True, timeout=60)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        config = self.store / 'launch.json'
        self.assertTrue(config.is_file())
        result = subprocess.run([self.pwsh, '-NoProfile', '-NonInteractive', '-File',
                                 str(ROOT / 'scripts/launch_installed.ps1'), '-Configuration', str(config)],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = self.read_data(self.manager.status())
        self.assertTrue((data / 'memory/tasks/signed-app-fixture.jsonl').is_file())


if __name__ == '__main__':
    unittest.main()
