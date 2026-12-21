"""O28 local SQLite operator effects over existing native CLI/HTTPS fixtures.

Synthetic keys, repository and CI declaration; no remote provider, production
IdP or SLA proof. The 64-byte case proves only the explicitly configured
original-object limit, not the default HTTP limit or large-profile capacity.
An external installed-fixture loader may call load_operating_profile_suite().
"""
import base64
from contextlib import closing, contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import time
import unittest

SOURCE_ROOT = Path(__file__).resolve().parents[2]
try:
    product_spec = importlib.util.find_spec('lib.axiom_runtime.contracts')
except ModuleNotFoundError:
    product_spec = None
if product_spec is None:
    sys.path[:0] = [str(SOURCE_ROOT/'scripts'), str(SOURCE_ROOT/'services/control-center-api')]
sys.path.append(str(SOURCE_ROOT/'services/control-center-api/tests'))

import httpx
from lib.axiom_runtime import contracts
from test_runtime_api import SigningFixture, AUDIENCE
from test_runtime_jwks_tls import jwks_server

PRODUCT_ROOT = Path(contracts.__file__).resolve().parents[3]
PROFILE = 'axiom-v2.1-local-single-host/1'
PREFIX = '/api/runtime/v1'


class OperatingProfileQualificationTests(unittest.TestCase):
    product_root = PRODUCT_ROOT
    evidence_root = None

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='axiom-O28-SYNTHETIC-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.owned = []
        self.logs = []
        self.sequence = 0
        if self.evidence_root is None:
            self.output = self.root/'logs'; self.output.mkdir(mode=0o700)
        else:
            Path(self.evidence_root).mkdir(mode=0o700, parents=True, exist_ok=True)
            self.output = Path(tempfile.mkdtemp(prefix=self._testMethodName+'-', dir=self.evidence_root))
        self.addCleanup(self.close_owned)
        self.repository = {'provider': 'github', 'instance': 'https://github.com',
                           'native_id': '42', 'path': 'SYNTHETIC/operating-profile'}
        self.repository_id = contracts.repository_identity(self.repository)[0]
        self.key = base64.b64encode(bytes(range(32))).decode()
        self.canary = 'SYNTHETIC-PRIVATE-OPERATOR-CONFIG-NEVER-PROJECT'
        self.config = {'state_root': str(self.root/'state'), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': self.key, 'repositories': [self.repository],
            'private_diagnostic_canary': self.canary,
            'oidc': {'issuer': 'https://SYNTHETIC.invalid', 'audience': AUDIENCE,
                'jwks_url': 'https://SYNTHETIC.invalid/jwks',
                'grants': {'alice': {self.repository_id: ['operator']}}}}
        self.path = self.root/'runtime.json'
        self.save_config()

    def save_config(self):
        self.path.write_text(json.dumps(self.config)); self.path.chmod(0o600)

    def command(self, action, *args):
        return [sys.executable, '-B', str(self.product_root/'scripts/axiom_runtime.py'),
                action, '--config', str(self.path), *map(str, args)]

    def environment(self):
        return {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONPATH': os.pathsep.join(
            str(self.product_root/path) for path in ('scripts', 'services/control-center-api'))}

    def cli(self, action, *args):
        result = subprocess.run(self.command(action, *args), cwd=self.root, env=self.environment(),
                                capture_output=True, timeout=20)
        self.sequence += 1
        (self.output/f'{self.sequence}-{action}.stdout').write_bytes(result.stdout)
        (self.output/f'{self.sequence}-{action}.stderr').write_bytes(result.stderr)
        return result

    def start(self, action, *args):
        self.sequence += 1
        log = (self.output/f'{self.sequence}-{action}.log').open('wb'); self.logs.append(log)
        process = subprocess.Popen(self.command(action, *args), cwd=self.root, env=self.environment(),
                                   stdout=log, stderr=subprocess.STDOUT)
        self.owned.append(process)
        return process

    def close_owned(self):
        for process in self.owned:
            if process.poll() is None: process.terminate()
        for process in self.owned:
            try: process.wait(timeout=25)
            except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=5)
        for log in self.logs: log.close()
        self.assertTrue(all(process.poll() is not None for process in self.owned))

    def assert_private_diagnostic(self, raw):
        self.assertLess(len(raw), 1024)
        for private in (self.key, self.canary, str(self.path), str(self.root)):
            self.assertNotIn(private.encode(), raw)
        self.assertNotIn(b'Traceback', raw)

    def record(self, case, **facts):
        record = {'profile': PROFILE, 'case': case, 'database': 'sqlite',
            'sqlite_version': sqlite3.sqlite_version, 'platform': platform.system(),
            'architecture': platform.machine(), 'python': platform.python_version(),
            'inputs': 'synthetic', 'provider_communication_qualified': False,
            'production_approval': False, **facts}
        (self.output/'observations.json').write_text(json.dumps(record, sort_keys=True)+'\n')
        print(json.dumps(record, sort_keys=True))

    @contextmanager
    def https_profile(self):
        signing = SigningFixture()
        with jwks_server(self.root, signing) as (issuer, ca, visits):
            token = self.root/'SYNTHETIC-ci-token'; token.touch(mode=0o600)
            token.write_text('SYNTHETIC-NeverLive-configured-adapter-only')
            self.config['oidc'].update(issuer=issuer, jwks_url=issuer+'/jwks', ca_file=str(ca))
            self.config['ci_integrations'] = {self.repository_id: {'provider': 'github-actions',
                'instance': 'https://github.com', 'native_id': '42', 'path': self.repository['path'],
                'token_file': str(token)}}
            self.config['originals'] = {'quota_bytes': 8*1024**2, 'max_original_bytes': 64,
                'deployment_id': 'SYNTHETIC-O28', 'key_id': 'SYNTHETIC-runtime-key'}
            self.save_config()
            with socket.socket() as selection:
                selection.bind(('127.0.0.1', 0)); port = selection.getsockname()[1]
            api = self.start('serve', '--port', port, '--tls-cert-file', self.root/'server.pem',
                             '--tls-key-file', self.root/'server-key.pem')
            with httpx.Client(base_url='https://localhost:'+str(port),
                    verify=ssl.create_default_context(cafile=ca), trust_env=False, timeout=2) as client:
                deadline = time.monotonic()+20
                while True:
                    if api.poll() is not None: self.fail('owned native API exited before liveness')
                    try:
                        if client.get(PREFIX+'/health').status_code == 200: break
                    except httpx.HTTPError: pass
                    if time.monotonic() >= deadline: self.fail('owned native API startup deadline')
                    time.sleep(.05)
                headers = {'Authorization': 'Bearer '+signing.token(issuer=issuer)}
                yield client, headers, api, visits

    def test_private_check_config_is_not_database_health_and_db_failure_is_bounded(self):
        checked = self.cli('check-config')
        self.assertEqual(checked.returncode, 0)
        self.assertIn(b'database and service health not tested', checked.stdout)
        self.assertFalse(Path(self.config['state_root']).exists())
        self.path.chmod(0o644)
        denied = self.cli('check-config')
        self.assertEqual(denied.returncode, 2)
        self.assertIn(b'[reason=runtime_configuration_requires_private_regular_file]', denied.stderr)
        self.assert_private_diagnostic(denied.stdout+denied.stderr)
        self.path.chmod(0o600)
        state = Path(self.config['state_root']); state.mkdir(mode=0o700)
        database = state/'runtime.sqlite3'
        damaged = ('SYNTHETIC invalid SQLite '+self.canary).encode()
        database.write_bytes(damaged); database.chmod(0o600)
        still_config = self.cli('check-config')
        self.assertEqual(still_config.returncode, 0)
        self.assertIn(b'database and service health not tested', still_config.stdout)
        failed = self.cli('worker', '--once')
        self.assertEqual(failed.returncode, 2)
        self.assertIn(b'[reason=runtime_configuration_or_operation_failed]', failed.stderr)
        self.assert_private_diagnostic(failed.stdout+failed.stderr)
        self.assertEqual(database.read_bytes(), damaged)
        self.record('private-config-versus-database', check_config_valid=True, db_health_tested_by_config=False,
                    actual_worker_db_failure=True, diagnostic='runtime_configuration_or_operation_failed')

    def test_authenticated_profile_separate_cli_worker_and_liveness_during_db_service_failure(self):
        with self.https_profile() as (client, headers, api, visits):
            self.assertEqual(client.get(PREFIX+'/health').json(), {'status': 'ok', 'mode': 'runtime'})
            self.assertEqual(client.get(PREFIX+'/capabilities').status_code, 401)
            declared = client.get(PREFIX+'/capabilities', headers=headers)
            self.assertEqual(declared.status_code, 200)
            self.assertEqual(declared.json(), {'mode': 'runtime', 'service_identity': False,
                'capabilities': {'platform': platform.system(), 'mutation_adapter': False,
                                 'ci_observation_adapter': True},
                'repository_roles': {self.repository_id: ['operator']}})
            repos = client.get(PREFIX+'/repositories', headers=headers)
            self.assertEqual(repos.status_code, 200)
            self.assertEqual([row['id'] for row in repos.json()['repositories']], [self.repository_id])
            raw = b'SYNTHETIC O28 separately processed work'
            body = {'kind': 'intake_evidence', 'repository_id': self.repository_id, 'payload': {
                'content_base64': base64.b64encode(raw).decode(), 'metadata': {'origin': 'SYNTHETIC O28'}}}
            submitted = client.post(PREFIX+'/jobs', headers={**headers, 'Idempotency-Key': 'SYNTHETIC-O28-work'}, json=body)
            self.assertEqual(submitted.status_code, 202)
            identifier = submitted.json()['job']['id']
            self.assertEqual(submitted.json()['job']['state'], 'queued')
            worker = self.start('worker', '--once')
            self.assertNotEqual(worker.pid, api.pid)
            self.assertEqual(worker.wait(timeout=20), 0)
            result = client.get(PREFIX+'/jobs/'+identifier, headers=headers).json()['job']
            self.assertEqual(result['state'], 'succeeded')
            self.assertEqual(result['result']['content_digest']['value'], hashlib.sha512(raw).hexdigest())
            self.assertEqual(result['result']['verification']['provenance'], 'unverified')
            self.assertTrue(visits)
            with closing(sqlite3.connect(Path(self.config['state_root'])/'runtime.sqlite3', timeout=2)) as db, db:
                db.execute('DROP TABLE axiom_runtime_repositories')
            unavailable = client.get(PREFIX+'/repositories', headers=headers)
            self.assertEqual(unavailable.status_code, 503)
            self.assertEqual(unavailable.json(), {'detail': {'code': 'runtime_operation_unavailable'}})
            self.assert_private_diagnostic(unavailable.content)
            self.assertEqual(client.get(PREFIX+'/health').json(), {'status': 'ok', 'mode': 'runtime'})
            api.terminate(); api.wait(timeout=25)
            with self.assertRaises(httpx.TransportError): client.get(PREFIX+'/health', timeout=1)
            self.record('https-capabilities-worker-liveness', mode_observed='runtime', api_processes=1,
                        worker_processes=1, ci_adapter_declared='github-actions',
                        liveness_survived_actual_db_read_failure=True, repository_read_status=503,
                        stopped_service_refused=True, producer_provenance='unverified')

    def test_named_configured_original_object_limit_is_actual_and_staging_is_not_completion(self):
        with self.https_profile() as (client, headers, api, visits):
            self.assertEqual(self.config['originals']['max_original_bytes'], 64)
            path = PREFIX+'/repositories/'+self.repository_id+'/originals/stages'
            upload = {**headers, 'Content-Type': 'application/octet-stream', 'Idempotency-Key': 'SYNTHETIC-O28-at-limit'}
            accepted = client.post(path, headers=upload, content=b'x'*64)
            self.assertEqual(accepted.status_code, 201)
            self.assertEqual(accepted.json()['staged_facts']['size_bytes'], 64)
            self.assertEqual(accepted.json()['authority'], 'unpublished_input')
            self.assertEqual(accepted.json()['requires_job'], 'import_original')
            denied = client.post(path, headers={**upload, 'Idempotency-Key': 'SYNTHETIC-O28-over-limit'}, content=b'x'*65)
            self.assertEqual(denied.status_code, 413)
            self.assertEqual(denied.json(), {'detail': {'code': 'original_content_length_invalid'}})
            self.assert_private_diagnostic(denied.content)
            jobs = client.get(PREFIX+'/repositories/'+self.repository_id+'/jobs', headers=headers)
            self.assertEqual(jobs.status_code, 200)
            self.assertEqual(jobs.json()['jobs'], [])
            self.assertTrue(visits)
            self.record('configured-original-object-budget', configured_budget='originals.max_original_bytes',
                        configured_bytes=64, accepted_input_bytes=64, rejected_input_bytes=65,
                        quota_bytes=self.config['originals']['quota_bytes'], staged_authority='unpublished_input',
                        general_http_limit_qualified=False, throughput_sla_qualified=False)


def load_operating_profile_suite(product_root, evidence_root=None):
    """Loader binds test instances; imported product code must already be from that root."""
    selected = Path(product_root).resolve(strict=True)
    if not Path(contracts.__file__).resolve().is_relative_to(selected):
        raise ValueError('operating_fixture_product_import_mismatch')
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(OperatingProfileQualificationTests)
    for case in suite:
        case.product_root = selected
        case.evidence_root = evidence_root
    return suite


if __name__ == '__main__':
    unittest.main()
