"""Synthetic counterexamples for joined publication validation boundaries."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from lib.axiom_runtime import assurance_history as history, assurance_join_jobs as joins
from lib.axiom_runtime import native_result_intake as intake, native_report_jobs as reports
from lib.axiom_runtime.contracts import RuntimeFault, digest


class JoinedPublicationTests(unittest.TestCase):
    def setUp(self):
        self.job = {'id': 'job_' + 'a' * 32, 'state': 'succeeded', 'kind': 'assess_measured',
                    'repository_id': 'synthetic', 'attempt': 1, 'payload': {'profile': joins.public.MEASURED},
                    'result': {'recorded': True}}
        self.entry = {'id': 'entry', 'entry_kind': 'assessment', 'sequence': 1,
                      'publication': {'job_id': self.job['id']}}
        self.app = SimpleNamespace(jobs=SimpleNamespace(store=object(), get=Mock(return_value=deepcopy(self.job))))

    def test_assessment_memo_is_local_to_the_validated_store(self):
        from lib.axiom_runtime.assurance_history_jobs import validate_entry_children
        other = SimpleNamespace(jobs=SimpleNamespace(store=object()))
        memo = {}
        with patch.object(joins, 'validate_entry', side_effect=[
                None, RuntimeFault('synthetic_projection_mismatch'), None]) as validate:
            validate_entry_children(self.app, self.entry, memo, None)
            validate_entry_children(self.app, self.entry, memo, None)
            self.assertEqual(validate.call_count, 1)
            with self.assertRaisesRegex(RuntimeFault, 'synthetic_projection_mismatch'):
                validate_entry_children(other, self.entry, memo, None)
            # A failed check cannot be reused. A successful one can only be
            # reused in the projection where it collected child references.
            validate_entry_children(other, self.entry, memo, None)
            validate_entry_children(other, self.entry, memo, None)
            self.assertEqual(validate.call_count, 3)

    def test_recursive_assessment_cannot_escape_through_another_store(self):
        from lib.axiom_runtime.assurance_history_jobs import validate_entry_children
        other = SimpleNamespace(jobs=SimpleNamespace(store=object()))
        memo = {}
        def revisit(application, entry, *, memo, check):
            if application is self.app:
                validate_entry_children(other, entry, memo, check)
        with patch.object(joins, 'validate_entry', side_effect=revisit):
            with self.assertRaisesRegex(RuntimeFault, 'historical_closure_cycle_or_depth'):
                validate_entry_children(self.app, self.entry, memo, None)
            self.assertFalse(memo['history-visiting'])

    def test_generic_memo_hit_is_not_a_validated_job(self):
        memo = {('history-entry', 'entry', digest(self.entry)): None}
        with self.assertRaisesRegex(RuntimeFault, 'historical_job_changed'):
            joins.require_validated_job(self.app, self.job, self.entry, memo)

    def test_store_entry_and_live_job_must_match_even_with_identical_result(self):
        memo = {joins._publication_key(self.app, self.entry): joins._job_fingerprint(self.job)}
        joins.require_validated_job(self.app, self.job, self.entry, memo)
        for field, value in (('attempt', True), ('repository_id', 'other'), ('state', 'running'),
                             ('payload', {**self.job['payload'], 'changed': True}), ('result', {'recorded': 1})):
            with self.subTest(field=field):
                self.app.jobs.get.return_value = {**self.job, field: value}
                with self.assertRaisesRegex(RuntimeFault, 'historical_job_changed'):
                    joins.require_validated_job(self.app, self.job, self.entry, memo)
        self.app.jobs.get.return_value = deepcopy(self.job)
        with self.assertRaisesRegex(RuntimeFault, 'historical_job_changed'):
            joins.require_validated_job(self.app, self.job, {**self.entry, 'sequence': 2}, memo)
        self.app.jobs.store = object()
        with self.assertRaisesRegex(RuntimeFault, 'historical_job_changed'):
            joins.require_validated_job(self.app, self.job, self.entry, memo)

    def test_interrupted_jobs_still_check_inputs_without_publication(self):
        for state in ('queued', 'failed', 'cancelled'):
            with self.subTest(state=state), patch.object(joins, '_historical_inputs',
                    side_effect=RuntimeFault('synthetic_invalid_input')) as inputs:
                job = {**self.job, 'state': state}
                with self.assertRaisesRegex(RuntimeFault, 'synthetic_invalid_input'):
                    joins.validate_snapshot(self.app, job)
                inputs.assert_called_once_with(self.app, job, None)

    def test_missing_publication_and_reverse_sweep_failure_are_not_recoverable(self):
        with patch.object(history, 'validate_store_snapshot', return_value=history.HistoryView(None, (), ())):
            with self.assertRaisesRegex(RuntimeFault, 'historical_publication_missing'):
                joins.validate_snapshot(self.app, self.job)
        with patch.object(history, 'validate_store_snapshot', side_effect=RuntimeFault('synthetic_reverse_failure')):
            with self.assertRaisesRegex(RuntimeFault, 'synthetic_reverse_failure'):
                joins.validate_snapshot(self.app, self.job)

    def test_full_report_path_owns_parent_and_later_check_reloads_it(self):
        check = lambda: False
        report = {'repository_id': 'synthetic', 'payload': {'evaluation_job_id': self.job['id'],
                  'export_profile': intake.joined_core.EXPORT_PROFILE}, 'result': {'native_export': {}}}
        with patch.object(reports, '_proposal', return_value=report), \
                patch.object(reports, '_parent', side_effect=RuntimeFault('synthetic_parent_drift')) as parent, \
                patch.object(reports, '_validate_completed_with_parent',
                             side_effect=RuntimeFault('synthetic_original_invalid')) as full:
            with self.assertRaisesRegex(RuntimeFault, 'synthetic_original_invalid'):
                intake._joined_graph(self.app, 'synthetic', 'report', verify_originals=True, check=check)
            full.assert_called_once_with(self.app, report, live=False, verify_originals=True, check=check)
            parent.assert_not_called()
            with self.assertRaisesRegex(RuntimeFault, 'synthetic_parent_drift'):
                intake._joined_graph(self.app, 'synthetic', 'report', check=check)
            parent.assert_called_once_with(self.app, 'synthetic', self.job['id'], verify_originals=False,
                                           check=check, profile=intake.joined_core.EXPORT_PROFILE)
