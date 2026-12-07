import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.atomic_io import remove_tree, replace_file


class AtomicTests(unittest.TestCase):
    def test_transient_lock_recovers_with_bound(self):
        error = PermissionError('synthetic lock'); error.winerror = 32
        with patch('core.atomic_io.os.replace', side_effect=[error, error, None]) as replace, patch('core.atomic_io.time.sleep'):
            replace_file('source', 'destination')
            self.assertEqual(replace.call_count, 3)

    def test_persistent_error_is_not_hidden(self):
        error = PermissionError('synthetic lock'); error.winerror = 5
        with patch('core.atomic_io.os.replace', side_effect=error) as replace, patch('core.atomic_io.time.sleep'):
            with self.assertRaises(PermissionError): replace_file('source', 'destination', attempts=3)
            self.assertEqual(replace.call_count, 3)


class RemoveTreeTests(unittest.TestCase):
    def test_read_only_files_are_removed_and_missing_path_is_fine(self):
        # Objetos do git ficam somente leitura: rmtree(ignore_errors=True) deixava a pasta para trás em silêncio
        import os, stat, tempfile
        base = Path(tempfile.mkdtemp(prefix='rmtree-'))
        locked = base / 'objects' / 'ab' / 'cd'
        locked.parent.mkdir(parents=True)
        locked.write_text('x')
        os.chmod(locked, stat.S_IREAD)
        self.assertTrue(remove_tree(base))
        self.assertFalse(base.exists())
        self.assertTrue(remove_tree(base))

    def test_persistent_leftover_is_reported_not_raised(self):
        import tempfile
        base = Path(tempfile.mkdtemp(prefix='rmtree-'))
        self.addCleanup(remove_tree, base)
        with patch('core.atomic_io.shutil.rmtree'), patch('core.atomic_io.time.sleep'),                 self.assertLogs('atomic_io', 'WARNING'):
            self.assertFalse(remove_tree(base))


if __name__ == '__main__': unittest.main()
