"""Conteúdo coincidente não prova autoria de publicação interrompida."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core.artifact_export import ExportRefused, export, reconcile
from core.task_ledger import TaskLedger


class ExportIdentityTests(unittest.TestCase):
    def test_unrelated_identical_file_does_not_reconcile(self):
        with TemporaryDirectory() as root, patch('core.artifact_export._INTERNAL', ()):
            folder = Path(root) / 'dest'; folder.mkdir()
            (folder / 'doc.txt').write_bytes(b'fixture')
            record = {'name': 'doc.txt', 'artifact_id': 'fixture', 'size': 7,
                      'sha256': hashlib.sha256(b'fixture').hexdigest()}
            ledger = TaskLedger(Path(root) / 'ledger')
            ledger.begin('fixture', 'fixture')
            ledger.effect('fixture', 'export-fixture', 'intent', agent='CODE', action='export_artifact',
                          kind='write', session_id='s', policy='fixture')
            with self.assertRaises(ExportRefused):
                reconcile(ledger, 'fixture', str(folder), record)
            self.assertEqual(len(list(folder.iterdir())), 1)

    def test_replaced_file_even_with_same_content_is_refused(self):
        with TemporaryDirectory() as root, patch('core.artifact_export._INTERNAL', ()):
            folder = Path(root) / 'dest'; folder.mkdir()
            source = Path(root) / 'doc.txt'; source.write_bytes(b'fixture')
            record = {'name': 'doc.txt', 'artifact_id': 'fixture', 'size': 7,
                      'sha256': hashlib.sha256(b'fixture').hexdigest()}
            ledger = TaskLedger(Path(root) / 'ledger')
            ledger.begin('fixture', 'fixture')
            ledger.effect('fixture', 'export-fixture', 'intent', agent='CODE', action='export_artifact',
                          kind='write', session_id='s', policy='fixture')
            export(str(source), str(folder), record, on_allocate=lambda proof: ledger._write(
                'fixture', {'type': 'note', 'kind': 'artifact_export_allocated', **proof}, required=True))
            self.assertEqual(reconcile(ledger, 'fixture', str(folder), record)['method'], 'reconciled_after_crash')
            target = folder / 'doc.txt'
            target.rename(folder / 'previous.txt')
            target.write_bytes(b'fixture')
            with self.assertRaises(ExportRefused):
                reconcile(ledger, 'fixture', str(folder), record)
