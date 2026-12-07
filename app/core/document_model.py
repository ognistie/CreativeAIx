"""Manifesto declarativo de documento (v2) e renderizadores PDF/DOCX confiáveis.

O conteúdo vem do modelo ou de fontes lidas; a FORMA é decidida aqui. Nada do manifesto vira código, HTML ativo,
caminho de arquivo ou referência externa: todo texto é escapado, imagens são só gráficos gerados de dados do
próprio manifesto, e os limites são fixos.

Blocos suportados: heading (1-3), paragraph, list (ordenada ou não), table (cabeçalho + linhas), quote, note
(destaque), chart (barras a partir de rótulos e valores numéricos), page_break. Metadados: title, subtitle, author,
header, footer, toc (sumário com página no PDF; campo TOC no DOCX), references (citações numeradas [n]).
O manifesto v1 ({name, title, paragraphs}) continua aceito e é convertido.
"""
from __future__ import annotations

import io
import math
import re
import zipfile
from datetime import datetime, timezone
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape as _xml

MAX_BLOCKS = 400
MAX_TEXT = 8000
MAX_TOTAL = 200_000
MAX_TABLE_ROWS = 200
MAX_TABLE_COLS = 12
MAX_LIST_ITEMS = 100
MAX_CHART_POINTS = 24
MAX_REFERENCES = 100
# Marcadores de template. Em texto corrido também vale {{campo}}; em células e blocos de código (trechos citados
# do código-fonte, como JSX) só os marcadores explícitos contam, para não recusar evidência legítima.
PLACEHOLDER_MARKER = re.compile(r"\[\s*(?:PREENCHER|TODO|INSERIR|XXX|FILL)\b|lorem ipsum", re.I)
# Instrução no lugar do conteúdo ("(adicione aqui o resumo)", "[...]" sozinho, "<nome do cliente>", "R$ X.XXX,XX"):
# o documento parece pronto e não está. Só em texto corrido; células e código ficam de fora. "[...]" dentro de
# citação (supressão, ABNT) e "a ser definido" (plano de projeto) são conteúdo legítimo e passam.
_INSTRUCTION = (r"|\(\s*(?:adicione|insira|inserir|preencha|preencher|escreva|coloque|descreva)\b[^)]{0,80}\)"
                r"|^\s*\[\s*(?:\.\.\.|…)\s*\]\s*$"
                r"|<\s*(?:nome|data|valor|empresa|cliente|endere[cç]o|insira|inserir)\b[^>]{0,40}>"
                r"|\bR\$\s*X[X.,]*X\b")
PLACEHOLDER = re.compile(PLACEHOLDER_MARKER.pattern + r"|\{\{\s*\w[\w .-]*\s*\}\}" + _INSTRUCTION, re.I)
BLOCK_TYPES = ("heading", "paragraph", "list", "table", "quote", "note", "code", "chart", "page_break")
_FORMATS = ("pdf", "docx")


def _text(value, field, limit=MAX_TEXT, allow_empty=False, literal=False):
    if not isinstance(value, str) or (not allow_empty and not value.strip()) or len(value) > limit:
        raise ValueError(f"Texto inválido em {field}.")
    if (PLACEHOLDER_MARKER if literal else PLACEHOLDER).search(value):
        raise ValueError(f"Conteúdo incompleto (marcador de preenchimento) em {field}.")
    if "\x00" in value:
        raise ValueError(f"Caractere inválido em {field}.")
    return value


def normalize(manifest) -> dict:
    """Valida e devolve o manifesto v2 canônico. Erros são ValueError com motivo legível."""
    if not isinstance(manifest, dict):
        raise ValueError("Documento deve ser um objeto.")
    if set(manifest) == {"name", "title", "paragraphs"}:          # v1
        paragraphs = manifest["paragraphs"]
        if not isinstance(paragraphs, list) or not 1 <= len(paragraphs) <= 200:
            raise ValueError("Documento sem conteúdo ou com parágrafos demais.")
        manifest = {"name": manifest["name"], "title": manifest["title"],
                    "blocks": [{"type": "paragraph", "text": p} for p in paragraphs]}
    allowed = {"name", "title", "subtitle", "author", "header", "footer", "toc", "blocks", "references"}
    extra = set(manifest) - allowed
    if extra:
        raise ValueError("Campos desconhecidos no documento: " + ", ".join(sorted(extra)))
    from core.artifact_builder import _file_name
    _file_name(manifest.get("name"))
    out = {"name": manifest["name"], "title": _text(manifest.get("title"), "title", 300)}
    for key in ("subtitle", "author", "header", "footer"):
        if manifest.get(key) not in (None, ""):
            out[key] = _text(manifest[key], key, 300)
    out["toc"] = manifest.get("toc") is True
    blocks = manifest.get("blocks")
    if not isinstance(blocks, list) or not 1 <= len(blocks) <= MAX_BLOCKS:
        raise ValueError("Documento sem conteúdo ou com blocos demais.")
    clean = []
    for i, block in enumerate(blocks, 1):
        if not isinstance(block, dict) or block.get("type") not in BLOCK_TYPES:
            raise ValueError(f"Bloco {i} com tipo inválido.")
        kind = block["type"]
        where = f"bloco {i}"
        if kind == "heading":
            level = block.get("level", 1)
            if type(level) is not int or not 1 <= level <= 3:
                raise ValueError(f"Nível de título inválido no {where}.")
            clean.append({"type": kind, "level": level, "text": _text(block.get("text"), where, 300)})
        elif kind in ("paragraph", "quote", "note"):
            clean.append({"type": kind, "text": _text(block.get("text"), where)})
        elif kind == "code":
            clean.append({"type": kind, "text": _text(block.get("text"), where, literal=True)})
        elif kind == "list":
            items = block.get("items")
            if not isinstance(items, list) or not 1 <= len(items) <= MAX_LIST_ITEMS:
                raise ValueError(f"Lista vazia ou longa demais no {where}.")
            clean.append({"type": kind, "ordered": block.get("ordered") is True,
                          "items": [_text(t, where, 2000) for t in items]})
        elif kind == "table":
            header, rows = block.get("header"), block.get("rows")
            if not isinstance(header, list) or not 1 <= len(header) <= MAX_TABLE_COLS:
                raise ValueError(f"Cabeçalho de tabela inválido no {where}.")
            if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_TABLE_ROWS:
                raise ValueError(f"Tabela sem linhas ou longa demais no {where}.")
            if any(not isinstance(r, list) or len(r) != len(header) for r in rows):
                raise ValueError(f"Linha de tabela com colunas diferentes do cabeçalho no {where}.")
            cell = lambda v: _text(str(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v,
                                   where, 1000, allow_empty=True, literal=True)
            clean.append({"type": kind, "caption": _text(block["caption"], where, 300) if block.get("caption") else "",
                          "header": [_text(h, where, 200) for h in header],
                          "rows": [[cell(v) for v in r] for r in rows]})
        elif kind == "chart":
            labels, values = block.get("labels"), block.get("values")
            if (not isinstance(labels, list) or not isinstance(values, list) or len(labels) != len(values)
                    or not 1 <= len(labels) <= MAX_CHART_POINTS):
                raise ValueError(f"Gráfico precisa de rótulos e valores do mesmo tamanho no {where}.")
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
                raise ValueError(f"Gráfico com valor não numérico no {where}.")
            clean.append({"type": kind, "title": _text(block.get("title"), where, 200),
                          "labels": [_text(str(l), where, 60) for l in labels], "values": [float(v) for v in values],
                          "unit": _text(block["unit"], where, 20) if block.get("unit") else ""})
        else:
            clean.append({"type": "page_break"})
    if not any(b["type"] not in ("page_break", "heading") for b in clean):
        raise ValueError("Documento sem conteúdo além de títulos.")
    refs = manifest.get("references") or []
    if not isinstance(refs, list) or len(refs) > MAX_REFERENCES:
        raise ValueError("Referências inválidas.")
    out["references"] = [_text(r if isinstance(r, str) else (r or {}).get("text"), "referência", 1000) for r in refs]
    out["blocks"] = clean
    if sum(len(t) for t in texts(out)) > MAX_TOTAL:
        raise ValueError("Documento grande demais.")
    return out


def texts(doc: dict, cells: bool = True) -> list[str]:
    """Todo texto visível que o verificador precisa reencontrar no arquivo final (fidelidade ao manifesto).
    cells=False deixa as células de tabela de fora (conferidas palavra a palavra por `cell_words`)."""
    out = [doc["title"]] + [doc[k] for k in ("subtitle", "author") if doc.get(k)]
    for b in doc["blocks"]:
        if b["type"] in ("heading", "paragraph", "quote", "note"):
            out.append(b["text"])
        elif b["type"] == "code":
            out += [line for line in b["text"].splitlines() if line.strip()]
        elif b["type"] == "list":
            out += b["items"]
        elif b["type"] == "table":
            out += b["header"] + ([c for r in b["rows"] for c in r if c] if cells else []) + (
                [b["caption"]] if b["caption"] else [])
        elif b["type"] == "chart":
            out.append(b["title"])
    out += doc.get("references", [])
    return [t for t in out if t and t.strip()]


def cell_words(doc: dict) -> list[str]:
    """Palavras das células de tabela. No PDF, a linha que atravessa a página é extraída com os fragmentos das
    células fora de ordem; cada palavra precisa estar no arquivo, mesmo que a ordem entre células se perca."""
    words = set()
    for b in doc["blocks"]:
        if b["type"] == "table":
            for row in b["rows"]:
                for cell in row:
                    words.update(w for w in cell.split() if w)
    return sorted(words)


# ── Gráfico: imagem gerada localmente dos números do manifesto ────────────────────────────────────────
def chart_png(block: dict, width=1200, height=560) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(QColor("#ffffff"))
    p = QPainter(image)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # O título fica na legenda do documento (texto pesquisável), não dentro da imagem
        left, top, right, bottom = 120, 30, width - 40, height - 70
        values, labels = block["values"], block["labels"]
        hi, lo = max(0.0, max(values)), min(0.0, min(values))
        span = (hi - lo) or 1.0
        zero = bottom - (0 - lo) / span * (bottom - top)
        p.setPen(QPen(QColor("#cbd2d9"), 2))
        p.drawLine(left, int(zero), right, int(zero))
        p.setFont(QFont("Arial", 14))
        for k in range(5):
            v = lo + span * k / 4
            y = bottom - (v - lo) / span * (bottom - top)
            p.setPen(QPen(QColor("#e4e7eb"), 1))
            p.drawLine(left, int(y), right, int(y))
            p.setPen(QColor("#52606d"))
            label = f"{v:,.0f}" if abs(span) >= 20 else f"{v:,.2f}"
            label = label.replace(",", "§").replace(".", ",").replace("§", ".")   # 25.519 / 7,50 (pt-BR)
            p.drawText(QRectF(0, y - 12, left - 12, 24), Qt.AlignmentFlag.AlignRight, label)
        slot = (right - left) / len(values)
        for i, (label, v) in enumerate(zip(labels, values)):
            x = left + i * slot + slot * 0.15
            y = bottom - (v - lo) / span * (bottom - top)
            p.fillRect(QRectF(x, min(y, zero), slot * 0.7, abs(zero - y)), QColor("#3e6ea8"))
            p.setPen(QColor("#1f2933"))
            p.drawText(QRectF(x - slot * 0.1, bottom + 8, slot * 0.9, 56), Qt.AlignmentFlag.AlignHCenter
                       | Qt.TextFlag.TextWordWrap, label)
    finally:
        p.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(data)


# ── PDF ──────────────────────────────────────────────────────────────────────────────────────────────
# O QTextDocument entende só parte do CSS: margens por lado (sem atalho), cores, tamanhos e bordas de tabela.
_CSS = """
body { font-family: 'Segoe UI', 'Segoe UI Symbol', 'Segoe UI Emoji', Arial, sans-serif; font-size: 10.5pt; color: #1f2933; }
h1 { font-size: 19pt; color: #102a43; margin-top: 16pt; margin-bottom: 6pt; }
h2 { font-size: 14pt; color: #243b53; margin-top: 12pt; margin-bottom: 4pt; }
h3 { font-size: 12pt; color: #334e68; margin-top: 9pt; margin-bottom: 3pt; }
p { margin-top: 0; margin-bottom: 7pt; line-height: 140%; }
li { margin-bottom: 3pt; }
.doctitle { font-size: 24pt; color: #102a43; margin-top: 0; margin-bottom: 4pt; }
.subtitle { font-size: 13pt; color: #486581; margin-bottom: 2pt; }
.meta { font-size: 9pt; color: #627d98; margin-bottom: 14pt; }
.quote { margin-left: 18pt; color: #486581; font-style: italic; }
.caption { font-size: 8.5pt; color: #627d98; margin-top: 2pt; margin-bottom: 12pt; }
.toc { font-size: 10.5pt; margin-bottom: 10pt; }
"""


# Margens inline: o QTextDocument ignora margens vindas da folha de estilo padrão em vários elementos
_P = "style='margin-top:0px; margin-bottom:9px; line-height:135%'"
_H = {1: "style='margin-top:18px; margin-bottom:6px'", 2: "style='margin-top:14px; margin-bottom:5px'",
      3: "style='margin-top:10px; margin-bottom:4px'"}


def _esc(text):
    from html import escape
    return escape(text).replace("\n", "<br>")


def _html(doc: dict, toc_pages: dict | None) -> tuple[str, list[tuple[str, bytes]]]:
    images, parts = [], [f"<h1 class='doctitle'>{_esc(doc['title'])}</h1>"]
    if doc.get("subtitle"):
        parts.append(f"<p class='subtitle'>{_esc(doc['subtitle'])}</p>")
    if doc.get("author"):
        parts.append(f"<p class='meta'>{_esc(doc['author'])}</p>")
    headings = [b for b in doc["blocks"] if b["type"] == "heading"]
    if doc["toc"] and headings:
        parts.append(f"<h2 {_H[2]}>Sumário</h2><table class='toc' width='100%' style='margin-bottom:12px'>")
        for n, h in enumerate(headings):
            page = (toc_pages or {}).get(n, "000")
            indent = "&nbsp;" * 4 * (h["level"] - 1)
            parts.append(f"<tr><td>{indent}{_esc(h['text'])}</td><td align='right'>{page}</td></tr>")
        parts.append("</table>")
    for i, b in enumerate(doc["blocks"]):
        kind = b["type"]
        if kind == "heading":
            parts.append(f"<h{b['level']} {_H[b['level']]}>{_esc(b['text'])}</h{b['level']}>")
        elif kind == "paragraph":
            parts.append(f"<p {_P}>{_esc(b['text'])}</p>")
        elif kind == "quote":
            parts.append(f"<p class='quote' style='margin-left:24px; margin-bottom:9px'>{_esc(b['text'])}</p>")
        elif kind == "code":
            parts.append("<table width='100%' cellpadding='8' cellspacing='0' bgcolor='#f5f7fa' style='margin-bottom:10px'>"
                         f"<tr><td><pre style='font-family: Consolas, monospace; font-size: 8.5pt'>{_esc(b['text'])}</pre>"
                         "</td></tr></table>")
        elif kind == "note":
            parts.append("<table width='100%' cellpadding='8' cellspacing='0' bgcolor='#f0f4f8' "
                         f"style='margin-bottom: 10pt'><tr><td>{_esc(b['text'])}</td></tr></table>")
        elif kind == "list":
            tag = "ol" if b["ordered"] else "ul"
            parts.append(f"<{tag} style='margin-top:0px; margin-bottom:9px'>"
                         + "".join(f"<li style='margin-bottom:3px'>{_esc(t)}</li>" for t in b["items"]) + f"</{tag}>")
        elif kind == "table":
            head = "".join(f"<th align='left'><font color='#ffffff'>{_esc(h)}</font></th>" for h in b["header"])
            rows = "".join("<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in r) + "</tr>" for r in b["rows"])
            parts.append("<table width='100%' cellspacing='0' cellpadding='5' border='1' "
                         f"style='border-color: #bcccdc; border-style: solid'><tr bgcolor='#243b53'>{head}</tr>{rows}</table>")
            if b["caption"]:
                parts.append(f"<p class='caption'>{_esc(b['caption'])}</p>")
        elif kind == "chart":
            name = f"chart{i}.png"
            images.append((name, chart_png(b)))
            # Unidades do HTML são escaladas para a resolução do PDF: 600x300 ocupa a largura útil da página A4
            parts.append(f"<p align='center' style='margin-top:6px'><img src='{name}' width='600' height='280'></p>"
                         f"<p class='caption' align='center'>{_esc(b['title'])}</p>")
        elif kind == "page_break":
            parts.append("<p style='page-break-after: always'></p>")
    if doc["references"]:
        parts.append(f"<h2 {_H[2]}>Referências</h2><ol>"
                     + "".join(f"<li style='margin-bottom:3px'>{_esc(r)}</li>" for r in doc["references"]) + "</ol>")
    return "<html><body>" + "".join(parts) + "</body></html>", images


def render_pdf(doc: dict, path) -> int:
    """Renderiza com cabeçalho, rodapé e 'página X de N'. Retorna o número de páginas."""
    from PySide6.QtCore import QMarginsF, QRectF, QSizeF, QUrl, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QTextDocument
    writer = QPdfWriter(str(path))
    writer.setTitle(doc["title"])
    writer.setCreator("Creative AIx")
    writer.setResolution(144)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                     QMarginsF(18, 22, 18, 22), QPageLayout.Unit.Millimeter))
    page = writer.pageLayout().paintRectPixels(writer.resolution())
    band = 40                                         # espaço de cabeçalho e rodapé, em pixels do writer

    def layout(toc_pages):
        html, images = _html(doc, toc_pages)
        content = QTextDocument()
        content.documentLayout().setPaintDevice(writer)   # fontes em pontos na resolução do PDF, não da tela
        content.setDefaultStyleSheet(_CSS)
        for name, data in images:
            image = QImage()
            image.loadFromData(data, "PNG")
            content.addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), image)
        content.setHtml(html)
        content.setPageSize(QSizeF(page.width(), page.height() - 2 * band))
        return content

    content = layout(None)
    if doc["toc"]:                                    # 2ª passagem: números reais das páginas no sumário
        found, block = [], content.begin()
        height = page.height() - 2 * band
        while block.isValid():
            if block.blockFormat().headingLevel() and block.text().strip():
                y = content.documentLayout().blockBoundingRect(block).top()
                found.append(str(int(y // height) + 1))
            block = block.next()
        # Ordem dos títulos no layout: título do documento, "Sumário" e depois os títulos do manifesto
        headings = [b for b in doc["blocks"] if b["type"] == "heading"]
        content = layout({i: found[i + 2] for i in range(len(headings)) if i + 2 < len(found)})
    total = content.pageCount()
    painter = QPainter(writer)
    try:
        height = page.height() - 2 * band
        for number in range(total):
            if number:
                writer.newPage()
            painter.save()
            painter.translate(0, band - number * height)
            content.drawContents(painter, QRectF(0, number * height, page.width(), height))
            painter.restore()
            painter.setFont(QFont("Arial", 8))
            painter.setPen(QColor("#627d98"))
            if doc.get("header"):
                painter.drawText(QRectF(0, 0, page.width(), band - 8), Qt.AlignmentFlag.AlignLeft
                                 | Qt.AlignmentFlag.AlignBottom, doc["header"])
            footer = f"Página {number + 1} de {total}"
            painter.drawText(QRectF(0, page.height() - band + 8, page.width(), band - 8),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, footer)
            if doc.get("footer"):
                painter.drawText(QRectF(0, page.height() - band + 8, page.width(), band - 8),
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, doc["footer"])
    finally:
        painter.end()
    del writer
    return total


# ── DOCX (WordprocessingML escrito à mão: sem dependência nova, sem macro, sem conteúdo externo) ────────
_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _run(text, bold=False, italic=False, size=None, color=None):
    props = "".join([("<w:b/>" if bold else ""), ("<w:i/>" if italic else ""),
                     (f'<w:color w:val="{color}"/>' if color else ""),
                     (f'<w:sz w:val="{size}"/>' if size else "")])
    pieces = text.split("\n")
    body = "<w:br/>".join(f'<w:t xml:space="preserve">{_xml(piece)}</w:t>' for piece in pieces)
    return f"<w:r>{'<w:rPr>' + props + '</w:rPr>' if props else ''}{body}</w:r>"


def _para(text, style=None, num=None, **run):
    props = (f'<w:pStyle w:val="{style}"/>' if style else "") + (
        f'<w:numPr><w:ilvl w:val="0"/><w:numId w:val="{num}"/></w:numPr>' if num else "")
    return f"<w:p>{'<w:pPr>' + props + '</w:pPr>' if props else ''}{_run(text, **run)}</w:p>"


def _drawing(rid, n, cx=5486400, cy=2926080):
    return (f'<w:p><w:r><w:drawing><wp:inline><wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{n}" name="Grafico {n}"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:nvPicPr><pic:cNvPr id="{n}" name="grafico{n}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
            '</wp:inline></w:drawing></w:r></w:p>')


_STYLES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{_W}">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="21"/><w:lang w:val="pt-BR"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="140" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:rPr><w:b/><w:color w:val="102A43"/><w:sz w:val="44"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Subtitle"><w:name w:val="Subtitle"/><w:basedOn w:val="Normal"/><w:rPr><w:color w:val="486581"/><w:sz w:val="28"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="360" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:color w:val="102A43"/><w:sz w:val="34"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="280" w:after="80"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:color w:val="243B53"/><w:sz w:val="28"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="200" w:after="60"/><w:outlineLvl w:val="2"/></w:pPr><w:rPr><w:b/><w:color w:val="334E68"/><w:sz w:val="24"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Quote"><w:name w:val="Quote"/><w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="567"/></w:pPr><w:rPr><w:i/><w:color w:val="486581"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Caption"><w:name w:val="caption"/><w:basedOn w:val="Normal"/><w:rPr><w:sz w:val="18"/><w:color w:val="627D98"/></w:rPr></w:style>
<w:style w:type="table" w:styleId="DataTable"><w:name w:val="Data Table"/><w:tblPr><w:tblBorders>
<w:top w:val="single" w:sz="4" w:color="BCCCDC"/><w:left w:val="single" w:sz="4" w:color="BCCCDC"/><w:bottom w:val="single" w:sz="4" w:color="BCCCDC"/>
<w:right w:val="single" w:sz="4" w:color="BCCCDC"/><w:insideH w:val="single" w:sz="4" w:color="BCCCDC"/><w:insideV w:val="single" w:sz="4" w:color="BCCCDC"/>
</w:tblBorders><w:tblCellMar><w:left w:w="80" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>
</w:styles>"""

_NUMBERING = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering xmlns:w="{_W}">
<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="567" w:hanging="283"/></w:pPr></w:lvl></w:abstractNum>
<w:abstractNum w:abstractNumId="1"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="567" w:hanging="340"/></w:pPr></w:lvl></w:abstractNum>
{{nums}}
</w:numbering>"""


def render_docx(doc: dict, path) -> None:
    ns = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
          'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"')
    body, media, nums, rels = [_para(doc["title"], "Title")], [], [], []
    if doc.get("subtitle"):
        body.append(_para(doc["subtitle"], "Subtitle"))
    if doc.get("author"):
        body.append(_para(doc["author"], "Caption"))
    if doc["toc"]:
        body.append(_para("Sumário", "Heading1"))
        body.append('<w:p><w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r><w:r><w:instrText xml:space="preserve">'
                    ' TOC \\o "1-3" \\h \\z \\u </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>'
                    + "".join(f'<w:r><w:t xml:space="preserve">{_xml(b["text"])}</w:t></w:r><w:r><w:br/></w:r>'
                              for b in doc["blocks"] if b["type"] == "heading")
                    + '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')
    next_num = 1
    for i, b in enumerate(doc["blocks"]):
        kind = b["type"]
        if kind == "heading":
            body.append(_para(b["text"], f"Heading{b['level']}"))
        elif kind == "paragraph":
            body.append(_para(b["text"]))
        elif kind == "quote":
            body.append(_para(b["text"], "Quote"))
        elif kind == "code":
            body += ['<w:p><w:pPr><w:shd w:val="clear" w:color="auto" w:fill="F5F7FA"/></w:pPr><w:r><w:rPr>'
                     '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/><w:sz w:val="17"/></w:rPr>'
                     f'<w:t xml:space="preserve">{_xml(line)}</w:t></w:r></w:p>' for line in b["text"].splitlines()]
        elif kind == "note":
            body.append('<w:p><w:pPr><w:shd w:val="clear" w:color="auto" w:fill="F0F4F8"/></w:pPr>'
                        + _run(b["text"]) + "</w:p>")
        elif kind == "list":
            nums.append(f'<w:num w:numId="{next_num}"><w:abstractNumId w:val="{1 if b["ordered"] else 0}"/></w:num>')
            body += [_para(t, num=next_num) for t in b["items"]]
            next_num += 1
        elif kind == "table":
            width = 9000 // len(b["header"])
            grid = "".join(f'<w:gridCol w:w="{width}"/>' for _ in b["header"])
            cell = lambda t, head=False: (f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>'
                                          + ('<w:shd w:val="clear" w:color="auto" w:fill="243B53"/>' if head else "")
                                          + "</w:tcPr>" + _para(t, bold=head, color="FFFFFF" if head else None) + "</w:tc>")
            rows = ["<w:tr>" + "".join(cell(h, True) for h in b["header"]) + "</w:tr>"]
            rows += ["<w:tr>" + "".join(cell(c) for c in r) + "</w:tr>" for r in b["rows"]]
            body.append('<w:tbl><w:tblPr><w:tblStyle w:val="DataTable"/><w:tblW w:w="5000" w:type="pct"/></w:tblPr>'
                        f"<w:tblGrid>{grid}</w:tblGrid>" + "".join(rows) + "</w:tbl>")
            if b["caption"]:
                body.append(_para(b["caption"], "Caption"))
        elif kind == "chart":
            n = len(media) + 1
            media.append((f"media/grafico{n}.png", chart_png(b)))
            rels.append(f'<Relationship Id="rIdImg{n}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                        f'relationships/image" Target="media/grafico{n}.png"/>')
            body.append(_drawing(f"rIdImg{n}", n))
            body.append(_para(b["title"], "Caption"))
        elif kind == "page_break":
            body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
    if doc["references"]:
        body.append(_para("Referências", "Heading1"))
        nums.append(f'<w:num w:numId="{next_num}"><w:abstractNumId w:val="1"/></w:num>')
        body += [_para(r, num=next_num) for r in doc["references"]]
    sect = '<w:sectPr>'
    if doc.get("header"):
        sect += '<w:headerReference w:type="default" r:id="rIdHeader"/>'
    sect += ('<w:footerReference w:type="default" r:id="rIdFooter"/><w:pgSz w:w="11906" w:h="16838"/>'
             '<w:pgMar w:top="1247" w:right="1020" w:bottom="1247" w:left="1020" w:header="567" w:footer="567"/></w:sectPr>')
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {ns}><w:body>'
                + "".join(body) + sect + "</w:body></w:document>")
    footer_text = (doc.get("footer") + "    " if doc.get("footer") else "")
    footer = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr {ns}><w:p><w:pPr><w:jc w:val="right"/></w:pPr>'
              + _run(footer_text + "Página ", size=16, color="627D98")
              + '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
              '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
              "</w:p></w:ftr>")
    header = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr {ns}>'
              + _para(doc.get("header", ""), size=16, color="627D98") + "</w:hdr>") if doc.get("header") else None
    doc_rels = ['<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>',
                '<Relationship Id="rIdNumbering" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>',
                '<Relationship Id="rIdFooter" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>',
                *rels]
    if header:
        doc_rels.append('<Relationship Id="rIdHeader" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>')
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
            '<Default Extension="png" ContentType="image/png"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
            '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
            '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
            + ('<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>' if header else "")
            + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>',
        "docProps/core.xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{_xml(doc["title"])}</dc:title><dc:creator>Creative AIx</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created></cp:coreProperties>',
        "word/document.xml": document,
        "word/styles.xml": _STYLES,
        "word/numbering.xml": _NUMBERING.replace("{nums}", "".join(nums)),
        "word/footer1.xml": footer,
        "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(doc_rels) + "</Relationships>",
    }
    if header:
        files["word/header1.xml"] = header
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as package:
        for name, data in files.items():
            package.writestr(name, data)
        for name, data in media:
            package.writestr("word/" + name, data)


# ── Verificação independente de DOCX (parser XML, não o renderizador) ────────────────────────────────────
DOCX_LIMIT = 16 * 1024 * 1024
_ALLOWED_PARTS = re.compile(r"^(?:\[Content_Types\]\.xml|_rels/\.rels|docProps/core\.xml|word/(?:document|styles|numbering|"
                            r"footer1|header1)\.xml|word/_rels/document\.xml\.rels|word/media/grafico\d{1,3}\.png)$")


def read_docx(path, max_chars=None) -> str:
    """Texto visível do DOCX (parágrafos e tabelas), recusando pacote com partes inesperadas (macro, OLE, links)."""
    with zipfile.ZipFile(path) as package:
        names = package.namelist()
        if any(not _ALLOWED_PARTS.match(n) for n in names) or "word/document.xml" not in names:
            raise ValueError("Pacote DOCX com partes não permitidas ou incompleto.")
        if sum(i.file_size for i in package.infolist()) > 64 * 1024 * 1024:
            raise ValueError("DOCX descompactado grande demais.")
        rels = package.read("word/_rels/document.xml.rels").decode("utf-8")
        if 'TargetMode="External"' in rels:
            raise ValueError("DOCX com referência externa.")
        root = ET.fromstring(package.read("word/document.xml"))
    w = "{" + _W + "}"
    paragraphs = []
    for para in root.iter(w + "p"):
        if para.find(".//" + w + "instrText") is not None:          # campo TOC: texto de cache, não conteúdo
            continue
        text = "".join(t.text or "" for t in para.iter(w + "t"))
        if text:
            paragraphs.append(text)
    out = "\n".join(paragraphs)
    return out[:max_chars] if max_chars else out


def verify_docx(path, expected=()) -> bool:
    try:
        from pathlib import Path
        p = Path(path)
        if not p.is_file() or not 0 < p.stat().st_size <= DOCX_LIMIT:
            return False
        text = re.sub(r"\s+", "", read_docx(p))
    except (zipfile.BadZipFile, ValueError, KeyError, ET.ParseError, OSError):
        return False
    return bool(text) and all(re.sub(r"\s+", "", t) in text for t in expected)
