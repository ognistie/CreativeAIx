"""Leitura da Conversa: escopo mínimo, snapshots estáveis e extração delimitada."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED

from core.chat_tools import ReadScope, ToolError, read_text, read_image
from core.document_model import normalize, render_docx


class ChatFileSnapshotsTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.scope = ReadScope([self.root])

    def test_no_implicit_home_and_attachment_does_not_authorize_siblings(self):
        selected, other = self.root / 'escolhido.txt', self.root / 'vizinho.txt'
        selected.write_text('permitido', encoding='utf-8')
        other.write_text('privado', encoding='utf-8')
        empty = ReadScope.for_conversation(['oi'], home=str(self.root))
        self.assertEqual(empty.roots, [])
        scope = ReadScope.for_conversation(attached=[str(selected)])
        self.assertIn('permitido', read_text(scope, str(selected)))
        with self.assertRaises(ToolError):
            read_text(scope, str(other))

    def test_relative_paths_and_redirected_paths_are_rejected(self):
        with self.assertRaises(ToolError):
            self.scope.check('README.md')
        source = self.root / 'arquivo.txt'
        source.write_text('seguro', encoding='utf-8')
        with patch('core.resumable_reads._plain_source', return_value=False):
            with self.assertRaises(ToolError):
                read_text(self.scope, str(source))
            self.assertEqual(ReadScope.for_conversation(attached=[str(source)]).roots, [])

    def test_real_docx_obeys_line_window_and_labels_partial_extraction(self):
        source = self.root / 'relatorio.docx'
        doc = normalize({'name': 'relatorio', 'title': 'Relatório', 'blocks': [
            {'type': 'paragraph', 'text': 'Primeiro trecho'},
            {'type': 'paragraph', 'text': 'Segundo trecho'},
            {'type': 'paragraph', 'text': 'Terceiro trecho'}]})
        render_docx(doc, source)
        excerpt = read_text(self.scope, str(source), start=2, max_lines=1)
        self.assertIn('    2  Primeiro trecho', excerpt)
        self.assertNotIn('Segundo trecho', excerpt)
        self.assertIn('não comprova leitura integral', excerpt)
        self.assertIn('linha_inicial=3', excerpt)

    def test_office_size_and_archive_expansion_are_checked_before_parser(self):
        source = self.root / 'grande.docx'
        source.write_bytes(b'x' * 12)
        with patch('core.chat_tools.MAX_FILE_BYTES', 10), patch('core.artifact_qa.read_file') as parser:
            with self.assertRaises(ToolError):
                read_text(self.scope, str(source))
            parser.assert_not_called()
        with ZipFile(source, 'w', compression=ZIP_DEFLATED) as archive:
            archive.writestr('word/document.xml', b'x' * (33 * 1024 * 1024))
        with patch('core.artifact_qa.read_file') as parser:
            with self.assertRaisesRegex(ToolError, 'limite de extração'):
                read_text(self.scope, str(source))
            parser.assert_not_called()

    def test_unstable_image_is_not_transmitted(self):
        source = self.root / 'imagem.png'
        source.write_bytes(b'\x89PNG\r\n\x1a\n' + b'x' * 10)
        with patch('core.memory_retrieval.read_memory_file', return_value=None):
            with self.assertRaisesRegex(ToolError, 'mudou'):
                read_image(self.scope, str(source))

    def test_bounded_snapshot_text_keeps_line_numbers_and_masks_secrets(self):
        source = self.root / 'texto.txt'
        source.write_text('primeira\nsenha: segredo123\nterceira\n', encoding='utf-8')
        excerpt = read_text(self.scope, str(source), start=2, max_lines=1)
        self.assertIn('    2 ', excerpt)
        self.assertNotIn('primeira', excerpt)
        self.assertNotIn('segredo123', excerpt)
