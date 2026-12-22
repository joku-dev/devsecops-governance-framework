"""Authenticated bounded browse ports, independent of proof eligibility.

Synthetic completed payloads here exercise real sealed job/header/state/events,
SQL pagination, current API ACL and strict public projections. They do not
qualify provider acquisition, proof verification or joined family execution.
"""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'services/control-center-api')]
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, repository_identity, principal_key
from lib.axiom_runtime import assurance_links as links


class AssuranceReferenceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix='axiom-assurance-reference-')
        self.addCleanup(self.folder.cleanup)
        self.repository = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '9', 'path': 'team/app'}
        self.other = {**self.repository, 'native_id': '10', 'path': 'foreign/private'}
        self.repo = repository_identity(self.repository)[0]
        self.foreign = repository_identity(self.other)[0]
        self.actor = principal_key('https://identity.example', 'operator')
        self.config = {'state_root': str(Path(self.folder.name) / 'runtime'), 'database': {'driver': 'sqlite'},
            'repositories': [self.repository, self.other], 'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(),
            'oidc': {'issuer': 'https://identity.example', 'audience': 'axiom', 'jwks_url': 'https://identity.example/jwks',
                'grants': {'operator': {self.repo: ['viewer', 'operator']}}},
            'originals': {'deployment_id': 'reference-test', 'key_id': 'reference-test', 'quota_bytes': 32 * 1024**2, 'max_original_bytes': 16 * 1024**2}}
        self.app = create_runtime(self.config)
        self.addCleanup(self.app.close)
        self.index = 0

    def recorded(self, *, kind='capture_ci_facts', repo=None, members=0):
        self.index += 1
        payload = {'run_id': str(self.index), 'attempt': 1, 'revision': 'a' * 40}
        repo = repo or self.repo
        if kind == 'capture_scm_source': payload = {'commit': 'b' * 40, 'path': 'quality/traceability.json'}
        if kind in ('collect_ci', 'collect_ci_originals'): payload.update(job_id='7', artifact_id='8')
        job = self.app.jobs.submit(kind, repo, payload, actor=self.actor, idempotency_key='recorded-' + str(self.index))
        ref = {'profile': 'axiom-original-stream-v1', 'id': format(self.index, '032x')}
        if kind == 'capture_ci_facts': result = {'profile': 'ci-provider-facts-capture-v1', 'original_reference': ref}
        elif kind == 'capture_scm_source': result = {'profile': 'scm-source-capture-v1', 'original_reference': ref}
        else:
            result = {'profile': 'ci-original-archive-stream-v1', 'archive_reference': ref,
                'members': [{'name': 'nested/member-' + str(i) + '.json', 'reference': {'profile': ref['profile'], 'id': format(1000 + i, '032x')},
                    'content_digest': {'algorithm': 'sha512', 'value': 'c' * 128}, 'sha256': 'd' * 64, 'size_bytes': i + 1} for i in range(members)]}
        completed = self.app.jobs.run_one({kind: lambda current, cancelled: result})
        self.assertEqual(completed['id'], job['id']); self.assertEqual(completed['state'], 'succeeded')
        return completed

    def test_catalogue_exact_complete_roles_and_no_private_configuration(self):
        value = links.contracts(self.app, self.repo)
        self.assertEqual([len(row['original_roles']) for row in value['families']], [2, 94, 105, 14])
        self.assertTrue(all(row['proof_roles'] == row['original_roles'] for row in value['families']))
        self.assertEqual(value['families'][3]['producer_context_roles'], [])
        for family, count in zip(value['families'][1:3], (14, 19)):
            self.assertEqual(len(family['producer_context_roles']), count)
            for name in ('dependency-audit.json', 'dependency-audit.execution.json'):
                self.assertIn('source/' + name, family['producer_context_roles'])
        self.assertNotIn(self.folder.name, json.dumps(value))
        self.assertNotIn('foreign/private', json.dumps(value))

    def test_page_and_exact_lookup_beyond_generic100_with_purpose_bound_cursors(self):
        old = self.recorded()
        for _ in range(102): self.recorded()
        self.assertNotIn(old['id'], {j['id'] for j in self.app.jobs.list_jobs(self.repo)})
        ids = []; cursor = None
        while True:
            page = links.references(self.app, self.repo, kind='capture_ci_facts', limit=20, cursor=cursor)
            ids.extend(row['job_id'] for row in page['entries'])
            self.assertLessEqual(len(json.dumps(page).encode()), 128 * 1024)
            cursor = page['next_cursor']
            if cursor is None: break
            with self.assertRaises(RuntimeFault): links.references(self.app, self.repo, kind='capture_scm_source', cursor=cursor)
        self.assertEqual(len(ids), 103); self.assertEqual(len(set(ids)), 103); self.assertIn(old['id'], ids)
        self.assertEqual(links.reference(self.app, self.repo, old['id'], kind='capture_ci_facts')['job_id'], old['id'])
        foreign = self.recorded(repo=self.foreign)
        with self.assertRaises(RuntimeFault) as error: links.reference(self.app, self.repo, foreign['id'], kind='capture_ci_facts')
        self.assertEqual(error.exception.status, 404)
        with self.assertRaises(RuntimeFault) as error: links.reference(self.app, self.repo, old['id'], kind='capture_scm_source')
        self.assertEqual(error.exception.status, 409)

    def test_member_pagination_strict_kind_and_same_job_cursor(self):
        job = self.recorded(kind='collect_ci_originals', members=45)
        other = self.recorded(kind='collect_ci_originals', members=1)
        first = links.members(self.app, self.repo, job['id'])
        self.assertEqual(len(first['entries']), 20)
        with self.assertRaises(RuntimeFault): links.members(self.app, self.repo, other['id'], cursor=first['next_cursor'])
        second = links.members(self.app, self.repo, job['id'], cursor=first['next_cursor'])
        third = links.members(self.app, self.repo, job['id'], cursor=second['next_cursor'])
        self.assertEqual(len(third['entries']), 5); self.assertIsNone(third['next_cursor'])
        self.assertEqual(len({r['member'] for page in (first, second, third) for r in page['entries']}), 45)

    def test_changed_indexed_identity_and_result_ciphertext_refuse(self):
        job = self.recorded()
        with self.app.jobs.store.transaction() as session:
            session.execute('UPDATE axiom_runtime_jobs SET kind=? WHERE id=?', ('capture_scm_source', job['id']))
        with self.assertRaises(RuntimeFault): links.reference(self.app, self.repo, job['id'], kind='capture_scm_source')
        with self.app.jobs.store.transaction() as session:
            session.execute('UPDATE axiom_runtime_jobs SET kind=?,result=? WHERE id=?', ('capture_ci_facts', '{}', job['id']))
        with self.assertRaises((RuntimeFault, ValueError)): links.references(self.app, self.repo, kind='capture_ci_facts')

    def test_actual_authenticated_api_current_acl_no_foreign_or_private_projection(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from axiom_control_center.runtime_api import create_runtime_api
        from axiom_control_center.runtime_auth import AccessPolicy
        policy = AccessPolicy({'viewer': {self.repo: ['viewer']}})
        class Verifier:
            def verify(_, token): return policy.principal({'sub': 'viewer'}, 'https://identity.example')
        api = FastAPI(); api.include_router(create_runtime_api(self.app.jobs, Verifier(), application=self.app))
        job = self.recorded()
        client = TestClient(api); headers = {'Authorization': 'Bearer TEST'}
        prefix = '/api/runtime/v1/repositories/' + self.repo
        for suffix in ('/assurance-contracts', '/assurance-references?kind=capture_ci_facts',
                '/assurance-references/' + job['id'] + '?kind=capture_ci_facts'):
            response = client.get(prefix + suffix, headers=headers)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.headers['cache-control'], 'no-store')
            self.assertNotIn(self.folder.name, response.text); self.assertNotIn('foreign/private', response.text)
        self.assertEqual(client.get('/api/runtime/v1/repositories/' + self.foreign + '/assurance-contracts', headers=headers).status_code, 404)
        policy = AccessPolicy({'viewer': {}})
        self.assertEqual(client.get(prefix + '/assurance-contracts', headers=headers).status_code, 404)
