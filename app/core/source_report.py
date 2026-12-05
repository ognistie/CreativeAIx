"""Inventário estático fundamentado em fontes locais, sem executar ou enviar código."""
import ast
import hashlib
import os
import re
from pathlib import Path

from core.document_artifact import build_document
from core.action_policy import authorize
from core.paths import is_network_path
from core.resumable_reads import _plain_source
from core.verification import file_identity

EXCLUDED = {'.git', '.venv', 'node_modules', 'dist', 'memory', 'data', 'logs', 'captures', 'reports', '__pycache__'}


def request(task):
    if not re.search(r'\b(analis\w*|an[aá]lis\w*|audit\w*|invent[aá]ri\w*)\b', task, re.I):
        return None
    from core.goal import Goal
    goal = Goal.parse(task)
    paths = list(goal.sources) if goal.intent == 'deliver_artifact' else list(dict.fromkeys(re.findall(r'"([^"\r\n]+)"', task)))
    paths = [value for value in paths if Path(value).is_absolute()]
    if len(paths) > 1:
        return None
    source = paths[0] if paths else None
    if source is None:
        from core.paths import extract_path, existing_prefix
        cited = extract_path(task)
        source = existing_prefix(cited) if cited and not is_network_path(cited) else None
    try:
        return source if source and not is_network_path(source) and _plain_source(Path(source)) and Path(source).is_dir() else None
    except OSError:
        return None


def requires_sources(task):
    return bool(re.search(r'\b(analis\w*|an[aá]lis\w*|audit\w*)\b', task, re.I)
                and re.search(r'\b(c[oó]digo|fontes?|reposit[oó]rio|projeto)\b', task, re.I))


def inspect_source(source, should_stop=lambda: False):
    root = Path(source)
    if not root.is_absolute() or is_network_path(source) or not _plain_source(root) or not root.is_dir():
        raise ValueError('Origem local indisponível ou redirecionada.')
    paragraphs, receipts, exclusions = [], [], []
    visited = 0
    def fail_walk(error):
        raise error
    for directory, folders, files in os.walk(root, followlinks=False, onerror=fail_walk):
        visited += 1
        if visited > 256 or should_stop():
            raise ValueError('Inventário interrompido antes da conclusão.')
        folders[:] = sorted(name for name in folders if name not in EXCLUDED and not name.startswith('.')
                            and _plain_source(Path(directory) / name))
        for name in sorted(files):
            if should_stop():
                raise ValueError('Inventário cancelado.')
            path = Path(directory) / name
            if name.startswith('.') or path.suffix != '.py':
                continue
            if len(receipts) >= 40:
                raise ValueError('O inventário excede quarenta fontes; delimite a origem.')
            before = file_identity(str(path))
            if not _plain_source(path) or before is None or before[4] > 64000:
                exclusions.append(path.relative_to(root).as_posix())
                continue
            if authorize('FILE', 'Inventário de fontes no escopo autorizado', 'read_file',
                         {'path': str(path)}, file_scope=[root]):
                raise PermissionError('Leitura da fonte recusada pela política FILE.')
            with path.open('rb') as stream:
                data = stream.read(64001)
                opened = os.fstat(stream.fileno())
            if (before != file_identity(str(path)) or before[1:3] != (opened.st_dev, opened.st_ino)
                    or len(data) != before[4]):
                raise ValueError('Fonte mudou durante a leitura.')
            text = data.decode('utf-8-sig')
            tree = ast.parse(text)
            relative = path.relative_to(root).as_posix()
            definitions = [(node.lineno, node.name) for node in ast.walk(tree)
                           if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
            detail = '\n'.join(f'{relative}:{line} — {symbol}' for line, symbol in sorted(definitions))
            paragraphs.append(f'{relative} — {len(text.splitlines())} linhas. '
                              + (detail or 'Nenhuma definição de função ou classe.'))
            receipts.append({'relative': relative, 'identity': list(before),
                             'sha256': hashlib.sha256(data).hexdigest()})
    if not receipts:
        raise ValueError('Nenhuma fonte Python elegível foi lida.')
    paragraphs.insert(0, f'Fontes Python efetivamente lidas — {len(receipts)}. '
                         'As referências indicam definições encontradas no código. O programa não foi executado. '
                         'Este documento não certifica segurança, qualidade semântica ou prontidão de produção.')
    paragraphs.append('Escopo excluído: formatos diferentes de Python, diretórios gerados e estado local. '
                      + ('Fontes acima do limite ou redirecionadas: ' + ', '.join(exclusions) if exclusions else
                         'Todas as fontes Python elegíveis dentro dos limites foram lidas.'))
    return {'name': 'relatorio_fontes', 'title': 'Inventário verificável das fontes', 'paragraphs': paragraphs}, receipts


def build_source_report(source, *, session, run, should_stop=lambda: False, root=None, fmt='pdf', request=''):
    """Análise local hierárquica (core/source_analysis.py) -> documento v2 com cobertura e achados arquivo:linha.
    Origem grande demais não falha mais: o relatório sai PARCIAL, com o que foi lido e o que ficou de fora."""
    from core.source_analysis import (analyze_source, focus_terms, grounding_errors, requirements_coverage,
                                      to_manifest)
    focus = focus_terms(request)
    report = analyze_source(source, should_stop=should_stop, focus=focus)
    report['requirements'] = requirements_coverage(report, source, focus)
    if should_stop():
        raise ValueError('Relatório cancelado antes da renderização.')
    errors = grounding_errors(report, source)
    if errors:
        raise ValueError('Achados sem sustentação no código atual: ' + ', '.join(errors[:5]))
    manifest = to_manifest(report)
    result = build_document(manifest, session=session, run=run, root=root, should_stop=should_stop, fmt=fmt)
    result['source_evidence'] = {'source': source, 'receipts': report['receipts'], 'manifest': manifest,
                                 'coverage': report['coverage'], 'analyzer': report['version'],
                                 'limits': report['limits'], 'focus': list(focus)}
    result['result'] = ('Análise de fontes entregue com cobertura completa do escopo elegível. ' if report['coverage']['complete']
                        else 'Análise de fontes entregue com cobertura PARCIAL. ') +                        'A análise é estática e não certifica segurança nem auditoria semântica integral.'
    return result
