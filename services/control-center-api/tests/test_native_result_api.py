"""Authenticated recorded candidate consumer; synthetic provider wire, real jobs/OPA.

No producer attestation, hosted intake, public publication or approval is implied.
"""
from copy import deepcopy
import base64
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from fastapi import FastAPI

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tests/axiom_runtime'))
from axiom_control_center.runtime_api import RuntimeRequestBoundary, create_runtime_api
from axiom_control_center.runtime_auth import AccessPolicy, JwtAccessVerifier
from lib.axiom_runtime.contracts import canonical_json, repository_identity
from lib.axiom_runtime import native_reports, domain_reports
from test_axiom_runtime_domain_report_jobs import GeneralReportFixture, OPA
from test_axiom_runtime_native_report_jobs import NativeReportFixture
from test_runtime_api import SigningFixture, request


@unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class NativeResultAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.signing = SigningFixture()

    def attach(self, fixture):
        fixture.setUp(); self.addCleanup(fixture.doCleanups)
        self.fixture, self.runtime, self.repo = fixture, fixture.app, fixture.repo
        oidc = fixture.config['oidc']
        self.issuer, self.audience = oidc['issuer'], oidc['audience']
        grants = {'reader': {self.repo: ['viewer']}, 'foreign': {}, 'operator': {self.repo: ['operator']}}
        self.verifier = JwtAccessVerifier(issuer=self.issuer, audience=self.audience,
            jwks_url=oidc['jwks_url'], policy=AccessPolicy(grants), jwks_loader=self.signing.jwks)
        self.api = FastAPI(); self.api.include_router(create_runtime_api(self.runtime.jobs, self.verifier, application=self.runtime))
        self.api.add_middleware(RuntimeRequestBoundary)

    def call(self, job_id, subject='reader'):
        token = None if subject is None else self.signing.token(subject=subject, issuer=self.issuer, audience=self.audience)
        return request(self.api, '/jobs/' + job_id + '/native-result', token=token)

    def candidate(self, report):
        response = self.call(report['id'])
        self.assertEqual(200, response.status_code, response.text)
        self.assertEqual('no-store', response.headers['cache-control'])
        self.assertEqual('nosniff', response.headers['x-content-type-options'])
        model = response.json(); self.assertEqual(1, model['version']); self.assertEqual([], model['repositories'])
        self.assertEqual(1, len(model['native_result_candidates']))
        row = model['native_result_candidates'][0]
        expected = json.loads(base64.b64decode(next(x['content_base64'] for x in report['result']['plan']['files'] if x['path'].endswith('/assessment.json'))))
        self.assertEqual(expected, row['recorded_projection'])
        self.assertEqual(report['id'], row['report_job_id']); self.assertEqual(self.repo, row['repository_id'])
        self.assertEqual(report['updated_at'], row['report_recorded_at'])
        self.assertEqual('not_established', row['history_completeness']); self.assertEqual('not_performed', row['replay_admission'])
        self.assertFalse(row['official_latest']); self.assertFalse(row['freshness_renewed'])
        self.assertLessEqual(len(response.content), 140 * 1024)
        return row

    def test_four_general_profiles_are_consumed_without_official_selection_or_private_prose(self):
        self.attach(GeneralReportFixture())
        for domain in ('devsecops', 'architecture'):
            for profile in ('released-l1', 'repository-model'):
                with self.subTest(domain=domain, profile=profile):
                    parent = self.fixture.create_parent(domain, profile, findings=True)
                    report = self.fixture.prepare_report(parent)
                    saved, events = deepcopy(report), self.runtime.jobs.events(report['id'])
                    row = self.candidate(report); value = row['recorded_projection']
                    if domain == 'devsecops': self.assertEqual(16 if profile == 'released-l1' else 46, len(value['controls']))
                    else:
                        self.assertEqual(4, len(value['gates']))
                        self.assertEqual(4 if profile == 'released-l1' else 11, len(value['requirements']))
                    self.assertEqual('declared_input', value['context_authority']); self.assertNotIn('recorded_context', value)
                    self.assertNotIn('assessment_evidence_id', canonical_json(row)); self.assertNotIn('plan', row)
                    self.assertEqual(saved, self.runtime.jobs.get(report['id'])); self.assertEqual(events, self.runtime.jobs.events(report['id']))
        self.assertEqual([], self.fixture.wire.writes)

    def test_measured_and_consolidated_retain_their_actual_recorded_context_and16plus16(self):
        self.attach(NativeReportFixture())
        for kind in ('assess_measured', 'assess_consolidated'):
            with self.subTest(kind=kind):
                parent = self.fixture.create_parent(kind, full=kind == 'assess_consolidated')
                report = self.fixture.prepare_report(parent); row = self.candidate(report); value = row['recorded_projection']
                self.assertEqual(16, len(value['technical'])); self.assertEqual(16, len(value['assurance']))
                self.assertEqual('recorded_assessment', value['context_authority'])
                self.assertFalse(value['producer_authority']); self.assertFalse(value['governance_acceptance'])
                self.assertEqual('main', value['recorded_context']['branch'])
                self.assertEqual(105 if kind == 'assess_consolidated' else 94, value['coverage']['measured_original_count'])
                self.assertNotIn('synthetic-staging-host', canonical_json(row)); self.assertNotIn('archive_reference', canonical_json(row))
        self.assertEqual([], self.fixture.wire.publication.writes)

    def test_acl_historical_policy_drift_and_non_report_refusal_with_no_mutation(self):
        self.attach(GeneralReportFixture()); parent = self.fixture.create_parent(); report = self.fixture.prepare_report(parent)
        for subject, code in ((None, 401), ('foreign', 404)):
            with patch('lib.axiom_runtime.native_result_reads.read', side_effect=AssertionError('reader called before ACL')):
                self.assertEqual(code, self.call(report['id'], subject).status_code)
        self.assertEqual(409, self.call(parent['id']).status_code)
        before = deepcopy(self.runtime.jobs.get(report['id']))
        with patch.object(self.runtime, 'authorize', side_effect=AssertionError('read asked for mutation authority')), \
             patch.object(native_reports, 'source_binding', side_effect=AssertionError('read rehashed current source')), \
             patch.object(domain_reports, 'render', side_effect=AssertionError('historical rerender')), \
             patch.object(domain_reports, '_catalog', side_effect=AssertionError('historical model reinterpretation')):
            self.candidate(report)
        self.assertEqual(before, self.runtime.jobs.get(report['id'])); self.assertEqual([], self.fixture.wire.writes)
