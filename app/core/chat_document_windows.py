"""Janelas textuais de documentos sobre bytes já autorizados e estáveis.

Não segue relações externas, não executa macros/fórmulas e não realiza OCR.
Limites de bytes compactados pertencem ao chamador; expansão XML é limitada aqui.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import posixpath
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

MAX_ZIP_MEMBERS = 5000
MAX_ZIP_EXPANSION = 32 * 1024 * 1024
MAX_XML_BYTES = 4 * 1024 * 1024
MAX_UNIT_CHARS = 12000
MAX_DOCUMENT_UNITS = 1000
MAX_PDF_PAGES = 200


class DocumentWindowError(ValueError):
    pass


@dataclass(frozen=True)
class TextWindow:
    units: tuple[tuple[str, str], ...]
    partial: bool
    total: int | None = None


@contextmanager
def office_archive(raw):
    try:
        with ZipFile(BytesIO(raw)) as archive:
            members = archive.infolist()
            if (len(members) > MAX_ZIP_MEMBERS or len({item.filename for item in members}) != len(members)
                    or sum(item.file_size for item in members) > MAX_ZIP_EXPANSION
                    or any(item.flag_bits & 1 for item in members)):
                raise DocumentWindowError('documento compactado excede o limite de extração ou é criptografado')
            yield archive
    except BadZipFile:
        raise DocumentWindowError('documento compactado inválido') from None


def _xml(archive, name):
    try:
        info = archive.getinfo(name)
        if info.file_size > MAX_XML_BYTES:
            raise DocumentWindowError('XML do documento excede o limite de extração')
        with archive.open(info) as stream:
            data = stream.read(MAX_XML_BYTES + 1)
        if len(data) > MAX_XML_BYTES or b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():
            raise DocumentWindowError('XML excessivo ou com declaração de entidades não permitida')
        return ET.fromstring(data)
    except (KeyError, ET.ParseError):
        raise DocumentWindowError('estrutura XML do documento inválida') from None


def pdf_window(raw, start, count):
    from PySide6.QtPdf import QPdfDocument
    from core.document_artifact import _application
    _application()
    from shiboken6 import delete
    with TemporaryDirectory(prefix='caix-pdf-window-') as temporary:
        document = QPdfDocument(None)
        try:
            snapshot = Path(temporary) / 'snapshot.pdf'
            snapshot.write_bytes(raw)
            if document.load(str(snapshot)) != QPdfDocument.Error.None_:
                raise DocumentWindowError('PDF inválido, criptografado ou indisponível')
            total = document.pageCount()
            if not 1 <= total <= MAX_PDF_PAGES:
                raise DocumentWindowError(f'PDF fora do limite de {MAX_PDF_PAGES} páginas')
            if start > total:
                raise DocumentWindowError(f'página inicial fora do documento ({total} páginas)')
            units, cut = [], False
            for index in range(start - 1, min(total, start - 1 + count)):
                text = document.getAllText(index).text()
                cut = cut or len(text) > MAX_UNIT_CHARS
                units.append((f'página {index + 1}', text[:MAX_UNIT_CHARS]))
            return TextWindow(tuple(units), cut or start != 1 or start - 1 + len(units) < total, total)
        finally:
            # QtPdf retém o handle até a destruição; liberar antes de apagar o snapshot no Windows.
            document.close()
            delete(document)


def pptx_window(raw, start, count):
    p = 'http://schemas.openxmlformats.org/presentationml/2006/main'
    a = 'http://schemas.openxmlformats.org/drawingml/2006/main'
    r = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    with office_archive(raw) as archive:
        presentation = _xml(archive, 'ppt/presentation.xml')
        relationships = _xml(archive, 'ppt/_rels/presentation.xml.rels')
        mapping = {}
        for item in relationships:
            if item.get('Type', '').endswith('/slide'):
                if item.get('TargetMode') == 'External':
                    raise DocumentWindowError('slide aponta para relação externa não permitida')
                target = posixpath.normpath(posixpath.join('ppt', item.get('Target', '')))
                if not target.startswith('ppt/slides/') or not target.endswith('.xml'):
                    raise DocumentWindowError('relação de slide fora do documento')
                if item.get('Id') in mapping:
                    raise DocumentWindowError('relação de slide duplicada')
                mapping[item.get('Id')] = target
        slides = presentation.findall(f'{{{p}}}sldIdLst/{{{p}}}sldId')
        total = len(slides)
        if not 1 <= total <= MAX_DOCUMENT_UNITS or start > total:
            raise DocumentWindowError(f'slide inicial fora do documento ou limite de {MAX_DOCUMENT_UNITS} slides')
        units, cut = [], False
        for index in range(start - 1, min(total, start - 1 + count)):
            target = mapping.get(slides[index].get(f'{{{r}}}id'))
            if target is None:
                raise DocumentWindowError('slide sem relacionamento interno válido')
            root = _xml(archive, target)
            paragraphs = []
            length = 0
            for paragraph in root.iter(f'{{{a}}}p'):
                text = ''.join(node.text or '' for node in paragraph.iter(f'{{{a}}}t'))
                if text:
                    length += len(text) + 1
                    paragraphs.append(text[:MAX_UNIT_CHARS])
                if length > MAX_UNIT_CHARS:
                    cut = True
                    break
            text = '\n'.join(paragraphs)
            units.append((f'slide {index + 1}', text[:MAX_UNIT_CHARS]))
        return TextWindow(tuple(units), cut or start != 1 or start - 1 + len(units) < total, total)


def search_units(raw, extension):
    """Busca deliberadamente parcial; cada unidade mantém sua fonte lógica."""
    if extension == '.pdf':
        return pdf_window(raw, 1, 10)
    if extension == '.pptx':
        return pptx_window(raw, 1, 30)
    if extension == '.docx':
        with office_archive(raw) as archive:
            root = _xml(archive, 'word/document.xml')
            namespace = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
            units = []
            for number, paragraph in enumerate(root.iter(f'{{{namespace}}}p'), 1):
                if number > MAX_DOCUMENT_UNITS:
                    break
                text = ''.join(item.text or '' for item in paragraph.iter(f'{{{namespace}}}t'))
                units.append((f'parágrafo {number}', text[:MAX_UNIT_CHARS]))
            return TextWindow(tuple(units), True)
    if extension in ('.xlsx', '.xlsm'):
        from openpyxl import load_workbook
        with office_archive(raw):
            workbook = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
            units = []
            try:
                for sheet in workbook.worksheets[:3]:
                    for number, row in enumerate(sheet.iter_rows(max_row=MAX_DOCUMENT_UNITS, max_col=64, values_only=True), 1):
                        text = '\t'.join('' if value is None else str(value)[:500] for value in row)
                        units.append((f'aba {sheet.title}, linha {number}', text[:MAX_UNIT_CHARS]))
                        if len(units) >= MAX_DOCUMENT_UNITS:
                            return TextWindow(tuple(units), True)
                return TextWindow(tuple(units), True)
            finally:
                workbook.close()
    raise DocumentWindowError('formato sem leitor de busca documental')
