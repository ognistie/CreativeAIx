"""Classificação do resultado observado na fronteira de execução."""
import hashlib
import os
import stat
from enum import IntEnum


class EvidenceLevel(IntEnum):
    DECLARED = 0
    OPERATIONAL = 1
    OBSERVED = 2
    INDEPENDENT = 3
    OBJECTIVE = 4


def evidence_level(result: dict, independent: dict | None = None) -> EvidenceLevel:
    outcome = classify(result)
    if outcome not in ("verified", "operational"):
        return EvidenceLevel.DECLARED
    if (outcome == "verified" and independent and independent.get("ok") is True
            and independent.get("method") != "destination_present_source_absent"):
        return EvidenceLevel.INDEPENDENT
    return EvidenceLevel.OBSERVED if outcome == "verified" else EvidenceLevel.OPERATIONAL


def file_identity(path: str) -> tuple | None:
    try:
        info = os.stat(path, follow_symlinks=False)
        return (os.path.normcase(os.path.realpath(path)), info.st_dev, info.st_ino,
                info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    except OSError:
        return None


def file_copy(source: str, destination: str, original: os.stat_result) -> bool:
    """Confere conteúdo de cópias regulares pequenas e estabilidade da origem."""
    if original.st_size > 16 * 1024 * 1024:
        return False
    def identity(info):
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    try:
        with open(source, "rb") as origin, open(destination, "rb") as copy:
            if identity(os.fstat(origin.fileno())) != identity(original):
                return False
            copy_before = os.fstat(copy.fileno())
            if original.st_size != copy_before.st_size:
                return False
            # Limita inclusive arquivos modificados por outro processo durante a conferência.
            left, right = origin.read(original.st_size + 1), copy.read(original.st_size + 1)
            return (len(left) == len(right) == original.st_size
                    and hashlib.sha256(left).digest() == hashlib.sha256(right).digest()
                    and identity(os.stat(source)) == identity(original)
                    and identity(os.stat(destination)) == identity(copy_before))
    except OSError:
        return False


def bounded_content(path: str) -> str | None:
    """Hash de arquivo regular pequeno, estável durante a leitura e sem link final."""
    before = file_identity(path)
    if before is None or not stat.S_ISREG(before[3]) or before[4] > 16 * 1024 * 1024:
        return None
    try:
        with open(path, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (info.st_dev, info.st_ino) != before[1:3]:
                return None
            data = stream.read(before[4] + 1)
        return hashlib.sha256(data).hexdigest() if len(data) == before[4] and file_identity(path) == before else None
    except OSError:
        return None


def classify(result: dict) -> str:
    status = result.get("status")
    if status in ("simulated", "cancelled", "timeout", "action_limit", "budget_limit"):
        return status
    if status in ("rejected", "needs_confirmation"):
        return "policy_stop"
    if status in ("uncertain", "partial"):
        return status
    if result.get("false_success") is True:
        return "false_success"
    if result.get("success") is True:
        return "verified" if result.get("verified") is True else "observed" if result.get("executor_confirmed") else "operational"
    if result.get("effect_started") is False:
        return "pre_effect_failure"
    return "unverified_failure"


# ── Verificação independente (Phase VI.2) ─────────────────────────────────────────────────────────
# Uma segunda conferência, fora do handler que executou: observa o estado final do recurso. O executor deixa de
# ser a única fonte de verdade; divergência vira "falso sucesso" e o passo deixa de contar como verificado.
VERIFIER_VERSION = "independent-v4"


def revert_contract(folder):
    """Captura externa ao handler da versão que poderá ser desfeita."""
    import json
    from pathlib import Path
    from core.project_versions import VERSIONS_DIR, _versions, safe_rel
    folder = os.path.realpath(folder)
    versions = _versions(folder)
    if not versions:
        return None
    path = Path(folder) / VERSIONS_DIR / versions[-1] / 'manifest.json'
    if path.stat().st_size > 65536:
        return None
    before = file_identity(str(path))
    manifest = json.loads(path.read_text(encoding='utf-8'))
    changed, created = manifest.get('changed'), manifest.get('created')
    hashes = manifest.get('before_hashes')
    if (not isinstance(changed, list) or not isinstance(created, list) or not isinstance(hashes, dict)
            or not changed + created or len(changed + created) > 100
            or any(not isinstance(p, str) or not safe_rel(folder, p) for p in changed + created)
            or any(not isinstance(hashes.get(p), str) or len(hashes[p]) != 64 for p in changed)
            or file_identity(str(path)) != before):
        return None
    return {'manifest': str(path), 'changed': changed, 'created': created, 'hashes': hashes,
            'folder_identity': file_identity(folder)[:4]}


def normalize_manifest(manifest):
    from core.document_model import normalize
    return normalize(manifest)


def independent_check(action: str, params: dict, result: dict) -> dict | None:
    """-> {action, resource, method, observed, ok, version, at} ou None quando não há verificador para a ação.
    Só leitura, limitada (16 MiB); nunca repete nem desfaz o efeito."""
    from datetime import datetime
    from pathlib import Path
    from core.automation_files import expand

    def record(resource, method, ok, observed):
        return {"action": action, "resource": str(resource)[:300], "method": method, "observed": observed,
                "ok": bool(ok), "version": VERIFIER_VERSION, "at": datetime.now().isoformat(timespec="seconds")}

    p = params if isinstance(params, dict) else {}
    try:
        if action == 'revert_project':
            from core.project_versions import safe_rel
            folder, contract = p.get('folder', ''), p.get('_revert_contract')
            ok = isinstance(contract, dict) and tuple(contract.get('folder_identity') or ()) == (file_identity(folder) or ())[:4]
            if ok:
                import json
                manifest = json.loads(Path(contract['manifest']).read_text(encoding='utf-8'))
                ok = (manifest.get('status') == 'reverted' and manifest.get('changed') == contract['changed']
                      and manifest.get('created') == contract['created']
                      and manifest.get('before_hashes') == contract['hashes'])
                for rel in contract['changed']:
                    path = safe_rel(folder, rel)
                    ok = ok and bool(path) and bounded_content(path) == contract['hashes'][rel]
                for rel in contract['created']:
                    ok = ok and not os.path.lexists(os.path.join(folder, rel))
            return record(folder, 'versioned_restore_hashes_and_absences', ok,
                          'Versão anterior conferida' if ok else 'Restauração não corresponde à versão anterior')
        if action == 'delete_file':
            path = expand(p.get('path', ''))
            before = p.get('_pre_effect_identity')
            ok = bool(before) and os.path.isabs(path) and not os.path.lexists(path)
            return record(path, 'preexisting_resource_absent', ok,
                          'Recurso anterior ausente. Restaurabilidade na lixeira não foi comprovada.' if ok
                          else 'Ausência ou identidade anterior não comprovada.')
        if action == 'create_source_report':
            # Refaz a análise sobre o código atual: mesmos recibos e manifesto, achados ainda sustentados
            # (arquivo:linha) e todo texto do manifesto no documento. Cobertura e semântica ficam declaradas.
            from core.source_analysis import analyze_source, focus_terms, grounding_errors, requirements_coverage, to_manifest
            from core.document_artifact import verify_pdf
            from core.document_model import cell_words, texts, verify_docx
            evidence = result.get('source_evidence') or {}
            limits = evidence.get('limits') or {}
            focus = (focus_terms(p['_source_request']) if '_source_request' in p
                     else tuple(evidence.get('focus') or ()))
            if (len(focus) > 12 or any(not isinstance(term, str) or len(term) > 64 for term in focus)
                    or tuple(evidence.get('focus') or ()) != tuple(focus)):
                return record(p.get('source', ''), 'source_request_binding', False, 'Foco da análise divergiu do pedido.')
            report = analyze_source(p.get('source', ''), max_files=limits.get('max_files'),
                                    max_total=limits.get('max_total'), focus=focus)
            report['requirements'] = requirements_coverage(report, p.get('source', ''), focus)
            manifest = to_manifest(report)
            files = (result.get('artifacts') or {}).get('files') or []
            canonical = normalize_manifest(manifest)
            expected = texts(canonical)
            rendered = len(files) == 1 and (verify_docx(files[0], expected) if files[0].lower().endswith('.docx')
                                            else verify_pdf(files[0], texts(canonical, cells=False) + cell_words(canonical),
                                                            furniture=(canonical.get('header'), canonical.get('footer'))))
            ok = (evidence.get('source') == p.get('source') and report['receipts'] == evidence.get('receipts')
                  and manifest == evidence.get('manifest') and not grounding_errors(report, p.get('source', ''))
                  and rendered)
            coverage = report['coverage']
            observed = ('Análise de fontes conferida; cobertura ' + ('completa' if coverage['complete'] else
                        f"parcial ({coverage['read']} de {coverage['eligible']} elegíveis)")
                        + '. A auditoria semântica permanece parcial.') if ok else 'Conteúdo ou fontes divergentes'
            return {**record(p.get('source', ''), 'source_analysis_grounding_and_document', ok, observed),
                    'complete': False, 'coverage': coverage}
        if action == 'create_document':
            # Camadas separadas: formato válido, integridade dos bytes (recibo), fidelidade ao manifesto e ausência de
            # marcadores. Nenhuma delas prova veracidade, qualidade ou atendimento integral de uma análise aberta.
            from core.document_artifact import validate_document, verify_pdf
            from core.document_model import PLACEHOLDER_MARKER as PLACEHOLDER, read_docx, texts, verify_docx
            doc = validate_document(p.get('manifest'))
            files = (result.get('artifacts') or {}).get('files') or []
            documents = (result.get('artifacts') or {}).get('documents') or []
            fmt = (p.get('format') or 'pdf')
            layers = {'format': False, 'integrity': False, 'fidelity': False, 'no_placeholders': False}
            if len(files) == 1 and files[0].lower().endswith('.' + fmt) and fmt not in ('pdf', 'docx'):
                # PPTX, Markdown, CSV e JSON: leitor independente do renderizador (core/document_formats.py)
                from core import document_formats
                layers['format'] = document_formats.verify(files[0], fmt)
                layers['fidelity'] = document_formats.verify(files[0], fmt, doc)
                digest = hashlib.sha256(Path(files[0]).read_bytes()).hexdigest()
                layers['integrity'] = len(documents) == 1 and documents[0].get('sha256') == digest
                try:
                    layers['no_placeholders'] = not PLACEHOLDER.search(document_formats.read_text(files[0], fmt))
                except (OSError, ValueError):
                    layers['no_placeholders'] = False
            elif len(files) == 1 and files[0].lower().endswith('.' + fmt):
                expected = texts(doc)
                layers['format'] = verify_pdf(files[0]) if fmt == 'pdf' else verify_docx(files[0])
                from core.document_model import cell_words
                layers['fidelity'] = (verify_pdf(files[0], texts(doc, cells=False) + cell_words(doc),
                                                 furniture=(doc.get('header'), doc.get('footer')))
                                      if fmt == 'pdf' else verify_docx(files[0], expected))
                digest = hashlib.sha256(Path(files[0]).read_bytes()).hexdigest()
                layers['integrity'] = len(documents) == 1 and documents[0].get('sha256') == digest
                if fmt == 'docx':
                    body = read_docx(files[0])
                else:
                    from core.document_artifact import read_pdf
                    body = read_pdf(files[0], 200000)
                layers['no_placeholders'] = not PLACEHOLDER.search(body)
            ok = all(layers.values())
            return {**record(files[0] if files else '', f'{fmt}_format_integrity_fidelity', ok,
                             f'{fmt.upper()} conferido: formato, bytes e texto do manifesto' if ok else
                             'Documento divergente: ' + ', '.join(k for k, v in layers.items() if not v)),
                    'layers': {**layers, 'truthfulness': 'não verificada', 'goal_complete': 'não verificado'}}
        if action == "create_folder":
            path = expand(p.get("path", ""))
            return record(path, "directory_exists", os.path.isdir(path), "pasta presente" if os.path.isdir(path) else "pasta ausente")
        if action == "move_file":
            src, dst = expand(p.get("source", "")), expand(p.get("destination", ""))
            ok = os.path.lexists(dst) and not os.path.lexists(src)
            return record(dst, "destination_present_source_absent", ok, "movido" if ok else "origem ou destino divergente")
        if action == "copy_file":
            src, dst = expand(p.get("source", "")), expand(p.get("destination", ""))
            if os.path.isfile(src) and os.path.isfile(dst):
                a, b = bounded_content(src), bounded_content(dst)
                ok = a is not None and a == b
                return record(dst, "sha256_equal", ok, "conteúdo igual" if ok else "conteúdo diferente ou grande demais")
            return record(dst, "sha256_equal", False, "origem ou destino regular ausente")
        if action == "read_file":
            path = expand(p.get("path", ""))
            before = file_identity(path)
            if before is None or not stat.S_ISREG(before[3]):
                return record(path, "stable_text_excerpt", False, "arquivo regular indisponível")
            with open(path, encoding="utf-8") as stream:
                observed = os.fstat(stream.fileno())
                text = stream.read(5000)
                complete = not stream.read(1)
            ok = (before[1:3] == (observed.st_dev, observed.st_ino)
                  and before == file_identity(path) and text == result.get("result"))
            return {**record(path, "stable_text_excerpt", ok, "trecho conferido" if ok else "arquivo ou trecho divergente"),
                    "complete": ok and complete, "identity": before}
        if action == "write_file":
            path, content = expand(p.get("path", "")), p.get("content", "")
            digest = bounded_content(path)
            ok = isinstance(content, str) and digest == hashlib.sha256(content.encode("utf-8")).hexdigest()
            return record(path, "sha256_of_requested_content", ok, "conteúdo igual ao pedido" if ok else "conteúdo divergente")
        if action == "create_workbook":
            files = ((result or {}).get("artifacts") or {}).get("files") or []
            manifest = p.get("manifest") or {}
            if not files:
                return record("", "workbook_reopen", False, "planilha sem arquivo registrado")
            from openpyxl import load_workbook
            wb = load_workbook(files[0], read_only=True, data_only=False)
            try:
                expected = [s.get("title") for s in manifest.get("sheets", []) if isinstance(s, dict)]
                ok = bool(wb.sheetnames) and (not expected or wb.sheetnames == expected)
                for sheet in manifest.get("sheets", []):
                    if sheet.get("title") not in wb.sheetnames:
                        ok = False
                        continue
                    ws = wb[sheet["title"]]
                    for r, row in enumerate(sheet.get("rows", []), 1):
                        for c, value in enumerate(row, 1):
                            observed = ws.cell(r, c).value
                            expected_value = None if value == "" else value
                            ok = ok and observed == expected_value and isinstance(observed, bool) == isinstance(value, bool)
            finally:
                wb.close()
            return record(files[0], "workbook_reopen_requested_cells", ok, ", ".join(wb.sheetnames)[:200])
        if action in ("create_project", "edit_project"):
            from core.artifact_builder import _default_root, validate_project
            from core.project_versions import safe_rel, validate_edit

            reported = (result.get("artifacts") or {}).get("folder", "")
            if action == "create_project":
                manifest = validate_project(p.get("manifest"))
                folder = Path(reported).resolve()
                if (folder.parent != _default_root().resolve()
                        or not folder.name.startswith(manifest["name"] + "-")):
                    return record("", "project_manifest_sha256", False, "pasta fora do destino de criação")
                files = manifest["files"]
            else:
                folder = Path(p.get("folder", "")).resolve()
                files = p.get("files")
                if not reported or Path(reported).resolve() != folder or validate_edit(str(folder), files):
                    return record("", "project_manifest_sha256", False, "pasta ou alterações divergentes")

            matched = 0
            for entry in files:
                rel = entry["path"]
                path = folder / rel
                canonical = os.path.normcase(os.path.realpath(path))
                if action == "edit_project" and safe_rel(str(folder), rel) is None:
                    continue
                if canonical != os.path.normcase(os.path.abspath(path)):
                    continue
                expected = hashlib.sha256(entry["content"].encode("utf-8")).hexdigest()
                if bounded_content(str(path)) == expected:
                    matched += 1
            return record(folder, "project_manifest_sha256", matched == len(files),
                          f"{matched}/{len(files)} arquivos correspondem ao manifesto")
    except Exception as error:                 # verificador nunca derruba a tarefa: falha vira não verificado
        return record("", "verifier_error", False, type(error).__name__)
    return None


def apply_independent_check(action: str, params: dict, result: dict) -> dict:
    """Passo dado como verificado pelo executor passa pela segunda conferência. Divergência -> não verificado."""
    if not isinstance(result, dict) or result.get("verified") is not True or result.get("dry_run"):
        return result
    check = independent_check(action, params, result)
    if check is None:
        return result
    out = {**result, "independent_check": check}
    if not check["ok"]:
        out.update(success=False, verified=False, false_success=True, status="false_success",
                   result="A conferência independente encontrou divergência no resultado.")
    return out
