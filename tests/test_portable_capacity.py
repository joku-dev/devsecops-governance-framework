"""Synthetic audit regressions using the portable queue and receipt store."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib.consumer_intake_store import file_digest
from lib.portable.contracts import execution_key, repository_key
from lib.portable_intake.controller import Queue
from lib.portable_intake.store import Store
from lib.portable_intake.transport import native_identity
from test_portable_runtime import context

spec = importlib.util.spec_from_file_location('capacity_audit', ROOT/'tests/capacity/summarize_portable_intake.py')
audit_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit_module)


class CapacityAuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        store = Store(self.root/'private')
        self.addCleanup(store.close)
        self.db = store.db
        queue = Queue(store)
        self.profiles, self.tasks = [], []
        for index, provider in enumerate(('gitlab-ci', 'github-actions')):
            ctx = context(provider)
            ci = ctx['ci']
            policy = {'scm': ctx['scm'], 'ci': ci, 'transport': {'logical_job_id': ci['job_id']}}
            profile = {'policy': policy}
            locator = {k: ci[k] for k in ('run_id', 'job_id', 'attempt')}
            if provider == 'github-actions':
                locator['job_id'] = '10001'
            key = queue.discover(profile, locator, at=1)
            self.profiles.append(profile)
            decision = 'pass' if index == 0 else 'fail'
            self.tasks.append({'profile_index': index, 'locator': locator, 'expected_decision': decision})
            self.receipt = {
                'schema_version': '2.0.0', 'producer': ctx, 'decision': decision, 'execution': 'complete',
                'execution_key': execution_key(ctx), 'repository_key': repository_key(ctx['scm']),
                'bundle_digest': 'b'*64, 'verifier': {'version': '2.0.0', 'source_digest': 'a'*64},
                'collector': {'kind': provider}, 'evaluated_at': '2026-11-15T12:05:00Z',
                'trust': 'integrity_verified', 'replay': 'new', 'freshness': 'fresh',
                'candidate_eligible': False, 'official_acceptance': False, 'blocks_merge': None,
                'checks': {k: True for k in ('content_digest_verified', 'subject_identity_complete', 'baseline_ref_resolved')},
            }
            relative = 'raw/native/' + key + '/synthetic'
            self.raw = store.root / relative
            self.raw.mkdir(parents=True)
            (self.raw/'native-artifact.zip').write_bytes(b'synthetic archive bytes')
            self.capture = self.raw/'native-capture.json'
            self.write(self.capture, {'observation': {
                'identity': native_identity(ctx), 'kind': provider, 'native_job_id': locator['job_id'],
                'bundle_digest': self.receipt['bundle_digest'], 'native_default_branch': 'trunk',
                'archive_digest': file_digest(self.raw/'native-artifact.zip'),
            }, 'result_generated_at': '2026-11-15T12:00:00Z'})
            self.write(self.raw/'receipt.json', self.receipt)
            queue.finish(queue.claim(at=2), self.receipt, relative)
            self.key = key
        queue.put('benchmark_restart_receipts', 1)
        self.write('fixtures/profiles.json', self.profiles)
        self.write('fixtures/tasks.json', self.tasks)
        self.phases = [
            {'phase': 1, 'recovered_tasks': 0, 'receipts': 1, 'counts': {'held': 1, 'working': 1}},
            {'phase': 2, 'recovered_tasks': 1, 'receipts': 2, 'counts': {'held': 2}},
        ]
        for phase in self.phases:
            self.write(f"worker-{phase['phase']}.json", phase)
        self.report = {'execution_count': 2, 'repository_count': 2, 'worker_phases': self.phases,
                       'synthetic': True, 'production_capacity_approved': False,
                       'real_remote_publications': 0, 'identity_collisions': 0, 'missing_receipts': 0,
                       'verifier_source_digest': 'a'*64}
        self.write('report.json', self.report)

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def reject(self, reason):
        self.db.commit()
        with self.assertRaisesRegex(ValueError, reason):
            audit_module.audit(self.root)

    def update_receipt(self):
        self.db.execute('UPDATE receipts SET receipt=? WHERE key=?',
                        (json.dumps(self.receipt), self.receipt['execution_key']))

    def test_exact_negative_decision_is_audited(self):
        result = audit_module.audit(self.root)['execution_audit']
        self.assertEqual(result['negative_decisions_verified'], 1)
        self.assertEqual(result['positive_decisions_verified'], 1)
        self.assertEqual(result['matched_receipts'], 2)
        self.assertEqual(result['distinct_repository_keys'], 2)

    def test_changed_decision_is_rejected(self):
        self.receipt['decision'] = 'pass'
        self.update_receipt()
        self.reject('decision_or_identity')

    def test_missing_receipt_is_rejected(self):
        self.db.execute('DELETE FROM receipts')
        self.reject('missing_receipt')

    def test_duplicate_expected_identity_is_rejected(self):
        self.write('fixtures/tasks.json', self.tasks * 2)
        self.reject('duplicate_expected')

    def test_missing_or_duplicate_repository_coverage_is_rejected(self):
        self.write('fixtures/profiles.json', [self.profiles[0]] * 2)
        self.reject('duplicate_repository')
        self.write('fixtures/profiles.json', self.profiles)
        self.write('fixtures/tasks.json', self.tasks[:1])
        self.reject('repository_coverage')

    def test_negative_profile_index_is_not_an_alias(self):
        self.tasks[1]['profile_index'] = -1
        self.write('fixtures/tasks.json', self.tasks)
        self.reject('profile_index')

    def test_swapped_physical_job_despite_same_logical_job_is_rejected(self):
        data = json.loads(self.capture.read_bytes())
        data['observation']['native_job_id'] = '10002'
        self.write(self.capture, data)
        self.reject('native_job')

    def test_profile_and_stored_locator_are_checked(self):
        self.db.execute("UPDATE native_tasks SET locator='{}' WHERE key=?", (self.key,))
        self.reject('task_binding')

    def test_receipt_digest_is_bound_to_original(self):
        self.db.execute("UPDATE receipts SET digest=?", ('f'*64,))
        self.reject('receipt_binding')

    def test_untyped_verification_cannot_pass(self):
        self.receipt['checks']['content_digest_verified'] = 'false'
        self.update_receipt()
        self.reject('invalid_portable_intake_receipt')

    def test_changed_native_archive_is_rejected(self):
        (self.raw/'native-artifact.zip').write_bytes(b'changed')
        self.reject('capture_binding')

    def test_stored_receipt_copy_cannot_disagree(self):
        self.write(self.raw/'receipt.json', dict(self.receipt, official_acceptance=True))
        self.reject('receipt_binding')

    def test_phase_and_recovery_must_match_durable_checkpoint(self):
        self.db.execute("UPDATE meta SET value='0' WHERE key='portable:benchmark_restart_receipts'")
        self.reject('restart')

    def test_changed_phase_cannot_be_summarized(self):
        self.phases[1]['recovered_tasks'] = 0
        self.write('report.json', self.report)
        self.reject('restart')

    def test_boolean_recovery_is_not_a_task_count(self):
        self.phases[1]['recovered_tasks'] = True
        self.write('worker-2.json', self.phases[1])
        self.write('report.json', self.report)
        self.reject('restart')

    def test_fractional_type_is_not_a_repository_count(self):
        self.report['repository_count'] = 2.0
        self.write('report.json', self.report)
        self.reject('measurement_count')

    def test_production_and_publication_claims_are_refused(self):
        for key, value in [('synthetic', False), ('production_capacity_approved', True),
                           ('real_remote_publications', 1), ('identity_collisions', 1),
                           ('missing_receipts', 1)]:
            with self.subTest(key=key):
                self.write('report.json', {**self.report, key: value})
                self.reject('synthetic_scope')
