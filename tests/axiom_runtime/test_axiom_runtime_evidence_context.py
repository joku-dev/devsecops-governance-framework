"""Known CI contradictions and custody gaps fail before shared assessment."""
from copy import deepcopy
import json
import unittest

import test_axiom_runtime_assessments as domain

import test_axiom_runtime_ci_artifacts as fixtures
from test_axiom_runtime_ci import REPOSITORY, SELECTOR, REVISION
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, principal_key
from lib.axiom_runtime.evidence_context import verify_acquired_context


class EvidenceContextTests(unittest.TestCase):
    setUp = fixtures.RuntimeCIArtifactTests.setUp
    system = fixtures.RuntimeCIArtifactTests.system
    runtime_config = fixtures.RuntimeCIArtifactTests.runtime_config

    def captured(self, provider='gitlab-ci'):
        registry, wire, _, profile = self.system(provider)
        wire.run['event'] = 'pull_request' if provider == 'github-actions' else 'push'
        app = create_runtime(self.runtime_config(profile)); self.addCleanup(app.close); app.ci = registry
        payload = app.prepare_submission('collect_ci', self.repository_id,
            {**SELECTOR, 'job_id': '7', 'artifact_id': '7' if provider == 'gitlab-ci' else '9'})
        app.jobs.submit('collect_ci', self.repository_id, payload, idempotency_key='capture',
            actor=principal_key('https://identity.example', 'operator'))
        job = app.jobs.run_one(app.handlers)
        self.assertEqual(job['state'], 'succeeded', job.get('error'))
        raw, receipt = app.evidence.get(self.repository_id, job['result']['members'][0]['evidence_id'])
        bundle = {'context': {'ci': {'provider': provider, 'instance': profile['instance'], 'run_id': '123',
            'job_id': '7', 'attempt': 1}, 'revision': {'tested': REVISION, 'source': REVISION}}}
        return app, receipt, bundle

    def test_gitlab_known_context_claims_are_checked_separately(self):
        app, receipt, valid = self.captured()
        proof = verify_acquired_context(valid, receipt, app.jobs)
        self.assertEqual(proof['producer_provenance'], 'unverified')
        for field, value, reason in [('run_id', '999', 'context'), ('provider', 'other-ci', 'context'),
                ('instance', 'https://other.example', 'context'), ('job_id', '88', 'job'), ('attempt', 7, 'attempt')]:
            changed = deepcopy(valid); changed['context']['ci'][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_' + reason + '_mismatch'):
                verify_acquired_context(changed, receipt, app.jobs)
        changed = deepcopy(valid); changed['context']['revision']['tested'] = 'b' * 40
        with self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_revision_mismatch'):
            verify_acquired_context(changed, receipt, app.jobs)

    def test_github_merge_checkout_is_not_confused_with_source_head(self):
        app, receipt, bundle = self.captured('github-actions')
        bundle['context']['revision']['tested'] = 'b' * 40
        bundle['context']['ci'].update(attempt=2, job_id='logical-job')
        proof = verify_acquired_context(bundle, receipt, app.jobs)
        self.assertEqual(proof['revision_role'], 'source')
        self.assertEqual(proof['artifact_attempt'], 'unavailable')
        self.assertEqual(proof['artifact_job'], 'unavailable')
        bundle['context']['revision']['source'] = 'c' * 40
        with self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_revision_mismatch'):
            verify_acquired_context(bundle, receipt, app.jobs)
        # An assessment envelope without source context cannot prove a merge
        # checkout from a GitHub source head. It remains declared/unverified.
        proof = verify_acquired_context({'revision': 'b' * 40}, receipt, app.jobs)
        self.assertEqual(proof['producer_provenance'], 'unverified')

    def test_reusing_capture_metadata_does_not_import_another_receipts_custody(self):
        app, receipt, bundle = self.captured()
        forged = app.evidence.put(self.repository_id, b'{}', receipt['metadata'])
        with self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_custody_mismatch'):
            verify_acquired_context(bundle, forged, app.jobs)

    def test_incomplete_capture_is_not_a_completed_member_set(self):
        app, receipt, bundle = self.captured()
        pending = app.jobs.submit('collect_ci', self.repository_id,
            {**SELECTOR, 'job_id': '7', 'artifact_id': '7'}, idempotency_key='pending',
            actor=principal_key('https://identity.example', 'operator'))
        forged = app.evidence.put(self.repository_id, b'{}', {**receipt['metadata'], 'capture_job_id': pending['id']})
        with self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_capture_incomplete'):
            verify_acquired_context(bundle, forged, app.jobs)

    def test_nested_v1_payload_claims_cannot_contradict_the_capture_or_envelope(self):
        app, receipt, bundle = self.captured()
        for field, value, reason in [('pipeline_run_id', '999', 'run'), ('commit_id', 'b' * 40, 'revision')]:
            changed = deepcopy(bundle); changed['payload'] = {'pipeline': {field: value}}
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_payload_' + reason + '_mismatch'):
                verify_acquired_context(changed, receipt, app.jobs)
            with self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_payload_' + reason + '_mismatch'):
                verify_acquired_context({'revision': REVISION, 'payload': changed['payload']}, receipt, app.jobs)
        with self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_payload_repository_mismatch'):
            verify_acquired_context({**bundle, 'payload': {'repository': {'repository_id': 'other/repository'}}}, receipt, app.jobs)

    @unittest.skipUnless(domain.OPA.is_file(), 'Pinned OPA required')
    def test_live_submission_and_worker_check_the_retained_ci_run(self):
        value = domain.bundle(profile='released-l1')
        value['repository'] = REPOSITORY
        payload = value['payload']
        payload['repository']['repository_id'] = payload['target_repository']['path'] = REPOSITORY['path']
        payload['pipeline'].pop('pipeline_run_id', None)
        payload['run_context'] = {'run_id': '999'}
        raw = fixtures.archive_bytes([('input.json', json.dumps(value).encode())])
        registry, _, _, profile = self.system(raw=raw)
        config = self.runtime_config(profile)
        config['opa'] = str(domain.OPA)
        app = create_runtime(config)
        self.addCleanup(app.close)
        app.ci = registry
        actor = principal_key(config['oidc']['issuer'], 'operator')
        request = {**SELECTOR, 'job_id': '7', 'artifact_id': '9'}
        capture = app.prepare_submission('collect_ci', self.repository_id, request, actor=actor)
        app.jobs.submit('collect_ci', self.repository_id, capture, actor=actor, idempotency_key='capture')
        result = app.jobs.run_one(app.handlers)
        self.assertEqual(result['state'], 'succeeded', result.get('error'))
        evidence = {'evidence_id': result['result']['members'][0]['evidence_id']}
        with self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_payload_run_mismatch'):
            app.prepare_submission('assess_evidence', self.repository_id, evidence, actor=actor)
        # A domain-only binding cannot substitute for the live worker's custody check.
        binding = domain.service.prepare_assessment(value, REPOSITORY, opa=domain.OPA)
        app.jobs.submit('assess_evidence', self.repository_id, {**evidence, 'binding': binding},
                        actor=actor, idempotency_key='stale-assessment')
        failed = app.jobs.run_one(app.handlers)
        self.assertEqual(failed['state'], 'failed')
        self.assertEqual(failed['error'], 'evaluation_ci_payload_run_mismatch')
        self.assertIsNone(failed['result'])

    def test_domain_run_claim_is_checked_even_without_a_pipeline_run_id(self):
        from lib.axiom_runtime.assessments import verify_domain_acquisition
        app, receipt, _ = self.captured()
        bundle = {'domain': 'devsecops', 'revision': REVISION, 'payload': {'run_context': {'run_id': '999'}}}
        with self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_payload_run_mismatch'):
            verify_domain_acquisition(bundle, receipt, app.jobs)
        bundle['payload']['run_context'] = {'run_id': '123', 'run_attempt': '2'}
        with self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_attempt_mismatch'):
            verify_domain_acquisition(bundle, receipt, app.jobs)
        for attempt in (1, '1'):
            bundle['payload']['run_context']['run_attempt'] = attempt
            verify_domain_acquisition(bundle, receipt, app.jobs)

    def test_domain_source_head_and_unobserved_attempt_stay_unverified(self):
        from lib.axiom_runtime.assessments import verify_domain_acquisition
        app, receipt, _ = self.captured('github-actions')
        bundle = {'domain': 'devsecops', 'revision': 'b' * 40,
                  'payload': {'run_context': {'run_id': '123', 'run_attempt': '2'}}}
        proof = verify_domain_acquisition(bundle, receipt, app.jobs)
        self.assertEqual(proof['artifact_attempt'], 'unavailable')
        self.assertEqual(proof['producer_provenance'], 'unverified')
        bundle['payload']['run_context']['run_id'] = '999'
        with self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_payload_run_mismatch'):
            verify_domain_acquisition(bundle, receipt, app.jobs)

    def test_new_domain_envelope_checks_known_tested_revision(self):
        app, receipt, _ = self.captured()
        with self.assertRaisesRegex(RuntimeFault, 'evaluation_ci_revision_mismatch'):
            verify_acquired_context({'revision': 'b' * 40}, receipt, app.jobs)
        proof = verify_acquired_context({'revision': REVISION}, receipt, app.jobs)
        self.assertEqual(proof['producer_provenance'], 'unverified')


if __name__ == '__main__': unittest.main()
