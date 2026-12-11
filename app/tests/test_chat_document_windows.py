"""Páginas, slides e busca Office reais, sem modelo e sem bibliotecas adicionais."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from core.chat_tools import ReadScope, ToolError, read_text, search_files
from core.chat_document_windows import pptx_window, DocumentWindowError


def pptx_bytes(path, external=False):
    with ZipFile(path, 'w') as z:
        z.writestr('ppt/presentation.xml', '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><p:sldIdLst><p:sldId id="1" r:id="r2"/><p:sldId id="2" r:id="r1"/></p:sldIdLst></p:presentation>')
        mode = ' TargetMode="External"' if external else ''
        z.writestr('ppt/_rels/presentation.xml.rels', '<Relationships><Relationship Id="r1" Type="office/slide" Target="slides/slide1.xml"/><Relationship Id="r2" Type="office/slide" Target="slides/slide2.xml"' + mode + '/></Relationships>')
        for number, text in [(1, 'SEGUNDO beta'), (2, 'PRIMEIRO alfa')]:
            z.writestr(f'ppt/slides/slide{number}.xml', '<sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:t>' + text + '</a:t></a:p></sld>')


class DocumentWindowTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(prefix='doc-window-', dir=Path.cwd())
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.scope = ReadScope([self.root])

    def test_pdf_window_selects_only_requested_page(self):
        from core.document_artifact import _application
        from PySide6.QtGui import QPdfWriter, QPainter, QFont
        _application()
        path = self.root / 'duas.pdf'
        writer = QPdfWriter(str(path))
        painter = QPainter(writer)
        painter.setFont(QFont('Arial', 14))
        painter.drawText(100, 500, 'PRIMEIRA alfa')
        writer.newPage()
        painter.drawText(100, 500, 'SEGUNDA beta')
        painter.end()
        del writer
        text = read_text(self.scope, str(path), page_start=2, max_pages=1)
        self.assertIn('SEGUNDA', text)
        self.assertNotIn('PRIMEIRA', text)
        self.assertIn('página 2', text)
        self.assertIn('PARCIAL', text)
        with self.assertRaises(ToolError):
            read_text(self.scope, str(path), page_start=3)
        with self.assertRaises(ToolError):
            read_text(self.scope, str(path), max_pages=13)

    def test_pptx_uses_declared_slide_order_and_rejects_external_relationship(self):
        path = self.root / 'slides.pptx'
        pptx_bytes(path)
        result = read_text(self.scope, str(path), slide_start=2, max_slides=1)
        self.assertIn('SEGUNDO', result)
        self.assertNotIn('PRIMEIRO', result)
        pptx_bytes(path, external=True)
        with self.assertRaises(DocumentWindowError):
            pptx_window(path.read_bytes(), 1, 1)

    def test_irrelevant_window_and_invalid_integer_are_rejected(self):
        path = self.root / 'texto.txt'
        path.write_text('abc', encoding='utf-8')
        with self.assertRaises(ToolError):
            read_text(self.scope, str(path), page_start=1)
        slides = self.root / 'a.pptx'
        pptx_bytes(slides)
        for invalid in (False, 0, -1, 1.5):
            with self.subTest(invalid=invalid), self.assertRaises(ToolError):
                read_text(self.scope, str(slides), slide_start=invalid)

    def test_content_search_in_docx_and_xlsx_preserves_sources_and_partial_label(self):
        from core.document_model import normalize, render_docx
        from openpyxl import Workbook
        source = self.root / 'contrato.docx'
        render_docx(normalize({'name': 'contrato', 'title': 'Contrato', 'paragraphs': ['Cliente Lince revisado.']}), str(source))
        book = Workbook()
        book.active.title = 'Clientes'
        book.active.append(['Cliente', 'Lince'])
        book.save(self.root / 'clientes.xlsx')
        book.close()
        result = search_files(self.scope, str(self.root), text='Lince')
        self.assertIn('contrato.docx [parágrafo', result)
        self.assertIn('clientes.xlsx [aba Clientes, linha 1]', result)
        self.assertIn('PARCIAL', result)
