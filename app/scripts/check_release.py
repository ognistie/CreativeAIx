"""Local release gate. Reports code validation separately from publication readiness.

No Git mutations, network, model calls or personal desktop actions. A passing code
gate is not a certification of production behavior across arbitrary apps/audio.
"""
import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
REPO = APP.parent
sys.path.insert(0, str(APP))


from core.atomic_io import remove_tree
from core.host_tools import ENVIRONMENT_MARK, strict_environment
from core.source_revision import source_digest


def environment_skips(path):
    """Provas que não rodaram por falta de ferramenta do host (testes pulados com a marca de ambiente)."""
    try:
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return []
    found = re.compile(r"^(.*?) \.\.\. skipped '" + re.escape(ENVIRONMENT_MARK) + r"\s*(.*)'$")
    return sorted({f'{m[1].strip()}: {m[2]}' for m in map(found.match, lines) if m})


def failure_excerpt(path, limit=120):
    """O motivo de uma verificacao reprovada, no proprio log: na CI o arquivo completo so sai com login.
    Blocos FAIL/ERROR do unittest, ou o fim do log quando nao houver nenhum."""
    try:
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return '(log indisponivel)'
    picked, keep = [], False
    for line in lines:
        if line.startswith(('FAIL:', 'ERROR:', 'FAIL |')):
            keep = True
        elif line.startswith('=' * 20):
            keep = False
        if keep or line.startswith('FAIL |'):
            picked.append(line)
    return '\n'.join((picked or lines[-40:])[:limit])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--code-only', action='store_true', help='exit status covers code checks only')
    parser.add_argument('--output', type=Path, default=APP / 'memory' / 'release-check.json')
    args = parser.parse_args()
    logs = APP / 'memory' / 'release-check'
    logs.mkdir(parents=True, exist_ok=True)
    # Pasta do gate: começa vazia, e o que os testes deixarem é contado (vazamento visível) e apagado no fim
    tmp = APP / 'memory' / 'test_tmp'
    remove_tree(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, 'TMP': str(tmp), 'TEMP': str(tmp), 'PYTHONIOENCODING': 'utf-8',
           # registro de acoes dos testes fora do logs/actions.jsonl real (core/action_logger.py)
           'CREATIVE_AIX_ACTION_LOG': str(tmp / 'actions.jsonl'),
           'CREATIVE_AIX_LEARNED_PLANS': str(tmp / 'learned_plans.json')}
    report = {'schema': 1, 'python': sys.version.split()[0], 'source_digest_schema': 2,
              'source_digest': source_digest(), 'checks': [], 'environment_unproven': []}
    commands = [
        ('dependencies', [sys.executable, '-m', 'pip', 'check']),
        ('compile', [sys.executable, '-m', 'compileall', '-q', *[str(APP / name) for name in ('agents', 'core', 'desktop', 'scripts', 'tests', 'main.py', 'mcp_server.py')]]),
        ('regressions', [sys.executable, '-m', 'unittest', 'discover', '-s', str(APP / 'tests'), '-v']),
        ('smoke', [sys.executable, str(APP / 'scripts' / 'smoke_code_agent.py')]),
        ('vault', [sys.executable, str(APP / 'scripts' / 'check_vault.py')]),
        ('ui_build', ['node', str(REPO / 'ui' / 'scripts' / 'stamp.mjs'), 'check']),
        ('ui_contract', [sys.executable, str(APP / 'scripts' / 'export_ui_contract.py'), '--check']),
        ('whitespace', ['git', 'diff', '--check']),
    ]
    for name, command in commands:
        started = time.monotonic()
        with (logs / (name + '.txt')).open('w', encoding='utf-8') as log:
            try:
                # A suíte completa já se aproxima de cinco minutos em máquinas ocupadas.
                # Mantém um limite finito sem interromper regressões válidas por disputa de CPU.
                timeout = 600 if name == 'regressions' else 300
                process = subprocess.run(command, cwd=REPO, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
                passed, code = process.returncode == 0, process.returncode
            except subprocess.TimeoutExpired:
                passed, code = False, 'timeout'
            except FileNotFoundError:
                # Ferramenta do host ausente (ex.: node): a verificação não rodou; não é aprovação nem defeito
                log.write(f'{ENVIRONMENT_MARK} {command[0]}\n')
                passed, code = (False if strict_environment() else None), 'missing_tool'
                report['environment_unproven'].append(f'{name}: {command[0]} ausente')
        row = {'name': name, 'passed': passed, 'exit_code': code, 'seconds': round(time.monotonic() - started, 2)}
        if name == 'regressions':
            report['environment_unproven'] += environment_skips(logs / (name + '.txt'))
        report['checks'].append(row)
        print(json.dumps(row), flush=True)
        if passed is False:
            excerpt = failure_excerpt(logs / (name + '.txt'))
            print(excerpt, flush=True)
            if os.environ.get('GITHUB_ACTIONS'):
                # Anotacao aparece na pagina publica da execucao, sem login
                body = excerpt[-3500:].replace('%', '%25').replace('\r', '').replace('\n', '%0A')
                print(f'::error title=Gate: {name}::{body}', flush=True)
    deleted = subprocess.check_output(['git', 'diff', 'HEAD', '--name-only', '--diff-filter=D', '-z'], cwd=REPO).decode('utf-8').split('\0')
    deleted = [path for path in deleted if path.startswith('vault/')]
    report['vault_deletions'] = len(deleted)
    report['curation_errors'] = []
    try:
        from core.vault_curation import review_deletions
        queries = ''.join('HEAD:' + path + '\n' for path in deleted)
        if any('\n' in path for path in deleted):
            raise ValueError('Nome de arquivo invalido para a auditoria.')
        blobs = subprocess.check_output(['git', 'cat-file', '--batch'], input=queries.encode('utf-8'), cwd=REPO)
        stream, hashes = io.BytesIO(blobs), {}
        for path in deleted:
            header = stream.readline().split()
            if len(header) != 3 or header[1] != b'blob':
                raise ValueError('Baseline ausente: ' + path)
            hashes[path] = hashlib.sha256(stream.read(int(header[2]))).hexdigest()
            stream.read(1)
        review = review_deletions(REPO / 'vault', hashes)
        report['reviewed_vault_deletions'] = len(review['reviewed'])
        report['pending_vault_deletions'] = len(review['pending'])
    except (OSError, ValueError) as error:
        report['curation_errors'].append(str(error))
        report['reviewed_vault_deletions'] = 0
        report['pending_vault_deletions'] = len(deleted)
    candidates = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=REPO).decode('utf-8').split('\0')
    secret_files = []
    token = re.compile(r'sk-ant-[A-Za-z0-9_\-]{24,}')
    for relative in candidates:
        path = REPO / relative
        if not relative or not path.is_file() or path.suffix.lower() not in ('.py', '.ps1', '.js', '.mjs', '.ts', '.tsx', '.css', '.html', '.md', '.json', '.yaml', '.yml', '.txt', '.example', '.env'):
            continue
        if path.stat().st_size > 2 * 1024 * 1024:
            continue
        text = path.read_text(encoding='utf-8', errors='replace')
        matches = token.findall(text)
        if any(not any(word in match.lower() for word in ('fake', 'test', 'example', 'placeholder', 'cole_sua', 'synthetic')) for match in matches):
            secret_files.append(relative)
    report['suspected_secret_files'] = secret_files  # never print matched values
    report['source_unchanged'] = report['source_digest'] == source_digest()
    report['test_tmp_leftovers'] = sum(1 for entry in tmp.iterdir() if entry.name != 'actions.jsonl')
    remove_tree(tmp)
    # CODE_READY: tudo o que rodou passou. Prova não executada por ambiente fica listada e impede MAIN_READY.
    report['code_ready'] = (all(row['passed'] is not False for row in report['checks'])
                            and not secret_files and report['source_unchanged'])
    report['main_ready'] = (report['code_ready'] and not report['environment_unproven']
                            and report['pending_vault_deletions'] == 0 and not report['curation_errors'])
    report['production_ready'] = False
    report['production_pending'] = [
        'representative native-app end-to-end coverage',
        'human audio and interruption evaluation',
        'consequential GUI effect authorization',
        'historical credential revocation confirmation',
        'release scope and data review',
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    for item in report['environment_unproven']:
        print('NAO PROVADO (ambiente) |', item, flush=True)
    print('CODE_READY', report['code_ready'], 'MAIN_READY', report['main_ready'], 'PENDING_VAULT_DELETIONS', report['pending_vault_deletions'])
    return 0 if (report['code_ready'] if args.code_only else report['main_ready']) else 1


if __name__ == '__main__': raise SystemExit(main())
