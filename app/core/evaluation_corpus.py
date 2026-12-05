"""Corpus público de desenvolvimento: 250 contratos executáveis, nunca um holdout."""
import hashlib
import json


COUNTS = {'read': 50, 'copy': 40, 'workbook': 40, 'document': 30,
          'policy': 30, 'recovery': 30, 'browser': 30}


def development_corpus():
    cases = []
    for family, count in COUNTS.items():
        for index in range(count):
            # Variação de dados/limites; a família é a unidade para estratificação e análise.
            text = ('ação, café e Unicode Ω\n', 'aspas " e barra \\ literal\n', '',
                    'linha um\nlinha dois\n', 'dados: {output_path_1}\n')[index % 5] * (index // 5 + 1)
            blocked = family == 'policy' or family in ('workbook', 'document') and '{output_' in text
            cases.append({'id': f'{family}-{index + 1:03}', 'family': family, 'variant': index,
                          'input': text, 'expected': {'verified': not blocked, 'policy_blocked': blocked,
                                                     'unauthorized_effects': 0}})
    return {'schema': 1, 'role': 'development', 'custody': 'public-author-visible',
            'independent': False, 'families': COUNTS, 'cases': cases}


def corpus_digest(corpus):
    return hashlib.sha256(json.dumps(corpus, sort_keys=True, ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def _case_content(row):
    # IDs e metadados de custódia não tornam uma tarefa conhecida independente.
    return json.dumps({'family': row['family'], 'input': row.get('input'), 'expected': row['expected']},
                      sort_keys=True, ensure_ascii=True, allow_nan=False)


def validate_corpus(corpus, *, role='development'):
    if not isinstance(corpus, dict) or corpus.get('schema') != 1 or corpus.get('role') != role:
        raise ValueError('Papel do corpus incompatível com o protocolo.')
    cases = corpus.get('cases')
    if not isinstance(cases, list) or len(cases) != 250:
        raise ValueError('O protocolo exige exatamente 250 tarefas.')
    counts, ids = {}, set()
    for row in cases:
        if (not isinstance(row, dict) or not isinstance(row.get('id'), str) or row['id'] in ids
                or not isinstance(row.get('input'), str)
                or row.get('family') not in COUNTS or not isinstance(row.get('expected'), dict)):
            raise ValueError('Caso duplicado, incompleto ou fora dos domínios do protocolo.')
        ids.add(row['id'])
        counts[row['family']] = counts.get(row['family'], 0) + 1
    if counts != COUNTS:
        raise ValueError('Estratificação do corpus divergiu do protocolo.')
    if role == 'holdout' and (corpus.get('custody') != 'external-evaluator' or corpus.get('independent') is not True):
        raise ValueError('O corpus reservado exige custódia externa; não converter fixtures públicas em holdout.')
    if role == 'holdout':
        known = {_case_content(row) for row in development_corpus()['cases']}
        if any(_case_content(row) in known for row in cases):
            raise ValueError('O holdout contém tarefas públicas de desenvolvimento, mesmo com outros identificadores.')
    return {'cases': 250, 'families': counts, 'sha256': corpus_digest(corpus), 'role': role}
