"""Actual acquiring worker lease exception, distinct from complete snapshots."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import sys
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).parent))
from test_axiom_runtime_assurance_history_jobs import NativeHistoryCaptureTests as Fixture
from lib.axiom_runtime import assurance_native_history as scanner, assurance_history as history, assurance_history_jobs as jobs
from lib.axiom_runtime.contracts import RuntimeFault


class NativeHistoryAcquisitionTests(unittest.TestCase):
    setUp = Fixture.setUp
    git = Fixture.git
    commit = Fixture.commit
    run_capture = Fixture.run_capture

    def test_real_capture_keeps_background_heartbeat_and_bound_original_renewal_receipt(self):
        calls = []
        def observe(frame, event, argument):
            if event == 'call' and frame.f_code.co_name == '_heartbeat' and frame.f_code.co_filename.endswith('/jobs.py'):
                calls.append(threading.current_thread().name)
        threading.setprofile(observe)
        try: result = self.run_capture(lease_seconds=.5)
        finally: threading.setprofile(None)
        self.assertIn('axiom-job-lease', calls)
        view = history.read_view(self.app)
        entry = history.selected_capture(view, result['id'])
        raw, _ = jobs._read_retained(self.app, self.repo, entry['payload']['native_inventory']['reference'], scanner.MAX_TOTAL_BYTES, None)
        manifest = json.loads(raw)
        self.assertEqual(manifest['acquisition_renewal']['job_id'], result['id'])
        captured = next(row for row in manifest['records'] if row['source_job_id'] == result['id'])
        first, _ = jobs._read_retained(self.app, self.repo, captured['original'], scanner.MAX_RECORD_BYTES, None)
        before = json.loads(first)['row']; after = manifest['acquisition_renewal']['after_row']
        self.assertLessEqual(before['lease_until'], after['lease_until'])
        self.assertNotEqual(before['state_document'], after['state_document'])
        jobs.validate_snapshot(self.app, result)

    def _handler_case(self, action):
        item = self.app.jobs.submit(jobs.KIND, self.repo, {'case': 'SYNTHETIC-guard-port'}, actor=self.actor, idempotency_key='guard-' + action)
        def handler(job, cancelled):
            lease = scanner.acquisition_lease(self.app, job, cancelled)
            before = scanner._sql(self.app, None)[1]
            cancelled()
            after = scanner._sql(self.app, None)[1]
            witness = scanner._sql_observation(self.app, before, after, lease)
            self.assertIsNotNone(witness)
            for field in ('worker_id', 'claim_token', 'actor', 'attempt', 'state', 'cancellation_requested', 'payload', 'header', 'result', 'plan_digest'):
                altered = deepcopy(after); row = next(r for r in altered['jobs'] if r['id'] == job['id'])
                row[field] = 999 if type(row[field]) is int else 'SYNTHETIC-changed'
                with self.assertRaises(RuntimeFault): scanner._sql_observation(self.app, before, altered, lease)
            for field in ('updated_at', 'lease_until'):
                altered = deepcopy(after); row = next(r for r in altered['jobs'] if r['id'] == job['id']); row[field] = -1
                with self.assertRaises(RuntimeFault): scanner._sql_observation(self.app, before, altered, lease)
            # A dataclass shaped like the lease cannot replace the factory's
            # actual same-fenced-session capability.
            forged = scanner.AcquisitionLease(lease.job_id, lease.repository_id, lease.actor, lease.worker_id, lease.claim_token, lease.attempt)
            with self.assertRaises(RuntimeFault): scanner._sql_observation(self.app, before, after, forged)
            if action == 'newrow':
                self.app.jobs.submit('inspect_ci', self.repo, {'run_id': '44', 'attempt': 1, 'revision': 'a' * 40}, actor=self.actor, idempotency_key='new-row')
            elif action == 'cancel': self.app.jobs.cancel(job['id'], actor=self.actor)
            elif action == 'event':
                with self.app.jobs.store.transaction() as session: self.app.jobs._event(session, job['id'], 'SYNTHETIC-extra-event', self.actor)
            elif action == 'result':
                with self.app.jobs.store.transaction() as session:
                    sealed = self.app.jobs.store.encode_document({'SYNTHETIC': 'unpublished-result'}, table='jobs', column='result', record_id=job['id'])
                    session.execute('UPDATE axiom_runtime_jobs SET result=? WHERE id=?', (sealed, job['id']))
                    self.app.jobs._seal_state(session, job['id'])
            changed = scanner._sql(self.app, None)[1]
            with self.assertRaises(RuntimeFault): scanner._sql_observation(self.app, before, changed, lease)
            return {'guard_refused_actual_semantic_change': action}
        result = self.app.jobs.run_one({jobs.KIND: handler})
        self.assertEqual(result['id'], item['id']); self.assertEqual(result['state'], 'succeeded', result.get('error'))

    def test_authentic_new_rows_and_cancellation_remain_refusals(self):
        self._handler_case('newrow')
        # The separately inserted inspect job is not consumed by a guard
        # handler; do not broaden handler registry or cancel unrelated work.

    def test_authentic_event_and_result_changes_remain_refusals(self):
        self._handler_case('event')
        self._handler_case('result')

    def test_authentic_cancel_and_factory_missing_refuse(self):
        self._handler_case('cancel')
        with self.assertRaises(RuntimeFault): scanner.acquisition_lease(self.app, {'id': 'job_' + '0' * 32}, lambda: False)

# Keep the fixture's test class out of this module's discovery namespace.
del Fixture
