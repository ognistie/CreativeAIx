"""Qualificação local reproduzível. Não concede selo de produção nem promoção científica."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

REPO = Path(__file__).resolve().parents[2]
from check_release import source_digest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--native', action='store_true', help='Qt oculto em perfil descartável, nunca perfil pessoal')
    parser.add_argument('--acceptance', type=Path, help='Atestado de aceitação externa da candidata')
    parser.add_argument('--acceptance-signature', type=Path)
    parser.add_argument('--package-sha256', help='Digest do pacote final aprovado')
    args = parser.parse_args(argv)
    if any((args.acceptance, args.acceptance_signature, args.package_sha256)) and not all(
            (args.acceptance, args.acceptance_signature, args.package_sha256)):
        parser.error('Aceitação exige atestado, assinatura e digest do pacote.')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    digest = source_digest()
    rows = []

    def check(name, command, timeout=300):
        started = monotonic()
        with (output / (name + '.txt')).open('x', encoding='utf-8') as log:
            try:
                process = subprocess.run(command, cwd=REPO, stdout=log, stderr=subprocess.STDOUT,
                                         timeout=timeout, env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
                code = process.returncode
            except subprocess.TimeoutExpired:
                code = 'timeout'
            except OSError as error:
                code = type(error).__name__
        row = {'name': name, 'passed': code == 0, 'exit_code': code, 'seconds': round(monotonic() - started, 3)}
        rows.append(row)
        print(json.dumps(row), flush=True)
        return code == 0

    check('engineering', [sys.executable, 'app/scripts/check_release.py', '--output', str(output / 'gate.json')], 1000)
    check('effect-observers', [sys.executable, 'app/scripts/probe_effect_observers.py', '--output', str(output / 'observers.json')])
    with TemporaryDirectory(prefix='caix-qualification-') as temporary:
        root = Path(temporary)
        folder = root / 'created-by-cli'
        goal = f'Crie a pasta "{folder}"'
        request = {'goal': goal, 'session': 'qualification-fixture', 'plan': {'subtasks': [
            {'agent': 'FILE', 'task': goal, 'steps': [{'action': 'create_folder', 'params': {'path': str(folder)}}]}]}}
        path = root / 'request.json'
        path.write_text(json.dumps(request), encoding='utf-8')
        command = [sys.executable, 'app/scripts/harness_cli.py', str(path), '--ledger', str(root / 'ledger')]
        if check('cli-create', command):
            lines = (output / 'cli-create.txt').read_text(encoding='utf-8').splitlines()
            admitted = next(json.loads(line) for line in lines if line.startswith('{') and 'admitted' in line)
            before = folder.stat().st_mtime_ns
            resumed = check('cli-resume', [sys.executable, 'app/scripts/harness_cli.py',
                '--ledger', str(root / 'ledger'), '--session', request['session'], '--resume', admitted['task_id']])
            if resumed and folder.stat().st_mtime_ns != before:
                rows[-1]['passed'] = False
                rows[-1]['reason'] = 'efeito repetido'
        release_root = root / 'release-fixture'
        release_root.mkdir()
        check('signed-slots', ['pwsh', '-NoProfile', '-NonInteractive', '-File',
              'app/tests/smoke_release_slots.ps1', '-Root', str(release_root)])
    if args.native:
        # Sequencial: disputar Qt/CPU com a regressão distorce prazos.
        for name, flag in (('native-resume', '--read-resume'), ('native-artifacts', '--artifact-delivery')):
            check(name, [sys.executable, 'app/scripts/check_native_isolated.py', flag,
                         '--evidence', str(output / name)])
    report = {'schema': 1, 'source_digest': digest, 'source_unchanged': digest == source_digest(),
        'checks': rows, 'local_checks_passed': all(row['passed'] for row in rows),
        'production_ready': False, 'independent_evaluation_ready': False, 'paid_calls': 0,
        'external_pending': ['corpus independente sob custódia distinta e sondagem na conta autora',
            'atestado assinado por autoridade avaliadora aprovada',
            'contas de teste e efeitos reais nos aplicativos suportados',
            'avaliação humana de áudio e interrupção',
            'assinatura de distribuição aprovada e instalador/launcher com migração e rollback de dados'],
        'limitations': ['slots usam chave efêmera de teste e payload sintético',
                        'fixtures de navegação não comprovam efeitos remotos',
                        'comparação de saídas JSON não comprova inferência real']}
    if args.acceptance:
        from core.config import get_config
        from core.production_acceptance import verify_acceptance
        from core.resumable_reads import _plain_source
        if (not _plain_source(args.acceptance) or not _plain_source(args.acceptance_signature)
                or args.acceptance.stat().st_size > 65536 or args.acceptance_signature.stat().st_size > 1024):
            raise ValueError('Evidência externa redirecionada ou fora dos limites.')
        accepted = verify_acceptance(args.acceptance.read_bytes(), args.acceptance_signature.read_bytes(),
            get_config().get('qualification.authority', None), source_digest=digest, package_sha256=args.package_sha256)
        report['external_acceptance'] = accepted
        report['production_ready'] = report['local_checks_passed'] and report['source_unchanged']
        if report['production_ready']:
            report['external_pending'] = []
    (output / 'qualification.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('source_unchanged', 'local_checks_passed', 'production_ready')}))
    return 0 if report['local_checks_passed'] and report['source_unchanged'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
