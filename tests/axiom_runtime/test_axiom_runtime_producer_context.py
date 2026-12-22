"""SYNTHETIC independent producer resource; actual Ed25519 signatures, no mocks.

This qualifies only the pure private verifier. Runtime capture/authority loader,
jobs, publication/history and authentic target resources are separate contracts.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import base64
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from lib.axiom_runtime import producer_context as port
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault

CAPTURED = '2026-12-13T10:00:00Z'
VERIFIED = '2026-12-13T10:01:00Z'
ISSUED = '2026-12-13T09:59:00Z'


class ProducerContextTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.subject = b'{"fixture":"SYNTHETIC captured subject; not production evidence"}'
        body = io.BytesIO()
        with zipfile.ZipFile(body, 'w') as archive:
            archive.writestr('vulnerabilities.json', self.subject)
        self.archive = body.getvalue()
        self.context = port.ResolvedContext(
            repository_id='repo_' + 'a' * 128,
            scm_provider='github', scm_instance='https://github.com',
            native_repository_id='42', repository_path='SYNTHETIC/producer',
            ci_provider='github-actions', ci_instance='https://github.com',
            workflow_id='.github/workflows/SYNTHETIC.yml', run_id='100', run_attempt=2,
            attempt_semantics='specific_run_attempt', observed_job_ids=('101', '102'),
            artifact_job_id='101', provider_tested_revision='b' * 40,
            source_revision='a' * 40, tested_revision='b' * 40, checkout_kind='git_merge_commit',
            artifact_id='103', artifact_name='SYNTHETIC-subject-artifact',
            artifact_sha256=hashlib.sha256(self.archive).hexdigest(),
            subjects=(port.SubjectBinding('vulnerability_scan_report', 'vulnerability_scan_report',
                                         hashlib.sha256(self.subject).hexdigest()),),
            assertion_role='scan_execution', captured_at=CAPTURED,
            context_reference='axiom-original-stream-v1:' + 'c' * 32,
            subject_reference='axiom-original-stream-v1:' + 'd' * 32,
            binding_sha512='e' * 128)
        public = self.key.public_key().public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        self.resource = {'profile': port.AUTHORITY_PROFILE, 'roots': [{
            'issuer': 'SYNTHETIC-independent-producer', 'key_id': 'synthetic-key',
            'algorithm': 'ed25519', 'public_key_pem': public, 'status': 'active',
            'valid_from': '2026-01-01T00:00:00Z', 'valid_until': '2027-01-01T00:00:00Z',
            'scopes': [{'scm_provider': 'github', 'scm_instance': 'https://github.com',
                'native_repository_id': '42', 'repository_path': 'SYNTHETIC/producer',
                'ci_provider': 'github-actions', 'ci_instance': 'https://github.com',
                'workflow_ids': ['.github/workflows/SYNTHETIC.yml'],
                'assertion_roles': ['scan_execution', 'sbom_execution', 'build_execution'],
                'subject_roles': list(port.ROLE_MEMBERS)}]}]}

    def authority(self, value=None, *, captured_at=VERIFIED):
        raw = json.dumps(self.resource if value is None else value).encode()
        return port.AuthoritySnapshot('SYNTHETIC-configured-authority:' + hashlib.sha512(raw).hexdigest(),
            hashlib.sha512(raw).hexdigest(), raw, captured_at)

    def envelope(self, context=None):
        c = context or self.context
        return {'profile': port.PROFILE, 'algorithm': 'ed25519', 'statement': {
            'issuer': 'SYNTHETIC-independent-producer', 'key_id': 'synthetic-key', 'issued_at': ISSUED,
            'repository': {'provider': c.scm_provider, 'instance': c.scm_instance,
                           'native_id': c.native_repository_id, 'path': c.repository_path},
            'ci': {'provider': c.ci_provider, 'instance': c.ci_instance, 'workflow_id': c.workflow_id,
                   'run_id': c.run_id, 'job_id': '101', 'attempt': c.run_attempt,
                   'attempt_semantics': c.attempt_semantics},
            'source_revision': c.source_revision,
            'tested_checkout': {'commit': c.tested_revision, 'kind': c.checkout_kind},
            'artifact': {'id': c.artifact_id, 'name': c.artifact_name, 'sha256': c.artifact_sha256},
            'assertion_role': c.assertion_role,
            'subjects': [{'role': s.role, 'subject_id': s.subject_id, 'sha256': s.sha256, 'service': s.service}
                         for s in c.subjects]}}

    def signed(self, value=None):
        value = deepcopy(self.envelope() if value is None else value)
        value['signature'] = base64.b64encode(self.key.sign(port.signing_bytes(value))).decode()
        return json.dumps(value).encode()

    def verify(self, raw=None, context=None, authority=True):
        return port.verify(self.signed() if raw is None else raw,
            context=context or self.context,
            authority=self.authority() if authority is True else authority, evaluated_at=VERIFIED)

    def test_real_signature_and_separate_outer_archive_identity_preserve_source_tested_distinction(self):
        raw = self.signed(); record = self.verify(raw)
        self.assertTrue(record.admissible)
        self.assertEqual(record.tested_revision_basis, 'provider_observed')
        self.assertEqual(record.artifact_job_association, 'provider_observed')
        self.assertEqual(record.context.source_revision, 'a' * 40)
        self.assertEqual(record.context.tested_revision, 'b' * 40)
        self.assertFalse(record.signing_time_authenticated)
        self.assertNotEqual(hashlib.sha256(raw).hexdigest(), self.context.artifact_sha256)
        self.assertTrue(port.evaluate_current_policy(record, authority=self.authority(), evaluated_at=VERIFIED).eligible)
        # A legacy signature over statement alone must not verify in this domain.
        old = self.envelope()
        old['signature'] = base64.b64encode(self.key.sign(json.dumps(old['statement'], sort_keys=True,
            separators=(',', ':'), ensure_ascii=False).encode())).decode()
        self.assertFalse(self.verify(json.dumps(old).encode()).admissible)

    def test_all_eighteen_finite_subject_combinations_have_genuine_positive_signatures(self):
        for kind, (assertion, member) in port.ROLE_MEMBERS.items():
            for service in (None, *port.SERVICES):
                with self.subTest(kind=kind, service=service):
                    identifier = kind if service is None else service.replace('-', '_') + '_' + member.replace('.', '_')
                    context = replace(self.context, assertion_role=assertion,
                        subjects=(port.SubjectBinding(kind, identifier, hashlib.sha256(self.subject).hexdigest(), service),))
                    self.assertTrue(self.verify(self.signed(self.envelope(context)), context).admissible)

    def test_audit_has_no_implicit_authority_from_image_or_sbom_scopes(self):
        for kind in port.AUDIT_MEMBERS:
            binding = port.SubjectBinding(kind, kind, hashlib.sha256(self.subject).hexdigest(), None)
            context = replace(self.context, artifact_name='l1-source', assertion_role='scan_execution', subjects=(binding,))
            raw = self.signed(self.envelope(context))
            self.assertFalse(self.verify(raw, context).admissible)
            resource = deepcopy(self.resource)
            resource['roots'][0]['scopes'][0]['subject_roles'].append(kind)
            self.assertTrue(self.verify(raw, context, self.authority(resource)).admissible)
            for wrong in (replace(context, artifact_name='l1-other'),
                          replace(context, subjects=(replace(binding, service='query-api'),))):
                with self.assertRaisesRegex(RuntimeFault, 'subject_invalid'):
                    self.verify(raw, wrong)

    def test_unknown_provider_association_uses_authorized_signed_assertion_and_actual_job_inventory(self):
        context = replace(self.context, artifact_job_id=None, provider_tested_revision=None)
        record = self.verify(context=context)
        self.assertTrue(record.admissible)
        self.assertEqual(record.artifact_job_association, 'signed_scoped_assertion')
        self.assertEqual(record.tested_revision_basis, 'signed_scoped_assertion')
        for changed in (replace(context, observed_job_ids=('102',)),
                        replace(context, artifact_job_id='102'),
                        replace(context, provider_tested_revision='a' * 40)):
            self.assertFalse(self.verify(context=changed).admissible)

    def test_resigned_foreign_context_and_subject_fields_never_inherit_authority(self):
        paths = [('repository', 'provider'), ('repository', 'instance'), ('repository', 'native_id'),
                 ('repository', 'path'), ('ci', 'provider'), ('ci', 'instance'), ('ci', 'workflow_id'),
                 ('ci', 'run_id'), ('ci', 'job_id'), ('artifact', 'id'), ('artifact', 'name'),
                 ('artifact', 'sha256'), ('tested_checkout', 'commit'), ('tested_checkout', 'kind')]
        for group, field in paths:
            with self.subTest(group=group, field=field):
                value = self.envelope(); old = value['statement'][group][field]
                value['statement'][group][field] = ('f' * len(old) if field in ('sha256', 'commit') else
                    'git_commit' if field == 'kind' else 'SYNTHETIC-foreign')
                self.assertFalse(self.verify(self.signed(value)).admissible)
        for field in ('source_revision', 'assertion_role'):
            value = self.envelope(); value['statement'][field] = 'f' * 40 if field == 'source_revision' else 'build_execution'
            self.assertFalse(self.verify(self.signed(value)).admissible)
        value = self.envelope(); value['statement']['ci']['attempt'] = 3
        self.assertFalse(self.verify(self.signed(value)).admissible)
        value = self.envelope(); value['statement']['subjects'][0]['sha256'] = 'f' * 64
        self.assertFalse(self.verify(self.signed(value)).admissible)

    def test_missing_revoked_expired_future_wrong_scope_and_signature_are_not_admitted(self):
        missing = self.verify(authority=None)
        self.assertFalse(missing.admissible)
        self.assertIn('not_evaluated', [x.result for x in missing.checks])
        # Obtaining current policy later cannot retroactively admit missing proof.
        self.assertFalse(port.evaluate_current_policy(missing, authority=self.authority(), evaluated_at=VERIFIED).eligible)
        for field, value in [('status', 'revoked'), ('valid_until', '2026-12-12T00:00:00Z'),
                             ('valid_from', '2026-12-14T00:00:00Z'), ('issuer', 'SYNTHETIC-other'),
                             ('key_id', 'synthetic-other')]:
            with self.subTest(root_field=field):
                resource = deepcopy(self.resource); resource['roots'][0][field] = value
                self.assertFalse(self.verify(authority=self.authority(resource)).admissible)
        for field, value in [('workflow_ids', ['SYNTHETIC-other']), ('assertion_roles', ['build_execution']),
                             ('subject_roles', ['evaluated_artifact']), ('repository_path', 'SYNTHETIC/other')]:
            with self.subTest(scope_field=field):
                resource = deepcopy(self.resource); resource['roots'][0]['scopes'][0][field] = value
                self.assertFalse(self.verify(authority=self.authority(resource)).admissible)
        value = self.envelope(); value['signature'] = base64.b64encode(bytes(64)).decode()
        self.assertFalse(self.verify(json.dumps(value).encode()).admissible)

    def test_current_key_replacement_and_revocation_never_rewrite_historical_record(self):
        record = self.verify(); saved = port.to_dict(record)
        restored = port.verification_from_dict(saved)
        self.assertEqual(restored, record)
        resource = deepcopy(self.resource)
        replacement = Ed25519PrivateKey.generate().public_key().public_bytes(serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        resource['roots'][0]['public_key_pem'] = replacement
        current = port.evaluate_current_policy(restored, authority=self.authority(resource), evaluated_at=VERIFIED)
        self.assertFalse(current.eligible)
        self.assertEqual(next(c.result for c in current.checks if c.id == 'same_verified_public_key'), 'fail')
        resource['roots'][0]['status'] = 'revoked'
        self.assertFalse(port.evaluate_current_policy(restored, authority=self.authority(resource), evaluated_at=VERIFIED).eligible)
        self.assertEqual(port.to_dict(restored), saved)

    def test_signed_time_is_not_independent_time_and_cannot_activate_future_root(self):
        for issued in ('2026-12-14T00:00:00Z',):
            value = self.envelope(); value['statement']['issued_at'] = issued
            self.assertFalse(self.verify(self.signed(value)).admissible)
        self.assertFalse(self.verify(context=replace(self.context, captured_at='2026-12-14T00:00:00Z')).admissible)
        self.assertFalse(self.verify(authority=self.authority(captured_at='2026-12-14T00:00:00Z')).admissible)
        record = self.verify()
        self.assertFalse(port.evaluate_current_policy(record, authority=self.authority(captured_at=CAPTURED),
                                                       evaluated_at=CAPTURED).eligible)
        resource = deepcopy(self.resource); resource['roots'][0]['valid_from'] = '2026-12-14T00:00:00Z'
        for issued in ('2020-01-01T00:00:00Z', '2026-12-13T09:59:00Z'):
            value = self.envelope(); value['statement']['issued_at'] = issued
            self.assertFalse(self.verify(self.signed(value), authority=self.authority(resource)).admissible)

    def test_strict_missing_duplicate_extra_nonfinite_oversized_and_ambiguous_inputs_refuse(self):
        raw = self.signed()
        for bad in (raw.replace(b'{', b'{"profile":"duplicate",', 1), b'NaN', b'[' * 32 + b'0' + b']' * 32,
                    b'x' * (port.MAX_BYTES + 1)):
            with self.assertRaises(RuntimeFault): self.verify(bad)
        value = json.loads(raw); value['unsigned_context'] = self.envelope()['statement']
        with self.assertRaises(RuntimeFault): self.verify(json.dumps(value).encode())
        value = json.loads(raw); del value['statement']['issuer']
        with self.assertRaises(RuntimeFault): self.verify(json.dumps(value).encode())
        resource = deepcopy(self.resource); resource['roots'].append(deepcopy(resource['roots'][0]))
        with self.assertRaisesRegex(RuntimeFault, 'authority_ambiguous'): self.verify(authority=self.authority(resource))
        authority = self.authority()
        with self.assertRaisesRegex(RuntimeFault, 'digest_mismatch'):
            self.verify(authority=replace(authority, raw=authority.raw + b' '))

    def test_frozen_records_roundtrip_and_detached_projection_reject_changed_record(self):
        record = self.verify(); value = port.to_dict(record)
        with self.assertRaises(FrozenInstanceError): record.admissible = False
        value['context']['repository_path'] = 'SYNTHETIC/changed'
        self.assertEqual(record.context.repository_path, 'SYNTHETIC/producer')
        with self.assertRaises(RuntimeFault): port.verification_from_dict(value)
        value = port.to_dict(record); value['extra'] = True
        with self.assertRaises(RuntimeFault): port.verification_from_dict(value)
        self.assertEqual(port.verification_from_dict(port.to_dict(record)), record)

    def test_parallel_verification_is_deterministic_and_does_not_cache_changed_authority(self):
        raw = self.signed(); authority = self.authority()
        with ThreadPoolExecutor(max_workers=4) as pool:
            records = list(pool.map(lambda _: port.verify(raw, context=self.context,
                authority=authority, evaluated_at=VERIFIED), range(12)))
        self.assertEqual(len({r.record_digest for r in records}), 1)
        resource = deepcopy(self.resource); resource['roots'][0]['status'] = 'revoked'
        self.assertFalse(self.verify(raw, authority=self.authority(resource)).admissible)
        self.assertTrue(records[0].admissible)

    def test_cancellation_has_no_storage_or_authority_side_effect(self):
        with self.assertRaises(JobCancelled):
            port.verify(self.signed(), context=self.context, authority=self.authority(),
                        evaluated_at=VERIFIED, check=lambda: True)
        self.assertTrue(self.verify().admissible)

    def test_malformed_private_port_types_refuse_without_coercion_or_untyped_exception(self):
        for jobs in (["101"], ({'id': '101'},), (True,), ('101', '101')):
            with self.subTest(jobs=jobs):
                with self.assertRaises(RuntimeFault):
                    self.verify(context=replace(self.context, observed_job_ids=jobs))
        record = self.verify()
        for change in ('context_pairs', 'job_string', 'subject_mapping'):
            value = port.to_dict(record)
            if change == 'context_pairs': value['context'] = list(value['context'].items())
            elif change == 'job_string': value['context']['observed_job_ids'] = '101'
            else: value['context']['subjects'] = {'subject': value['context']['subjects'][0]}
            with self.subTest(change=change), self.assertRaises(RuntimeFault):
                port.verification_from_dict(value)

    def test_unknown_issuer_cannot_publish_malformed_authority_capture_time(self):
        resource = deepcopy(self.resource); resource['roots'][0]['issuer'] = 'SYNTHETIC-other'
        with self.assertRaisesRegex(RuntimeFault, 'time_invalid'):
            self.verify(authority=self.authority(resource, captured_at='invalid-capture-time'))
