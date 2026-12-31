"""Real durable OPA16/report/native-intake chains with synthetic provider wire.

Fixture composition has no inherited tests. Its local captures/actors are never
represented as independent producer provenance, central CI or live acceptance.
"""
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_axiom_runtime_domain_report_jobs as general
from lib import native_manual_result as core
from lib.axiom_runtime import native_result_intake as intake
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault, canonical_json, digest, principal_key


class NativeManualIntakeFixture(unittest.TestCase):
    """Composition only. Exposes actual app/repo/actor/folder/config/wire."""
    def setUp(self):
        self.general = general.GeneralReportFixture(methodName='runTest')
        self.general.setUp(); self.addCleanup(self.general.doCleanups)
        self.use_application(self.general.app)
        self.repo, self.actor = self.general.repo, self.general.actor
        self.folder, self.config = self.general.folder, self.general.config
        self.repository, self.wire = self.general.repository, self.general.wire
        self.counter = 0

    def use_application(self, application):
        self.app = application
        if hasattr(self, 'general'):
            self.general.app = application

    def create_parent(self, domain='devsecops', profile='released-l1', findings=False):
        return self.general.create_parent(domain, profile, findings)

    def create_report(self, findings=False, *, domain='devsecops', profile='released-l1', ci=False):
        if ci:
            parent, capture = self.general.create_ci_parent(domain, profile, findings)
            self.capture = capture
        else: parent = self.create_parent(domain, profile, findings)
        self.parent = parent
        return self.general.prepare_report(parent)

    def enqueue_intake(self, report, *, actor=None, idempotency_key=None):
        self.counter += 1
        key = idempotency_key or 'native-manual-' + str(self.counter)
        actor = actor or self.actor
        payload = {'profile': core.PROFILE, 'report_job_id': report['id']}
        prepared = self.app.prepare_submission(intake.KIND, self.repo, payload, actor=actor, idempotency_key=key)
        return self.app.jobs.submit(intake.KIND, self.repo, prepared, actor=actor, idempotency_key=key)

    def run_intake(self, report, *, actor=None, idempotency_key=None):
        queued = self.enqueue_intake(report, actor=actor, idempotency_key=idempotency_key)
        result = self.app.jobs.run_one(self.app.handlers, worker_id='native-manual-fixture')
        self.assertEqual(result['id'], queued['id']); self.assertEqual(result['state'], 'succeeded', result.get('error'))
        return result

    def assert_finished_marker(self, completed):
        _, receipt = self.app.evidence.get(self.repo, completed['result']['attempts']['finished']['id'])
        self.assertEqual(receipt['metadata']['owned_core'], completed['result']['record'])

    def run_job(self, kind, payload): return self.general.run_job(kind, payload)


@unittest.skipUnless(general.OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class NativeManualIntakeTests(NativeManualIntakeFixture):
    def test_real_fail_report_record_attempts_and16row_history_without_private_body_reads(self):
        report = self.create_report(findings=True)
        with patch.object(self.app.originals, 'read_verified', side_effect=AssertionError('prepare body')):
            prepared = intake.prepare(self.app, self.repo, {'profile': core.PROFILE, 'report_job_id': report['id']}, actor=self.actor)
        self.assertIn('intake_binding', prepared)
        completed = self.run_intake(report)
        self.assertEqual(completed['result']['outcome'], 'recorded')
        self.assert_finished_marker(completed)
        self.assertNotEqual(completed['result']['attempts']['started']['id'], completed['result']['attempts']['finished']['id'])
        with patch.object(self.app.originals, 'read_verified', side_effect=AssertionError('history body')):
            page = intake.history(self.app, self.repo)
        self.assertEqual(len(page['entries']), 1); entry = page['entries'][0]
        self.assertEqual(len(entry['controls']), 16); self.assertEqual(entry['decision'], self.parent['result']['evaluation']['decision'])
        self.assertFalse(page['official_latest']); self.assertEqual(self.wire.writes, [])
        intake.validate_snapshot(self.app, completed)

    def test_same_and_different_authorized_actor_redelivery_retains_exact_record(self):
        report = self.create_report(); first = self.run_intake(report); second = self.run_intake(report)
        other = principal_key('https://identity.example', 'second-operator')
        self.config['oidc']['grants']['second-operator'] = {self.repo: ['viewer', 'operator']}
        third = self.run_intake(report, actor=other)
        for row in (second, third):
            self.assertEqual(row['result']['outcome'], 'duplicate'); self.assertEqual(row['result']['record'], first['result']['record'])
            self.assertNotEqual(row['result']['attempts']['started'], first['result']['attempts']['started'])
        page = intake.history(self.app, self.repo)
        self.assertEqual(len(page['entries']), 1)
        for row in (first, second, third):
            self.assert_finished_marker(row)
            intake.validate_snapshot(self.app, row)

    def test_wrong_profile_cross_repo_and_extra_authority_are_refused(self):
        report = self.create_report()
        for domain, profile in (('devsecops', 'repository-model'), ('architecture', 'released-l1')):
            bad = self.create_report(domain=domain, profile=profile)
            with self.assertRaises(RuntimeFault): intake.prepare(self.app, self.repo, {'profile': core.PROFILE, 'report_job_id': bad['id']}, actor=self.actor)
        other = self.app.jobs.register_repository({**self.repository, 'native_id': '999'})['id']
        with self.assertRaises(RuntimeFault): intake.prepare(self.app, other, {'profile': core.PROFILE, 'report_job_id': report['id']}, actor=self.actor)
        with self.assertRaises(RuntimeFault): intake.prepare(self.app, self.repo, {'profile': core.PROFILE, 'report_job_id': report['id'], 'trust': 'verified'}, actor=self.actor)

    def test_actual_input_cipher_corruption_after_prepare_prevents_any_local_attempt(self):
        report = self.create_report(ci=True); queued = self.enqueue_intake(report)
        raw, receipt = self.app.evidence.get(self.repo, self.capture['result']['archive_evidence_id'])
        path = self.app.evidence.root / 'blobs' / (receipt['content_digest']['value'] + '.blob')
        old = path.read_bytes(); path.write_bytes(old[:-1] + bytes([old[-1] ^ 1]))
        with patch.object(self.app.evidence, 'put_deterministic', side_effect=AssertionError('publication before closure')) as retained:
            finished = self.app.jobs.run_one(self.app.handlers)
        retained.assert_not_called()
        self.assertEqual(finished['state'], 'failed'); self.assertIsNone(finished['result'])

    def test_source_drift_and_cancel_before_commit_do_not_retain_or_publish(self):
        report = self.create_report(); queued = self.enqueue_intake(report)
        real = intake.source_binding
        def changed(*args, **kwargs):
            value = real(*args, **kwargs); value['source_digest'] = 'a' * 128; return value
        with patch.object(intake, 'source_binding', side_effect=changed), patch.object(self.app.evidence, 'put_deterministic', side_effect=AssertionError('retention')) as retained:
            finished = self.app.jobs.run_one(self.app.handlers)
        retained.assert_not_called()
        self.assertEqual(finished['state'], 'failed')
        queued = self.enqueue_intake(report)
        raw_get = self.app.evidence.get
        def cancel(repo, identifier):
            value = raw_get(repo, identifier); self.app.jobs.cancel(queued['id'], actor=self.actor); return value
        with patch.object(self.app.evidence, 'get', side_effect=cancel), patch.object(self.app.evidence, 'put_deterministic', side_effect=AssertionError('retention')) as retained:
            finished = self.app.jobs.run_one(self.app.handlers)
        retained.assert_not_called()
        self.assertEqual(finished['state'], 'cancelled'); self.assertEqual(self.wire.writes, [])

    def test_missing_owned_record_fails_history_and_finished_attempt_is_mandatory(self):
        report = self.create_report(); completed = self.run_intake(report)
        identifier = completed['result']['record']['id']
        path = self.app.evidence.root / 'receipts' / self.repo / (identifier + '.receipt')
        if not path.exists():
            path = next(self.app.evidence.root.rglob(identifier + '.receipt'))
        saved = path.read_bytes(); path.unlink()
        with self.assertRaises(RuntimeFault): intake.history(self.app, self.repo)
        path.write_bytes(saved); path.chmod(0o600)
        finish = completed['result']['attempts']['finished']['id']
        path = next(self.app.evidence.root.rglob(finish + '.receipt')); saved = path.read_bytes(); path.unlink()
        with self.assertRaises(RuntimeFault): intake.validate_snapshot(self.app, completed)
        path.write_bytes(saved); path.chmod(0o600)

    def test_intermediate_receipts_without_successful_job_are_not_candidates(self):
        report = self.create_report(); queued = self.enqueue_intake(report)
        real = self.app.evidence.put_deterministic; calls = []
        def stop_after_start(*args, **kwargs):
            answer = real(*args, **kwargs); calls.append(kwargs['purpose'])
            if kwargs['purpose'] == intake.ATTEMPT_PURPOSE: self.app.jobs.cancel(queued['id'], actor=self.actor)
            return answer
        with patch.object(self.app.evidence, 'put_deterministic', side_effect=stop_after_start):
            finished = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(finished['state'], 'cancelled'); self.assertEqual(calls, [intake.ATTEMPT_PURPOSE])
        self.assertEqual(intake.history(self.app, self.repo)['entries'], [])

    def test_changed_semantics_same_processing_identity_is_conflict_not_second_record(self):
        # Seed an authenticated older business variant at the same logical key;
        # genuine native report/worker remains unchanged, not forged succeeded.
        report = self.create_report(); prepared = intake.prepare(self.app, self.repo,
            {'profile': core.PROFILE, 'report_job_id': report['id']}, actor=self.actor)
        _, _, incoming, _ = intake._graph(self.app, self.repo, report['id'])
        earlier = deepcopy(incoming); earlier['source']['evaluation_digest'] = '0' * 128
        del earlier['source']['semantic_digest']; earlier['source']['semantic_digest'] = digest(earlier)
        core.validate_record(earlier)
        old = self.app.evidence.put_deterministic(self.repo, purpose=intake.RECORD_PURPOSE,
            key=earlier['processing_key'], content=core.encoded(earlier, core.CAPS['record']),
            metadata=intake._metadata('recorded_manual_result', earlier['processing_key']))
        completed = self.run_intake(report)
        self.assertEqual(completed['result']['outcome'], 'conflict')
        self.assert_finished_marker(completed)
        self.assertEqual(completed['result']['record']['id'], old['receipt']['id'])
        entry = intake.read(self.app, completed)
        self.assertEqual(entry['entry_kind'], 'conflict'); self.assertIsNotNone(entry['conflict_reference'])
        self.assertEqual(entry['commitments']['evaluation_digest'], earlier['source']['evaluation_digest'])
        intake.validate_snapshot(self.app, completed)

    def test_retry_success_does_not_hide_corrupt_earlier_started_receipt(self):
        report = self.create_report(); queued = self.enqueue_intake(report)
        real_put = self.app.evidence.put_deterministic
        def interrupted(*args, **kwargs):
            value = real_put(*args, **kwargs)
            if kwargs['metadata'].get('phase') == 'started': raise SystemExit('synthetic worker interruption')
            return value
        with patch.object(self.app.evidence, 'put_deterministic', side_effect=interrupted):
            with self.assertRaises(SystemExit): self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(self.app.jobs.get(queued['id'])['state'], 'running')
        original_clock = self.app.jobs.clock
        self.app.jobs.clock = lambda: original_clock() + 1000
        self.assertIn(queued['id'], self.app.jobs.recover())
        completed = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(completed['state'], 'succeeded', completed.get('error'))
        self.assertEqual(completed['attempt'], 2)
        intake.validate_snapshot(self.app, completed)
        key = core.key([queued['id'], 1, 'started'])
        identifier = intake._slot_id(self.repo, intake.ATTEMPT_PURPOSE, key)
        path = next(self.app.evidence.root.rglob(identifier + '.receipt'))
        raw = path.read_bytes(); path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        with self.assertRaises(RuntimeFault): intake.validate_snapshot(self.app, completed)

    def test_duplicate_between_pages_is_not_reintroduced_after_cursor(self):
        first_report = self.create_report(); first = self.run_intake(first_report)
        second_report = self.create_report(findings=True); second = self.run_intake(second_report)
        duplicate = self.run_intake(first_report)
        self.assertEqual(duplicate['result']['record'], first['result']['record'])
        page1 = intake.history(self.app, self.repo, limit=1)
        self.assertEqual(page1['entries'][0]['record_reference'], first['result']['record'])
        self.assertIsNotNone(page1['next_cursor'])
        page2 = intake.history(self.app, self.repo, limit=1, cursor=page1['next_cursor'])
        self.assertEqual([x['record_reference'] for x in page2['entries']], [second['result']['record']])
        self.assertIsNone(page2['next_cursor'])
        with self.assertRaises(RuntimeFault): intake.history(self.app, self.repo, cursor=page1['next_cursor'] + 'x')

    def test_sealed_owned_core_loss_is_refused_before_any_new_slot(self):
        report = self.create_report(); first = self.run_intake(report)
        path = next(self.app.evidence.root.rglob(first['result']['record']['id'] + '.receipt'))
        path.unlink(); queued = self.enqueue_intake(report)
        with patch.object(self.app.evidence, 'put_deterministic', side_effect=AssertionError('silent repair')) as retained:
            finished = self.app.jobs.run_one(self.app.handlers)
        retained.assert_not_called()
        self.assertEqual(finished['state'], 'failed'); self.assertIsNone(finished['result'])
        self.assertFalse(path.exists()); self.assertEqual(self.app.jobs.get(first['id']), first)

    def test_owned_core_delete_between_store_preflight_and_guard_is_refused(self):
        report = self.create_report(); first = self.run_intake(report)
        path = next(self.app.evidence.root.rglob(first['result']['record']['id'] + '.receipt'))
        queued = self.enqueue_intake(report); real_put = self.app.evidence.put_deterministic
        removed = []
        def delete_before_guard(*args, **kwargs):
            guard = kwargs['publish_guard']
            @contextmanager
            def intercepted():
                if not removed:
                    path.unlink(); removed.append(True)
                with guard(): yield
            return real_put(*args, **{**kwargs, 'publish_guard': intercepted})
        with patch.object(self.app.evidence, 'put_deterministic', side_effect=delete_before_guard):
            finished = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(removed, [True]); self.assertEqual(finished['state'], 'failed')
        self.assertFalse(path.exists()); self.assertIsNone(finished['result'])
        started_id = intake._slot_id(self.repo, intake.ATTEMPT_PURPOSE, core.key([queued['id'], 1, 'started']))
        self.assertFalse(list(self.app.evidence.root.rglob(started_id + '.receipt')))

    def test_concurrent_new_succeeded_admission_after_preflight_refuses_missing_core_recreation(self):
        report = self.create_report(); queued = self.enqueue_intake(report)
        real_put = self.app.evidence.put_deterministic; intervened = []
        def concurrent_success_then_loss(*args, **kwargs):
            if not intervened:
                intervened.append(None)
                concurrent = self.run_intake(report, idempotency_key='concurrent-real-native-intake')
                intervened[0] = concurrent
                path = next(self.app.evidence.root.rglob(concurrent['result']['record']['id'] + '.receipt'))
                path.unlink()
            return real_put(*args, **kwargs)
        with patch.object(self.app.evidence, 'put_deterministic', side_effect=concurrent_success_then_loss):
            finished = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(finished['id'], queued['id']); self.assertEqual(finished['state'], 'failed')
        # Store FINISHED dependency check refuses before the admission-token guard.
        self.assertEqual(finished['error'], 'native_manual_stored_contract_invalid')
        self.assertEqual(intervened[0]['state'], 'succeeded')
        self.assertFalse(list(self.app.evidence.root.rglob(intervened[0]['result']['record']['id'] + '.receipt')))
        self.assertEqual(self.wire.writes, [])

    def test_failed_after_finished_owns_core_without_becoming_candidate(self):
        report = self.create_report(); queued = self.enqueue_intake(report)
        real_put = self.app.evidence.put_deterministic
        grants = deepcopy(self.config['oidc']['grants']['operator']); finishes = []
        def revoke_after_finish(*args, **kwargs):
            answer = real_put(*args, **kwargs)
            if kwargs['metadata'].get('phase') == 'finished':
                finishes.append(answer['receipt'])
                self.config['oidc']['grants']['operator'] = {self.repo: ['viewer']}
            return answer
        with patch.object(self.app.evidence, 'put_deterministic', side_effect=revoke_after_finish):
            failed = self.app.jobs.run_one(self.app.handlers)
        self.config['oidc']['grants']['operator'] = grants
        self.assertEqual(failed['state'], 'failed'); self.assertEqual(failed['error'], 'operator_authority_revoked')
        self.assertIsNone(failed['result']); self.assertEqual(len(finishes), 1)
        self.assertEqual(intake.history(self.app, self.repo)['entries'], [])
        intake.validate_snapshot(self.app, failed)
        marker = finishes[0]['metadata']['owned_core']
        path = next(self.app.evidence.root.rglob(marker['id'] + '.receipt')); path.unlink()
        queued = self.enqueue_intake(report)
        fresh = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(fresh['state'], 'failed'); self.assertIsNone(fresh['result'])
        self.assertFalse(path.exists()); self.assertEqual(self.app.jobs.get(failed['id']), failed)
        self.assertEqual(intake.history(self.app, self.repo)['entries'], [])
        with self.assertRaises(RuntimeFault): intake.validate_snapshot(self.app, failed)

    def test_cancelled_and_unknown_finished_markers_keep_historical_core_dependency(self):
        for mode in ('cancelled', 'outcome_unknown'):
            with self.subTest(state=mode):
                report = self.create_report(); queued = self.enqueue_intake(report)
                real_put = self.app.evidence.put_deterministic; finishes = []
                def stop_after_finish(*args, **kwargs):
                    answer = real_put(*args, **kwargs)
                    if kwargs['metadata'].get('phase') == 'finished':
                        finishes.append(answer['receipt'])
                        if mode == 'cancelled': self.app.jobs.cancel(queued['id'], actor=self.actor)
                        else: raise JobCancelled(cleanup_confirmed=False)
                    return answer
                with patch.object(self.app.evidence, 'put_deterministic', side_effect=stop_after_finish):
                    stopped = self.app.jobs.run_one(self.app.handlers)
                self.assertEqual(stopped['state'], mode); self.assertIsNone(stopped['result'])
                self.assertEqual(len(finishes), 1); intake.validate_snapshot(self.app, stopped)
                marker = finishes[0]['metadata']['owned_core']
                path = next(self.app.evidence.root.rglob(marker['id'] + '.receipt')); saved = path.read_bytes(); path.unlink()
                try:
                    with self.assertRaises(RuntimeFault): intake.validate_snapshot(self.app, stopped)
                    queued = self.enqueue_intake(report); fresh = self.app.jobs.run_one(self.app.handlers)
                    self.assertEqual(fresh['state'], 'failed'); self.assertFalse(path.exists())
                finally: path.write_bytes(saved); path.chmod(0o600)
                self.assertEqual(intake.history(self.app, self.repo)['entries'], [])

    def test_authenticated_foreign_finished_owned_core_is_refused_by_historical_reader(self):
        first = self.run_intake(self.create_report())
        second = self.run_intake(self.create_report(findings=True))
        reference = first['result']['attempts']['finished']
        path = next(self.app.evidence.root.rglob(reference['id'] + '.receipt')); saved = path.read_bytes()
        record = self.app.evidence._record(self.repo, reference['id'])
        record['metadata']['owned_core'] = deepcopy(second['result']['record'])
        aad = ('AXIOM-RECEIPT-v1:' + self.repo + ':' + reference['id']).encode()
        path.write_bytes(self.app.evidence._encrypt(canonical_json(record).encode(), aad))
        try:
            with self.assertRaisesRegex(RuntimeFault, 'native_manual_owned_core_reference_invalid'):
                intake.validate_snapshot(self.app, first)
        finally: path.write_bytes(saved); path.chmod(0o600)
