"""Reversão precisa corresponder aos hashes anteriores, fora do handler."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from core.project_versions import apply_edit, revert_last
from core.run_context import RunContext


class RevertVerificationTests(unittest.TestCase):
    def run_revert(self, folder, handler):
        run = RunContext(f'Desfaça a última edição em "{folder}"', lambda: False)
        return run.execute_step('CODE', 'revert_project', {'folder': str(folder)}, handler,
                                authorize_patch=lambda _: False, allow_directory=lambda _: False)

    def test_reopens_previous_content_and_checks_created_file_absence(self):
        with TemporaryDirectory() as root:
            folder = Path(root)
            (folder / 'a.txt').write_text('antes', encoding='utf-8')
            result = apply_edit(str(folder), [{'path': 'a.txt', 'content': 'depois'}, {'path': 'b.txt', 'content': 'novo'}])
            self.assertTrue(result['ok'])
            def handler(params):
                reverted = revert_last(params['folder'])
                return {'success': reverted['ok'], 'verified': reverted['ok']}
            result = self.run_revert(folder, handler)
            self.assertTrue(result['verified'])
            self.assertEqual(result['evidence_level'], 3)
            self.assertEqual((folder / 'a.txt').read_text(encoding='utf-8'), 'antes')
            self.assertFalse((folder / 'b.txt').exists())

    def test_handler_cannot_claim_revert_without_restoring_files(self):
        with TemporaryDirectory() as root:
            folder = Path(root)
            (folder / 'a.txt').write_text('antes', encoding='utf-8')
            self.assertTrue(apply_edit(str(folder), [{'path': 'a.txt', 'content': 'depois'}])['ok'])
            result = self.run_revert(folder, lambda _: {'success': True, 'verified': True})
            self.assertTrue(result['false_success'])

    def test_real_legacy_handler_is_verified_by_host_contract(self):
        from core.automation_files import FileActions
        with TemporaryDirectory() as root:
            folder = Path(root)
            (folder / 'a.txt').write_text('antes', encoding='utf-8')
            self.assertTrue(apply_edit(str(folder), [{'path': 'a.txt', 'content': 'depois'}])['ok'])
            handler = FileActions()
            handler.dry_run = False
            result = self.run_revert(folder, handler._revert_project)
            self.assertTrue(result['verified'])
            self.assertEqual(result['independent_check']['method'], 'versioned_restore_hashes_and_absences')
