"""Signed HTTP -> separate CLI workers -> real TLS provider ->105 roles -> restore.

Provider contents and identity are explicit test fixtures. Actual TLS, adapters,
original storage, domain work, process boundaries and recovery are exercised;
this is not a hosted ha-CPsWMS or enterprise qualification claim.
"""
from copy import deepcopy
import base64
import hashlib
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
from fastapi import FastAPI

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tests/axiom_runtime'))
sys.path.insert(0, str(ROOT / 'tests'))
import test_axiom_runtime_measured_assurance as domain_fixture
import test_axiom_runtime_measured_jobs as wire_fixture
from test_runtime_jwks_tls import make_tls
from test_runtime_api import SigningFixture, ISSUER, AUDIENCE, request
from axiom_control_center.runtime_api import RuntimeRequestBoundary, create_runtime_api
from lib.axiom_runtime.bootstrap import configured_policy, create_runtime, load_config
from lib.axiom_runtime.contracts import repository_identity
from lib.axiom_runtime import streaming_snapshots
from lib.axiom_runtime.snapshot_closure import validate_closure
from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey


class MeasuredPipelineAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.signing = SigningFixture()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='axiom-measured-tls-api-')
        self.addCleanup(temporary.cleanup); self.folder = Path(temporary.name)
        image_factory = domain_fixture.image_original
        self.large_image = 'fresh_signed_restore' in self._testMethodName
        def image(name):
            layer = b'\0' * (24 * 1024**2) if self.large_image and name == 'query-api' else None
            return image_factory(name, layer=layer)
        with patch.object(domain_fixture, 'image_original', side_effect=image):
            inputs, _, legacy = domain_fixture.fixture(full=True)
        self.wire = wire_fixture.Wire(legacy, inputs); self.visits = []
        self.ca, cert, key = make_tls(self.folder)
        # Only the synthetic registry supplies redirect targets. The request
        # can select a target but cannot contribute any bytes to its header.
        storage = {key: '/storage/' + key for key in self.wire.archives
                   if key.isascii() and key.isdecimal()}
        self.assertEqual(set(storage), set(self.wire.archives))
        outer = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_GET(self):
                outer.visits.append((self.path, self.headers.get('Authorization')))
                parsed = urlsplit(self.path)
                if parsed.path.startswith('/storage/'):
                    if self.headers.get('Authorization') is not None:
                        self.send_response(403); self.end_headers(); return
                    raw = outer.wire.archives[parsed.path.rsplit('/', 1)[1]]
                    self.send_response(200); self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw); return
                if self.headers.get('Authorization') != 'Bearer ' + outer.wire.token:
                    self.send_response(403); self.end_headers(); return
                if parsed.path.endswith('/zip') and '/actions/artifacts/' in parsed.path:
                    identifier = parsed.path.split('/')[-2]
                    if identifier not in storage or identifier not in outer.wire.archives:
                        self.send_response(404); self.end_headers(); return
                    self.send_response(302)
                    self.send_header('Location', outer.origin + storage[identifier])
                    self.end_headers(); return
                try:
                    route = parsed.path.removeprefix('/api/v3') + ('?' + parsed.query if parsed.query else '')
                    value = outer.wire.request('GET', 'https://test-provider.invalid' + route, headers=dict(self.headers))
                    raw = json.dumps(value).encode()
                except (AssertionError, KeyError):
                    self.send_response(500); self.end_headers(); return
                self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert, key)
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start()
        self.addCleanup(self.close_server)
        self.origin = 'https://localhost:' + str(self.server.server_port)
        self.repository = {**domain_fixture.REPO, 'instance': self.origin}
        self.repo = repository_identity(self.repository)[0]
        token = self.folder / 'provider.token'; token.write_text(self.wire.token); token.chmod(0o600)
        self.config = {'state_root': str(self.folder / 'runtime'), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(), 'repositories': [self.repository],
            'oidc': {'issuer': ISSUER, 'audience': AUDIENCE, 'jwks_url': 'https://identity.example/jwks',
                'grants': {'operator': {self.repo: ['operator']}, 'reader': {self.repo: ['viewer']}}},
            'originals': {'deployment_id': 'measured-tls-test', 'key_id': 'runtime-key',
                'quota_bytes': 256*1024**2, 'max_original_bytes': 2*1024**3+128*1024**2},
            'streaming_snapshot': {'max_bytes': 512*1024**2},
            'ci_streaming': {'max_archive_bytes': 4*1024**2, 'max_expanded_bytes': 64*1024**2,
                'max_member_bytes': 32*1024**2, 'max_members': 256},
            'ci_integrations': {self.repo: {'provider': 'github-actions', 'instance': self.origin, 'native_id': '9',
                'path': self.repository['path'], 'token_file': str(token), 'artifact_origins': [self.origin]}},
            'integrations': {self.repo: {'token_file': str(token)}}}
        self.path = self.folder / 'runtime.json'; self.save_config(); self.apps = []; self.counter = 0
        self.addCleanup(lambda: [app.close() for app in self.apps]); self.recompose()

    def close_server(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=5)

    def test_tls12_fixture_redirects_only_registered_artifacts_without_header_injection(self):
        context = ssl.create_default_context(cafile=self.ca)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.maximum_version = ssl.TLSVersion.TLSv1_2
        client = HTTPSConnection('localhost', self.server.server_port, context=context, timeout=5)
        self.addCleanup(client.close)
        base = '/api/v3/repos/' + self.repository['path'] + '/actions/artifacts/'
        headers = {'Authorization': 'Bearer ' + self.wire.token}
        # Even a late addition to the backing store cannot extend the redirect registry.
        injected = '%0D%0AX-Injected%3A%20yes'
        self.wire.archives[injected] = b'synthetic'
        for identifier in ('not-registered', injected, '999999999999999999999', '%2F..%2F'):
            client.request('GET', base + identifier + '/zip', headers=headers)
            response = client.getresponse()
            self.assertEqual(response.status, 404)
            self.assertIsNone(response.getheader('Location'))
            self.assertIsNone(response.getheader('X-Injected'))
            response.read()
        identifier = next(iter(self.wire.archives))
        client.request('GET', base + identifier + '/zip', headers=headers)
        response = client.getresponse()
        self.assertEqual(response.status, 302)
        self.assertEqual(response.getheader('Location'), self.origin + '/storage/' + identifier)
        response.read()
        self.assertEqual(self.wire.requests, [])
        self.assertFalse(any(path.startswith('/storage/') for path, _ in self.visits))

    def save_config(self): self.path.write_text(json.dumps(self.config)); self.path.chmod(0o600)

    def recompose(self):
        self.runtime = create_runtime(load_config(self.path)); self.apps.append(self.runtime)
        self.http = FastAPI(); self.http.include_router(create_runtime_api(self.runtime.jobs,
            self.signing.verifier(configured_policy(self.config)), application=self.runtime))
        self.http.add_middleware(RuntimeRequestBoundary)

    def submit(self, kind, payload, *, subject='operator'):
        self.counter += 1
        return request(self.http, '/jobs', method='POST', token=self.signing.token(subject=subject),
            headers={'Idempotency-Key': 'measured-http-' + str(self.counter)},
            body={'kind': kind, 'repository_id': self.repo, 'payload': payload})

    def worker(self):
        env = dict(os.environ, SSL_CERT_FILE=str(self.ca), PYTHONDONTWRITEBYTECODE='1',
            PYTHONPATH=str(ROOT / 'scripts') + os.pathsep + str(ROOT / 'services/control-center-api'))
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/axiom_runtime.py'), 'worker',
            '--config', str(self.path), '--once'], cwd=ROOT, env=env, capture_output=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(self.wire.token.encode(), result.stdout + result.stderr)

    def complete(self, kind, payload):
        response = self.submit(kind, payload); self.assertEqual(response.status_code, 202, response.text)
        identifier = response.json()['job']['id']; self.worker(); job = self.runtime.jobs.get(identifier)
        self.assertEqual(job['state'], 'succeeded', job.get('error')); return job

    def captured(self):
        selector = {'run_id': '42', 'attempt': 1, 'revision': 'a'*40}
        run = self.complete('capture_ci_facts', selector)
        source = self.complete('capture_scm_source', {'commit': 'a'*40, 'path': 'quality/traceability.json'})
        originals = {'repository/quality/traceability.json': source['result']['original_reference']}
        for artifact in self.wire.artifacts:
            capture = self.complete('collect_ci_originals', {**selector, 'job_id': '7', 'artifact_id': str(artifact['id'])})
            group = 'report' if artifact['name'] == 'l1-control-coverage' else artifact['name'].removeprefix('l1-')
            for member in capture['result']['members']:
                role = group + '/' + member['name']
                if role in domain_fixture.service.CONTAINER_ROLES: originals[role] = member['reference']
        self.assertEqual(len(originals), 105)
        return {'profile': 'ha-cpswms-l1-measured-v2', 'scope': 'container_verified',
            'run_facts_job_id': run['id'], 'source_job_id': source['id'], 'originals': originals}

    def test_signed_http_real_tls_capture105_separate_workers_and_fresh_signed_restore(self):
        payload = self.captured(); measured = self.complete('assess_measured', payload)
        result = measured['result']['assessment']['measured_result']
        self.assertEqual(result['coverage']['original_count'], 105)
        self.assertEqual(result['coverage']['technical_controls'], 16)
        self.assertEqual(result['coverage']['assurance_rows'], 16)
        self.assertTrue(result['coverage']['full_container_branch_executed'])
        self.assertGreater(result['originals']['image-query-api/image.tar']['size_bytes'], 16*1024**2)
        self.assertFalse(measured['result']['assessment']['governance_acceptance'])
        self.assertTrue(any(path.startswith('/storage/') and auth is None for path, auth in self.visits))
        historical_events = self.runtime.jobs.events(measured['id'])
        self.runtime.close()
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        key = MLDSA65PrivateKey.generate(); private = self.folder / 'backup-private.pem'; public = self.folder / 'backup-public.pem'
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())); private.chmod(0o600)
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        signer = CryptographySigner(KeyRegistry({'backup-test': TrustKey('backup-test', public, '2020-01-01T00:00:00Z', '2100-01-01T00:00:00Z')}))
        backup_key = os.urandom(32); bundle = self.folder / 'complete-stream.axs'
        context = streaming_snapshots.snapshot_context(self.config, deployment_id='measured-tls-test',
            runtime_revision='a'*40, snapshot_id='complete105', signing_key_id='backup-test')
        streaming_snapshots.backup_runtime(self.config, bundle, deployment_id='measured-tls-test',
            runtime_revision='a'*40, snapshot_id='complete105', encryption_key=backup_key, signer=signer,
            key_id='backup-test', private_key_path=private, validate_closure=validate_closure)
        self.config['state_root'] = str(self.folder / 'fresh'); self.save_config()
        restored = streaming_snapshots.restore_runtime(self.config, bundle, expected_context=context,
            encryption_key=backup_key, verifier=signer, validate_closure=validate_closure)
        self.assertTrue(restored['restored']); self.recompose()
        self.assertEqual(self.runtime.jobs.get(measured['id']), measured)
        self.assertEqual(self.runtime.jobs.events(measured['id']), historical_events)
        response = request(self.http, '/jobs/' + measured['id'] + '/result', token=self.signing.token(subject='reader'))
        self.assertEqual(response.status_code, 200); self.assertEqual(response.json()['result'], measured['result'])

    def test_signed_http_rejects_caller_confidence_and_worker_budget_change(self):
        payload = self.captured()
        self.assertEqual(self.submit('assess_measured', {**payload, 'confidence': {'producer': 'pass'}}).status_code, 400)
        denied = self.submit('assess_measured', payload, subject='reader'); self.assertEqual(denied.status_code, 403)
        queued = self.submit('assess_measured', payload); self.assertEqual(queued.status_code, 202, queued.text)
        self.config['measured_small_byte_budget'] = 128*1024**2; self.save_config(); self.worker()
        failed = self.runtime.jobs.get(queued.json()['job']['id'])
        self.assertEqual(failed['state'], 'failed'); self.assertEqual(failed['error'], 'measured_binding_changed')
        self.assertEqual(self.runtime.evidence.list(self.repo), [])


if __name__ == '__main__': unittest.main()
