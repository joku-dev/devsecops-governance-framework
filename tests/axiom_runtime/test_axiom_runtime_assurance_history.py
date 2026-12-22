"""Actual SQL/job-fence ports; complete provider/join qualification is separate."""
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import threading
import unittest

from lib.axiom_runtime.application import RuntimeApplication
from lib.axiom_runtime.contracts import RuntimeFault, digest
from lib.axiom_runtime.jobs import RuntimeJobs
from lib.axiom_runtime.store import SQLiteStore
from lib.axiom_runtime import assurance_history as history


def claim(subject='b' * 64, artifact='c' * 64, *, status='recorded', commit='a' * 40, subject_id='vulnerability_scan_report'):
    return {'domain': 'generic', 'origin_reference': 'SYNTHETIC:retained-history',
        'context_status': status, 'reserve_eligible': status == 'verified', 'gaps': [],
        'trust': {'model_id': 'evidence-trust-model-v1', 'capture': {'evidence_type': 'vulnerability_scan',
            'source': {'repository_id': 'team/app', 'commit_id': commit, 'workflow_name': 'SYNTHETIC-scanner',
                'run_id': '7', 'run_attempt': 1, 'artifact_name': 'scan', 'artifact_digest': artifact},
            'subjects': [{'id': subject_id, 'algorithm': 'sha256', 'digest': subject}]}}}


def capture_payload(claims=None):
    return {'source_id': 'SYNTHETIC-ledger', 'revision': 'a' * 40, 'frontier_digest': 'd' * 128,
        'component_frontier': {'algorithm': 'sha256', 'value': 'd' * 64},
        'implementation': {'profile': 'SYNTHETIC-storage-port-only'}, 'domain_binding': 'd' * 128,
        'descriptor_reference': {'profile': 'SYNTHETIC-storage-port-only', 'id': 'e' * 32},
        'originals': [], 'claims': claims or [], 'gaps': [], 'inventory_complete': True,
        'replay_context_complete': True, 'native_inventory': {'scope': 'storage-port-fixture'}}


class SQLiteAssuranceHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='axiom-history-store-')
        self.addCleanup(self.temp.cleanup); self.path = Path(self.temp.name) / 'runtime.sqlite3'
        self.key = os.urandom(32)
        self.app = self.application(); self.addCleanup(self.app.close)
        self.repo = self.app.jobs.register_repository({'provider': 'github', 'instance': 'https://github.com',
            'native_id': '17', 'path': 'team/app'})['id']

    def application(self):
        return RuntimeApplication(RuntimeJobs(SQLiteStore(self.path, encryption_key=self.key)), None)

    def submit(self, app=None, key='capture'):
        return (app or self.app).jobs.submit('capture_assurance_history', self.repo,
            {'source_id': 'SYNTHETIC-ledger', 'revision': 'a' * 40}, actor='SYNTHETIC-operator', idempotency_key=key)

    def publish(self, payload=None, *, fail_after=False):
        item = self.submit()
        def handler(job, cancelled):
            entry = history.publish(self.app, job, cancelled, history.read_view(self.app),
                                    entry_kind='capture', payload=payload or capture_payload())
            if fail_after: raise RuntimeFault('SYNTHETIC-after-publication', 503)
            return {'history': history.public_reference(entry)}
        result = self.app.jobs.run_one({'capture_assurance_history': handler})
        return item, result

    def test_real_fenced_capture_has_chain_and_job_witness(self):
        item, result = self.publish()
        self.assertEqual(result['state'], 'succeeded', result['error'])
        view = history.validate_store_snapshot(self.app)
        self.assertEqual(view.sequence, 1)
        entry = history.selected_capture(view, item['id'])
        self.assertEqual(entry['publication']['job_id'], item['id'])
        self.assertEqual(result['result']['history'], history.public_reference(entry))
        self.assertEqual(self.app.jobs.store.schema_version, 4)

    def test_failed_after_publish_keeps_witness_and_missing_row_cannot_hide(self):
        item, result = self.publish(fail_after=True)
        self.assertEqual(result['state'], 'failed')
        self.assertEqual(history.validate_store_snapshot(self.app).sequence, 1)
        with self.app.jobs.store.transaction() as session:
            session.execute('DELETE FROM axiom_runtime_assurance_history_entries')
            session.execute('DELETE FROM axiom_runtime_assurance_history_heads')
        with self.assertRaisesRegex(RuntimeFault, 'publication_inventory_invalid'):
            history.validate_store_snapshot(self.app)

    def test_head_index_tamper_refuses_without_repair(self):
        self.publish()
        with self.app.jobs.store.transaction() as session:
            session.execute('UPDATE axiom_runtime_assurance_history_heads SET sequence=99')
        with self.assertRaisesRegex(RuntimeFault, 'head_integrity'):
            history.read_view(self.app)
        with self.app.jobs.store.transaction(write=False) as session:
            self.assertEqual(session.execute('SELECT sequence FROM axiom_runtime_assurance_history_heads').fetchone()['sequence'], 99)

    def test_changed_archive_and_subject_same_execution_conflicts(self):
        item, result = self.publish(capture_payload([claim()]))
        self.assertEqual(result['state'], 'succeeded')
        candidate = claim(subject='f' * 64, artifact='1' * 64, status='verified')
        decision = history.assess_replay(candidate, history.read_view(self.app), item['id'])
        self.assertEqual(decision['v1_check']['result'], 'pass')
        self.assertEqual(decision['logical_execution_check']['result'], 'fail')
        self.assertEqual(decision['check']['result'], 'fail')
        public = history.public_decision(decision)
        self.assertEqual(public['check']['result'], 'fail')
        self.assertNotIn('related_replay_keys', str(public))
        self.assertNotIn('SYNTHETIC:retained-history', str(public))
        self.assertNotIn('team/app', str(public))

    def test_repackaged_identical_subject_is_duplicate_and_report_reuse_remains(self):
        item, _ = self.publish(capture_payload([claim(subject_id='control_evaluation_report', status='verified')]))
        view = history.read_view(self.app)
        same = claim(artifact='1' * 64, status='verified', subject_id='control_evaluation_report')
        duplicate = history.assess_replay(same, view, item['id'])
        self.assertEqual(duplicate['check']['result'], 'pass')
        self.assertEqual(duplicate['outcome'], 'duplicate')
        different = claim(artifact='1' * 64, status='verified', commit='2' * 40, subject_id='control_evaluation_report')
        reuse = history.assess_replay(different, view, item['id'])
        self.assertEqual(reuse['v1_check']['result'], 'pass')
        self.assertEqual(reuse['logical_execution_check']['result'], 'pass')
        self.assertEqual(reuse['check']['result'], 'pass')

    def test_recorded_diagnostic_repeat_does_not_reserve_accepted_first(self):
        item, _ = self.publish(capture_payload([claim()]))
        result = history.assess_replay(claim(status='verified'), history.read_view(self.app), item['id'])
        self.assertEqual(result['check']['result'], 'pass')
        self.assertEqual(result['outcome'], 'new')
        self.assertIsNone(result['first_reference'])
        self.assertIsNone(result['first_recorded_at'])

    def test_raw_incompatible_reuse_failure_survives_unrelated_opaque_gap(self):
        payload = capture_payload([claim(commit='2' * 40)])
        payload['gaps'] = ['SYNTHETIC-unrelated-opaque-accepted-record']
        payload['replay_context_complete'] = False
        item, _ = self.publish(payload)
        decision = history.assess_replay(claim(status='verified'), history.read_view(self.app), item['id'])
        self.assertEqual(decision['v1_check']['result'], 'fail')
        self.assertEqual(decision['logical_execution_check']['result'], 'pass')
        self.assertEqual(decision['check']['result'], 'fail')
        self.assertEqual(decision['outcome'], 'conflict')
        public = history.public_decision(decision)
        self.assertEqual(public['raw_v1_check'], {key: decision['v1_check'][key] for key in ('id', 'result', 'reason')})
        self.assertGreater(public['coverage_gap_count'], 0)
        self.assertFalse(public['reservation_eligible'])
        self.assertNotIn('team/app', str(public))

    def test_invalid_signature_complete_identity_stays_raw_diagnostic_then_valid_is_first_eligible(self):
        from dataclasses import replace
        import json
        import test_axiom_runtime_producer_context as fixture_module
        from lib.axiom_runtime import assurance_join_jobs as joins, producer_context as producer
        from lib.axiom_runtime.assurance_join_mapping import ResolvedProof
        fixture = fixture_module.ProducerContextTests(methodName='runTest'); fixture.setUp()
        raw = json.loads(fixture.signed()); raw['signature'] = 'A' * 86 + '=='
        bad = fixture.verify(json.dumps(raw).encode())
        self.assertFalse(bad.admissible)
        facts = {'custody': None, 'reference': {'profile': 'axiom-original-stream-v1', 'id': 'd' * 32},
                 'subject_role': bad.context.subjects[0].role, 'subject_id': bad.context.subjects[0].subject_id,
                 'service': None, 'sha256': bad.context.subjects[0].sha256}
        proof = ResolvedProof('proof_' + '1' * 64, bad.context.subject_reference,
            facts['subject_id'], facts['sha256'], (), bad,
            producer.evaluate_current_policy(bad, authority=fixture.authority(), evaluated_at='2026-12-13T10:01:00Z'))
        diagnostic = joins._replay_claim('scan', facts, (('job_' + '1' * 32, proof),))
        self.assertEqual(diagnostic['context_status'], 'recorded')
        self.assertEqual(diagnostic['gaps'], [])
        self.assertFalse(diagnostic['reserve_eligible'])
        item, _ = self.publish(capture_payload([diagnostic]))
        valid = fixture.verify()
        current = producer.evaluate_current_policy(valid, authority=fixture.authority(), evaluated_at='2026-12-13T10:01:00Z')
        candidate = joins._replay_claim('scan', facts, (('job_' + '2' * 32, replace(proof, producer_record=valid, current_policy=current)),))
        candidate['reserve_eligible'] = True
        decision = history.assess_replay(candidate, history.read_view(self.app), item['id'])
        self.assertEqual(decision['v1_check']['reason'], 'An identical replay key already exists; intake is idempotent.')
        self.assertEqual(decision['check']['result'], 'pass')
        self.assertEqual(decision['outcome'], 'new')
        self.assertIsNone(decision['first_reference'])
        public = history.public_decision(decision)
        self.assertEqual(public['raw_v1_check']['result'], 'pass')
        self.assertTrue(public['reservation_eligible'])
        self.assertEqual(public['reservation_policy'], 'axiom-native-eligible-first-v1')
        # Current revocation changes eligibility, never completeness/old diagnostics.
        resource = deepcopy(fixture.resource); resource['roots'][0]['status'] = 'revoked'
        revoked = producer.evaluate_current_policy(valid, authority=fixture.authority(resource), evaluated_at='2026-12-13T10:01:00Z')
        later = joins._replay_claim('scan', facts, (('job_' + '3' * 32, replace(proof, producer_record=valid, current_policy=revoked)),))
        self.assertEqual(later['context_status'], 'recorded'); self.assertEqual(later['gaps'], [])
        self.assertFalse(later['reserve_eligible'])
        self.assertEqual(history.assess_replay(later, history.read_view(self.app), item['id'])['v1_check'], decision['v1_check'])

    def test_opaque_accepted_inventory_keeps_replay_unknown(self):
        payload = capture_payload([claim()]); payload['gaps'] = ['SYNTHETIC-preTrust-no-subjects']; payload['replay_context_complete'] = False
        item, _ = self.publish(payload)
        decision = history.assess_replay(claim(status='verified'), history.read_view(self.app), item['id'])
        self.assertEqual(decision['check']['result'], 'not_evaluated')
        self.assertEqual(decision['coverage_gaps'], ['SYNTHETIC-preTrust-no-subjects', 'declared_frontier_incomplete'])

    def test_two_connections_eligible_first_is_atomic_after_recorded_diagnostic(self):
        item, _ = self.publish(capture_payload([claim()]))
        peer = self.application(); self.addCleanup(peer.close)
        candidates = [claim(status='verified'), claim(status='verified')]
        for number, (app, value) in enumerate(zip((self.app, peer), candidates)):
            value['origin_reference'] = 'SYNTHETIC:qualified-candidate-' + str(number)
            app.jobs.submit('verify_evidence', self.repo, {'fixture': 'storage-fence-only', 'candidate': number},
                actor='SYNTHETIC-independent-actor-' + str(number), idempotency_key='eligible-' + str(number))
        barrier = threading.Barrier(2); answers = []; errors = []
        def run(app):
            def handler(job, cancelled):
                candidate = candidates[job['payload']['candidate']]
                view = history.read_view(app)
                decision = history.assess_replay(candidate, view, item['id'])
                self.assertEqual(decision['outcome'], 'new')
                self.assertEqual(decision['v1_check']['reason'], 'An identical replay key already exists; intake is idempotent.')
                barrier.wait(timeout=15)
                payload = {'history_capture_job_id': item['id'], 'legacy_frontier': 'd' * 128,
                    'semantic_result_digest': '1' * 128, 'result_reference': {'profile': 'SYNTHETIC-storage-only', 'id': 'r'},
                    'context_reference': {'profile': 'SYNTHETIC-storage-only', 'id': 'c'},
                    'decision_id': history.decision_id(job, view), 'claims': [candidate],
                    'decisions': [{'role': 'scan', 'check': {'id': 'replay_key_unique', 'result': 'pass'},
                        'outcome': decision['outcome'], 'decision_digest': digest(decision)}],
                    'accepted_claim': True, 'gaps': [], 'proof_bindings': [], 'replay_protocol': 'axiom-native-joined-replay-v1'}
                entry = history.publish(app, job, cancelled, view, entry_kind='assessment', payload=payload)
                return {'history': history.public_reference(entry)}
            try: answers.append(app.jobs.run_one({'verify_evidence': handler}, worker_id='SYNTHETIC-eligible-' + str(id(app))))
            except BaseException as error: errors.append(type(error).__name__)
        threads = [threading.Thread(target=run, args=(app,)) for app in (self.app, peer)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(timeout=30)
        self.assertTrue(all(not thread.is_alive() for thread in threads)); self.assertEqual(errors, [])
        self.assertEqual(sorted(row['state'] for row in answers), ['failed', 'succeeded'])
        self.assertEqual([row['error'] for row in answers if row['state'] == 'failed'], ['assurance_history_frontier_changed'])
        view = history.validate_store_snapshot(self.app)
        self.assertEqual(view.sequence, 2)
        winner = next(entry for entry in view.documents() if entry['entry_kind'] == 'assessment')
        result = history.assess_replay(claim(status='verified'), view, item['id'])
        self.assertEqual(result['outcome'], 'duplicate')
        self.assertEqual(result['first_reference']['entry_id'], winner['id'])
        self.assertEqual(result['first_recorded_at'], winner['recorded_at'])
        # Diagnostic row remains fully inventoried, and the original reservation
        # does not get its timestamp/actor rewritten by a later replay lookup.
        self.assertEqual(len(view.documents()[0]['payload']['claims']), 1)
        self.assertEqual(history.assess_replay(claim(status='verified'), view, item['id'])['first_recorded_at'], result['first_recorded_at'])

    def test_independent_connections_cannot_publish_same_empty_frontier(self):
        peer = self.application(); self.addCleanup(peer.close)
        self.submit(key='first'); self.submit(peer, key='second')
        barrier = threading.Barrier(2); answers = []; errors = []
        def run(app):
            def handler(job, cancelled):
                view = history.read_view(app); barrier.wait(timeout=15)
                entry = history.publish(app, job, cancelled, view, entry_kind='capture', payload=capture_payload())
                return {'history': history.public_reference(entry)}
            try: answers.append(app.jobs.run_one({'capture_assurance_history': handler}, worker_id='SYNTHETIC-worker-' + str(id(app))))
            except BaseException as error: errors.append(type(error).__name__)
        threads = [threading.Thread(target=run, args=(app,)) for app in (self.app, peer)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(timeout=30)
        self.assertTrue(all(not t.is_alive() for t in threads)); self.assertEqual(errors, [])
        self.assertEqual(sorted(r['state'] for r in answers), ['failed', 'succeeded'])
        self.assertEqual([r['error'] for r in answers if r['state'] == 'failed'], ['assurance_history_frontier_changed'])
        self.assertEqual(history.validate_store_snapshot(self.app).sequence, 1)
