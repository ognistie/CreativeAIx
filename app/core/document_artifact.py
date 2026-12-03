"""Documento declarativo local. Conteúdo do modelo nunca é código ou HTML executável."""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from uuid import uuid4

from core.resumable_reads import _plain_source

_qt_app = None


def requested_format(task):
    if re.match(r"\s*(?:como\b|(?:me )?explique\b|o que\b)", task, re.I):
        return ""
    if re.search(r"\b(?:crie|desenvolva|escreva|gere)\s+(?:(?:um|uma)\s+)?(?:código|codigo|programa|script|aplicativo)\b", task, re.I):
        return ""
    if not re.search(r"\b(cri\w*|ger\w*|produz\w*|elabor\w*|entreg\w*|faça|quero|preciso|analise|audite)\b", task, re.I):
        return ""
    formats = {value.lower() for value in re.findall(r"\b(pdf|docx|xlsx)\b", task, re.I)}
    # "documento Word" / "arquivo do Word" pedem DOCX (a palavra solta "word" nao basta)
    if re.search(r"\b(?:documento|arquivo|formato)\s+(?:do\s+|em\s+)?word\b|\bno\s+word\b", task, re.I):
        formats.add("docx")
    return formats.pop() if len(formats) == 1 else ""


DOCUMENT_FORMATS = {"pdf": "application/pdf",
                    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def validate_document(manifest):
    """Manifesto v1 ou v2 (core/document_model.py) -> manifesto canônico; ValueError com o motivo."""
    from core.document_model import normalize
    return normalize(manifest)


def _application():
    global _qt_app
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _qt_app = QApplication([])
    from PySide6.QtGui import QFontDatabase
    if not QFontDatabase.families():
        font = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf"
        if not font.is_file() or QFontDatabase.addApplicationFont(str(font)) < 0:
            raise ValueError("Renderizador PDF sem fonte local disponível.")


def verify_pdf(path, texts=(), furniture=()):
    """Parsing e conteúdo conferidos por QtPdf, independente do renderizador."""
    from PySide6.QtPdf import QPdfDocument
    _application()
    path = Path(path)
    if not _plain_source(path) or not path.is_file() or not 0 < path.stat().st_size <= 16 * 1024 * 1024:
        return False
    document = QPdfDocument(None)
    try:
        if document.load(str(path)) != QPdfDocument.Error.None_ or not 1 <= document.pageCount() <= 200:
            return False
        # Cabeçalho, rodapé e "Página X de N" são retirados por POSIÇÃO em cada página (início e fim), nunca do
        # meio do texto: um bloco que atravessa a página não pode virar divergência, nem conteúdo igual ao rodapé sumir
        header, footer = (list(furniture) + ["", ""])[:2]
        tail = [r"P[áa]gina\s*\d+\s*de\s*\d+"] + ([re.escape(footer)] if footer else [])
        pages = []
        for i in range(document.pageCount()):
            page = document.getAllText(i).text()
            if header:
                page = re.sub(r"^\s*" + re.escape(header), "", page)
            page = re.sub(r"(?:\s*(?:" + "|".join(tail) + r"))+\s*$", "", page)
            pages.append(page)
        actual = "".join(pages)
        # Sem espaços: o layout quebra tokens longos (caminhos, arquivo:linha) em células estreitas
        actual = re.sub(r"\s+", "", actual)
        return bool(actual) and all(re.sub(r"\s+", "", text) in actual for text in texts)
    finally:
        document.close()
        del document


def read_pdf(path, max_chars=12000):
    from PySide6.QtPdf import QPdfDocument
    _application()
    path = Path(path)
    if not _plain_source(path) or not path.is_file() or not 0 < path.stat().st_size <= 16 * 1024 * 1024:
        raise ValueError("PDF indisponível ou acima do limite de leitura.")
    document = QPdfDocument(None)
    try:
        if document.load(str(path)) != QPdfDocument.Error.None_ or not 1 <= document.pageCount() <= 200:
            raise ValueError("PDF inválido ou acima do limite de páginas.")
        parts, length = [], 0
        for index in range(document.pageCount()):
            text = document.getAllText(index).text()
            parts.append(text)
            length += len(text)
            if length > max_chars:
                return "[Leitura parcial do PDF]\n" + "\n".join(parts)[:max_chars]
        return "\n".join(parts) or "[PDF sem texto extraível]"
    finally:
        document.close()
        del document


def artifact_root():
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local" / "share"))) / "CreativeAIx" / "artifacts"


def _parent(session, run, root):
    if any(not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", key) for key in (session, run)):
        raise ValueError("Documento sem sessão e execução válidas.")
    root = Path(root) if root is not None else artifact_root()
    from core.paths import is_network_path
    if not root.is_absolute() or is_network_path(str(root)):
        raise ValueError("Armazenamento de artefatos deve ser local e absoluto.")
    ancestor = root
    while not ancestor.exists() and ancestor != ancestor.parent:
        ancestor = ancestor.parent
    if not _plain_source(ancestor):
        raise ValueError("Armazenamento de artefatos redirecionado.")
    root.mkdir(parents=True, exist_ok=True)
    parent = root
    for component in (session, run):
        parent = parent / component
        if not _plain_source(parent):
            raise ValueError("Armazenamento de artefatos redirecionado.")
        parent.mkdir(exist_ok=True)
    if not _plain_source(parent):
        raise ValueError("Armazenamento de artefatos redirecionado.")
    return parent


def build_document(manifest, *, session, run, root=None, should_stop=lambda: False, fmt="pdf"):
    """Renderiza PDF ou DOCX a partir do manifesto declarativo, confere o arquivo com um parser separado do
    renderizador (fidelidade de todo texto do manifesto) e publica no armazenamento gerenciado da conversa."""
    from core.document_model import cell_words, render_docx, render_pdf, texts, verify_docx
    if fmt not in DOCUMENT_FORMATS:
        raise ValueError("Formato de documento não suportado: " + str(fmt))
    doc = validate_document(manifest)
    if should_stop():
        raise ValueError("Documento cancelado antes da criação.")
    _application()
    parent = _parent(session, run, root)
    identifier = uuid4().hex
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=parent) as temporary:
        stage = Path(temporary)
        path = stage / (doc["name"] + "." + fmt)
        expected = texts(doc)
        if fmt == "pdf":
            pages = render_pdf(doc, path)
            ok = verify_pdf(path, texts(doc, cells=False) + cell_words(doc),
                            furniture=(doc.get("header"), doc.get("footer")))
        else:
            render_docx(doc, path)
            pages, ok = None, verify_docx(path, expected)
        if not ok:
            raise ValueError(f"{fmt.upper()} sem comprovação de conteúdo.")
        if should_stop():
            raise ValueError("Documento cancelado antes da publicação.")
        result = _publish(stage, path, parent, identifier, session, run, DOCUMENT_FORMATS[fmt])
    result["result"] = f"{fmt.upper()} criado e todo o texto do manifesto conferido no arquivo final."
    result["document"] = {"format": fmt, "pages": pages, "blocks": len(doc["blocks"]), "texts_checked": len(expected)}
    return result


def _publish(stage, path, parent, identifier, session, run, mime):
    record = {"artifact_id": identifier, "session": session, "run": run, "name": path.name,
              "mime": mime, "size": path.stat().st_size,
              "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "version": 1}
    with path.open("r+b") as stream:
        os.fsync(stream.fileno())
    with (stage / "artifact.json").open("x", encoding="utf8") as stream:
        json.dump(record, stream, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    destination = parent / identifier
    stage.rename(destination)
    return {"success": True, "verified": True, "artifacts": {"folder": str(destination),
            "files": [str(destination / record["name"])], "documents": [record]}}


def build_managed_workbook(manifest, *, session, run, root=None, should_stop=lambda: False):
    from core.artifact_builder import build_workbook
    if should_stop():
        raise ValueError("Planilha cancelada antes da criação.")
    parent = _parent(session, run, root)
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=parent) as temporary:
        stage = Path(temporary)
        built = build_workbook(manifest, root=stage)
        source = Path(built["artifacts"]["files"][0])
        folder = source.parent
        target = stage / source.name
        source.rename(target)
        folder.rmdir()
        if should_stop():
            raise ValueError("Planilha cancelada antes da publicação.")
        result = _publish(stage, target, parent, uuid4().hex, session, run,
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    result["result"] = "Planilha criada e conteúdo conferido."
    return result


def verify_file(path):
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        return verify_pdf(path)
    if path.suffix.lower() == ".docx":
        from core.document_model import verify_docx
        return verify_docx(path)
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True, data_only=False)
        try:
            return bool(workbook.sheetnames)
        finally:
            workbook.close()
    return False


def resolve_artifact(identifier, session, *, root=None):
    if not re.fullmatch(r"[a-f0-9]{32}", identifier) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", session):
        raise ValueError("Referência de artefato inválida.")
    root = Path(root) if root is not None else artifact_root()
    matches = list((root / session).glob("*/" + identifier + "/artifact.json"))
    if len(matches) != 1 or not _plain_source(matches[0]):
        raise ValueError("Artefato indisponível nesta conversa.")
    if matches[0].stat().st_size > 65536:
        raise ValueError("Registro de artefato excede o limite.")
    record = json.loads(matches[0].read_text(encoding="utf8"))
    if not isinstance(record, dict):
        raise ValueError("Registro de artefato inválido.")
    if not isinstance(record.get("name"), str):
        raise ValueError("Registro de artefato inválido.")
    if (record.get("artifact_id") != identifier or record.get("session") != session
            or record.get("run") != matches[0].parent.parent.name or record.get("version") != 1
            or type(record.get("size")) is not int or not 0 < record["size"] <= 16 * 1024 * 1024
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}\.(?:pdf|xlsx|docx)", record.get("name", ""))):
        raise ValueError("Registro de artefato inválido.")
    from core.artifact_builder import _file_name
    _file_name(Path(record["name"]).stem)
    path = matches[0].parent / record["name"]
    if (not _plain_source(path) or path.stat().st_size != record["size"]
            or hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"] or not verify_file(path)):
        raise ValueError("Artefato alterado ou inválido.")
    return path
