"""Formatos de entrega além de PDF/DOCX (G7): PPTX, Markdown, CSV e JSON, todos sem dependência nova.

Mesmo contrato do PDF/DOCX (core/document_artifact.py): o manifesto declarativo validado (core/document_model.py)
é a única fonte; o conteúdo do modelo nunca vira código, HTML ou fórmula; cada formato tem um verificador
SEPARADO do renderizador, que reabre o arquivo final e reencontra o texto do manifesto.

  - PPTX: OOXML escrito à mão (zip), um slide por seção (título de nível 1/2 ou quebra de página) e divisão
    automática quando o corpo passa de MAX_LINES linhas; tabelas viram linhas "a | b"; gráfico vira os pares
    rótulo: valor (a imagem fica no PDF/DOCX). O verificador lê o XML de cada slide.
  - Markdown: texto com escape de marcação; o verificador relê o arquivo e confere os textos sem a marcação.
  - CSV: só as tabelas do documento (uma após a outra, separadas por linha vazia); células que começam com
    = + - @ recebem um apóstrofo (injeção de fórmula em planilhas). O verificador relê pelo módulo csv.
  - JSON: o manifesto canônico; o verificador reabre e compara com o manifesto (igualdade estrutural).
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import re
import zipfile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

FORMATS = {
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "md": "text/markdown",
    "csv": "text/csv",
    "json": "application/json",
}
LIMIT = 16 * 1024 * 1024
MAX_LINES = 12
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


# ── Conteúdo comum ─────────────────────────────────────────────────────────────────────────────────────
def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value).replace(".", ",")


def _lines(block: dict) -> list[str]:
    kind = block["type"]
    if kind in ("paragraph", "quote", "note"):
        return [block["text"]]
    if kind == "code":
        return [line for line in block["text"].splitlines() if line.strip()]
    if kind == "list":
        return [(f"{i}. " if block["ordered"] else "• ") + item for i, item in enumerate(block["items"], 1)]
    if kind == "table":
        rows = [" | ".join(block["header"])] + [" | ".join(row) for row in block["rows"]]
        return ([block["caption"]] if block["caption"] else []) + rows
    if kind == "chart":
        unit = f" {block['unit']}" if block["unit"] else ""
        return [block["title"]] + [f"{label}: {_number(value)}{unit}"
                                   for label, value in zip(block["labels"], block["values"])]
    return []


# ── PPTX ───────────────────────────────────────────────────────────────────────────────────────────────
_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_NS = f'xmlns:a="{_A}" xmlns:r="{_R}" xmlns:p="{_P}"'


def slides_of(doc: dict) -> list[tuple[str, list[str]]]:
    """[(título, linhas)], primeiro o slide de capa. Divide seções longas em slides de até MAX_LINES linhas."""
    cover = [doc[k] for k in ("subtitle", "author") if doc.get(k)]
    out = [(doc["title"], cover)]
    title, body = "", []

    def flush():
        nonlocal body
        if not title and not body:
            return
        chunks = [body[i:i + MAX_LINES] for i in range(0, len(body), MAX_LINES)] or [[]]
        for n, chunk in enumerate(chunks):
            out.append((title + (f" ({n + 1}/{len(chunks)})" if len(chunks) > 1 else ""), chunk))
        body = []

    for block in doc["blocks"]:
        if block["type"] == "page_break" or (block["type"] == "heading" and block["level"] <= 2):
            flush()
            title = block["text"] if block["type"] == "heading" else title
            continue
        if block["type"] == "heading":
            body.append(block["text"])
            continue
        body += _lines(block)
    flush()
    if doc.get("references"):
        refs = doc["references"]
        for i in range(0, len(refs), MAX_LINES):
            out.append(("Referências", refs[i:i + MAX_LINES]))
    return out


def _shape(ident: int, name: str, kind: str, paragraphs: list[str], y: int, cy: int, size: int) -> str:
    paras = "".join(f'<a:p><a:r><a:rPr lang="pt-BR" sz="{size}" dirty="0"/><a:t>{escape(text)}</a:t></a:r></a:p>'
                    for text in paragraphs) or '<a:p><a:endParaRPr lang="pt-BR"/></a:p>'
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{ident}" name="{name}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="457200" y="{y}"/><a:ext cx="8229600" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square"><a:normAutofit/></a:bodyPr><a:lstStyle/>{paras}</p:txBody></p:sp>')


def _slide(title: str, lines: list[str]) -> str:
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sld {_NS}><p:cSld><p:spTree>'
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/>'
            '<a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            + _shape(2, "Título", "title", [title], 365760, 1005840, 3200)
            + _shape(3, "Conteúdo", "body", lines, 1463040, 4846320, 1800)
            + '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


_THEME = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><a:theme xmlns:a="{_A}" name="Creative AIx">'
          '<a:themeElements><a:clrScheme name="Creative AIx">'
          '<a:dk1><a:srgbClr val="000000"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
          '<a:dk2><a:srgbClr val="1F2937"/></a:dk2><a:lt2><a:srgbClr val="F3F4F6"/></a:lt2>'
          + "".join(f'<a:accent{i}><a:srgbClr val="{c}"/></a:accent{i}>' for i, c in
                    enumerate(("2563EB", "16A34A", "D97706", "DC2626", "7C3AED", "0891B2"), 1))
          + '<a:hlink><a:srgbClr val="2563EB"/></a:hlink><a:folHlink><a:srgbClr val="7C3AED"/></a:folHlink>'
          '</a:clrScheme><a:fontScheme name="Creative AIx"><a:majorFont><a:latin typeface="Arial"/><a:ea typeface=""/>'
          '<a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Arial"/><a:ea typeface=""/>'
          '<a:cs typeface=""/></a:minorFont></a:fontScheme><a:fmtScheme name="Creative AIx"><a:fillStyleLst>'
          + '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3
          + '</a:fillStyleLst><a:lnStyleLst>'
          + '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>' * 3
          + '</a:lnStyleLst><a:effectStyleLst>' + '<a:effectStyle><a:effectLst/></a:effectStyle>' * 3
          + '</a:effectStyleLst><a:bgFillStyleLst>' + '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3
          + '</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')

_EMPTY_TREE = ('<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
               '<p:grpSpPr/></p:spTree></p:cSld>')


def render_pptx(doc: dict, path) -> int:
    slides = slides_of(doc)
    rel = lambda rid, kind, target: (f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/'
                                     f'officeDocument/2006/relationships/{kind}" Target="{target}"/>')
    rels = lambda *rows: f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{_REL}">' \
                         + "".join(rows) + "</Relationships>"
    types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.'
             'presentationml.presentation.main+xml"/>'
             '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-'
             'officedocument.presentationml.slideMaster+xml"/>'
             '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-'
             'officedocument.presentationml.slideLayout+xml"/>'
             '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.'
             'theme+xml"/>'
             + "".join(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-'
                       f'officedocument.presentationml.slide+xml"/>' for i in range(1, len(slides) + 1))
             + "</Types>")
    presentation = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:presentation {_NS}>'
                    '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>'
                    + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, len(slides) + 1))
                    + '</p:sldIdLst><p:sldSz cx="9144000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/>'
                    '</p:presentation>')
    master = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sldMaster {_NS}>{_EMPTY_TREE}'
              '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
              'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" '
              'folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/>'
              '</p:sldLayoutIdLst></p:sldMaster>')
    layout = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sldLayout {_NS} type="blank" '
              f'preserve="1">{_EMPTY_TREE}<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", types)
        package.writestr("_rels/.rels", rels(rel("rId1", "officeDocument", "ppt/presentation.xml")))
        package.writestr("ppt/presentation.xml", presentation)
        package.writestr("ppt/_rels/presentation.xml.rels", rels(
            rel("rId1", "slideMaster", "slideMasters/slideMaster1.xml"),
            *[rel(f"rId{i + 1}", "slide", f"slides/slide{i}.xml") for i in range(1, len(slides) + 1)],
            rel(f"rId{len(slides) + 2}", "theme", "theme/theme1.xml")))
        package.writestr("ppt/slideMasters/slideMaster1.xml", master)
        package.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", rels(
            rel("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml"), rel("rId2", "theme", "../theme/theme1.xml")))
        package.writestr("ppt/slideLayouts/slideLayout1.xml", layout)
        package.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", rels(
            rel("rId1", "slideMaster", "../slideMasters/slideMaster1.xml")))
        package.writestr("ppt/theme/theme1.xml", _THEME)
        for i, (title, lines) in enumerate(slides, 1):
            package.writestr(f"ppt/slides/slide{i}.xml", _slide(title, lines))
            package.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", rels(
                rel("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml")))
    return len(slides)


def read_pptx(path) -> list[str]:
    """Texto de cada slide, na ordem da apresentação (lida pelo presentation.xml, não pelo nome do arquivo)."""
    path = Path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("PPTX indisponível ou grande demais.")
    with zipfile.ZipFile(path) as package:
        if sum(i.file_size for i in package.infolist()) > 4 * LIMIT:
            raise ValueError("PPTX expande demais.")
        ns = {"p": _P, "r": _R}
        order = ET.fromstring(package.read("ppt/presentation.xml")).findall("p:sldIdLst/p:sldId", ns)
        targets = {row.get("Id"): row.get("Target") for row in
                   ET.fromstring(package.read("ppt/_rels/presentation.xml.rels"))}
        out = []
        for slide in order:
            target = targets.get(slide.get(f"{{{_R}}}id"), "")
            if not re.fullmatch(r"slides/slide\d+\.xml", target or ""):
                raise ValueError("Slide fora do pacote.")
            tree = ET.fromstring(package.read("ppt/" + target))
            out.append("\n".join("".join(t.text or "" for t in p.iter(f"{{{_A}}}t"))
                                 for p in tree.iter(f"{{{_A}}}p")))
        return out


# ── Markdown ───────────────────────────────────────────────────────────────────────────────────────────
_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]<>#|])")


def _md(text: str) -> str:
    return _MD_SPECIAL.sub(r"\\\1", text)


def render_md(doc: dict, path) -> int:
    out = [f"# {_md(doc['title'])}", ""]
    for key in ("subtitle", "author"):
        if doc.get(key):
            out += [f"_{_md(doc[key])}_", ""]
    for b in doc["blocks"]:
        kind = b["type"]
        if kind == "heading":
            out += ["#" * (b["level"] + 1) + " " + _md(b["text"]), ""]
        elif kind == "paragraph":
            out += [_md(b["text"]), ""]
        elif kind in ("quote", "note"):
            out += ["> " + _md(line) for line in b["text"].splitlines()] + [""]
        elif kind == "code":
            fence = "~~~~" if "```" in b["text"] else "```"
            out += [fence, b["text"], fence, ""]
        elif kind == "list":
            out += [(f"{i}. " if b["ordered"] else "- ") + _md(item) for i, item in enumerate(b["items"], 1)] + [""]
        elif kind == "table":
            if b["caption"]:
                out += [f"**{_md(b['caption'])}**", ""]
            out += ["| " + " | ".join(_md(h) for h in b["header"]) + " |",
                    "|" + "---|" * len(b["header"])]
            out += ["| " + " | ".join(_md(c).replace("\n", " ") for c in row) + " |" for row in b["rows"]] + [""]
        elif kind == "chart":
            out += _lines_md(b)
        elif kind == "page_break":
            out += ["---", ""]
    if doc.get("references"):
        out += ["## Referências", ""] + [f"- {_md(r)}" for r in doc["references"]] + [""]
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(out))
    return 1


def _lines_md(block):
    return [f"**{_md(block['title'])}**", ""] + [f"- {_md(line)}" for line in _lines(block)[1:]] + [""]


def read_md(path) -> str:
    path = Path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("Markdown indisponível ou grande demais.")
    text = re.sub(r"(?m)^> ?", "", path.read_text(encoding="utf-8"))      # citações de várias linhas
    return re.sub(r"\\([\\`*_{}\[\]<>#|])", r"\1", text)


# ── CSV ────────────────────────────────────────────────────────────────────────────────────────────────
def _cell(value: str) -> str:
    return "'" + value if value.startswith(_FORMULA) else value


def tables(doc: dict) -> list[dict]:
    return [b for b in doc["blocks"] if b["type"] == "table"]


def render_csv(doc: dict, path) -> int:
    found = tables(doc)
    if not found:
        raise ValueError("CSV exige ao menos uma tabela no documento.")
    with Path(path).open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";", quoting=csv.QUOTE_MINIMAL)
        for n, block in enumerate(found):
            if n:
                writer.writerow([])
            writer.writerow([_cell(h) for h in block["header"]])
            writer.writerows([_cell(c) for c in row] for row in block["rows"])
    return len(found)


def read_csv(path) -> list[list[str]]:
    path = Path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("CSV indisponível ou grande demais.")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [row for row in csv.reader(stream, delimiter=";")]


# ── JSON ───────────────────────────────────────────────────────────────────────────────────────────────
def render_json(doc: dict, path) -> int:
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump({"formato": "creative-aix-documento", "versao": 2, "documento": doc}, stream,
                  ensure_ascii=False, indent=2)
    return 1


def read_json(path) -> dict:
    path = Path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("JSON indisponível ou grande demais.")
    return json.loads(path.read_text(encoding="utf-8"))


# ── Fachada ────────────────────────────────────────────────────────────────────────────────────────────
RENDER = {"pptx": render_pptx, "md": render_md, "csv": render_csv, "json": render_json}


def render(fmt: str, doc: dict, path) -> int:
    if fmt not in RENDER:
        raise ValueError("Formato não suportado: " + str(fmt))
    return RENDER[fmt](doc, path)


def read_text(path, fmt: str) -> str:
    """Texto do arquivo final (para marcadores de rascunho e leitura)."""
    if fmt == "pptx":
        return "\n".join(read_pptx(path))
    if fmt == "md":
        return read_md(path)
    if fmt == "csv":
        return "\n".join(";".join(row) for row in read_csv(path))
    if fmt == "json":
        return json.dumps(read_json(path), ensure_ascii=False)
    raise ValueError("Formato não suportado: " + str(fmt))


def verify(path, fmt: str, doc: dict | None = None) -> bool:
    """Formato válido e, com `doc`, fidelidade ao manifesto. Nunca levanta: arquivo ruim é False."""
    from core.document_model import texts
    squash = lambda s: re.sub(r"\s+", "", s)
    try:
        if fmt == "json":
            data = read_json(path)
            ok = isinstance(data, dict) and data.get("formato") == "creative-aix-documento" \
                and isinstance(data.get("documento"), dict)
            return ok and (doc is None or data["documento"] == json.loads(json.dumps(doc, ensure_ascii=False)))
        if fmt == "csv":
            rows = read_csv(path)
            if not rows:
                return False
            if doc is None:
                return True
            expected = []
            for n, block in enumerate(tables(doc)):
                expected += ([[]] if n else []) + [[_cell(h) for h in block["header"]]] + \
                    [[_cell(c) for c in row] for row in block["rows"]]
            return rows == expected
        body = read_text(path, fmt)
        if not body.strip():
            return False
        if doc is None:
            return True
        if fmt == "pptx":
            want = [t for title, lines in slides_of(doc) for t in [title, *lines]]
        else:
            want = texts(doc)
        actual = squash(body)
        return all(squash(t) in actual for t in want if t.strip())
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError, UnicodeDecodeError, csv.Error):
        return False
