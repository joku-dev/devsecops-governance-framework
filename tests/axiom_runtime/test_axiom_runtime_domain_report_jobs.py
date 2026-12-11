"""Actual general assessment/input/capture/report chains; synthetic provider wire.

Composition fixture has no inherited tests. No hosted publication or acceptance
is established by the stateful wire or real local OPA/receipt roundtrips.
"""
from copy import deepcopy
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_axiom_runtime_assessments as domain_fixture
import test_axiom_runtime_ci_artifacts as ci_fixture
from test_axiom_runtime_providers import WireProvider
from lib.axiom_runtime import native_report_jobs as jobs, native_reports as common, domain_reports as reports
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json, digest, principal_key, repository_identity
from lib.axiom_runtime.providers import ProviderRegistry
from lib.axiom_runtime.ci import CIRegistry
from lib.axiom_runtime.ci_providers import GitHubActionsAdapter

OPA = Path(os.environ.get('AXIOM_RUNTIME_TEST_OPA', str(ROOT / '.venv-validation/bin/opa')))



class GeneralReportWire(WireProvider):
    """Keep the real API's head/base filter across several independent drafts."""
    def _request(self, method, path, query, payload):
        result = super()._request(method, path, query, payload)
        suffix = path.removeprefix(self.route)
        if method == 'GET' and suffix == '/pulls':
            head, base = query.get('head', [None])[0], query.get('base', [None])[0]
            if head is not None:
                owner, separator, branch = head.partition(':')
                if separator and owner != self.repo['path'].split('/')[0]: return []
                branch = branch if separator else owner
                result = [row for row in result if row['head']['ref'] == branch]
            if base is not None: result = [row for row in result if row['base']['ref'] == base]
        elif method == 'GET' and suffix == '/merge_requests':
            for field in ('source_branch', 'target_branch'):
                if field in query: result = [row for row in result if row[field] == query[field][0]]
        return result


class GeneralReportFixture(unittest.TestCase):
    """No inherited test methods; independent callers own their cleanup."""
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='axiom-general-report-')
        self.addCleanup(temporary.cleanup); self.folder = Path(temporary.name)
        self.repository = deepcopy(domain_fixture.REPOSITORY)
        self.repo = repository_identity(self.repository)[0]
        self.actor = principal_key('https://identity.example', 'operator')
        self.reviewer = principal_key('https://identity.example', 'reviewer')
        self.counter = 0
        self.token = self.folder / 'provider.token'; self.token.write_text('SYNTHETIC-CI-TOKEN'); self.token.chmod(0o600)
        self.config = {'state_root': str(self.folder / 'state'), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(), 'repositories': [self.repository],
            'opa': str(OPA), 'integrations': {self.repo: {'token_file': str(self.token),
                'candidate_prefix': 'axiom-candidates/', 'target_branch': 'main'}},
            'oidc': {'issuer': 'https://identity.example', 'audience': 'axiom-runtime', 'jwks_url': 'https://identity.example/jwks',
                'grants': {'operator': {self.repo: ['viewer', 'operator']},
                    'reviewer': {self.repo: ['viewer', 'reviewer']}, 'reader': {self.repo: ['viewer']}}},
            'originals': {'deployment_id': 'general-report-fixture', 'key_id': 'runtime-1',
                'max_original_bytes': 64 * 1024**2, 'quota_bytes': 256 * 1024**2},
            'streaming_snapshot': {'max_bytes': 512 * 1024**2}}
        self.app = create_runtime(self.config); self.addCleanup(lambda: self.app.close())
        self.wire = GeneralReportWire(self.repository, 'SYNTHETIC-CI-TOKEN')
        self.app.providers = ProviderRegistry(self.config['integrations'], self.wire)

    def enqueue(self, kind, payload, *, actor=None):
        self.counter += 1; key = 'general-' + str(self.counter)
        prepared = self.app.prepare_submission(kind, self.repo, payload, actor=actor or self.actor, idempotency_key=key)
        return self.app.jobs.submit(kind, self.repo, prepared, actor=actor or self.actor, idempotency_key=key)

    def run_job(self, kind, payload):
        queued = self.enqueue(kind, payload)
        completed = self.app.jobs.run_one(self.app.handlers, worker_id='general-report-fixture')
        self.assertEqual(completed['id'], queued['id']); self.assertEqual(completed['state'], 'succeeded', completed.get('error'))
        return completed

    def create_parent(self, domain='devsecops', profile='released-l1', findings=False):
        value = domain_fixture.bundle(domain, profile, findings=findings)
        if domain == 'devsecops' and findings:
            value['payload']['traceability']['testcases_linked'] = False
        original = self.run_job('intake_evidence', {'content_base64': base64.b64encode(canonical_json(value).encode()).decode(),
            'metadata': {'origin': 'explicitly_declared_general_report_fixture'}})
        return self.run_job('assess_evidence', {'evidence_id': original['result']['id']})

    def create_ci_parent(self, domain='devsecops', profile='released-l1', findings=False):
        value = domain_fixture.bundle(domain, profile, findings=findings)
        if 'pipeline' in value['payload']: value['payload']['pipeline']['pipeline_run_id'] = '123'
        raw = ci_fixture.archive_bytes([('governance/input.json', canonical_json(value).encode()), ('notes.txt', b'CI original fixture')])
        self.ci_wire = ci_fixture.CatalogWire('github-actions', raw)
        self.ci_download = ci_fixture.Download(raw)
        profile_config = {'provider': 'github-actions', 'instance': 'https://github.com', 'native_id': '42',
            'path': 'team/builds', 'token_file': str(self.token)}
        self.config['ci_integrations'] = {self.repo: profile_config}
        self.app.ci = CIRegistry(self.config['ci_integrations'], adapters={
            'github-actions': GitHubActionsAdapter(self.ci_wire, self.ci_download)})
        capture = self.run_job('collect_ci', {'run_id': '123', 'attempt': 1, 'revision': 'a' * 40, 'job_id': '7', 'artifact_id': '9'})
        member = next(row for row in capture['result']['members'] if row['name'] == 'governance/input.json')
        parent = self.run_job('assess_evidence', {'evidence_id': member['evidence_id']})
        return parent, capture

    def prepare_report(self, parent):
        return self.run_job('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': reports.PROFILE})


@unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class DomainReportJobsTests(GeneralReportFixture):
    def test_all_domain_profiles_actual_worker_exact_private_complete_public_and_metadata_prepare(self):
        for domain in ('devsecops', 'architecture'):
            for profile in ('released-l1', 'repository-model'):
                with self.subTest(domain=domain, profile=profile):
                    parent = self.create_parent(domain, profile, findings=True)
                    request = {'evaluation_job_id': parent['id'], 'export_profile': reports.PROFILE}
                    with patch.object(self.app.evidence, 'get', side_effect=AssertionError('HTTP prepare read raw bodies')):
                        prepared = self.app.prepare_submission('prepare_proposal', self.repo, request, actor=self.actor)
                    self.assertNotIn('assessment_evidence_id', prepared['export_binding']['parent'])
                    self.assertIn('input', prepared['export_binding']['parent'])
                    proposal = self.prepare_report(parent)
                    raw, media = jobs.artifact(self.app, proposal, 'assessment.json')
                    self.assertEqual(raw, canonical_json(parent['result']).encode()); self.assertEqual(media, 'application/json')
                    markdown, media = jobs.artifact(self.app, proposal, 'report.md')
                    self.assertEqual(media, 'text/plain; charset=utf-8'); self.assertIn(b'Complete recorded statements', markdown)
                    files = proposal['result']['plan']['files']; self.assertEqual(len(files), 2)
                    public = json.loads(base64.b64decode(next(x['content_base64'] for x in files if x['path'].endswith('/assessment.json'))))
                    evaluation = parent['result']['evaluation']
                    if domain == 'devsecops':
                        self.assertEqual({x['control_id']: x['status'] for x in public['controls']}, {x['control_id']: x['status'] for x in evaluation['controls']})
                    else:
                        self.assertEqual(len(public['gates']), 4); self.assertTrue(any(x['remediation_ids'] for x in public['gates']))
                    self.assertFalse(public['producer_authority']); self.assertLessEqual(sum(x['size'] for x in files), 128 * 1024)
                    self.assertEqual(parent, self.app.jobs.get(parent['id']))
                    jobs.validate_apply(self.app, proposal); jobs.validate_snapshot(self.app, proposal)

    def test_actual_ci_capture_archive_corruption_fails_worker_before_retention_or_provider(self):
        parent, capture = self.create_ci_parent()
        queued = self.enqueue('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': reports.PROFILE})
        raw, receipt = self.app.evidence.get(self.repo, capture['result']['archive_evidence_id'])
        path = self.app.evidence.root / 'blobs' / (receipt['content_digest']['value'] + '.blob')
        original = path.read_bytes(); path.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        with patch.object(self.app.originals, 'begin', side_effect=AssertionError('retention started')), \
                patch.object(self.app.providers, 'prepare', side_effect=AssertionError('provider began')):
            finished = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(finished['id'], queued['id']); self.assertEqual(finished['state'], 'failed'); self.assertIsNone(finished['result'])
        path.write_bytes(original)

    def test_ci_metadata_prepare_avoids_bodies_and_history_uses_actual_archive(self):
        parent, capture = self.create_ci_parent('architecture')
        with patch.object(self.app.evidence, 'get', side_effect=AssertionError('metadata prepare read bodies')):
            jobs.prepare(self.app, self.repo, {'evaluation_job_id': parent['id'], 'export_profile': reports.PROFILE})
        proposal = self.prepare_report(parent)
        with patch.object(reports, 'render', side_effect=AssertionError('historical rerender')), \
                patch.object(common, 'source_binding', side_effect=AssertionError('historical current source check')):
            jobs.validate_snapshot(self.app, proposal)
        original_get = self.app.evidence.get
        def absent(repo, identifier):
            if identifier == capture['result']['archive_evidence_id']: raise FileNotFoundError('synthetic missing archive')
            return original_get(repo, identifier)
        with patch.object(self.app.evidence, 'get', side_effect=absent), self.assertRaises(RuntimeFault):
            jobs.validate_snapshot(self.app, proposal)

    def test_legacy_general_remains_legacy_and_damaged_native_markers_use_genuine_receipts(self):
        parent = self.create_parent()
        legacy = self.run_job('prepare_proposal', {'evaluation_job_id': parent['id'], 'description': 'Legacy declared candidate'})
        self.assertFalse(jobs.is_native_job(self.app, legacy))
        proposal = self.prepare_report(parent)
        damaged = deepcopy(proposal); damaged['payload'].pop('export_profile'); damaged['payload'].pop('export_binding'); damaged['result'].pop('native_export')
        with self.assertRaises(RuntimeFault): jobs.is_native_job(self.app, damaged)
        wrong = {'evaluation_job_id': parent['id'], 'export_profile': common.PROFILE}
        with self.assertRaises(RuntimeFault): jobs.prepare(self.app, self.repo, wrong)

    def test_model_source_drift_and_cross_repo_are_rejected_before_outputs(self):
        parent = self.create_parent(); request = {'evaluation_job_id': parent['id'], 'export_profile': reports.PROFILE}
        other = self.app.jobs.register_repository({'provider': 'github', 'instance': 'https://github.com', 'native_id': '88', 'path': 'other/service'})
        with self.assertRaises(RuntimeFault): jobs.prepare(self.app, other['id'] if isinstance(other, dict) else other, request)
        queued = self.enqueue('prepare_proposal', request)
        real = common.source_binding
        def changed(*args, **kwargs):
            bound = real(*args, **kwargs); bound['source_digest'] = 'b' * 128; return bound
        with patch.object(common, 'source_binding', side_effect=changed), \
                patch.object(self.app.originals, 'begin', side_effect=AssertionError('retention')), \
                patch.object(self.app.providers, 'prepare', side_effect=AssertionError('provider')):
            finished = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(finished['id'], queued['id']); self.assertEqual(finished['state'], 'failed')

    def test_parent_body_cancellation_prevents_derived_publication(self):
        parent = self.create_parent(); queued = self.enqueue('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': reports.PROFILE})
        real = self.app.evidence.get; calls = []
        def cancel(repo, identifier):
            result = real(repo, identifier); calls.append(identifier)
            self.app.jobs.cancel(queued['id'], actor=self.actor); return result
        with patch.object(self.app.evidence, 'get', side_effect=cancel), \
                patch.object(self.app.originals, 'begin', side_effect=AssertionError('retention after cancellation')):
            finished = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(finished['state'], 'cancelled'); self.assertIsNone(finished['result']); self.assertEqual(len(calls), 1)

    def test_historical_declared_and_ci_reports_survive_rename_but_live_policy_and_foreign_identity_do_not(self):
        declared = self.create_parent()
        declared_report = self.prepare_report(declared)
        ci_parent, capture = self.create_ci_parent()
        ci_report = self.prepare_report(ci_parent)
        renamed = {**deepcopy(self.repository), 'path': 'team/renamed-service'}
        self.assertEqual(repository_identity(renamed)[0], self.repo)
        self.app.jobs.register_repository(renamed)
        for parent, report in ((declared, declared_report), (ci_parent, ci_report)):
            with self.subTest(input='ci' if parent['id'] == ci_parent['id'] else 'declared'):
                jobs.validate_snapshot(self.app, report)
                self.assertEqual(jobs.artifact(self.app, report, 'assessment.json')[0], canonical_json(parent['result']).encode())
                with self.assertRaisesRegex(RuntimeFault, 'native_report_binding_changed'):
                    jobs.validate_apply(self.app, report)
        other = self.app.jobs.register_repository({**renamed, 'native_id': '999'})
        self.assertNotEqual(other['id'], self.repo)
        with self.assertRaises(RuntimeFault):
            jobs.prepare(self.app, other['id'], {'evaluation_job_id': declared['id'], 'export_profile': reports.PROFILE})
