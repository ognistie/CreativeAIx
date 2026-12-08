"""Recuperação efetiva, offline, com notas e recibos inteiramente sintéticos."""
from contextlib import ExitStack
from datetime import date
import json
import sqlite3
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.brain import Brain
from core.brain_store import META
from core.memory_retrieval import reading_memory, retrieval_scope
from core.memory_types import MemoryItem, access_scope, eligible, kind_of_source, select


class MemoryConsolidationTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        folder = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.base, self.personal = folder / 'base', folder / 'personal'
        self.base.mkdir()
        self.cfg = SimpleNamespace(get=lambda key, default=None: default)
        self.stack.enter_context(patch('core.config.get_config', return_value=self.cfg))
        self.stack.enter_context(patch('core.panorama.activity'))
        self.brain = Brain(str(self.base), personal_path=str(self.personal))
        self.store = self.brain.store
        self.addCleanup(self.store.close)

    def note(self, rel, text, *, personal=False):
        path = (self.personal if personal else self.base) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def reference(self, metadata='', body='Conferir planilha mensal antes de entregar.'):
        return ('---\nverificado: sim\nagente: DATA\nkeywords: planilha mensal\n' + metadata +
                '---\n# Planilha\n\n## Caminho\n' + body + '\n')

    def test_guide_applies_validity_and_personal_consent(self):
        rel = '10 Agentes/Data/Data Agent.md'
        text = '## Regras de execucao\nConferir planilha mensal.'
        self.note(rel, text)
        self.assertIn('Conferir', self.brain.agent_guide('DATA'))
        self.note(rel, '---\nvalid_until: 2000-01-01\n---\n' + text)
        self.assertEqual(self.brain.agent_guide('DATA'), '')
        self.note(rel, text, personal=True)
        self.assertEqual(self.brain.agent_guide('DATA'), '')
        self.store.write(rel, text)
        self.assertIn('Conferir', self.brain.agent_guide('DATA'))
        self.note(rel, text + ' adulterado', personal=True)
        self.assertEqual(self.brain.agent_guide('DATA'), '')

    def test_filter_precedes_bm25_limit_and_does_not_touch_ui_index(self):
        for n in range(30):
            self.note(f'40 Execucoes/{n}.md', 'planilha mensal ' * 10)
        self.note('Notas/permitida.md', 'planilha mensal')
        rows = self.store.search_memory('planilha mensal', limit=1)
        self.assertEqual([r['rel'] for r in rows], ['Notas/permitida.md'])
        self.assertFalse((self.personal / META / 'indice.sqlite').exists())
        self.assertEqual(self.store.search_memory('planilha', limit=0), [])
        self.assertEqual(self.store.search_memory('planilha', limit=-2), [])

    def test_batch_search_checks_roots_once_but_never_trusts_a_swapped_root_or_linked_note(self):
        # Desempenho: raízes conferidas no início e no fim da busca, por nota só abaixo delas.
        # Segurança igual: raiz trocada durante o lote anula o lote; nota que é link continua recusada.
        self.note('Notas/publica.md', 'planilha mensal')
        self.assertEqual([r['rel'] for r in self.store.search_memory('planilha mensal')], ['Notas/publica.md'])
        with patch.object(type(self.store), '_roots_plain', side_effect=[True, False]):
            self.assertEqual(self.store.search_memory('planilha mensal'), [])
        with patch.object(type(self.store), '_roots_plain', return_value=False):
            self.assertEqual(self.store.search_memory('planilha mensal'), [])
        self.assertFalse(getattr(self.store._batch, 'roots_checked', False))    # flag não vaza do lote
        from core import brain_store
        real = brain_store._plain_below
        linked = lambda root, path, *rest: False if path.name == 'publica.md' else real(root, path, *rest)
        with patch('core.brain_store._plain_below', side_effect=linked):
            self.assertEqual(self.store.search_memory('planilha mensal'), [])

    def test_folder_turned_into_a_junction_during_the_batch_voids_the_batch(self):
        # Pastas são conferidas uma vez por lote (lstat é caro no OneDrive) e reconferidas no fim do lote.
        from core import brain_store
        self.note('Notas/publica.md', 'planilha mensal')
        swapped, real = [], brain_store._plain_node
        junction = lambda node: False if swapped and node.name == 'Notas' else real(node)
        accept = lambda rel, text: swapped.append(rel) or True
        with patch('core.brain_store._plain_node', side_effect=junction):
            self.assertEqual(self.store.search_memory('planilha mensal', accept=accept), [])
        self.assertEqual(swapped, ['Notas/publica.md'])
        with self.store.reading_batch() as ready:
            self.assertTrue(ready)
            self.assertIn('planilha', self.store.read_memory('Notas/publica.md'))
            self.assertEqual({folder.name for folder in self.store._batch.folders}, {'Notas'})
            self.assertTrue(self.store.batch_intact())
        self.assertFalse(getattr(self.store._batch, 'roots_checked', False))

    def test_fallback_without_fts_uses_only_eligible_corpus(self):
        class NoFTS(sqlite3.Connection):
            def execute(self, sql, *args):
                if sql.startswith('CREATE VIRTUAL TABLE'):
                    raise sqlite3.OperationalError('FTS indisponível na fixture')
                return super().execute(sql, *args)
        connect = sqlite3.connect
        self.note('40 Execucoes/privada.md', 'planilha mensal')
        self.note('Notas/publica.md', 'planilha mensal')
        with patch('core.brain_store.sqlite3.connect', side_effect=lambda *a, **k: connect(*a, factory=NoFTS, **k)):
            self.assertEqual([r['rel'] for r in self.store.search_memory('planilha mensal', 1)], ['Notas/publica.md'])

    def test_receipt_session_cannot_be_overridden_by_markdown_or_access(self):
        rel = '60 Aprendizados/episodio.md'
        text = '---\nmemory_kind: episodica\nsession_id: A\n---\nplanilha mensal'
        self.note(rel, text, personal=True)
        with access_scope('A', allow_personal=True):
            # O opt-in permite dados pessoais, mas não inventa a sessão de origem.
            self.assertEqual(self.store.read_memory(rel), '')
            self.store.write(rel, text)
            self.assertIn('planilha', self.store.read_memory(rel))
        for session in ('B', None):
            with access_scope(session, allow_personal=True):
                self.assertEqual(self.store.read_memory(rel), '')
                self.assertEqual(self.store.search_memory('planilha'), [])
        with access_scope('A'):
            self.assertIn('planilha', self.store.read_memory(rel))
            self.note(rel, text.replace('session_id: A', 'session_id: B'), personal=True)
            self.assertEqual(self.store.read_memory(rel), '')

    def test_legacy_receipts_preserve_consent_without_forging_session(self):
        import hashlib
        rel = '60 Aprendizados/legado.md'
        text = 'planilha mensal'
        self.store.write(rel, text)
        receipts = self.personal / META / 'recuperacao-aprovada.json'
        receipts.write_text(json.dumps({rel: hashlib.sha256(text.encode()).hexdigest()}), encoding='utf-8')
        self.assertIn('planilha', self.store.read_memory(rel))
        scoped = '---\nmemory_kind: episodica\nsession_id: A\n---\n' + text
        self.note(rel, scoped, personal=True)
        receipts.write_text(json.dumps({rel: hashlib.sha256(scoped.encode()).hexdigest()}), encoding='utf-8')
        with access_scope('A', allow_personal=True):
            self.assertEqual(self.store.read_memory(rel), '')

    def test_origin_kind_cannot_be_downgraded(self):
        for folder in ('40 Execucoes', 'Você', 'Lab'):
            rel = folder + '/segredo.md'
            self.note(rel, '---\nmemory_kind: semantica\n---\nplanilha mensal')
            with access_scope('A', allow_personal=True):
                self.assertEqual(self.store.read_memory(rel), '', folder)

    def test_scientific_notes_follow_consent_validity_and_session_binding(self):
        rel = 'Lab/hipotese.md'
        self.note(rel, 'planilha mensal', personal=True)
        self.assertEqual(self.store.read_memory(rel), '')
        with access_scope('A', allow_personal=True):
            self.assertIn('planilha', self.store.read_memory(rel))
            self.note(rel, '---\nvalid_until: 2000-01-01\n---\nplanilha mensal', personal=True)
            self.assertEqual(self.store.read_memory(rel), '')
            self.note(rel, '---\nsession_id: A\n---\nplanilha mensal', personal=True)
            self.assertEqual(self.store.read_memory(rel), '')

    def test_malformed_metadata_and_superseded_notes_never_rank(self):
        for metadata in ('valid_until: ontem\n', 'valid_until: []\n',
                         'session_id: ""\n',
                         'valid_until: 2999-01-01\nvalid_until: 2000-01-01\n',
                         'superseded_by: atual\n', 'memory_kind: desconhecida\n'):
            self.note('30 Tarefas de referencia/Planilha.md', self.reference(metadata))
            self.assertEqual(self.brain.find_references('planilha mensal', agent='DATA'), [], metadata)
        self.note('Notas/incompleta.md', '---\nvalid_until: 2000-01-01\nplanilha mensal')
        self.assertEqual(self.store.search_memory('planilha'), [])

    def test_reference_and_lesson_egress_is_masked_before_ranking(self):
        secret = 'sk-' + 'a' * 24
        self.note('30 Tarefas de referencia/Planilha.md', self.reference(body='planilha mensal ' + secret))
        self.note('60 Aprendizados/licao.md', '> [!lesson] planilha mensal\n> **Regra:** conferir ' + secret + '\n')
        refs = self.brain.find_references('planilha mensal', agent='DATA')
        lessons = self.brain.find_lessons('planilha mensal')
        self.assertEqual(len(refs), 1)
        self.assertEqual(len(lessons), 1)
        for output in (refs, lessons, self.store.search_memory('planilha')):
            self.assertNotIn(secret, str(output))
            self.assertIn('[omitido]', str(output))
        self.assertEqual(self.brain.find_lessons('planilha', k=-1), [])

    def test_reference_and_bm25_do_not_cache_another_session(self):
        rel = '30 Tarefas de referencia/Planilha.md'
        with access_scope('A'):
            self.store.write(rel, self.reference('session_id: A\n'))
            self.assertEqual(len(self.brain.find_references('planilha mensal', agent='DATA')), 1)
            self.assertIn(rel, self.brain._index_rank('planilha mensal'))
        with access_scope('B', allow_personal=True):
            self.assertEqual(self.brain.find_references('planilha mensal', agent='DATA'), [])
            self.assertNotIn(rel, self.brain._index_rank('planilha mensal'))

    def test_embeddings_receive_only_masked_eligible_reference_text(self):
        from unittest.mock import Mock
        secret = 'sk-' + 'b' * 24
        self.note('30 Tarefas de referencia/Permitida.md', self.reference(body='planilha mensal ' + secret))
        self.note('30 Tarefas de referencia/Vencida.md', self.reference('valid_until: 2000-01-01\n', 'NAO_ENVIAR'))
        backend = Mock(version='fixture', dim=2)
        backend.encode.side_effect = lambda texts: [[1.0, 0.0] for _ in texts]
        cfg = SimpleNamespace(get=lambda key, default=None: True if key == 'memory.semantic_retrieval' else default)
        with patch('core.config.get_config', return_value=cfg), \
             patch('core.embeddings.status', return_value={'available': True, 'configured': 'fixture'}), \
             patch('core.embeddings._model_version', return_value='fixture'), \
             patch('core.embeddings.backend', return_value=backend):
            self.assertEqual(len(self.brain.find_references('planilha mensal', agent='DATA')), 1)
        sent = str(backend.encode.call_args_list)
        self.assertNotIn('NAO_ENVIAR', sent)
        self.assertNotIn(secret, sent)
        self.assertIn('[omitido]', sent)

    def test_scoped_reads_keep_raw_editor_separate_and_restore_after_error(self):
        rel = '40 Execucoes/privada.md'
        self.note(rel, 'planilha mensal')
        self.assertIn('planilha', self.store.read(rel))
        with self.assertRaises(RuntimeError):
            with retrieval_scope():
                self.assertTrue(reading_memory())
                self.assertEqual(self.store.read(rel), '')
                self.assertEqual(self.store.search('planilha'), [])
                raise RuntimeError('falha sintética')
        self.assertFalse(reading_memory())
        self.assertIn('planilha', self.store.read(rel))

    def test_linked_context_in_actual_packet_cannot_bypass_policy(self):
        agent_rel = '10 Agentes/Data/Data Agent.md'
        from core.agent_studio import SECTIONS
        self.note(agent_rel, '## ' + SECTIONS['links'] + '\n[[Restrita]]\n')
        self.note('40 Execucoes/Restrita.md', 'MARCADOR_RESTRITO planilha mensal')
        self.note('Notas/Publica.md', 'MARCADOR_PUBLICO planilha mensal')
        with patch('core.skills.skills_for', return_value=('', [])), \
             patch('core.lexicon.get_lexicon', return_value=SimpleNamespace(relevant=lambda *a, **k: [])):
            packet = self.brain.context_packet('DATA', 'planilha mensal')
            self.assertNotIn('MARCADOR_RESTRITO', packet.render())
            self.note(agent_rel, '## ' + SECTIONS['links'] + '\n[[Publica]]\n')
            packet = self.brain.context_packet('DATA', 'planilha mensal')
            self.assertIn('MARCADOR_PUBLICO', packet.render())

    def test_packet_masks_egress_from_explicit_user_blocks_too(self):
        secret = 'sk-' + 'c' * 24
        with patch.object(self.brain.harness, 'agent_block', return_value='Preferência ' + secret), \
             patch('core.skills.skills_for', return_value=('', [])), \
             patch('core.lexicon.get_lexicon', return_value=SimpleNamespace(relevant=lambda *a, **k: [])):
            text = self.brain.context_packet('DATA', 'planilha mensal').render()
        self.assertIn('[omitido]', text)
        self.assertNotIn(secret, text)

    def test_redirected_notes_are_rejected_without_reading_target(self):
        self.note('Notas/normal.md', 'planilha mensal')
        from core.resumable_reads import _plain_source
        def reject_note(path):
            return path.name != 'normal.md' and _plain_source(path)
        with patch('core.resumable_reads._plain_source', side_effect=reject_note), \
             patch.object(Path, 'read_bytes', side_effect=AssertionError('não ler alvo')):
            self.assertEqual(self.store.read_memory('Notas/normal.md'), '')

    def test_note_replaced_during_read_is_not_retrieved(self):
        self.note('Notas/instavel.md', 'planilha mensal')
        from core.verification import file_identity
        before = file_identity(str(self.base / 'Notas/instavel.md'))
        with patch('core.verification.file_identity', side_effect=[before, None]):
            self.assertEqual(self.store.read_memory('Notas/instavel.md'), '')

    def test_kind_uses_folders_and_private_kind_wins_over_procedural(self):
        self.assertEqual(kind_of_source('Notas/colaboracao.md'), 'semantica')
        self.assertEqual(kind_of_source('Playbooks/40 Execucoes/x.md'), 'episodica')
        self.assertEqual(kind_of_source('Lab/hipotese.md'), 'cientifica')

    def test_untyped_invalid_validity_and_negative_limit_fail_closed(self):
        item = MemoryItem('x', 'semantica', 'planilha', 'Notas/x', valid_until=42)
        self.assertEqual(eligible(item, session=None, today=date.today()), 'validade ilegível')
        good = MemoryItem('x', 'semantica', 'planilha', 'Notas/x')
        self.assertEqual(select([good], 'planilha', session=None, today=date.today(), k=-1)[0], [])


if __name__ == '__main__':
    unittest.main()
