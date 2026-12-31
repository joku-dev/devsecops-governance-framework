"""Authenticated readback of independent synthetic histories for the same finding."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from axiom_control_center.runtime_api import RuntimeRequestBoundary, create_runtime_api
from axiom_control_center.runtime_auth import AccessPolicy
from lib.axiom_runtime.application import RuntimeApplication
from lib.axiom_runtime.evidence import EvidenceStore
from lib.axiom_runtime.jobs import RuntimeJobs
from lib.axiom_runtime.store import SQLiteStore
from lib.governance_lifecycle.store import load_transactions
from run_governance_lifecycle_closure_demo import run_closure_demo
from run_governance_lifecycle_exception_demo import run_exception_demo
from test_runtime_api import ISSUER, SigningFixture, request


class LifecycleViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.signing = SigningFixture()
        cls.samples = {}
        for name, run in [('closure', run_closure_demo), ('exception', run_exception_demo)]:
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                run(root/'ledger', root/'index.json', root/'report.md')
                index = json.loads((root/'index.json').read_bytes())
                cls.samples[name] = (
                    dict(as_of=index['as_of'], transactions=load_transactions(root/'ledger')),
                    dict(profile='axiom-synthetic-lifecycle-v1', finding_id=index['findings'][0]['finding_id'],
                         head_digest=index['ledger_head_ref']['digest']))

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        jobs = RuntimeJobs(SQLiteStore(root/'state.sqlite'))
        self.app = RuntimeApplication(jobs, EvidenceStore(root/'store', os.urandom(32)),
                                      configuration=lambda: {'oidc': {'issuer': ISSUER}})
        self.addCleanup(self.app.close)
        self.repo, self.other = [
            jobs.register_repository(dict(provider='github', instance='https://github.com',
                                          native_id=str(i), path=path))['id']
            for i, path in enumerate(['synthetic/governance-lifecycle', 'team/other'], 1)]
        self.policy = AccessPolicy({'reader': {self.repo: ['viewer']}, 'foreign': {self.other: ['viewer']},
                                    'ci': {self.repo: ['viewer']}}, service_subjects=['ci'])
        self.http = FastAPI()
        self.http.include_router(create_runtime_api(jobs, self.signing.verifier(self.policy), application=self.app))
        self.http.add_middleware(RuntimeRequestBoundary)

    def store(self, body, metadata, repo=None):
        target = repo or self.repo
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        return self.app.evidence.put(target, raw, dict(metadata, repository_id=target))

    def call(self, receipt, subject='reader', repo=None):
        path = '/repositories/' + (repo or self.repo) + '/evidence/' + receipt['id'] + '/lifecycle'
        return request(self.http, path, token=self.signing.token(subject=subject) if subject else None)

    def test_replay_closure_and_exception_separately(self):
        a, b = [self.store(*sample) for sample in self.samples.values()]
        before = self.app.list_evidence(self.repo)
        results = []
        for receipt in (a, b):
            response = self.call(receipt)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            data = response.json()
            self.assertEqual(data['digest'], receipt['content_digest']['value'])
            self.assertEqual(data['head_digest'], receipt['metadata']['head_digest'])
            self.assertEqual(data['evidence_id'], receipt['id'])
            self.assertEqual(data['enforcement'], 'report_only')
            self.assertFalse(data['official_state'])
            self.assertNotIn('resources', response.text)
            self.assertEqual(len(data['events']), 9)
            self.assertEqual(data['state'], 'open')
            self.assertEqual(data['actions'][0]['owner'], 'test-human:remediation-owner')
            self.assertEqual(data['actions'][0]['authorization'], 'approved')
            results.append(data)
        closed, waived = results
        self.assertEqual(closed['finding_id'], waived['finding_id'])
        self.assertNotEqual(closed['head_digest'], waived['head_digest'])
        self.assertEqual([x['kind'] for x in closed['events'][-3:]],
                         ['finding_closed', 'observation_added', 'finding_reopened'])
        self.assertEqual(closed['actions'][0]['progress'], 'completed')
        self.assertEqual(waived['actions'][0]['progress'], 'planned')
        self.assertEqual(waived['coverage'], 'full')
        grant, _, withdrawal, _ = waived['exceptions']
        self.assertEqual((grant['disposition'], grant['status']), ('approve', 'revoked'))
        self.assertEqual((withdrawal['disposition'], withdrawal['status']), ('revoke', 'withdrawal_recorded'))
        self.assertEqual(waived['decisions'][0]['disposition'], 'approve')
        for entry, position, clock in [(grant, 4, '16:00'), (withdrawal, 7, '16:30')]:
            event = waived['events'][position]
            self.assertEqual(entry['digest'], event['source'])
            self.assertEqual(event['recorded_at'], '2026-09-13T' + clock + ':00Z')
        self.assertEqual(before, self.app.list_evidence(self.repo))

    def test_reject_incomplete_or_unbound_history(self):
        for case in ('swap', 'cut', 'wrong_finding', 'resource', 'order', 'duplicate', 'future', 'profile'):
            body, meta = deepcopy(self.samples['closure'])
            tx = body['transactions']
            if case == 'swap':
                body = self.samples['exception'][0]
            elif case == 'cut':
                tx.pop()
            elif case == 'wrong_finding':
                meta['finding_id'] = 'finding:' + '0'*64
            elif case == 'resource':
                tx[0]['resources'].clear()
            elif case == 'order':
                tx[0], tx[1] = tx[1], tx[0]
            elif case == 'duplicate':
                body = b'{"as_of":"secret",' + json.dumps(body).encode()[1:]
            elif case == 'future':
                body['as_of'] = tx[5]['recorded_at']
            else:
                meta['profile'] = 'live'
            with self.subTest(case=case):
                response = self.call(self.store(body, meta))
                self.assertEqual(response.status_code, 409)
                self.assertEqual(response.json(), {'detail': {'code': 'lifecycle_evidence_invalid'}})

    def test_access_and_revalidation(self):
        receipt = self.store(*self.samples['closure'])
        foreign = self.store(*self.samples['closure'], repo=self.other)
        with patch.object(self.app.evidence, 'get', side_effect=AssertionError('before ACL')):
            for user, code in [(None, 401), ('foreign', 404), ('ci', 403)]:
                self.assertEqual(self.call(receipt, user).status_code, code)
        self.assertEqual(self.call(foreign, 'foreign', self.other).status_code, 409)
        self.assertEqual(self.call(foreign).status_code, 404)
        original = self.app.evidence.get

        def revoke(*args):
            self.policy.grants.pop('reader', None)
            return original(*args)

        with patch.object(self.app.evidence, 'get', side_effect=revoke):
            self.assertEqual(self.call(receipt).status_code, 404)

    def test_expiry_counts_only_the_selected_history(self):
        body, meta = deepcopy(self.samples['exception'])
        body['transactions'].pop()
        body['as_of'] = '2026-09-14T00:00:00Z'
        from lib.governance_lifecycle.kernel import transaction_ref
        meta['head_digest'] = transaction_ref(body['transactions'][-1])['digest']
        data = self.call(self.store(body, meta)).json()
        self.assertEqual(data['coverage'], 'none')
        self.assertEqual(data['state'], 'open')
        self.assertFalse(any(row['status'] == 'active' for row in data['exceptions']))

    def test_oversized_and_unverifiable_inputs_fail_closed(self):
        receipt = self.store(*self.samples['closure'])
        content, info = self.app.evidence.get(self.repo, receipt['id'])
        for signature in ('invalid', 'verifier_unavailable'):
            info['signature'] = {'test': 'invalid'}
            info['verification']['signature'] = signature
            with patch.object(self.app.evidence, 'get', return_value=(content, info)):
                self.assertEqual(self.call(receipt).status_code, 409)
        oversized = self.store(b' ' * (512 * 1024 + 1), self.samples['closure'][1])
        self.assertEqual(self.call(oversized).status_code, 409)
