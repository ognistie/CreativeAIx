"""Reconciliação RSI offline: quedas, prova de estado e decisões exclusivamente supervisionadas."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import attestation as att
from core.harness import Harness
from core.lab import Lab
from core.rsi import decide, reconcile


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='rsi-reconciliation-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.lab, self.h = Lab(self.root), Harness(self.root)
        self.base = self.lab.versions('FILE', self.h)[0]['id']
        self.candidate = self.lab.create_variant('FILE', self.base, 'Confira o destino e os nomes.')['id']
        self.audit = self.lab.folder / 'attestations.jsonl'

    def begin(self, kind='promocao'):
        context = self.lab._decision_context(self.candidate, self.base, self.h)
        att.begin(self.audit, kind, self.candidate, context=context)

    def recover(self, decision, lab=None, operator='operador de teste'):
        return reconcile(lab or self.lab, self.h, self.candidate, decision, operator)

    def active(self):
        return self.h.load()['agents']['FILE']['instructions']

    def assert_pending(self):
        self.assertTrue(att.pending_path(self.audit).exists())
        self.assertFalse(att.verify(self.audit)['ok'])

    def test_cancel_before_activation_survives_restart_without_promotion_record(self):
        self.begin()
        self.recover('cancelar', Lab(self.root))
        self.assertEqual(self.active(), '')
        self.assertTrue(att.verify(self.audit)['ok'])
        row = att._rows(self.audit)[-1]
        self.assertEqual(row['facts']['decisao'], 'cancelar')
        self.assertEqual(row['facts']['anterior'], self.base)
        self.assertNotIn('operador de teste', self.audit.read_text(encoding='utf-8'))

    def test_complete_cannot_activate_pending_candidate(self):
        self.begin()
        with mock.patch.object(self.lab, 'publish') as publish:
            with self.assertRaises(ValueError):
                self.recover('concluir')
            publish.assert_not_called()
        self.assert_pending()

    def test_revert_before_activation_is_not_disguised_cancellation(self):
        self.begin()
        with self.assertRaises(ValueError):
            self.recover('reverter')
        self.assert_pending()

    def test_complete_after_activation_uses_harness_and_repairs_index(self):
        self.begin()
        data = self.h.load()
        data['agents']['FILE']['instructions'] = self.lab.version(self.candidate)['instructions']
        self.h.save(data)
        self.assertTrue(self.lab.version(self.base)['published'])
        reopened = Lab(self.root)
        with mock.patch.object(reopened, 'publish') as publish:
            result = self.recover('concluir', reopened)
            publish.assert_not_called()
        self.assertEqual(result['active'], self.candidate)
        self.assertTrue(reopened.version(self.candidate)['published'])
        self.assertFalse(reopened.promotion_check(self.candidate)['ok'])

    def test_cancel_after_activation_is_refused(self):
        self.begin()
        self.lab.publish(self.candidate, self.h)
        with self.assertRaises(ValueError):
            self.recover('cancelar')
        self.assert_pending()

    def test_revert_after_activation_restores_previous(self):
        self.begin()
        self.lab.publish(self.candidate, self.h)
        result = self.recover('reverter', Lab(self.root))
        self.assertEqual(result['active'], self.base)
        self.assertEqual(self.active(), '')
        self.assertTrue(att.verify(self.audit)['ok'])

    def test_crash_after_restore_before_index_write_can_retry(self):
        self.begin()
        self.lab.publish(self.candidate, self.h)
        with mock.patch.object(self.lab, '_write', side_effect=OSError('queda no índice')):
            with self.assertRaises(OSError):
                self.recover('reverter')
        self.assertEqual(self.active(), '')
        self.assert_pending()
        with self.assertRaises(ValueError):
            self.recover('cancelar')
        self.recover('reverter', Lab(self.root))
        self.assertTrue(att.verify(self.audit)['ok'])

    def test_append_failure_leaves_choice_and_pending_retriable(self):
        self.begin()
        with mock.patch('core.attestation.append', side_effect=OSError('disco')):
            with self.assertRaises(OSError):
                self.recover('cancelar')
        self.assert_pending()
        self.recover('cancelar', Lab(self.root))
        self.assertEqual(len(att._rows(self.audit)), 1)

    def test_unlink_failure_does_not_duplicate_reconciliation_receipt(self):
        self.begin()
        original = Path.unlink

        def fail_marker(path, *args, **kwargs):
            if path == att.pending_path(self.audit):
                raise OSError('queda antes de remover')
            return original(path, *args, **kwargs)

        with mock.patch.object(Path, 'unlink', fail_marker):
            with self.assertRaises(OSError):
                self.recover('cancelar')
        self.assert_pending()
        self.assertEqual(len(att._rows(self.audit)), 1)
        self.recover('cancelar', Lab(self.root))
        self.assertEqual(len(att._rows(self.audit)), 1)

    def test_intent_update_failure_prevents_restoration(self):
        self.begin()
        self.lab.publish(self.candidate, self.h)
        before = self.active()
        with mock.patch('core.attestation.os.replace', side_effect=OSError('disco')):
            with self.assertRaises(OSError):
                self.recover('reverter')
        self.assertEqual(self.active(), before)
        self.assert_pending()

    def test_no_operator_or_wrong_subject_or_unknown_decision(self):
        self.begin()
        with self.assertRaises(PermissionError):
            self.recover('cancelar', operator='  ')
        with self.assertRaises(ValueError):
            self.lab.reconcile(self.base, self.h, 'cancelar', 'operador')
        with self.assertRaises(ValueError):
            self.recover('promover')
        self.assert_pending()

    def test_policy_change_blocks_even_cancellation(self):
        self.begin()
        with mock.patch.object(Lab, '_decision_policy', return_value='outra política'):
            with self.assertRaises(ValueError):
                self.recover('cancelar')
        self.assert_pending()

    def test_effective_permissions_change_is_not_reconciled(self):
        self.begin()
        with mock.patch('core.lab.effective_config', return_value={'tools': ['nova_permissao']}):
            with self.assertRaises(ValueError):
                self.recover('cancelar')
        self.assert_pending()

    def test_unknown_active_instructions_and_other_harness_change_are_refused(self):
        self.begin()
        data = self.h.load()
        data['agents']['FILE']['instructions'] = 'instruções externas'
        self.h.save(data)
        with self.assertRaises(ValueError):
            self.recover('cancelar')
        data['agents']['FILE']['instructions'] = ''
        data['agents']['WEB']['instructions'] = 'outra configuração'
        self.h.save(data)
        with self.assertRaises(ValueError):
            self.recover('cancelar')
        self.assert_pending()

    def test_corrupt_harness_cannot_be_default_state_proof(self):
        self.begin()
        self.h.file.parent.mkdir(parents=True, exist_ok=True)
        self.h.file.write_text('{quebrado', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.recover('cancelar')
        self.assert_pending()

    def test_changed_version_cannot_be_reconciled_even_with_recomputed_short_hash(self):
        from core.lab import _hash
        self.begin()
        data = self.lab._read('versions.json', {})
        candidate = data['FILE'][-1]
        candidate['instructions'] = 'alterada'
        candidate['hash'] = _hash(candidate)
        self.lab._write('versions.json', data)
        with self.assertRaises(ValueError):
            self.recover('cancelar')
        self.assert_pending()

    def test_corrupt_chain_or_unrelated_suffix_remains_blocked(self):
        self.begin()
        att.append(self.audit, 'promocao', 'web-v999', {})
        with self.assertRaises(ValueError):
            self.recover('cancelar')
        self.assert_pending()

    def test_truncated_chain_anchor_and_legacy_intent_are_refused(self):
        att.append(self.audit, 'promocao', 'file-v99', {})
        self.begin()
        self.audit.write_text('', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.recover('cancelar')
        self.assert_pending()
        att.pending_path(self.audit).unlink()
        att.begin(self.audit, 'promocao', self.candidate)
        with self.assertRaises(ValueError):
            self.recover('cancelar')
        self.assert_pending()

    def test_finish_cannot_reuse_a_receipt_before_intent(self):
        att.append(self.audit, 'promocao', self.candidate, {})
        self.begin()
        with self.assertRaises(ValueError):
            att.finish(self.audit, 'promocao', self.candidate)
        self.assert_pending()

    def test_rejection_before_and_after_archive(self):
        self.begin('rejeicao')
        with self.assertRaises(ValueError):
            self.recover('concluir')
        self.recover('cancelar')
        self.begin('rejeicao')
        self.lab.archive(self.candidate, True, self.h)
        self.recover('concluir', Lab(self.root))
        self.assertTrue(self.lab.version(self.candidate)['archived'])
        self.assertEqual(self.active(), '')

    def test_interrupted_rollback_complete_and_cancel_without_repromotion(self):
        self.lab.publish(self.candidate, self.h)
        self.begin('rollback')
        self.recover('cancelar')
        self.begin('rollback')
        with self.assertRaises(ValueError):
            self.recover('reverter')
        self.lab.publish(self.base, self.h)
        with mock.patch.object(self.lab, 'publish') as publish:
            self.recover('concluir', Lab(self.root))
            publish.assert_not_called()
        self.assertEqual(self.active(), '')

    def test_pending_blocks_new_promotion_even_with_fixture_verdict(self):
        self.begin()
        with mock.patch.object(self.lab, 'promotion_check', return_value={
                'ok': True, 'versus': self.base, 'run': 'fixture-run'}):
            with self.assertRaises(ValueError):
                self.lab.promote(self.candidate, self.h)
        self.assertEqual(self.active(), '')
        self.assert_pending()

    def test_actual_promotion_record_failure_has_enough_context_to_cancel(self):
        from tests.test_lab import run_with_observed_fixture, sloppy_planner
        from tests.test_rsi_lab import GOOD, by_instructions
        candidate = self.lab.create_variant('FILE', self.base, GOOD)['id']
        self.candidate = candidate
        run_with_observed_fixture(self.lab, [self.base], sloppy_planner)
        run_with_observed_fixture(self.lab, [self.base, candidate], by_instructions)
        original = self.lab._write

        def fail(name, data):
            if name.startswith('promotions/'):
                raise OSError('queda antes da ativação')
            return original(name, data)

        with mock.patch.object(self.lab, '_write', side_effect=fail), mock.patch(
                'core.independent_evaluation.promotion_attestation', return_value={'sha256': 'f' * 64}):
            with self.assertRaises(OSError):
                decide(self.lab, self.h, candidate, 'promover', 'operador')
        self.recover('cancelar', Lab(self.root))
        self.assertEqual(self.active(), '')
        self.assertTrue(att.verify(self.audit)['ok'])
        self.assertFalse(self.lab.promotion_check(candidate, require_improvement=True)['ok'])

    def test_original_terminal_receipt_can_be_completed_without_duplicate_promotion(self):
        self.begin()
        self.lab.publish(self.candidate, self.h)
        att.append(self.audit, 'promocao', self.candidate, {'execucao': 'fixture'})
        self.recover('concluir', Lab(self.root))
        self.assertEqual([r['kind'] for r in att._rows(self.audit)], ['promocao', 'reconciliacao'])

    def test_recorded_effect_cannot_be_cancelled_after_external_restore(self):
        self.begin()
        self.lab.publish(self.candidate, self.h)
        att.append(self.audit, 'promocao', self.candidate, {})
        self.lab.publish(self.base, self.h)
        with self.assertRaises(ValueError):
            self.recover('cancelar')
        self.assert_pending()

    def test_partial_append_is_never_repaired_by_discarding_bytes(self):
        self.begin()
        with self.audit.open('a', encoding='utf-8') as stream:
            stream.write('{"seq":')
        before = self.audit.read_bytes()
        with self.assertRaises(ValueError):
            self.recover('cancelar')
        self.assertEqual(self.audit.read_bytes(), before)
        self.assert_pending()

    def test_fsync_failure_keeps_pending_and_prevents_effect(self):
        with mock.patch('core.attestation.os.fsync', side_effect=OSError('fsync')):
            with self.assertRaises(OSError):
                self.begin()
        self.assertEqual(self.active(), '')
        self.assert_pending()
        self.recover('cancelar', Lab(self.root))

    def test_actual_rejection_archive_failure_can_be_cancelled(self):
        with mock.patch.object(self.lab, 'archive', side_effect=OSError('gravação')):
            with self.assertRaises(OSError):
                decide(self.lab, self.h, self.candidate, 'rejeitar', 'operador')
        self.assert_pending()
        self.recover('cancelar', Lab(self.root))
        self.assertFalse(self.lab.version(self.candidate).get('archived', False))

    def test_actual_rejection_audit_failure_can_be_completed(self):
        with mock.patch('core.attestation.append', side_effect=OSError('gravação')), mock.patch(
                'core.independent_evaluation.promotion_attestation', return_value={'sha256': 'f' * 64}):
            with self.assertRaises(OSError):
                decide(self.lab, self.h, self.candidate, 'rejeitar', 'operador')
        self.assert_pending()
        self.recover('concluir', Lab(self.root))
        self.assertTrue(self.lab.version(self.candidate)['archived'])

    def test_evaluation_changed_after_admitted_promotion_blocks_recovery(self):
        from tests.test_lab import run_with_observed_fixture, sloppy_planner
        from tests.test_rsi_lab import GOOD, by_instructions
        self.candidate = self.lab.create_variant('FILE', self.base, GOOD)['id']
        run_with_observed_fixture(self.lab, [self.base], sloppy_planner)
        run = run_with_observed_fixture(self.lab, [self.base, self.candidate], by_instructions)
        with mock.patch('core.attestation.append', side_effect=OSError('gravação')), mock.patch(
                'core.independent_evaluation.promotion_attestation', return_value={'sha256': 'f' * 64}):
            with self.assertRaises(OSError):
                decide(self.lab, self.h, self.candidate, 'promover', 'operador')
        # O atestado não substitui a prova original nem autoriza a edição posterior dela.
        run['results'][0]['status'] = 'resultado alterado'
        self.lab._write(f"runs/{run['id']}.json", run)
        with self.assertRaises(ValueError):
            self.recover('concluir', Lab(self.root))
        self.assert_pending()


if __name__ == '__main__':
    unittest.main()
