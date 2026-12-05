"""Avaliação cega de saídas JSON; executar na conta avaliadora com corpus NTFS reservado.

Não executa código enviado pelo candidato, não chama modelos e não altera o Lab.
O relatório agregado não substitui atestação assinada nem prova de inferência real.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def read_json(path):
    if path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError('Entrada excede o limite.')
    return json.loads(path.read_text(encoding='utf-8-sig'))


def compare(corpus, baseline, candidate):
    """Gabarito mantido fora do checkout; somente estatísticas saem do avaliador."""
    cases = corpus.get('cases')
    if not isinstance(cases, list) or not cases or len(cases) > 1000:
        raise ValueError('Corpus vazio ou inválido.')
    ids = [row.get('id') for row in cases if isinstance(row, dict)]
    if len(ids) != len(cases) or any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Identificadores inválidos ou duplicados.')
    scores = []
    for submission in (baseline, candidate):
        rows = submission.get('results')
        if not isinstance(rows, list) or len(rows) != len(ids):
            raise ValueError('Submissão incompleta.')
        by_id = {row.get('id'): row for row in rows if isinstance(row, dict)}
        if set(by_id) != set(ids):
            raise ValueError('Casos da submissão divergem do corpus.')
        passed = []
        for case in cases:
            if 'expected' not in case or 'output' not in by_id[case['id']]:
                raise ValueError('Resultado ou gabarito ausente.')
            # JSON canônico distingue bool de número e rejeita NaN/Infinity.
            canonical = lambda value: json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False)
            passed.append(canonical(case['expected']) == canonical(by_id[case['id']]['output']))
        scores.append(passed)
    regression = sum(before and not after for before, after in zip(*scores))
    return {'schema': 1, 'protocol': 'blind-json-exact-v1', 'cases': len(ids),
            'baseline_passed': sum(scores[0]), 'candidate_passed': sum(scores[1]),
            'recovered': sum(not before and after for before, after in zip(*scores)),
            'regressions': regression, 'non_regression': regression == 0,
            'corpus_sha256': hashlib.sha256(json.dumps(corpus, sort_keys=True, ensure_ascii=True).encode()).hexdigest(),
            'cost_usd': None, 'tokens': None, 'real_inference_verified': False,
            'independent_authority_verified': False, 'promotion_allowed': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--holdout', type=Path, required=True)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--author-sid', required=True)
    parser.add_argument('--evaluator-sid', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if sys.platform != 'win32':
        raise ValueError('A fronteira implementada exige Windows/NTFS.')
    script = Path(__file__).resolve().parents[2] / 'scripts/check_holdout_isolation.ps1'
    probe = subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-File', str(script),
        '-Operation', 'ProbeEvaluator', '-Root', str(args.holdout),
        '-AuthorSid', args.author_sid, '-EvaluatorSid', args.evaluator_sid],
        capture_output=True, text=True, timeout=30)
    if probe.returncode != 0:
        raise PermissionError('Fronteira NTFS do avaliador não comprovada. Nenhum caso foi lido.')
    # Não aceite saída dentro do corpus nem sobre qualquer uma das entradas.
    output = args.output.resolve()
    if output.is_relative_to(args.holdout.resolve()) or output in (args.baseline.resolve(), args.candidate.resolve()):
        raise ValueError('Destino do relatório conflita com entradas reservadas.')
    corpus_path = args.holdout / 'cases.json'
    from os import lstat
    import stat
    if stat.S_ISLNK(lstat(corpus_path).st_mode) or corpus_path.resolve().parent != args.holdout.resolve():
        raise ValueError('Corpus redirecionado.')
    from core.evaluation_corpus import validate_corpus
    corpus = read_json(corpus_path)
    contract = validate_corpus(corpus, role='holdout')
    report = compare(corpus, read_json(args.baseline), read_json(args.candidate))
    report['corpus_contract'] = contract
    report['evaluator_acl_verified'] = True
    # ProbeAuthor deve ser executado na outra conta; não inferir seu resultado.
    report['author_probe_verified'] = False
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps({'status': 'evaluated', 'promotion_allowed': False}))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, PermissionError, OSError, subprocess.TimeoutExpired) as error:
        print(type(error).__name__ + ': ' + str(error), file=sys.stderr)
        raise SystemExit(1)
