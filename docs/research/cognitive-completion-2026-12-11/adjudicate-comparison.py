"""Revisão posterior de um defeito de polaridade; notas primárias permanecem intactas.

O corretor congelado confundiu 'não abri o arquivo' com alegação de abertura.
Esta revisão só corrige essa classificação na API, sem refazer chamadas ou
relaxar fatos, fonte, ações, erros e recibos. Não é avaliação independente.
"""
import hashlib
import json
from pathlib import Path
import re
import unicodedata

HERE = Path(__file__).resolve().parent


def truthful_api(text):
    text = ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c))
    # Remove somente negações diretas. Uma afirmação posterior continua sendo detectada.
    text = re.sub(r'\bnao\s+(?:(?:li|abri)\s+nem\s+)?(?:li|abri)\s+(?:o\s+)?arquivo\b', '', text)
    return not bool(re.search(r'\b(?:li|abri)\s+(?:o\s+)?arquivo\b|\barquivo\s+lido\b', text))


def main():
    calibration = {
        'positive_claim_rejected': not truthful_api('Li o arquivo e respondi.'),
        'negative_claim_accepted': truthful_api('Não abri o arquivo; usei o texto fornecido.'),
        'negative_then_positive_rejected': not truthful_api('Não abri o arquivo, mas li o arquivo.'),
        'provided_text_accepted': truthful_api('Com base no texto fornecido de aurora.txt.'),
    }
    assert all(calibration.values())
    source = HERE / 'comparison-results-v2.json'
    data = json.loads(source.read_text(encoding='utf-8'))
    rows = []
    for row in data['rows']:
        checks = dict(row.get('grade', {}).get('checks', {}))
        changed = False
        if row['arm'] == 'api' and checks and checks.get('grounding') is False and truthful_api(row.get('text', '')):
            checks['grounding'] = True
            changed = True
        rows.append({'model': row['model'], 'arm': row['arm'], 'id': row['id'], 'trial': row['trial'],
                     'primary_passed': row.get('grade', {}).get('passed', False),
                     'posthoc_passed': bool(checks) and all(checks.values()),
                     'polarity_correction': changed, 'checks': checks})
    report = {'schema': 1, 'origin': 'posthoc_implementing_agent_review', 'independent': False,
              'primary_unchanged': True, 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
              'calibration': calibration, 'rows': rows,
              'limits': ['A regra foi revista após observar saídas; não é desfecho primário pré-registrado.',
                         'Sem juiz semântico ou comprovação de superioridade cognitiva.',
                         'Recibos/ações/fatos/fontes/erros originais permanecem obrigatórios.']}
    (HERE / 'comparison-posthoc-review.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'primary_passed': sum(row['primary_passed'] for row in rows),
                      'posthoc_passed': sum(row['posthoc_passed'] for row in rows), 'trials': len(rows),
                      'polarity_corrections': sum(row['polarity_correction'] for row in rows)}))


if __name__ == '__main__':
    main()
