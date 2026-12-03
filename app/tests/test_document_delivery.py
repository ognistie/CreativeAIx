"""Documentos reais e controles de entrega, usando somente perfis e fontes de teste."""
from pathlib import Path
import tempfile
import unittest
import threading
from unittest.mock import patch

from core.document_artifact import build_document, resolve_artifact, verify_pdf
from core.document_artifact import build_managed_workbook
from core.document_artifact import requested_format
from core.source_report import build_source_report


class DocumentDeliveryTests(unittest.TestCase):
    def test_executable_project_and_question_do_not_become_document(self):
        self.assertEqual(requested_format('Crie um script para gerar PDF'), '')
        self.assertEqual(requested_format('Como gerar um PDF?'), '')
        self.assertEqual(requested_format('Gere um PDF com instruções de uso'), 'pdf')
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def test_real_pdf_can_be_restored_by_id_and_rejects_tampering(self):
        manifest = {'name': 'relatorio', 'title': 'Relatório conferido',
                    'paragraphs': ['Resultado verificável da fixture.']}
        result = build_document(manifest, session='sessao', run='run', root=self.root)
        record, = result['artifacts']['documents']
        path = resolve_artifact(record['artifact_id'], 'sessao', root=self.root)
        self.assertTrue(verify_pdf(path, manifest['paragraphs']))
        from core.artifact_qa import read_file
        self.assertIn(manifest['paragraphs'][0], read_file(str(path)))
        with self.assertRaises(ValueError):
            resolve_artifact(record['artifact_id'], 'outra', root=self.root)
        path.write_bytes(b'conteudo adulterado')
        with self.assertRaises(ValueError):
            resolve_artifact(record['artifact_id'], 'sessao', root=self.root)

    def test_markdown_named_pdf_is_rejected(self):
        path = self.root / 'falso.pdf'
        path.write_text('# Relatório\n[PREENCHER]', encoding='utf8')
        self.assertFalse(verify_pdf(path))

    def test_workbook_uses_same_session_registry(self):
        result = build_managed_workbook({'name': 'Dados', 'sheets': [{'title': 'Dados', 'rows': [['Total'], [42]]}]},
                                        session='sessao', run='run', root=self.root)
        record, = result['artifacts']['documents']
        path = resolve_artifact(record['artifact_id'], 'sessao', root=self.root)
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True)
        try:
            self.assertEqual(workbook.active['A2'].value, 42)
        finally:
            workbook.close()

    def test_source_report_reads_actual_code_without_writing_to_source(self):
        source = self.root / 'source'
        source.mkdir()
        path = source / 'agent.py'
        path.write_text('class Maestro:\n    def execute(self):\n        return 42\n', encoding='utf8')
        before = path.read_bytes()
        result = build_source_report(str(source), session='sessao', run='run', root=self.root / 'output')
        self.assertEqual([p.name for p in source.iterdir()], ['agent.py'])
        self.assertEqual(path.read_bytes(), before)
        self.assertTrue(verify_pdf(result['artifacts']['files'][0], ['agent.py:1', 'Maestro', 'execute']))
        self.assertEqual(result['source_evidence']['receipts'][0]['relative'], 'agent.py')

    def test_template_is_rejected_before_creating_output(self):
        with self.assertRaises(ValueError):
            build_document({'name': 'relatorio', 'title': 'Relatório', 'paragraphs': ['[PREENCHER]']},
                           session='sessao', run='run', root=self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_reserved_windows_name_is_rejected_before_rendering(self):
        with self.assertRaises(ValueError):
            build_document({'name': 'CON', 'title': 'Relatório', 'paragraphs': ['Texto']},
                           session='sessao', run='run', root=self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_cancelled_document_is_not_published(self):
        with self.assertRaises(ValueError):
            build_document({'name': 'relatorio', 'title': 'Relatório', 'paragraphs': ['Texto']},
                           session='sessao', run='run', root=self.root, should_stop=lambda: True)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_session_roundtrip_keeps_artifact_reference_and_loads_legacy_turn(self):
        from core.session import Session
        session = Session()
        turn = session.add_turn('Gere PDF', 'Gere PDF', 'new')
        turn.artifacts = {'documents': [{'artifact_id': 'a' * 32, 'name': 'relatorio.pdf'}]}
        restored = Session()
        restored.load(session.to_dict())
        self.assertEqual(restored.turns[0].artifacts, turn.artifacts)
        legacy = session.to_dict()
        legacy['turns'][0].pop('artifacts')
        restored.load(legacy)
        self.assertEqual(restored.turns[0].artifacts, {})

    def test_final_reply_uses_outcome_instead_of_model_success_claim(self):
        from desktop.controller_reply import ReplyMixin
        finished = threading.Event()
        messages = []
        def collect(name, payload):
            if name == 'assistant_message':
                messages.append(payload)
            if name == 'conversations_changed':
                finished.set()
        controller = ReplyMixin()
        entry = {'success': False, 'artifact_delivery_error': 'O PDF solicitado não foi verificado.'}
        with patch('desktop.controller_reply.bus.emit', side_effect=collect), \
                patch('core.reply.compose', side_effect=AssertionError('síntese indevida')):
            controller._after_turn('Gere PDF', 'Gere PDF', {'kind': 'new', 'say': 'Li todo o código e gerei PDF!'},
                                   entry, session_id='fixture')
            self.assertTrue(finished.wait(3))
        self.assertEqual(messages[0]['text'], entry['artifact_delivery_error'])
        self.assertFalse(messages[0]['success'])

