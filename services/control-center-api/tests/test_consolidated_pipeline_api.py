"""Actual TLS/custody/native parent -> consolidated HTTP/CLI worker -> fresh restore.

All provider content, identities and staging observations here are synthetic.
Transport, actual adapters, native parent resolution, storage and workers are real.
These tests do not attest a live ha-CPsWMS target or human staging approval.
"""
from copy import deepcopy
from datetime import datetime, timezone
import os
from pathlib import Path
import unittest

import test_measured_pipeline_api as measured_api
import test_axiom_runtime_consolidated_assurance as staging_fixture
import test_axiom_runtime_consolidated_jobs as staging_wire
from test_runtime_api import SigningFixture, request
from lib.axiom_runtime import consolidated_assurance, streaming_snapshots
from lib.axiom_runtime.snapshot_closure import validate_closure
from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey

ROOT = Path(__file__).resolve().parents[3]


class ConsolidatedPipelineAPITests(unittest.TestCase):
    # Reuse actual transport/process fixture mechanics, without inheriting and
    # re-running the predecessor's separate measured-only test methods.
    setUp = measured_api.MeasuredPipelineAPITests.setUp
    close_server = measured_api.MeasuredPipelineAPITests.close_server
    save_config = measured_api.MeasuredPipelineAPITests.save_config
    recompose = measured_api.MeasuredPipelineAPITests.recompose
    submit = measured_api.MeasuredPipelineAPITests.submit
    worker = measured_api.MeasuredPipelineAPITests.worker
    complete = measured_api.MeasuredPipelineAPITests.complete
    captured = measured_api.MeasuredPipelineAPITests.captured

    @classmethod
    def setUpClass(cls):
        cls.signing = SigningFixture()

    def captured_staging(self, measured):
        parent = measured['result']['assessment']['measured_result']
        raw = staging_fixture.original_bytes(parent, verified_at=datetime.now(timezone.utc).isoformat())
        self.wire = staging_wire.SourceWire(self.wire, raw)
        references = {}
        for name in sorted(consolidated_assurance.STAGING_ROLES):
            capture = self.complete('capture_scm_source', {'commit': 'b' * 40, 'path': self.wire.prefix + name})
            references[name] = capture['result']['original_reference']
        compose = self.complete('capture_scm_source', {'commit': 'a' * 40, 'path': 'deployment/staging/compose.yml'})
        return {'profile': consolidated_assurance.PROFILE, 'measured_job_id': measured['id'],
                'staging_originals': references, 'compose_original': compose['result']['original_reference']}

    def restore_complete(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        self.runtime.close()
        key = MLDSA65PrivateKey.generate()
        private = self.folder / 'consolidated-backup-private.pem'
        public = self.folder / 'consolidated-backup-public.pem'
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                             serialization.NoEncryption())); private.chmod(0o600)
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                       serialization.PublicFormat.SubjectPublicKeyInfo))
        signer = CryptographySigner(KeyRegistry({'consolidated-test': TrustKey('consolidated-test', public,
            '2020-01-01T00:00:00Z', '2100-01-01T00:00:00Z')}))
        backup_key = os.urandom(32)
        path = self.folder / 'complete-consolidated.axs'
        context = streaming_snapshots.snapshot_context(self.config, deployment_id='measured-tls-test',
            runtime_revision='a' * 40, snapshot_id='complete-consolidated', signing_key_id='consolidated-test')
        streaming_snapshots.backup_runtime(self.config, path, deployment_id='measured-tls-test',
            runtime_revision='a' * 40, snapshot_id='complete-consolidated', encryption_key=backup_key,
            signer=signer, key_id='consolidated-test', private_key_path=private, validate_closure=validate_closure)
        self.config['state_root'] = str(self.folder / 'fresh-consolidated'); self.save_config()
        result = streaming_snapshots.restore_runtime(self.config, path, expected_context=context,
            encryption_key=backup_key, verifier=signer, validate_closure=validate_closure)
        self.assertTrue(result['restored']); self.recompose()

    def test_signed_http_full105_parent_actual14_scm_originals_consolidated_and_fresh_signed_restore(self):
        measured = self.complete('assess_measured', self.captured())
        saved_parent = deepcopy(measured)
        parent_events = self.runtime.jobs.events(measured['id'])
        payload = self.captured_staging(measured)
        job = self.complete('assess_consolidated', payload)
        result = job['result']['assessment']['consolidated_result']
        self.assertEqual(self.runtime.jobs.get(measured['id']), saved_parent)
        self.assertEqual(self.runtime.jobs.events(measured['id']), parent_events)
        self.assertEqual(result['measured_result'], saved_parent['result']['assessment']['measured_result'])
        self.assertEqual(result['coverage']['technical_controls'], 16)
        self.assertEqual(result['coverage']['assurance_rows'], 16)
        self.assertEqual(result['coverage']['staging_original_count'], 13)
        self.assertEqual(result['coverage']['compose_original_count'], 1)
        self.assertEqual(len(result['control_assurance']['controls']), 16)
        self.assertEqual(result['measured_result']['coverage']['original_count'], 105)
        self.assertGreater(result['measured_result']['originals']['image-query-api/image.tar']['size_bytes'], 16 * 1024**2)
        rows = {row['control_id']: row for row in result['technical_consolidation']['controls']}
        self.assertEqual(rows['DSCB-L1-REQ-013']['assessment'], 'measured')
        self.assertEqual(rows['DSCB-L1-REQ-014']['assessment'], 'measured')
        self.assertEqual(rows['DSCB-L1-REQ-016']['assessment'], 'partial')
        self.assertEqual(result['confidence']['qualification'], 'technical_candidate')
        self.assertIn('build_config_to_runtime_transport_equivalence', result['scope_unknowns'])
        for flag in ('governance_acceptance', 'production_approval', 'risk_acceptance', 'blocking_authorized', 'official_compliance_result'):
            self.assertIs(result[flag], False)
        events = self.runtime.jobs.events(job['id'])
        self.restore_complete()
        self.assertEqual(self.runtime.jobs.get(job['id']), job)
        self.assertEqual(self.runtime.jobs.events(job['id']), events)
        self.assertEqual(self.runtime.jobs.get(measured['id']), saved_parent)
        self.assertEqual(self.runtime.jobs.events(measured['id']), parent_events)
        response = request(self.http, '/jobs/' + job['id'] + '/result', token=self.signing.token(subject='reader'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['result'], job['result'])
        self.assertNotIn(self.wire.token, response.text)

    def test_signed_http_rejects_caller_authority_and_reader_then_worker_rejects_budget_drift(self):
        measured = self.complete('assess_measured', self.captured())
        payload = self.captured_staging(measured)
        before = self.runtime.evidence.list(self.repo)
        for field, value in (('confidence', {'producer': 'pass'}), ('verified_at', '2026-09-19T08:06:52Z'),
                             ('actor', 'declared-reviewer'), ('context', {})):
            response = self.submit('assess_consolidated', {**payload, field: value})
            self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(self.submit('assess_consolidated', payload, subject='reader').status_code, 403)
        queued = self.submit('assess_consolidated', payload)
        self.assertEqual(queued.status_code, 202, queued.text)
        self.config['measured_small_byte_budget'] = 128 * 1024**2; self.save_config(); self.worker()
        failed = self.runtime.jobs.get(queued.json()['job']['id'])
        self.assertEqual(failed['state'], 'failed')
        self.assertEqual(failed['error'], 'consolidated_binding_changed')
        self.assertEqual(self.runtime.evidence.list(self.repo), before)
        self.assertEqual(self.runtime.jobs.get(measured['id']), measured)


if __name__ == '__main__':
    unittest.main()
