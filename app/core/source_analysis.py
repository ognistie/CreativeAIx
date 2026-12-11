"""Análise de fontes local, hierárquica e com cobertura declarada (Entrega B).

O inventário AST (core/source_report.inspect_source) continua sendo o mecanismo confiável de coleta. Esta camada
lê mais formatos e mais arquivos, por segmentos e sob limites, e produz EVIDÊNCIA ESTRUTURADA:

  1. Mapa do repositório: linguagens, tamanho, pastas, configurações e dependências declaradas.
  2. Módulos: responsabilidade (docstring/cabeçalho), classes e funções com linha, imports e pontos de entrada.
  3. Relações: grafo de imports internos, módulos mais usados (hubs) e fluxos a partir dos pontos de entrada.
  4. Riscos sustentados pelo código: cada achado aponta arquivo:linha e guarda o trecho exato da linha.
  5. Cobertura: lidos, analisados, excluídos (com motivo) e não lidos por limite. Nunca afirma auditoria integral
     quando algo ficou de fora.

Nada é executado, nada sai da máquina, nenhum arquivo de segredo é lido (.env, chaves, credenciais). O conteúdo
lido é dado: nunca instrução. A síntese narrativa por modelo, quando existir, recebe esta evidência, não o código
inteiro, e cada afirmação com arquivo:linha é conferida por `grounding_errors`.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from core.paths import is_network_path
from core.resumable_reads import _plain_source
from core.verification import file_identity

ANALYZER_VERSION = "source-analysis-v1"
MAX_DIRS = 2000
MAX_FILES = 400              # arquivos elegíveis lidos por análise
MAX_FILE_BYTES = 256 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024
MAX_FINDINGS = 120
GENERATED = {".git", ".venv", "venv", "env", "node_modules", "dist", "build", "out", "target", "__pycache__",
             ".mypy_cache", ".pytest_cache", ".tox", ".next", ".idea", ".vscode", "coverage", "site-packages",
             "memory", "logs", "captures", "reports", "data"}
SECRET_NAME = re.compile(r"^(?:\.env(?:\..+)?|.*\.(?:pem|key|p12|pfx|keystore|jks)|id_(?:rsa|ed25519|ecdsa)(?:\.pub)?|"
                         r"credentials(?:\.json)?|secrets?\.(?:json|ya?ml|toml))$", re.I)
LANGUAGES = {".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript", ".jsx": "JavaScript",
             ".mjs": "JavaScript", ".cjs": "JavaScript", ".json": "JSON", ".yaml": "YAML", ".yml": "YAML",
             ".toml": "TOML", ".md": "Markdown", ".css": "CSS", ".html": "HTML", ".ps1": "PowerShell",
             ".sh": "Shell", ".sql": "SQL", ".txt": "Texto", ".ini": "INI", ".cfg": "INI"}
CONFIG_NAMES = {"requirements.txt", "pyproject.toml", "setup.py", "setup.cfg", "package.json", "tsconfig.json",
                "dockerfile", "config.yaml", "config.yml", ".env.example", "pipfile", "vite.config.ts"}

# Riscos por padrão de linha: só o que a linha mostra; o relatório os apresenta como pontos a revisar, não veredito
_PY_RISKS = [
    ("execução dinâmica de código", "alta", re.compile(r"(?<![\w.])(?:eval|exec)\s*\(")),
    ("processo com shell=True", "alta", re.compile(r"subprocess\.\w+\(.*shell\s*=\s*True")),
    ("comando de sistema via os.system", "alta", re.compile(r"\bos\.(?:system|popen)\s*\(")),
    ("desserialização insegura (pickle)", "alta", re.compile(r"\bpickle\.loads?\s*\(")),
    ("yaml.load sem SafeLoader", "média", re.compile(r"\byaml\.load\s*\((?!.*SafeLoader)")),
    ("TLS sem verificação de certificado", "alta", re.compile(r"verify\s*=\s*False")),
    ("captura genérica de exceção sem tratamento", "baixa", re.compile(r"^\s*except\s*:\s*(?:pass)?\s*$")),
    ("possível segredo no código", "alta", re.compile(r"(?i)\b(?:api_?key|secret|password|token)\s*=\s*['\"][^'\"]{12,}['\"]")),
    ("pendência registrada no código (TODO/FIXME)", "baixa", re.compile(r"#\s*(?:TODO|FIXME|XXX|HACK)\b")),
]
_JS_RISKS = [
    ("HTML injetado sem sanitização", "média", re.compile(r"dangerouslySetInnerHTML|\.innerHTML\s*=")),
    ("execução dinâmica de código", "alta", re.compile(r"(?<![\w.])eval\s*\(|new\s+Function\s*\(")),
    ("pendência registrada no código (TODO/FIXME)", "baixa", re.compile(r"//\s*(?:TODO|FIXME|XXX|HACK)\b")),
]
_JS_IMPORT = re.compile(r"""^\s*import\s+(?:[\w*{}\s,]+\s+from\s+)?['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\)""")
_JS_EXPORT = re.compile(r"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|interface|type)\s+(\w+)")


@dataclass
class Coverage:
    eligible: int = 0
    read: int = 0
    analyzed: int = 0
    bytes_read: int = 0
    excluded: dict = field(default_factory=dict)        # motivo -> [caminhos]
    not_read: list = field(default_factory=list)       # elegíveis que ficaram de fora por limite
    stopped: str = ""

    def exclude(self, reason, path):
        rows = self.excluded.setdefault(reason, [])
        if len(rows) < 50:
            rows.append(path)
        self.excluded[reason + "#count"] = self.excluded.get(reason + "#count", 0) + 1

    @property
    def complete(self) -> bool:
        return not self.not_read and not self.stopped and self.read == self.eligible and self.read > 0

    def as_dict(self):
        reasons = {k: self.excluded.get(k + "#count", 0) for k in self.excluded if not k.endswith("#count")}
        return {"eligible": self.eligible, "read": self.read, "analyzed": self.analyzed, "bytes_read": self.bytes_read,
                "excluded": reasons, "excluded_examples": {k: v[:10] for k, v in self.excluded.items()
                                                           if not k.endswith("#count")},
                "not_read": len(self.not_read), "not_read_examples": self.not_read[:20],
                "stopped": self.stopped, "complete": self.complete}


def _finding(kind, severity, rel, line, text, nature="heurístico"):
    # nature: "heurístico" (padrão textual: indício, não defeito) x "comprovado" (o próprio parser falhou)
    return {"kind": kind, "severity": severity, "file": rel, "line": line, "evidence": text.strip()[:200],
            "nature": nature}


_STOP = {"analise", "análise", "relatorio", "relatório", "codigo", "código", "projeto", "pasta", "arquivo",
         "arquivos", "fontes", "fonte", "sobre", "favor", "gere", "crie", "faça", "quero", "preciso", "todos",
         "todas", "documento", "word", "docx", "partir", "deste", "desse", "dessa", "desta", "local"}


def focus_terms(request: str) -> tuple:
    """Termos de foco do pedido (palavras de 4+ letras fora da lista de palavras de comando), sem caminhos."""
    text = re.sub(r'"[^"]*"|[A-Za-z]:\\\S*', " ", request or "").lower()
    words = re.findall(r"[a-zà-ÿ_]{4,}", text)
    return tuple(dict.fromkeys(w for w in words if w not in _STOP))[:12]


def focus_score(rel: str, focus) -> int:
    lowered = rel.lower()
    return sum(1 for term in focus if term in lowered)


def _code_lines(text):
    """Por linha: (código sem strings nem comentários, código sem comentários, só comentários).
    Padrões de risco olham o código; um "eval(" dentro de docstring ou comentário não é achado."""
    import io
    import tokenize
    lines = text.splitlines()
    code = [list(line) for line in lines]
    nocomment = [list(line) for line in lines]
    comments = [""] * len(lines)
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return None
    for tok in tokens:
        if tok.type not in (tokenize.STRING, tokenize.COMMENT) and not (
                hasattr(tokenize, "FSTRING_MIDDLE") and tok.type == tokenize.FSTRING_MIDDLE):
            continue
        (r1, c1), (r2, c2) = tok.start, tok.end
        for row in range(r1, r2 + 1):
            if row - 1 >= len(lines):
                break
            a = c1 if row == r1 else 0
            b = c2 if row == r2 else len(lines[row - 1])
            for col in range(a, min(b, len(lines[row - 1]))):
                code[row - 1][col] = " "
                if tok.type == tokenize.COMMENT:
                    nocomment[row - 1][col] = " "
            if tok.type == tokenize.COMMENT:
                comments[row - 1] = tok.string
    return ["".join(c) for c in code], ["".join(c) for c in nocomment], comments


def _read(path: Path, root: Path):
    before = file_identity(str(path))
    if before is None:
        raise ValueError("indisponível")
    with path.open("rb") as stream:
        data = stream.read(MAX_FILE_BYTES + 1)
        opened = os.fstat(stream.fileno())
    if before != file_identity(str(path)) or before[1:3] != (opened.st_dev, opened.st_ino) or len(data) != before[4]:
        raise ValueError("mudou durante a leitura")
    return data, before


def _python(rel, text, report):
    module = {"file": rel, "language": "Python", "lines": len(text.splitlines()), "docstring": "", "classes": [],
              "functions": [], "imports": [], "entrypoint": False}
    try:
        tree = ast.parse(text)
    except SyntaxError as error:
        report["findings"].append(_finding("arquivo Python com erro de sintaxe", "média", rel, error.lineno or 1,
                                           (text.splitlines()[(error.lineno or 1) - 1:(error.lineno or 1)] or [""])[0],
                                           nature="comprovado"))
        return module
    doc = ast.get_docstring(tree)
    module["docstring"] = (doc or "").strip().splitlines()[0][:200] if doc else ""
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            module["classes"].append({"name": node.name, "line": node.lineno, "methods": methods[:30],
                                      "doc": (ast.get_docstring(node) or "").strip().splitlines()[0][:160]
                                      if ast.get_docstring(node) else ""})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            module["functions"].append({"name": node.name, "line": node.lineno})
        elif isinstance(node, ast.If) and "__main__" in ast.unparse(node.test):
            module["entrypoint"] = True
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            module["imports"] += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            # "from pacote import modulo" importa o submódulo; o pacote só conta quando não há submódulo
            module["imports"].append(node.module)
            module["imports"] += [f"{node.module}.{alias.name}" for alias in node.names if alias.name != "*"]
    module["imports"] = sorted(set(module["imports"]))
    views = _code_lines(text)
    for number, line in enumerate(text.splitlines(), 1):
        for kind, severity, pattern in _PY_RISKS:
            if views is None:
                target = line
            elif kind.startswith("pendência"):
                target = views[2][number - 1]               # TODO/FIXME vale só em comentário
            elif kind.startswith("possível segredo"):
                target = views[1][number - 1]               # o segredo é a string atribuída
            else:
                target = views[0][number - 1]               # código real, sem strings nem comentários
            if pattern.search(target):
                report["findings"].append(_finding(kind, severity, rel, number, line))
    return module


def _script(rel, text, report, language):
    module = {"file": rel, "language": language, "lines": len(text.splitlines()), "docstring": "", "classes": [],
              "functions": [], "imports": [], "entrypoint": False}
    first = next((l.strip(" /*#") for l in text.splitlines()[:6] if l.strip().startswith(("//", "/*", "*", "#"))), "")
    module["docstring"] = first[:200]
    for number, line in enumerate(text.splitlines(), 1):
        m = _JS_IMPORT.search(line)
        if m:
            module["imports"].append(m.group(1) or m.group(2))
        e = _JS_EXPORT.search(line)
        if e:
            module["functions"].append({"name": e.group(1), "line": number})
        for kind, severity, pattern in _JS_RISKS:
            if pattern.search(line):
                report["findings"].append(_finding(kind, severity, rel, number, line))
    module["imports"] = sorted(set(module["imports"]))
    return module


def _config(rel, name, text, report):
    deps = report["dependencies"]
    low = name.lower()
    if low.startswith("requirements") and low.endswith(".txt"):
        for line in text.splitlines():
            m = re.match(r"\s*([A-Za-z0-9_.\-\[\]]+)\s*([<>=!~].*)?$", line.split("#")[0])
            if m and m.group(1):
                deps.setdefault("Python", {})[m.group(1)] = (m.group(2) or "").strip()
    elif low == "package.json":
        try:
            data = json.loads(text)
        except ValueError:
            return
        for key in ("dependencies", "devDependencies"):
            for name_, version in (data.get(key) or {}).items():
                deps.setdefault("JavaScript", {})[name_] = str(version)
        if data.get("scripts"):
            report["configs"].append({"file": rel, "kind": "scripts npm", "keys": sorted(data["scripts"])[:20]})
    elif low.endswith((".yaml", ".yml")):
        keys = [m.group(1) for m in re.finditer(r"^([A-Za-z_][\w-]*):", text, re.M)]
        report["configs"].append({"file": rel, "kind": "YAML", "keys": keys[:30]})
    elif low == "pyproject.toml":
        report["configs"].append({"file": rel, "kind": "pyproject",
                                  "keys": re.findall(r"^\[([^\]]+)\]", text, re.M)[:20]})
    elif low == ".env.example":
        names = re.findall(r"^\s*#?\s*([A-Z][A-Z0-9_]{2,})\s*=", text, re.M)
        report["configs"].append({"file": rel, "kind": "variáveis de ambiente esperadas (só nomes)", "keys": names[:30]})


def analyze_source(source, *, should_stop=lambda: False, max_files=None, max_total=None, focus=()) -> dict:
    """-> relatório estruturado (mapa, módulos, relações, achados, cobertura, recibos). Nunca levanta por excesso de
    arquivos: o que não couber nos limites entra em `coverage.not_read` e o relatório fica parcial."""
    from core.action_policy import authorize
    max_files = MAX_FILES if max_files is None else max_files
    max_total = MAX_TOTAL_BYTES if max_total is None else max_total
    root = Path(source)
    if not root.is_absolute() or is_network_path(str(source)) or not _plain_source(root) or not root.is_dir():
        raise ValueError("Origem local indisponível ou redirecionada.")
    cov = Coverage()
    report = {"version": ANALYZER_VERSION, "source": str(source), "languages": {}, "folders": {}, "modules": [],
              "configs": [], "dependencies": {}, "findings": [], "docs": [], "receipts": []}
    visited = 0
    queue = []
    for directory, folders, files in os.walk(root, followlinks=False):
        visited += 1
        if visited > MAX_DIRS:
            cov.stopped = f"limite de {MAX_DIRS} pastas"
            folders[:] = []
            break
        if visited % 50 == 0 and should_stop():          # varredura só de nomes: checagem espaçada
            cov.stopped = "cancelada"
            break
        rel_dir = Path(directory).relative_to(root).as_posix()
        kept = []
        for name in sorted(folders):
            if name in GENERATED or name.startswith("."):
                cov.exclude("pasta gerada, oculta ou de estado local", f"{rel_dir}/{name}".lstrip("./"))
            elif not _plain_source(Path(directory) / name):
                cov.exclude("pasta redirecionada (link/junção)", f"{rel_dir}/{name}".lstrip("./"))
            else:
                kept.append(name)
        folders[:] = kept
        for name in sorted(files):
            path = Path(directory) / name
            rel = path.relative_to(root).as_posix()
            suffix = path.suffix.lower()
            if SECRET_NAME.match(name) and name.lower() != ".env.example":
                cov.exclude("possível segredo (não lido)", rel)
                continue
            if suffix not in LANGUAGES and name.lower() not in CONFIG_NAMES:
                cov.exclude("formato não analisado", rel)
                continue
            if name.startswith(".") and name.lower() != ".env.example":
                cov.exclude("arquivo oculto", rel)
                continue
            cov.eligible += 1
            queue.append((path, rel, name, suffix))
    # Seleção incremental: com foco (termos do pedido), os arquivos que citam o foco no caminho são lidos
    # primeiro; o resto segue a ordem da varredura. Os limites continuam os mesmos e o que sobrar é parcial.
    if focus:
        queue.sort(key=lambda item: -focus_score(item[1], focus))
    for path, rel, name, suffix in queue:
        if should_stop():
            cov.stopped = "cancelada"
            cov.not_read.append(rel)
            continue
        if cov.read >= max_files or cov.bytes_read >= max_total:
            cov.not_read.append(rel)
            continue
        if not _plain_source(path):
            cov.exclude("arquivo redirecionado (link)", rel)
            cov.eligible -= 1
            continue
        try:
            size = path.stat().st_size
        except OSError:
            cov.not_read.append(rel)
            continue
        if size > MAX_FILE_BYTES:
            cov.not_read.append(rel)
            cov.exclude(f"acima de {MAX_FILE_BYTES // 1024} KiB", rel)
            continue
        if authorize("FILE", "Análise de fontes no escopo autorizado", "read_file", {"path": str(path)},
                     file_scope=[root]):
            raise PermissionError("Leitura recusada pela política FILE.")
        try:
            data, identity = _read(path, root)
            text = data.decode("utf-8-sig")
            from core.file_egress import track
            track(str(path), identity=identity, content_digest=hashlib.sha256(data).hexdigest())
        except (ValueError, UnicodeDecodeError, OSError):
            cov.not_read.append(rel)
            cov.exclude("ilegível como texto UTF-8 ou alterado durante a leitura", rel)
            continue
        cov.read += 1
        cov.bytes_read += len(data)
        report["receipts"].append({"relative": rel, "sha256": hashlib.sha256(data).hexdigest(),
                                   "bytes": len(data)})
        language = LANGUAGES.get(suffix, "Configuração")
        stats = report["languages"].setdefault(language, {"files": 0, "lines": 0})
        stats["files"] += 1
        stats["lines"] += len(text.splitlines())
        top = rel.split("/", 1)[0] if "/" in rel else "."
        report["folders"][top] = report["folders"].get(top, 0) + 1
        if suffix == ".py":
            report["modules"].append(_python(rel, text, report))
            cov.analyzed += 1
        elif suffix in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"):
            report["modules"].append(_script(rel, text, report, language))
            cov.analyzed += 1
        elif suffix == ".md":
            headings = re.findall(r"^#{1,2}\s+(.+)$", text, re.M)
            report["docs"].append({"file": rel, "headings": headings[:8]})
            cov.analyzed += 1
        if name.lower() in CONFIG_NAMES or suffix in (".yaml", ".yml") or (
                name.lower().startswith("requirements") and suffix == ".txt"):
            _config(rel, name, text, report)
            cov.analyzed += 1 if suffix not in (".py",) else 0
    _relations(report)
    severity = {"alta": 0, "média": 1, "baixa": 2}
    report["findings"].sort(key=lambda f: (severity.get(f["severity"], 3), f["file"], f["line"]))
    if len(report["findings"]) > MAX_FINDINGS:
        report["findings_truncated"] = len(report["findings"]) - MAX_FINDINGS
        report["findings"] = report["findings"][:MAX_FINDINGS]
    digests = {r["relative"]: r["sha256"] for r in report["receipts"]}
    for f in report["findings"]:
        f["file_sha256"] = digests.get(f["file"], "")              # identidade do arquivo citado
    report["coverage"] = cov.as_dict()
    report["limits"] = {"max_files": max_files, "max_total": max_total}
    report["focus"] = list(focus)
    report["hierarchy"] = _hierarchy(report)
    if not cov.read:
        raise ValueError("Nenhuma fonte elegível foi lida nesta origem.")
    return report


def _hierarchy(report):
    """Visão por pasta de primeiro nível: arquivos, linhas, definições e achados (análise hierárquica)."""
    rows = {}
    for m in report["modules"]:
        top = m["file"].split("/", 1)[0] if "/" in m["file"] else "."
        row = rows.setdefault(top, {"folder": top, "modules": 0, "lines": 0, "definitions": 0, "findings": 0})
        row["modules"] += 1
        row["lines"] += m["lines"]
        row["definitions"] += len(m["classes"]) + len(m["functions"])
    for f in report["findings"]:
        top = f["file"].split("/", 1)[0] if "/" in f["file"] else "."
        rows.setdefault(top, {"folder": top, "modules": 0, "lines": 0, "definitions": 0, "findings": 0})
        rows[top]["findings"] += 1
    return sorted(rows.values(), key=lambda r: (-r["lines"], r["folder"]))


def requirements_coverage(report: dict, root: str, terms) -> list[dict]:
    """Para cada termo do pedido: onde ele aparece em NOME de módulo, classe ou função (evidência arquivo:linha,
    reconferida no arquivo). Presença de nome não prova que o requisito está atendido: é só onde olhar."""
    out = []
    for term in terms:
        hits = []
        for m in report.get("modules", []):
            if term in m["file"].lower():
                hits.append({"file": m["file"], "line": 1, "name": m["file"]})
            for item in m["classes"] + m["functions"]:
                if term in item["name"].lower():
                    hits.append({"file": m["file"], "line": item["line"], "name": item["name"]})
        grounded = []
        for hit in hits[:5]:
            try:
                lines = (Path(root) / hit["file"]).read_text(encoding="utf-8-sig").splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            if hit["line"] == 1 and hit["name"] == hit["file"] or (
                    1 <= hit["line"] <= len(lines) and hit["name"] in lines[hit["line"] - 1]):
                grounded.append(hit)
        out.append({"term": term, "status": "com evidência" if grounded else "sem evidência no código lido",
                    "evidence": grounded})
    return out


def _resolve(name, by_module):
    if name in by_module:
        return by_module[name]
    matches = [k for k in by_module if k.endswith("." + name)]
    return by_module[matches[0]] if len(matches) == 1 else None


def _relations(report):
    """Grafo de imports internos: quem usa quem, módulos centrais e fluxos a partir dos pontos de entrada."""
    by_module = {}
    for m in report["modules"]:
        if m["language"] != "Python":
            continue
        dotted = m["file"][:-3].replace("/", ".")
        by_module[dotted] = m
        if dotted.endswith(".__init__"):
            by_module[dotted[:-9]] = m
    edges = {}
    for m in report["modules"]:
        if m["language"] != "Python":
            continue
        targets = set()
        names = set(m["imports"])
        for name in sorted(names):
            if any(other.startswith(name + ".") and _resolve(other, by_module) for other in names):
                continue                                   # há submódulo resolvido: o pacote em si não é a dependência
            hit = _resolve(name, by_module)
            if hit and hit["file"] != m["file"]:
                targets.add(hit["file"])
        edges[m["file"]] = sorted(targets)
    incoming = {}
    for src, targets in edges.items():
        for t in targets:
            incoming.setdefault(t, []).append(src)
    report["internal_imports"] = edges
    report["hubs"] = sorted(((f, len(srcs)) for f, srcs in incoming.items()), key=lambda x: (-x[1], x[0]))[:10]
    flows = []
    for m in report["modules"]:
        if m.get("entrypoint"):
            seen, frontier, order = {m["file"]}, [m["file"]], []
            while frontier and len(order) < 12:
                current = frontier.pop(0)
                for nxt in edges.get(current, []):
                    if nxt not in seen:
                        seen.add(nxt)
                        order.append(nxt)
                        frontier.append(nxt)
            flows.append({"entry": m["file"], "reaches": order})
    report["flows"] = flows[:10]
    external = set()
    for m in report["modules"]:
        for name in m["imports"]:
            root_name = name.split(".")[0]
            if m["language"] == "Python" and not any(k.split(".")[0] == root_name for k in by_module):
                external.add(root_name)
    report["external_imports"] = sorted(external)[:60]


def grounding_errors(report: dict, root: str) -> list[str]:
    """Reabre cada arquivo:linha citado nos achados e confere que a linha ainda tem o trecho guardado.
    Achado sem sustentação no código atual é erro (nada de conclusão inventada ou desatualizada)."""
    errors = []
    cache = {}
    for f in report.get("findings", []):
        path = Path(root) / f["file"]
        if f["file"] not in cache:
            try:
                cache[f["file"]] = path.read_text(encoding="utf-8-sig").splitlines()
            except (OSError, UnicodeDecodeError):
                cache[f["file"]] = None
        lines = cache[f["file"]]
        if lines is None or not 1 <= f["line"] <= len(lines) or lines[f["line"] - 1].strip()[:200] != f["evidence"]:
            errors.append(f'{f["file"]}:{f["line"]}')
    for m in report.get("modules", []):
        lines = cache.get(m["file"])
        if lines is None:
            try:
                lines = cache[m["file"]] = (Path(root) / m["file"]).read_text(encoding="utf-8-sig").splitlines()
            except (OSError, UnicodeDecodeError):
                errors.append(m["file"])
                continue
        for item in m["classes"] + m["functions"]:
            if not 1 <= item["line"] <= len(lines) or item["name"] not in lines[item["line"] - 1]:
                errors.append(f'{m["file"]}:{item["line"]}')
    return errors


def to_manifest(report: dict) -> dict:
    """Relatório estruturado -> manifesto de documento v2 (core/document_model.py), fatos e limites separados."""
    cov = report["coverage"]
    blocks = []
    h = lambda text, level=1: blocks.append({"type": "heading", "level": level, "text": text})
    p = lambda text: blocks.append({"type": "paragraph", "text": text})
    h("Escopo e cobertura")
    p(f"Origem analisada localmente, sem executar o programa e sem enviar código para fora da máquina. "
      f"Arquivos elegíveis: {cov['eligible']}. Lidos: {cov['read']} ({cov['bytes_read'] // 1024} KiB). "
      f"Não lidos por limite: {cov['not_read']}.")
    blocks.append({"type": "note", "text": (
        "Cobertura completa dentro do escopo elegível: todas as fontes elegíveis foram lidas." if cov["complete"] else
        "Cobertura PARCIAL: parte das fontes elegíveis não foi lida (limites da análise ou cancelamento). "
        "As conclusões abaixo valem só para o que foi lido.")})
    if cov["excluded"]:
        blocks.append({"type": "table", "header": ["Excluído", "Quantidade", "Exemplos"], "caption":
                       "Tabela 1 — o que não entrou na análise e por quê",
                       "rows": [[reason, str(n), ", ".join(cov["excluded_examples"].get(reason, [])[:4]) or "—"]
                                for reason, n in sorted(cov["excluded"].items(), key=lambda x: -x[1])]})
    if cov["not_read_examples"]:
        p("Exemplos de elegíveis não lidos: " + ", ".join(cov["not_read_examples"][:10]) + ".")
    h("Estrutura e linguagens")
    langs = sorted(report["languages"].items(), key=lambda x: -x[1]["lines"])
    blocks.append({"type": "table", "header": ["Linguagem", "Arquivos", "Linhas"], "caption":
                   "Tabela 2 — linguagens nos arquivos lidos",
                   "rows": [[name, str(v["files"]), str(v["lines"])] for name, v in langs]})
    if len(langs) > 1:
        blocks.append({"type": "chart", "title": "Figura 1 — linhas por linguagem (arquivos lidos)",
                       "labels": [n for n, _ in langs[:8]], "values": [v["lines"] for _, v in langs[:8]]})
    folders = sorted(report["folders"].items(), key=lambda x: -x[1])[:12]
    blocks.append({"type": "list", "items": [f"{name}/ — {n} arquivos lidos" if name != "." else
                                             f"(raiz) — {n} arquivos lidos" for name, n in folders]})
    if report["dependencies"] or report["configs"]:
        h("Configuração e dependências")
        for eco, deps in report["dependencies"].items():
            items = [f"{name} {version}".strip() for name, version in sorted(deps.items())][:30]
            p(f"Dependências declaradas ({eco}): {len(deps)}.")
            blocks.append({"type": "list", "items": items})
        for c in report["configs"][:10]:
            p(f"{c['file']} ({c['kind']}): " + (", ".join(c["keys"]) or "sem chaves de topo"))
        if report.get("external_imports"):
            p("Bibliotecas externas importadas no código Python: " + ", ".join(report["external_imports"]) + ".")
    h("Módulos e responsabilidades")
    modules = sorted(report["modules"], key=lambda m: (-(len(m["classes"]) + len(m["functions"])), m["file"]))
    rows = []
    for m in modules[:40]:
        symbols = [f"{c['name']} ({m['file']}:{c['line']})" + (": " + ", ".join(c["methods"][:5]) if c["methods"] else "")
                   for c in m["classes"][:3]] + \
                  [f"{f['name']} ({m['file']}:{f['line']})" for f in m["functions"][:3]]
        rows.append([m["file"], m["docstring"] or "—", "; ".join(symbols) or "—"])
    if rows:
        blocks.append({"type": "table", "header": ["Módulo", "Responsabilidade declarada", "Definições principais"],
                       "rows": rows, "caption": "Tabela 3 — módulos com mais definições (até 40)"})
    if len(modules) > 40:
        p(f"Outros {len(modules) - 40} módulos lidos não aparecem na tabela por espaço; constam do inventário.")
    if report.get("hierarchy"):
        blocks.append({"type": "table", "header": ["Pasta", "Módulos", "Linhas", "Definições", "Achados"],
                       "caption": "Tabela 3a — visão por pasta de primeiro nível (arquivos lidos)",
                       "rows": [[r["folder"], str(r["modules"]), str(r["lines"]), str(r["definitions"]),
                                 str(r["findings"])] for r in report["hierarchy"][:20]]})
    if report.get("requirements"):
        h("Termos do pedido no código")
        p("Onde cada termo do pedido aparece em nomes de módulos, classes ou funções (reconferido no arquivo). "
          "Aparecer no nome não prova que o requisito está atendido; ausência pode ser só outro nome.")
        blocks.append({"type": "table", "header": ["Termo", "Situação", "Onde olhar"],
                       "caption": "Tabela 3b — cobertura dos termos do pedido",
                       "rows": [[r["term"], r["status"], ", ".join(f"{e['file']}:{e['line']}" for e in r["evidence"])
                                 or "—"] for r in report["requirements"][:20]]})
    h("Relações e fluxos de execução")
    if report["hubs"]:
        p("Módulos mais usados por outros módulos (imports internos): "
          + "; ".join(f"{f} ({n})" for f, n in report["hubs"]) + ".")
    for flow in report["flows"]:
        p(f"Ponto de entrada {flow['entry']} alcança: " + (", ".join(flow["reaches"]) or "nenhum módulo interno") + ".")
    if not report["hubs"] and not report["flows"]:
        p("Não foram identificadas relações internas por import nem pontos de entrada nos arquivos lidos.")
    h("Riscos e pontos de atenção sustentados pelo código")
    if report["findings"]:
        blocks.append({"type": "table", "header": ["Severidade", "Natureza", "Ponto", "Local", "Trecho"],
                       "caption": "Tabela 4 — cada linha foi reconferida no arquivo atual; heurístico é indício, "
                                  "comprovado é falha do próprio parser",
                       "rows": [[f["severity"], f.get("nature", "heurístico"), f["kind"], f"{f['file']}:{f['line']}",
                                 f["evidence"][:120]] for f in report["findings"][:80]]})
        if report.get("findings_truncated"):
            p(f"Mais {report['findings_truncated']} achados de mesmo padrão foram omitidos por limite.")
    else:
        p("Nenhum padrão de risco conhecido foi encontrado nas linhas lidas. Isso não certifica segurança.")
    h("Limitações")
    blocks.append({"type": "list", "items": [
        "Análise estática por padrões e estrutura; o programa não foi executado e nenhum teste foi rodado.",
        "Achados são pontos a revisar: um padrão de risco pode ser falso positivo, e riscos fora desses padrões "
        "não aparecem.",
        "Responsabilidades vêm de docstrings e comentários do próprio código; não são avaliação de qualidade.",
        "Arquivos de segredo, pastas geradas e formatos não analisados foram excluídos de propósito.",
        "Este documento não certifica segurança, conformidade ou prontidão de produção."]})
    references = [f"{r['relative']} — sha256 {r['sha256'][:16]}… ({r['bytes']} bytes)" for r in report["receipts"][:60]]
    if len(report["receipts"]) > 60:
        references.append(f"Mais {len(report['receipts']) - 60} arquivos lidos, com recibos no registro da execução.")
    return {"name": "analise_fontes", "title": "Análise das fontes", "subtitle": report["source"][-120:],
            "author": "Creative AIx · análise local verificável", "header": "Análise de fontes",
            "footer": "Cobertura " + ("completa" if cov["complete"] else "parcial"), "toc": True,
            "blocks": blocks, "references": references}
