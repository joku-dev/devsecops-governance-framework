"""Actual local capture/assessment/derived-retention/provider-plan contracts.

The in-process provider wire is synthetic. No hosted publication, live consumer
or acceptance follows from these tests. Fixture has no inherited test methods.
"""
from copy import deepcopy
import base64
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import test_axiom_runtime_consolidated_jobs as chain
from test_axiom_runtime_providers import WireProvider
from lib.axiom_runtime import native_report_jobs as jobs, native_reports as reports
from lib.axiom_runtime.contracts import RuntimeFault, JobCancelled, canonical_json, digest
from lib.axiom_runtime.providers import ProviderRegistry


class ReportWire:
    """Existing publication fixture plus immutable original acquisition routes."""
    def __init__(self, source, repository):
        self.source = source; self.publication = WireProvider(repository, source.token)

    def __getattr__(self, name): return getattr(self.source, name)

    def request(self, method, url, *, headers, payload=None):
        path = urlsplit(url).path; suffix = path.removeprefix(self.publication.route)
        publication = (method != 'GET' or suffix == '' or suffix.startswith(('/branches/', '/contents/',
            '/git/', '/pulls', '/compare/', '/repository/branches/', '/repository/files/', '/merge_requests')))
        if publication: return self.publication.request(method, url, headers=headers, payload=payload)
        try: return self.source.request(method, url, headers=headers, payload=payload)
        except (AssertionError, KeyError): return self.publication.request(method, url, headers=headers, payload=payload)


class NativeReportFixture(unittest.TestCase):
    """Composition only: callers own cleanup and choose actual94/105 parent kind."""
    def setUp(self):
        self.chain = chain.ConsolidatedJobsTests(); self.chain.setUp(); self.addCleanup(self.chain.doCleanups)
        self.app, self.repo, self.actor, self.folder, self.config = (
            self.chain.app, self.chain.repo, self.chain.actor, self.chain.folder, self.chain.config)
        self.repository = self.chain.base.repository

    def run_job(self, *args, **kwargs): return self.chain.run_job(*args, **kwargs)

    def create_parent(self, kind='assess_measured', *, full=False):
        if kind == 'assess_measured':
            payload = self.chain.base.captured(full=full); parent = self.run_job(kind, payload)
            wire = self.chain.base.wire
        elif kind == 'assess_consolidated':
            payload, _ = self.chain.captured(full=full); parent = self.run_job(kind, payload)
            wire = self.chain.wire
        else: raise ValueError('unsupported synthetic native parent')
        self.wire = ReportWire(wire, self.repository)
        self.app.providers = ProviderRegistry({self.repo: {'token_file': str(self.folder / 'provider.token')}}, self.wire)
        return parent

    def prepare_report(self, parent):
        return self.run_job('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': reports.PROFILE})


class NativeReportJobsTests(NativeReportFixture):
    def test_actual94_parent_private_exact_bytes_redacted_plan_and_metadata_prepare(self):
        parent = self.create_parent(); original = deepcopy(parent)
        with patch.object(self.app.originals, 'verify_closure', side_effect=AssertionError('HTTP prepare read original bodies')), \
                patch.object(self.app.originals, 'open_verified', side_effect=AssertionError('HTTP prepare read original bodies')):
            prepared = self.app.prepare_submission('prepare_proposal', self.repo,
                {'evaluation_job_id': parent['id'], 'export_profile': reports.PROFILE}, actor=self.actor)
        self.assertEqual(digest(parent['result']), prepared['parent_result_digest'])
        proposal = self.prepare_report(parent); manifest = proposal['result']['native_export']
        self.assertEqual(reports.PROFILE, manifest['profile']); self.assertEqual('derived_report', manifest['classification'])
        raw, media = jobs.artifact(self.app, proposal, 'assessment.json')
        self.assertEqual(canonical_json(parent['result']).encode(), raw); self.assertEqual('application/json', media)
        markdown, media = jobs.artifact(self.app, proposal, 'report.md')
        self.assertEqual('text/plain; charset=utf-8', media); self.assertIn(b'Recorded technical controls', markdown)
        self.assertIn(b'Recorded assurance', markdown); self.assertIn(b'Complete recorded statements', markdown)
        self.assertEqual(original, self.app.jobs.get(parent['id']))
        files = proposal['result']['plan']['files']; self.assertEqual(2, len(files))
        view = json.loads(base64.b64decode(next(row['content_base64'] for row in files if row['path'].endswith('/assessment.json'))))
        self.assertEqual(16, len(view['technical'])); self.assertEqual(16, len(view['assurance']))
        self.assertEqual(94, view['coverage']['measured_original_count']); self.assertFalse(view['freshness_renewed'])
        self.assertNotIn('assessment_evidence_id', canonical_json(view)); self.assertLessEqual(sum(row['size'] for row in files), 128 * 1024)
        jobs.validate_apply(self.app, proposal)
        for name in ('../assessment.json', '/report.md', 'original.json', 'report.md?path=private'):
            with self.subTest(name=name), self.assertRaises(RuntimeFault): jobs.artifact(self.app, proposal, name)

    def test_actual105_consolidated_parent_export_preserves16_plus16_and_historical_time(self):
        parent = self.create_parent('assess_consolidated', full=True); proposal = self.prepare_report(parent)
        raw, _ = jobs.artifact(self.app, proposal, 'assessment.json'); self.assertEqual(parent['result'], json.loads(raw))
        files = proposal['result']['plan']['files']
        view = json.loads(base64.b64decode(next(row['content_base64'] for row in files if row['path'].endswith('/assessment.json'))))
        original = parent['result']['assessment']['consolidated_result']
        self.assertEqual(original['verified_at'], view['recorded_assessed_at'])
        self.assertEqual(105, view['coverage']['measured_original_count']); self.assertEqual(13, view['coverage']['staging_original_count'])
        actual = {row['control_id']: row['assessment'] for row in original['technical_consolidation']['controls']}
        self.assertEqual(actual, {row['control_id']: row['assessment'] for row in view['technical']})
        self.assertEqual('partial', actual['DSCB-L1-REQ-016'])
        public_bytes = b''.join(base64.b64decode(row['content_base64']) for row in files)
        for secret in (b'synthetic-staging-host', b'192.0.2.17', b'synthetic descriptive claimant', b'archive_reference', b'typed_result_pointer'):
            self.assertNotIn(secret, public_bytes)
        jobs.validate_snapshot(self.app, proposal)

    def test_profile_parent_markers_and_current_policy_drift_fail_without_legacy_fallback(self):
        parent = self.create_parent(); proposal = self.prepare_report(parent)
        with self.assertRaises(RuntimeFault): self.app.prepare_submission('prepare_proposal', self.repo,
            {'evaluation_job_id': parent['id'], 'description': 'Native parent without profile'}, actor=self.actor)
        for extra in ({'description': 'raw private text'}, {'export_profile': 'unknown'}, {'target': 'production'}):
            request = {'evaluation_job_id': parent['id'], 'export_profile': reports.PROFILE, **extra}
            with self.subTest(extra=extra), self.assertRaises(RuntimeFault): jobs.prepare(self.app, self.repo, request)
        damaged = deepcopy(proposal); damaged['payload'].pop('export_profile')
        with self.assertRaises(RuntimeFault): jobs.is_native_job(self.app, damaged)
        damaged = deepcopy(proposal); damaged['result'].pop('native_export')
        self.assertTrue(jobs.is_native_job(self.app, damaged))
        with self.assertRaises(RuntimeFault): jobs.validate_apply(self.app, damaged)
        self.app.providers.config[self.repo]['candidate_prefix'] = 'another-candidates/'
        with self.assertRaisesRegex(RuntimeFault, 'native_report_binding_changed'): jobs.validate_apply(self.app, proposal)
        # Stored historical files are available without today's provider policy.
        self.assertEqual(canonical_json(parent['result']).encode(), jobs.artifact(self.app, proposal, 'assessment.json')[0])

    def test_private_artifact_cipher_missing_and_cancellation_rejected(self):
        parent = self.create_parent(); proposal = self.prepare_report(parent)
        with self.assertRaises(JobCancelled): jobs.validate_apply(self.app, proposal, check=lambda: True)
        reference = proposal['result']['native_export']['artifacts']['report.md']['reference']
        # Preserve the receipt and replace only authenticated ciphertext.
        receipt = self.app.originals.get_receipt(self.repo, reference['id'])
        path = self.app.originals.root / 'objects' / (receipt['object_id'] + '.blob')
        raw = path.read_bytes(); path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        with self.assertRaises(RuntimeFault): jobs.artifact(self.app, proposal, 'report.md')
        with self.assertRaises(RuntimeFault): jobs.validate_snapshot(self.app, proposal)

    def test_historical_reports_ignore_current_renderer_defaults_and_model_but_live_apply_holds(self):
        parent = self.create_parent(); proposal = self.prepare_report(parent)
        expected = jobs.artifact(self.app, proposal, 'assessment.json')[0]
        with patch.object(reports, 'render', side_effect=AssertionError('historical re-render')), \
             patch.object(reports, 'source_binding', side_effect=RuntimeFault('synthetic_current_source_changed')), \
             patch.object(reports, 'DESCRIPTION', 'A different current formatter description'), \
             patch.object(reports, 'PUBLIC_TOTAL_BYTES', 1), patch.object(reports, 'PRIVATE_JSON_BYTES', 1), \
             patch.object(self.app, 'authorize', side_effect=RuntimeFault('synthetic_grant_revoked')):
            self.assertTrue(jobs.validate_snapshot(self.app, proposal))
            self.assertEqual(expected, jobs.artifact(self.app, proposal, 'assessment.json')[0])
            with self.assertRaises(RuntimeFault): jobs.validate_apply(self.app, proposal)

    def test_mid_provider_read_policy_change_cannot_publish_stale_export_binding(self):
        parent = self.create_parent()
        original = self.wire.publication.request; changed = False
        def request(method, url, *, headers, payload=None):
            nonlocal changed
            result = original(method, url, headers=headers, payload=payload)
            if not changed and '/git/ref/heads/' in url:
                self.app.originals.quota_bytes += 1; changed = True
            return result
        with patch.object(self.wire.publication, 'request', side_effect=request):
            job = self.run_job('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': reports.PROFILE}, expected='failed')
        self.assertTrue(changed); self.assertEqual('native_report_binding_changed', job['error'])
        self.assertIsNone(job['result']); self.assertEqual([], self.wire.publication.writes)

    def test_same_operator_cross_repo_and_pre_worker_helper_drift_stop_before_retention_or_provider(self):
        parent = self.create_parent()
        other = {**self.repository, 'native_id': '10'}
        other_id = self.app.jobs.register_repository(other)['id']
        self.config['repositories'].append(other); self.config['oidc']['grants']['operator'][other_id] = ['operator']
        self.app.authorize({'kind': 'prepare_proposal', 'repository_id': other_id, 'actor': self.actor})
        request = {'evaluation_job_id': parent['id'], 'export_profile': reports.PROFILE}
        with self.assertRaisesRegex(RuntimeFault, 'native_report_parent_invalid'):
            self.app.prepare_submission('prepare_proposal', other_id, request, actor=self.actor)
        prepared = self.app.prepare_submission('prepare_proposal', self.repo, request, actor=self.actor)
        submitted = self.app.jobs.submit('prepare_proposal', self.repo, prepared, actor=self.actor, idempotency_key='helper-drift')
        before = list(self.app.originals.receipt_ids(self.repo))
        with patch.object(reports, 'DESCRIPTION', 'Unexpected changed loaded helper default'), \
             patch.object(self.app.providers, 'prepare', side_effect=AssertionError('Providerprepare began after helper drift')) as provider:
            job = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(submitted['id'], job['id']); self.assertEqual('failed', job['state'])
        self.assertEqual('native_report_helper_reload_required', job['error']); self.assertIsNone(job['result'])
        provider.assert_not_called(); self.assertEqual(before, list(self.app.originals.receipt_ids(self.repo)))

    def test_returned_verified_receipt_is_rebound_after_metadata_lookup(self):
        parent = self.create_parent(); proposal = self.prepare_report(parent)
        original = self.app.originals.read_verified; calls = []
        def changed(repo, identifier, *, maximum_bytes, check=lambda: None):
            raw, receipt = original(repo, identifier, maximum_bytes=maximum_bytes, check=check)
            calls.append(identifier); receipt = deepcopy(receipt)
            receipt['metadata']['artifact_name'] = 'another-derived-slot'
            return raw, receipt
        with patch.object(self.app.originals, 'read_verified', side_effect=changed), \
             self.assertRaisesRegex(RuntimeFault, 'native_report_artifact_receipt_changed'):
            jobs.artifact(self.app, proposal, 'assessment.json')
        self.assertEqual(1, len(calls))
