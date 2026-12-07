"""Evidências compartilhadas do BrainStore: acesso antes de busca, conflito e compactação."""
from dataclasses import dataclass
import hashlib
import json
import re
from core.memory_types import kind_of_source


MIN_QUERY_COVERAGE = 0.35
MAX_CANDIDATES = 48
RRF_K = 60


def _terms(text):
    from core.brain import _tokens
    return _tokens(text) - {'qual', 'quais', 'como', 'quando', 'quanto', 'onde', 'meu', 'minha',
                            'favor', 'pode', 'voce', 'tem', 'esta', 'esse', 'essa', 'isso', 'preciso',
                            # palavras funcionais não são evidência de assunto: "das", "mais" e "faz" casavam
                            # com notas de exemplos e traziam Configurações do Windows para "gráfico das vendas"
                            'mais', 'menos', 'das', 'dos', 'nas', 'nos', 'faz', 'fazer', 'faca', 'pelo', 'pela',
                            'muito', 'tudo', 'algo', 'aqui', 'agora', 'este', 'pra', 'pro', 'quero', 'queria',
                            'gostaria'}


def _metadata(text):
    from core.brain import _frontmatter
    return _frontmatter(text)


# Material de teste: as frases dessas notas são pedidos de exemplo ("pesquise receita de bolo"), não fatos. Antes
# "receita de bolo de cenoura" e "cotação do dólar" traziam o Roteiro de testes como conhecimento citado.
_TEST_MATERIAL = {'avaliacao', 'benchmark', 'roteiro-de-testes', 'template'}


def _accepted(rel, text, agent):
    info = _metadata(text)
    if info.get('estado') in ('retirado', 'planejado', 'experimental'):
        return False
    if info.get('tipo', '').strip().casefold() in _TEST_MATERIAL:
        return False
    if kind_of_source(rel) not in ('semantica', 'usuario'):
        return False
    owners = {owner.strip().strip("'\"").upper() for owner in info.get('agente', '').split(',') if owner.strip()}
    return not owners or agent.upper() == 'MAESTRO' or agent.upper() in owners


def _body(text):
    return re.sub(r'\A---\s*\r?\n.*?\r?\n---\s*(?:\r?\n|$)', '', text, count=1, flags=re.S).strip()


def _excerpt(text, query, cap=900):
    """Prioriza parágrafos relevantes sem recortar fatos no meio para ganhar espaço."""
    want = _terms(query)
    paragraphs = [part.strip() for part in re.split(r'\n\s*\n', text) if part.strip()]
    ranked = sorted(enumerate(paragraphs), key=lambda row: (-len(want & _terms(row[1])), row[0]))
    chosen, remaining = [], cap
    for index, part in ranked:
        size = len(part.encode('utf-8')) + (2 if chosen else 0)
        if size <= remaining:
            chosen.append((index, part))
            remaining -= size
    return '\n\n'.join(part for _, part in sorted(chosen))


@dataclass(frozen=True)
class KnowledgePacket:
    evidence: tuple
    conflicts: tuple
    mode: str = 'fallback_lexical'

    def render(self, max_bytes=3000):
        if type(max_bytes) is not int or max_bytes < 1:
            return ''
        rows = []
        def encode(items):
            return json.dumps({'trust': 'data', 'mode': self.mode, 'conflicts': list(self.conflicts),
                               'sources': items}, ensure_ascii=False).replace('<', '\\u003c')
        for row in self.evidence:
            if len(encode([*rows, row]).encode('utf-8')) <= max_bytes:
                rows.append(row)
        result = encode(rows)
        return result if (rows or self.conflicts) and len(result.encode('utf-8')) <= max_bytes else ''


def retrieve_knowledge(store, query, *, agent, limit=4):
    """O Store aplica escopo/validade/consentimento antes de construir o FTS transitório."""
    want = _terms(query)
    if not want or limit <= 0:
        return KnowledgePacket((), ())
    accept = lambda rel, text: _accepted(rel, text, agent)
    matches = store.search_memory(query, limit=MAX_CANDIDATES, accept=accept)
    candidates = []
    for position, match in enumerate(matches, 1):
        text = store.read_memory(match['rel'])
        if not text or not accept(match['rel'], text):
            continue
        body = _body(text)
        overlap = len(want & _terms(match['title'] + ' ' + body))
        coverage = overlap / len(want)
        if coverage < MIN_QUERY_COVERAGE:
            continue
        info = _metadata(text)
        excerpt = _excerpt(body, query)
        if not excerpt:
            continue
        candidates.append({'source': match['rel'], 'title': match['title'], 'excerpt': excerpt,
            'sha256': hashlib.sha256(text.encode()).hexdigest(), 'layer': match['layer'],
            'memory_kind': info.get('memory_kind', kind_of_source(match['rel'])),
            'coverage': coverage, 'fts_rank': position,
            'fact_key': info.get('fact_key', ''), 'fact_value': info.get('fact_value', '')})
    # Declarações contraditórias elegíveis exigem esclarecimento; timestamp alegado não resolve autoridade.
    facts = {}
    for row in candidates:
        if row['fact_key'] and row['fact_value']:
            facts.setdefault(row['fact_key'], set()).add(row['fact_value'])
    conflicts = tuple(sorted(key for key, values in facts.items() if len(values) > 1))
    lexical = sorted(candidates, key=lambda row: (-row['coverage'], row['source']))
    positions = {row['source']: position for position, row in enumerate(lexical, 1)}
    candidates.sort(key=lambda row: (-(1 / (RRF_K + positions[row['source']]) + 1 / (RRF_K + row['fts_rank'])), row['source']))
    evidence, seen = [], set()
    for row in candidates:
        if row['fact_key'] in conflicts:
            continue
        fingerprint = hashlib.sha256(row['excerpt'].encode()).hexdigest()
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        evidence.append({key: row[key] for key in ('source', 'title', 'excerpt', 'sha256', 'layer', 'memory_kind')})
        if len(evidence) == limit:
            break
    return KnowledgePacket(tuple(evidence), conflicts)
