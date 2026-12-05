"""
ContextManager v3 — Interpolação segura de contexto entre subtarefas.
MUDANÇAS v3:
- _sanitize_for_json(): escapa TODOS os caracteres problemáticos antes de interpolar
- Resolve "Invalid control character at line 1 column X"
- Trunca texto longo a 400 chars para evitar mensagens gigantes
- Gera summary automático quando texto > 400 chars
- Variáveis: output_text, output_summary, output_folder, output_path, output_files, output_url
"""

import os
import re
import json


_PATH_RE = re.compile(r'[A-Za-z]:[/\\][\w/\\ .()\-]+')
_FILE_EXTS = {
    ".html", ".css", ".js", ".ts", ".py", ".json", ".md", ".txt",
    ".xlsx", ".csv", ".pdf", ".docx", ".pptx", ".png", ".jpg",
    ".jpeg", ".gif", ".svg", ".mp4", ".mov", ".zip", ".exe",
}
_UNRESOLVED_VAR = re.compile(r'\{output_\w+_\d+\}')


def _clean_path(raw):
    p = raw.strip().replace("\\", "/")
    p = re.sub(r'[\s)\'",;:!?]+$', "", p)
    return p


def _extract_paths(text):
    found, seen = [], set()
    for m in _PATH_RE.finditer(text):
        p = _clean_path(m.group())
        if p and p not in seen: seen.add(p); found.append(p)
    return found


def _extract_urls(text):
    return re.findall(r'https?://[\w./\-?=&#%:@+]+', text)


def _sanitize_for_json(text):
    """Escapa texto para ser seguro dentro de string JSON.
    Remove caracteres de controle, escapa aspas e barras."""
    if not text:
        return ""
    # Remove caracteres de controle (0x00-0x1F exceto \n \r \t)
    clean = ""
    for ch in text:
        code = ord(ch)
        if code < 32:
            if ch == '\n': clean += "\\n"
            elif ch == '\r': clean += ""  # Remove \r
            elif ch == '\t': clean += " "  # Tab vira espaço
            else: clean += ""  # Remove outros controles
        elif ch == '"': clean += '\\"'
        elif ch == '\\': clean += '\\\\'
        else: clean += ch
    return clean


def _extract_text_content(step_results):
    """Extrai conteúdo textual útil dos resultados."""
    texts = []
    for r in step_results:
        r_str = str(r)
        clean = re.sub(r'^[🌐🐍✅❌⚠️📊📁📄⏳👁️📸⌨️🎯📦\s]+', '', r_str).strip()
        # Piloto do navegador: a trilha de acoes e log, nao conteudo para a proxima etapa
        clean = re.split(r'\nTrilha( \(\d+ turnos\))?:', clean)[0].strip()
        if len(clean) < 15: continue
        skip = ["ok", "digitou", "clicou", "aguard", "aberto", "focado",
                "enviado", "instalado", "failsafe", "timeout", "enter"]
        if any(s in clean.lower()[:30] for s in skip): continue
        texts.append(clean[:1500])
    return "\n".join(texts) if texts else ""


def _make_summary(text, max_len=400):
    """Cria resumo truncado do texto."""
    if not text or len(text) <= max_len:
        return text
    # Corta na última frase completa antes do limite
    truncated = text[:max_len]
    last_period = truncated.rfind('.')
    if last_period > max_len * 0.5:
        return truncated[:last_period + 1]
    return truncated + "..."


class ContextManager:
    def __init__(self):
        self._store = {}

    def extract(self, subtask_index, agent_name, step_results, engine_workspace, workspace_snapshot,
                *, verified_text=()):
        idx = subtask_index + 1
        result = {
            "agent": agent_name, "files": [], "folder": None,
            "url": None, "primary_path": None,
            "text": "", "summary": "", "output": list(step_results),
        }

        diagnostic_results = [r for r in step_results if r not in verified_text]
        all_text = " ".join(str(r) for r in diagnostic_results)
        delta = {k: v for k, v in engine_workspace.items() if k not in workspace_snapshot}
        ws_text = " ".join(str(v.get("result", "")) if isinstance(v, dict) else str(v) for v in delta.values())
        combined = f"{all_text} {ws_text}"

        # Typed artifacts are authoritative; human-readable logs are a compatibility fallback.
        for value in delta.values():
            artifacts = value.get('artifacts', {}) if isinstance(value, dict) else {}
            if isinstance(artifacts, dict):
                if isinstance(artifacts.get('documents'), list):
                    result.setdefault('documents', []).extend(artifacts['documents'])
                if isinstance(artifacts.get('url'), str):
                    result['url'] = artifacts['url']
                folder = artifacts.get('folder')
                if isinstance(folder, str) and os.path.isdir(folder):
                    result['folder'] = folder
                    result['primary_path'] = folder
                for path in artifacts.get('files', []):
                    if isinstance(path, str) and os.path.isfile(path) and path not in result['files']:
                        result['files'].append(path)

        # Caminhos
        seen = set()
        for p in _extract_paths(combined):
            if p in seen: continue
            seen.add(p)
            if os.path.isfile(p) and p not in result['files']:
                result["files"].append(p)
                if not result["primary_path"]: result["primary_path"] = p
            elif os.path.isdir(p):
                if not result["folder"]: result["folder"] = p
                if not result["primary_path"]: result["primary_path"] = p

        if result["folder"] and not result["files"]:
            try:
                for f in os.listdir(result["folder"]):
                    full = os.path.join(result["folder"], f).replace("\\", "/")
                    if os.path.isfile(full): result["files"].append(full)
            except: pass

        # URLs
        urls = _extract_urls(combined)
        if urls: result["url"] = urls[-1]

        # Texto
        full_text = "\n".join(verified_text) if verified_text else _extract_text_content(step_results)
        result["text"] = full_text
        result["summary"] = _make_summary(full_text, 400)

        # Fallback paths
        if not result["primary_path"]:
            for m in re.finditer(r'(?:✅|📁|📄|🐍|→)\s*([A-Za-z]:[/\\][\w/\\ .()\-]+)', combined):
                p = _clean_path(m.group(1))
                if os.path.exists(p):
                    if os.path.isdir(p):
                        result["folder"] = p; result["primary_path"] = p
                        try:
                            for f in os.listdir(p):
                                full = os.path.join(p, f).replace("\\", "/")
                                if os.path.isfile(full): result["files"].append(full)
                        except: pass
                    else:
                        result["files"].append(p); result["primary_path"] = p
                    break

        self._store[idx] = result

        _log = []
        if result["folder"]: _log.append(f"pasta={result['folder']}")
        if result["files"]: _log.append(f"arquivos={len(result['files'])}")
        if result["url"]: _log.append(f"url={result['url']}")
        if result["text"]: _log.append(f"texto={len(result['text'])} chars")
        print(f"  [ContextManager] Sub {idx} ({agent_name}): {', '.join(_log) or 'sem saídas detectadas'}")
        return result

    def prepare_subtask(self, subtask, subtask_index):
        primary = subtask.get("depends_on")
        dependencies = (*subtask.get("requires", []), primary)
        replacements = {}
        for dep in dependencies:
            if dep not in self._store:
                continue
            ctx = self._store[dep]
            fields = {
                "folder": ctx.get("folder"),
                "path": ctx.get("primary_path"),
                "files": next(iter(ctx.get("files") or []), ""),
                "all_files": ";".join(ctx.get("files") or []),
                "url": ctx.get("url"),
                "text": ctx.get("summary") or ctx.get("text"),
                "summary": ctx.get("summary"),
            }
            for name, value in fields.items():
                replacements[f"{{output_{name}_{dep}}}"] = _sanitize_for_json(value or "")
            if dep == primary:
                replacements["{output_search_content}"] = replacements[f"{{output_text_{dep}}}"]
        # Substituição única. Dados recuperados não podem introduzir novas referências.
        pattern = re.compile(r"\{output_(?:\w+_\d+|search_content)\}")
        raw = json.dumps(subtask, ensure_ascii=False)
        enriched = json.loads(pattern.sub(lambda m: replacements.get(m[0], "[conteudo indisponivel]"), raw))
        if primary in self._store:
            enriched = self._auto_inject(enriched, primary, self._store[primary])
        return enriched


        enriched = self._clean_unresolved(enriched)
        return enriched

    def _auto_inject(self, subtask, dep, ctx):
        params = dict(subtask.get("params", {}))
        if ctx.get("files") and "files" not in params: params["files"] = ctx["files"]
        if ctx.get("folder") and "source_folder" not in params: params["source_folder"] = ctx["folder"]
        if ctx.get("primary_path") and "source_path" not in params: params["source_path"] = ctx["primary_path"]
        if ctx.get("url") and "source_url" not in params: params["source_url"] = ctx["url"]
        if ctx.get("summary") and "source_text" not in params: params["source_text"] = ctx["summary"][:400]
        result = dict(subtask); result["params"] = params
        return result

    def _clean_unresolved(self, subtask):
        try:
            s = json.dumps(subtask, ensure_ascii=False)
            unresolved = _UNRESOLVED_VAR.findall(s)
            if unresolved:
                for var in unresolved:
                    print(f"  [ContextManager] Limpando variável não resolvida: {var}")
                    s = s.replace(var, "[conteudo indisponivel]")
                return json.loads(s)
        except: pass
        return subtask

    def get(self, idx): return self._store.get(idx, {})

    def persist_output(self, ledger, task_id, node, *, session):
        """Persiste referências verificáveis, sem copiar texto de arquivo para o checkpoint."""
        import hashlib
        from pathlib import Path
        from core.verification import bounded_content, file_identity
        from core.resumable_reads import _plain_source
        row = self.get(node)
        files = list(dict.fromkeys(row.get('files') or []))
        if not files or len(files) > 32:
            return
        resources = []
        for path in files:
            if not isinstance(path, str) or not Path(path).is_absolute() or not _plain_source(Path(path)):
                return
            identity, content = file_identity(path), bounded_content(path)
            if identity is None or content is None or identity != file_identity(path):
                return
            resources.append({'path': path, 'identity': identity, 'sha256': content})
        folder = row.get('folder') or str(Path(files[0]).parent)
        if (not isinstance(folder, str) or not _plain_source(Path(folder)) or not Path(folder).is_dir()
                or not all(Path(path).is_relative_to(Path(folder)) for path in files)):
            return
        primary = row.get('primary_path') or files[0]
        if primary not in files and primary != folder:
            return
        payload = {'version': 1, 'node': node, 'session': session, 'agent': row.get('agent'),
                   'resources': resources, 'documents': row.get('documents') or [],
                   'folder': folder, 'folder_identity': file_identity(folder)[:4], 'primary_path': primary}
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=True)
        if len(encoded.encode()) > 65536:
            return
        ledger.node_output(task_id, payload, hashlib.sha256(encoded.encode()).hexdigest())

    def restore_output(self, record, *, session, rehydrate=False):
        """Revalida cada recurso antes de reutilizar o binding de um efeito concluído."""
        import hashlib
        from pathlib import Path
        from core.verification import bounded_content, file_identity
        from core.resumable_reads import _plain_source
        from core.task_ledger import LedgerUnavailable
        payload = record.get('payload') or {}
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=True)
        if (len(encoded.encode()) > 65536 or payload.get('version') != 1
                or payload.get('session') != session or type(payload.get('node')) is not int
                or payload['node'] < 1 or hashlib.sha256(encoded.encode()).hexdigest() != record.get('digest')):
            raise LedgerUnavailable('Referência persistente de resultado inválida.')
        resources = payload.get('resources')
        if not isinstance(resources, list) or not 1 <= len(resources) <= 32:
            raise LedgerUnavailable('Recursos persistentes ausentes ou inválidos.')
        files = []
        for resource in resources:
            path = resource.get('path', '')
            if (not isinstance(path, str) or not Path(path).is_absolute() or not _plain_source(Path(path))
                    or list(file_identity(path) or ()) != resource.get('identity')
                    or bounded_content(path) != resource.get('sha256')
                    or list(file_identity(path) or ()) != resource.get('identity')):
                raise LedgerUnavailable('Resultado anterior mudou; retomada bloqueada para reconciliação.')
            files.append(path)
        documents = payload.get('documents') or []
        if documents:
            from core.document_artifact import resolve_artifact
            for document in documents:
                if str(resolve_artifact(document.get('artifact_id', ''), session)) not in files:
                    raise LedgerUnavailable('Documento fora das referências persistidas.')
        folder = payload.get('folder')
        primary = payload.get('primary_path')
        if (not isinstance(folder, str) or not _plain_source(Path(folder))
                or list((file_identity(folder) or ())[:4]) != payload.get('folder_identity')
                or not all(Path(path).is_relative_to(Path(folder)) for path in files)
                or (primary not in files and primary != folder)):
            raise LedgerUnavailable('Pasta ou binding anterior divergiu.')
        self._store[payload['node']] = {'agent': payload.get('agent'), 'files': files,
            'primary_path': primary, 'folder': folder, 'documents': documents,
            'text': '', 'summary': '', 'output': []}
        if rehydrate:
            # Reconstrói dados a partir das fontes revalidadas, sem duplicar seus textos no ledger.
            texts, structured, provenance = [], [], []
            remaining = 8192
            for resource in resources:
                path = resource['path']
                if Path(path).suffix.lower() not in ('.txt', '.md', '.json', '.csv', '.tsv') or remaining <= 0:
                    continue
                before = file_identity(path)
                try:
                    with open(path, encoding='utf-8') as stream:
                        data = stream.read(remaining)
                        complete = not stream.read(1)
                except (OSError, UnicodeError):
                    continue
                if before != file_identity(path) or bounded_content(path) != resource['sha256']:
                    raise LedgerUnavailable('Fonte mudou durante a recuperação do contexto.')
                from core.memory_retrieval import prompt_text
                texts.append(prompt_text(data))
                remaining -= len(data)
                provenance.append({'path': path, 'sha256': resource['sha256'], 'complete': complete,
                                   'trust': 'data', 'session': session})
                if Path(path).suffix.lower() == '.json' and complete:
                    try:
                        structured.append({'source': path, 'value': json.loads(prompt_text(data))})
                    except ValueError:
                        pass
            row = self._store[payload['node']]
            row.update(text='\n'.join(texts), summary=_make_summary('\n'.join(texts)),
                       structured=structured, provenance=provenance)

    def summary(self):
        return {idx: {"agent": c.get("agent"), "files": len(c.get("files",[])),
                "folder": c.get("folder"), "url": c.get("url"),
                "text_len": len(c.get("text","")), "summary_len": len(c.get("summary",""))}
                for idx, c in self._store.items()}
