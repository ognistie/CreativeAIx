"""Mantém a matriz de execução e confere cobertura das fontes normativas preservadas."""
from collections import Counter
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / 'docs/research/cognitive-intelligence-2026-12-05'
STATES = ('PENDING', 'IN_PROGRESS', 'IMPLEMENTED', 'INTEGRATED', 'VERIFIED', 'BLOCKED')
FRONTS = ('Observabilidade', 'Integridade do runtime', 'Modularidade', 'Memória e aprendizado',
          'Independência de modelos', 'Verification Engine', 'Runtime adaptativo',
          'Inteligência conversacional', 'Segurança e isolamento', 'Context Engineering',
          'Navegação e Computer Use', 'Distribuição', 'Meta-Harness e RSI',
          'Validação científica', 'Artifact Engineering e Delivery')


def load():
    return json.loads((FOLDER / 'requirements.json').read_text(encoding='utf-8'))


def update(data, ids, state, evidence=(), *, blocker=None, acceptance=None):
    if state not in STATES:
        raise ValueError('Estado desconhecido.')
    selected = set(ids)
    if not selected <= {row['id'] for row in data['requirements']}:
        raise ValueError('Requisito desconhecido.')
    if state == 'VERIFIED' and not evidence:
        raise ValueError('VERIFIED exige evidência explícita.')
    if state == 'BLOCKED' and (not isinstance(blocker, dict) or
            set(blocker) != {'cause', 'alternatives', 'work_done', 'dependency', 'proof'}):
        raise ValueError('BLOCKED exige causa, alternativas, trabalho, dependência e prova.')
    for row in data['requirements']:
        if row['id'] in selected:
            row.update(status=state, evidence=list(dict.fromkeys([*row['evidence'], *evidence])), blocker=blocker)
            if acceptance:
                row['acceptance'] = acceptance


def save(data, *, checkpoint):
    import hashlib
    requirements = data['requirements']
    actual = {(row['source'], row['line']) for row in requirements}
    expected = {(source['source'], line) for source in data['sources'] for line in source['requirement_lines']}
    for source in data['sources']:
        raw = (FOLDER / source['source']).read_text(encoding='utf-8')
        if hashlib.sha256(raw.encode()).hexdigest() != source['sha256']:
            raise ValueError('Fonte normativa alterada; inventário requer nova auditoria.')
    if actual != expected or len({row['id'] for row in requirements}) != len(requirements):
        raise ValueError('Inventário com linhas ausentes ou identificadores duplicados.')
    counts = Counter(row['status'] for row in requirements)
    data['checkpoint'] = checkpoint
    data['summary'] = {'total': len(requirements), **{state: counts[state] for state in STATES},
                       'verified_percent': round(100 * counts['VERIFIED'] / len(requirements), 2),
                       'normative_lines': len(expected), 'covered_lines': len(actual)}
    def cell(value):
        return str(value).replace('|', '/').replace('\n', ' ')
    lines = ['# MASTER EXECUTION TRACKER — Creative AIx', '',
             'Somente VERIFIED conta como concluído. A cobertura mecânica de linhas não substitui auditoria semântica.', '',
             '## Continuidade e autorizações', '',
             'Após compactação/interrupção: reler integralmente master-prompt.md e execution-protocol.md nesta pasta de pesquisa, esta matriz, baseline, protocolo congelado e journal de orçamento.',
             'Preservar a árvore local. Sem instalações/downloads, administração, credenciais, commit/push ou sessões pessoais sem autorização.',
             ('Inferência da continuação atual: até US$' + str(data.get('current_authorization', {}).get('budget_usd', 2.87))
              + ', teto único cumulativo. Commit: ' + ('autorizado ao final' if data.get('current_authorization', {}).get('commit') else 'exige autorização')
              + '; push não autorizado. PRODUCTION_READY permanece falso sem aceite externo.'), '',
             '## Estado consolidado', '', f"{json.dumps(data['summary'], ensure_ascii=False)}", '',
             '## Fases', '', '| Fase | Escopo |', '| --- | --- |']
    lines += [f'| {key} | {title} |' for key, title in data['phases'].items()]
    lines += ['', '## Quinze frentes originais', '', '| # | Frente | Requisitos associados | VERIFIED |', '| --- | --- | ---: | ---: |']
    for number, name in enumerate(FRONTS, 1):
        own = [row for row in requirements if number in row.get('fronts', [])]
        lines.append(f"| {number} | {name} | {len(own)} | {sum(row['status'] == 'VERIFIED' for row in own)} |")
    lines += ['', '## Requisitos atômicos', '',
              '| ID | Frente / fase / prioridade | Requisito e origem | Dependências | Aceitação | Estado | Evidências / bloqueio |',
              '| --- | --- | --- | --- | --- | --- | --- |']
    for row in requirements:
        proof = '; '.join(row['evidence']) or '—'
        if row['blocker']:
            proof += '; BLOQUEIO: ' + json.dumps(row['blocker'], ensure_ascii=False)
        lines.append('| ' + ' | '.join(map(cell, (row['id'],
            f"{row.get('fronts', [])} / {row['phase']} / {row['priority']}",
            f"{row['requirement']} ({row['source']}:{row['line']})", ', '.join(row['dependencies']) or 'nenhuma',
            row['acceptance'], row['status'], proof))) + ' |')
    lines += ['', '## Checkpoint e próximo trabalho', '', checkpoint, '']
    (FOLDER / 'requirements.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    (ROOT / 'MASTER_EXECUTION_TRACKER.md').write_text('\n'.join(lines), encoding='utf-8')
    return data['summary']


if __name__ == '__main__':
    data = load()
    print(json.dumps(save(data, checkpoint=data.get('checkpoint', 'Inventário inicial; iniciar Entrega A.'))))
