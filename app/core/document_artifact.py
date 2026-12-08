"""Documento declarativo local. Conteúdo do modelo nunca é código ou HTML executável."""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from uuid import uuid4

from core.atomic_io import remove_tree, replace_file
from core.resumable_reads import _plain_source

_qt_app = None


def requested_format(task):
    if re.match(r"\s*(?:como\b|(?:me )?explique\b|o que\b)", task, re.I):
        return ""
    if re.search(r"\b(?:crie|desenvolva|escreva|gere)\s+(?:(?:um|uma)\s+)?(?:código|codigo|programa|script|aplicativo)\b", task, re.I):
        return ""
    # Revisão de conteúdo de um documento ("ajuste o relatório PDF", "acrescente a conclusão no documento Word")
    # também pede o formato; renomear/mover arquivo não (não cita documento/relatório com verbo de conteúdo).
    revision = re.search(r"\b(?:acrescent|ajust|corrij|corrig|revis|reescrev|atualiz)\w*\b[^.;\n]{0,40}?"
                         r"\b(?:documento|relat[oó]rio)\b", task, re.I)
    if not revision and not re.search(r"\b(cri\w*|ger\w*|produz\w*|elabor\w*|entreg\w*|faça|quero|preciso|analise|audite)\b", task, re.I):
        return ""
    found = requested_formats(task)
    if len(found) == 1:
        return found[0]
    # Vários formatos de documento no mesmo pedido ("o relatório em PDF e em Word"): um manifesto, um arquivo
    # conferido por formato. Planilha (xlsx) tem outro planejador e não entra na combinação.
    if len(found) > 1 and "xlsx" not in found:
        return "+".join(found)
    return ""


_FORMAT_WORDS = (
    ("pdf", r"\bpdf\b"),
    # "em PDF e Word" pedia os dois e saía só PDF (geração real, 08/12/2026)
    ("docx", r"\bdocx\b|\b(?:documento|arquivo|formato)\s+(?:do\s+|em\s+)?word\b|\bno\s+word\b|\bem\s+word\b"
             r"|\bpdf\s*(?:e|ou|/|\+)\s*(?:em\s+|no\s+)?(?P<at>word)\b|\bword\s*(?:e|ou|/|\+)\s*(?:em\s+)?pdf\b"),
    ("xlsx", r"\bxlsx\b"),
    ("pptx", r"\bpptx\b|\bpower\s*point\b|\bapresenta[cç][aã]o\s+(?:de\s+|em\s+)?slides\b"),
    ("md", r"\bmarkdown\b|\bem\s+md\b"),          # "README.md" num projeto é código
    # CSV e JSON só como exportação de um relatório/documento/tabela: "crie um JSON de configuração" é código
    ("csv", r"\bcsv\b(?=[^.;\n]{0,60}\b(?:relat[oó]rio|documento|tabela)\b)|"
            r"\b(?:relat[oó]rio|documento|tabela)\b[^.;\n]{0,60}\bcsv\b"),
    ("json", r"\bjson\b(?=[^.;\n]{0,60}\b(?:relat[oó]rio|documento)\b)|"
             r"\b(?:relat[oó]rio|documento)\b[^.;\n]{0,60}\bjson\b"),
)


def requested_formats(task):
    """Formatos citados no pedido, na ordem em que aparecem (sem filtrar se é pedido de entrega)."""
    hits = []
    for fmt, pattern in _FORMAT_WORDS:
        match = re.search(pattern, task or "", re.I)
        if match:
            # (?P<at>...) marca onde o formato aparece quando o padrão começa antes dele ("PDF e Word")
            at = match.start("at") if "at" in match.re.groupindex and match.group("at") else match.start()
            hits.append((at, fmt))
    return [fmt for _, fmt in sorted(hits)]


def formats_of(expected):
    """'pdf+docx' -> ['pdf', 'docx']."""
    return [f for f in str(expected or "").split("+") if f]


def is_document(expected):
    return bool(expected) and all(f in DOCUMENT_FORMATS for f in formats_of(expected))


from core.document_formats import FORMATS as _EXTRA_FORMATS  # noqa: E402

DOCUMENT_FORMATS = {"pdf": "application/pdf",
                    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    **_EXTRA_FORMATS}


def validate_document(manifest):
    """Manifesto v1 ou v2 (core/document_model.py) -> manifesto canônico; ValueError com o motivo."""
    from core.document_model import normalize
    return normalize(manifest)


_PDF_FONTS = ("arial.ttf", "segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf",
              "seguisym.ttf", "seguiemj.ttf", "consola.ttf", "consolab.ttf")


def _application():
    global _qt_app
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _qt_app = QApplication([])
    from PySide6.QtGui import QFontDatabase
    families = set(QFontDatabase.families())
    if {"Segoe UI", "Segoe UI Symbol", "Segoe UI Emoji"} <= families:
        return
    # Sem janela (headless/CLI) o Qt não carrega as fontes do sistema: só havia Arial, o CSS pedia Segoe UI e
    # ✓, ★ e emoji sumiam do PDF (o verificador recusava o documento inteiro). Registra as famílias do CSS.
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for name in _PDF_FONTS:
        if (fonts / name).is_file():
            QFontDatabase.addApplicationFont(str(fonts / name))
    if not QFontDatabase.families():
        raise ValueError("Renderizador PDF sem fonte local disponível.")


def strip_furniture(page, header="", footer=""):
    """Retira cabeçalho, rodapé e "Página X de N" de uma página extraída, só como LINHAS INTEIRAS no início e no
    fim, nunca do meio do texto. O Qt extrai o cabeçalho no fim da página, junto do rodapé. Antes o cabeçalho
    era cortado como prefixo: com cabeçalho "Boas Praticas de Backup" e título "Boas Praticas de Backup para
    Pequenas Empresas", o começo do título sumia e um PDF correto era recusado (geração real, 08/12/2026)."""
    tokens = [re.escape(t.strip()) for t in (header, footer) if t and t.strip()] + [r"P[áa]gina\s*\d+\s*de\s*\d+"]
    any_token = "(?:" + "|".join(tokens) + ")"
    line = any_token + r"(?:[ \t]+" + any_token + ")*"
    page = re.sub(r"(?:(?:^|\r?\n)[ \t]*" + line + r"[ \t]*)+\s*$", "", page)
    if header and header.strip():
        page = re.sub(r"^\s*" + re.escape(header.strip()) + r"[ \t]*(?:\r?\n|$)", "", page)
    return page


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
        header, footer = (list(furniture) + ["", ""])[:2]
        pages = [strip_furniture(document.getAllText(i).text(), header, footer) for i in range(document.pageCount())]
        actual = "".join(pages)
        # Sem espaços: o layout quebra tokens longos (caminhos, arquivo:linha) em células estreitas
        actual = re.sub(r"\s+", "", actual)
        return bool(actual) and all(re.sub(r"\s+", "", text) in actual for text in texts)
    finally:
        document.close()
        del document


def _unprinted(path, texts, limit=8):
    """Símbolos do manifesto ausentes do texto extraído do PDF (ex.: emoji colorido): motivo acionável da recusa."""
    from PySide6.QtPdf import QPdfDocument
    document = QPdfDocument(None)
    try:
        if document.load(str(path)) != QPdfDocument.Error.None_:
            return ""
        actual = "".join(document.getAllText(i).text() for i in range(document.pageCount()))
    finally:
        document.close()
    lost = []
    for char in dict.fromkeys("".join(texts)):
        if ord(char) > 0x2000 and not char.isspace() and char not in actual and char not in "️‍":
            lost.append(char)
    return " ".join(lost[:limit])


def visual_qa(path, width=120, max_pages=40):
    """QA visual por imagem (QtPdf, local): página em branco e tinta encostada na borda (texto/tabela cortados).
    -> {"pages", "checked", "blank_pages", "edge_pages"}. Amostra as primeiras `max_pages` páginas."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImage
    from PySide6.QtPdf import QPdfDocument
    _application()
    document = QPdfDocument(None)
    try:
        if document.load(str(path)) != QPdfDocument.Error.None_:
            raise ValueError("PDF inválido para QA visual.")
        total = document.pageCount()
        blank, edge = [], []
        for index in range(min(total, max_pages)):
            size = document.pagePointSize(index)
            height = max(1, round(width * size.height() / max(1.0, size.width())))
            # ARGB32: fundo transparente não é tinta; tinta = pixel opaco e escuro
            image = document.render(index, QSize(width, height)).convertToFormat(QImage.Format.Format_ARGB32)
            stride, rows = image.bytesPerLine(), image.height()
            data = bytes(image.constBits())[:stride * rows]
            ink_cols = set()
            for y in range(rows):
                row = y * stride
                for x in range(image.width()):
                    b_, g_, r_, a_ = data[row + 4 * x:row + 4 * x + 4]
                    if a_ > 40 and (r_ + g_ + b_) < 600:
                        ink_cols.add(x)
            if not ink_cols:
                blank.append(index + 1)
            elif min(ink_cols) <= 0 or max(ink_cols) >= image.width() - 1:
                edge.append(index + 1)
        return {"pages": total, "checked": min(total, max_pages), "blank_pages": blank, "edge_pages": edge}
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


MAX_VERSION = 1000


def _lineage(parent, session, root):
    """Versão nova de um documento da MESMA conversa: (versão, pai, linhagem). Sem pai, versão 1."""
    if parent is None:
        return {"version": 1}
    resolve_artifact(parent, session, root=root)          # pai íntegro, desta sessão
    record = _record_file(parent, session, root)
    version = record["version"] + 1
    if version > MAX_VERSION:
        raise ValueError("Limite de versões do documento atingido.")
    return {"version": version, "parent_id": parent, "lineage": record.get("lineage") or parent}


def _record_file(identifier, session, root):
    root = Path(root) if root is not None else artifact_root()
    matches = list((root / session).glob("*/" + identifier + "/artifact.json"))
    if len(matches) != 1:
        raise ValueError("Artefato indisponível nesta conversa.")
    return json.loads(matches[0].read_text(encoding="utf8"))


def load_manifest(identifier, session, *, root=None):
    """Manifesto conferido de uma versão anterior (base de uma revisão). Só desta sessão, íntegro."""
    path = resolve_artifact(identifier, session, root=root)
    manifest = path.parent / "manifest.json"
    if not _plain_source(manifest) or not manifest.is_file() or manifest.stat().st_size > 512 * 1024:
        raise ValueError("Versão anterior sem manifesto disponível.")
    return validate_document(json.loads(manifest.read_text(encoding="utf8")))


def build_document(manifest, *, session, run, root=None, should_stop=lambda: False, fmt="pdf", parent=None):
    """Renderiza PDF ou DOCX a partir do manifesto declarativo, confere o arquivo com um parser separado do
    renderizador (fidelidade de todo texto do manifesto) e publica no armazenamento gerenciado da conversa."""
    from core.document_model import cell_words, render_docx, render_pdf, texts, verify_docx
    if fmt not in DOCUMENT_FORMATS:
        raise ValueError("Formato de documento não suportado: " + str(fmt))
    doc = validate_document(manifest)
    if should_stop():
        raise ValueError("Documento cancelado antes da criação.")
    _application()
    lineage = _lineage(parent, session, root)
    parent = _parent(session, run, root)
    identifier = uuid4().hex
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=parent) as temporary:
        stage = Path(temporary)
        path = stage / (doc["name"] + "." + fmt)
        expected = texts(doc)
        qa = None
        if fmt == "pdf":
            pages = render_pdf(doc, path)
            ok = verify_pdf(path, texts(doc, cells=False) + cell_words(doc),
                            furniture=(doc.get("header"), doc.get("footer")))
            qa = visual_qa(path)
            if ok and qa["blank_pages"]:
                raise ValueError("PDF com página em branco: " + ", ".join(map(str, qa["blank_pages"][:5])))
        elif fmt == "docx":
            render_docx(doc, path)
            pages, ok = None, verify_docx(path, expected)
        else:
            from core import document_formats
            count = document_formats.render(fmt, doc, path)
            pages = count if fmt == "pptx" else None
            ok = document_formats.verify(path, fmt, doc)
        if not ok:
            lost = _unprinted(path, expected) if fmt == "pdf" else ""
            raise ValueError(f"{fmt.upper()} sem comprovação de conteúdo." + (
                f" Caracteres que o PDF não imprime: {lost}. Reescreva sem eles ou use DOCX." if lost else ""))
        if should_stop():
            raise ValueError("Documento cancelado antes da publicação.")
        with (stage / "manifest.json").open("x", encoding="utf8") as stream:
            json.dump(doc, stream, ensure_ascii=False)
        result = _publish(stage, path, parent, identifier, session, run, DOCUMENT_FORMATS[fmt], lineage)
    result["result"] = f"{fmt.upper()} criado e todo o texto do manifesto conferido no arquivo final."
    result["document"] = {"format": fmt, "pages": pages, "blocks": len(doc["blocks"]), "texts_checked": len(expected),
                          **({"visual_qa": qa} if qa is not None else {})}
    return result


def _publish(stage, path, parent, identifier, session, run, mime, lineage=None):
    record = {"artifact_id": identifier, "session": session, "run": run, "name": path.name,
              "mime": mime, "size": path.stat().st_size,
              "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "version": 1, **(lineage or {})}
    with path.open("r+b") as stream:
        os.fsync(stream.fileno())
    with (stage / "artifact.json").open("x", encoding="utf8") as stream:
        json.dump(record, stream, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    destination = parent / identifier
    replace_file(stage, destination)  # OneDrive/antivírus seguram a pasta por instantes no Windows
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
    if path.suffix.lower().lstrip(".") in _EXTRA_FORMATS:
        from core.document_formats import verify
        return verify(path, path.suffix.lower().lstrip("."))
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
            or record.get("run") != matches[0].parent.parent.name
            or type(record.get("version")) is not int or not 1 <= record["version"] <= MAX_VERSION
            or (record["version"] > 1 and not all(isinstance(record.get(k), str) and re.fullmatch(r"[a-f0-9]{32}", record[k])
                                                  for k in ("parent_id", "lineage")))
            or type(record.get("size")) is not int or not 0 < record["size"] <= 16 * 1024 * 1024
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}\.(?:pdf|xlsx|docx|pptx|md|csv|json)", record.get("name", ""))):
        raise ValueError("Registro de artefato inválido.")
    from core.artifact_builder import _file_name
    _file_name(Path(record["name"]).stem)
    path = matches[0].parent / record["name"]
    if (not _plain_source(path) or path.stat().st_size != record["size"]
            or hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"] or not verify_file(path)):
        raise ValueError("Artefato alterado ou inválido.")
    return path


_REVISION = re.compile(r"\b(?:alter|ajust|corrij|corrig|acrescent|adicion|atualiz|refac|refaz|mud|inclu|remov|revis|edit|"
                       r"reescrev|melhor)\w*\b")
_DOCUMENT_REF = re.compile(r"\b(?:documento|relatorio|pdf|docx|word|arquivo|versao|texto)\b")


def revision_parent(task, session, fmt):
    """Revisão pedida em continuação ("ajuste o relatório PDF e acrescente a conclusão") -> artifact_id do último
    documento do mesmo formato desta conversa. Sem verbo de revisão ou sem documento anterior, None (documento novo).
    A escolha vem do pedido da pessoa e do registro da sessão; nunca do texto de um documento."""
    import unicodedata
    if fmt not in DOCUMENT_FORMATS or session is None:
        return None
    text = "".join(c for c in unicodedata.normalize("NFKD", (task or "").lower()) if not unicodedata.combining(c))
    if not (_REVISION.search(text) and _DOCUMENT_REF.search(text)):
        return None
    for turn in reversed(list(getattr(session, "turns", []) or [])[-6:]):
        for record in reversed(list((getattr(turn, "artifacts", None) or {}).get("documents") or [])):
            if (isinstance(record, dict) and str(record.get("name", "")).lower().endswith("." + fmt)
                    and isinstance(record.get("artifact_id"), str) and re.fullmatch(r"[a-f0-9]{32}", record["artifact_id"])):
                return record["artifact_id"]
    return None


# ── Pré-visualização local e retenção (G7) ─────────────────────────────────────────────────────────────
PREVIEW_CHARS = 4000


def preview(identifier, session, *, root=None, width=820):
    """Pré-visualização local do artefato da conversa, sem abrir outro programa e sem sair da máquina.
    PDF: a primeira página como PNG (QtPdf); demais formatos: o começo do texto lido do arquivo final."""
    import base64
    path = resolve_artifact(identifier, session, root=root)          # recibo e formato conferidos
    fmt = path.suffix.lower().lstrip(".")
    if fmt == "pdf":
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize
        from PySide6.QtPdf import QPdfDocument
        _application()
        document = QPdfDocument(None)
        try:
            if document.load(str(path)) != QPdfDocument.Error.None_ or document.pageCount() < 1:
                raise ValueError("PDF sem página para pré-visualizar.")
            size = document.pagePointSize(0)
            height = max(1, round(width * size.height() / max(1.0, size.width())))
            image = document.render(0, QSize(int(width), int(min(height, 4 * width))))
            data = QByteArray()
            buffer = QBuffer(data)
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            image.save(buffer, "PNG")
            buffer.close()
            return {"kind": "image", "mime": "image/png", "pages": document.pageCount(),
                    "data": base64.b64encode(bytes(data)).decode("ascii")}
        finally:
            document.close()
            del document
    if fmt == "docx":
        from core.document_model import read_docx
        text = read_docx(path)
    elif fmt == "xlsx":
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            rows = []
            for row in workbook.worksheets[0].iter_rows(max_row=40, values_only=True):
                rows.append(" | ".join("" if v is None else str(v) for v in row))
            text = "\n".join(rows)
        finally:
            workbook.close()
    else:
        from core.document_formats import read_text
        text = read_text(path, fmt)
    clipped = len(text) > PREVIEW_CHARS
    return {"kind": "text", "text": text[:PREVIEW_CHARS], "clipped": clipped}


def storage_usage(root=None):
    """(artefatos publicados, bytes) do armazenamento gerenciado."""
    root = Path(root) if root is not None else artifact_root()
    count = size = 0
    for record in root.glob("*/*/*/artifact.json"):
        count += 1
        size += sum(f.stat().st_size for f in record.parent.iterdir() if f.is_file())
    return count, size


def cleanup(root=None, *, now=None, retention_days=0, staging_age_s=3600):
    """Remove só o que NUNCA foi entregue: pastas .staging-* de quedas antigas e pastas sem artifact.json
    (publicação interrompida). Documentos publicados só saem com retenção configurada pela pessoa
    (documents.retention_days > 0) e mais antigos que ela. -> resumo do que foi removido."""
    import time as _time
    root = Path(root) if root is not None else artifact_root()
    now = _time.time() if now is None else now
    removed = {"staging": 0, "incomplete": 0, "expired": 0}
    if not root.is_dir() or not _plain_source(root):
        return removed
    # Não destruir ancestrais necessários à validação de uma versão ainda publicada.
    parents = set()
    metadata_safe = True
    if retention_days > 0:
        for receipt in root.glob('*/*/*/artifact.json'):
            try:
                if not _plain_source(receipt) or receipt.stat().st_size > 65536:
                    raise ValueError('Recibo inválido para retenção.')
                data = json.loads(receipt.read_text(encoding='utf-8'))
                if not isinstance(data, dict):
                    raise ValueError('Recibo inválido para retenção.')
                if data.get('parent_id'):
                    parents.add((receipt.parent.parent.parent.name, data['parent_id']))
            except (OSError, ValueError, TypeError):
                metadata_safe = False
    for run_dir in root.glob("*/*"):
        if not run_dir.is_dir() or not _plain_source(run_dir):
            continue
        for entry in run_dir.iterdir():
            if not entry.is_dir() or not _plain_source(entry):
                continue
            age = now - entry.stat().st_mtime
            if entry.name.startswith(".staging-"):
                if age > staging_age_s:
                    remove_tree(entry)
                    removed["staging"] += 1
            elif re.fullmatch(r"[a-f0-9]{32}", entry.name):
                if not (entry / "artifact.json").is_file():
                    if age > staging_age_s:
                        remove_tree(entry)
                        removed["incomplete"] += 1
                elif (retention_days > 0 and metadata_safe and age > retention_days * 86400
                      and (run_dir.parent.name, entry.name) not in parents):
                    remove_tree(entry)
                    removed["expired"] += 1
    return removed
