"""Actual versioned candidate imports and retained v1 custody; all input is SYNTHETIC."""
from copy import deepcopy
from dataclasses import replace
import base64
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'tests'), str(ROOT/'tests/axiom_runtime'),
               str(ROOT/'services/control-center-api'), str(ROOT/'services/control-center-api/tests')]
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, principal_key
from lib.axiom_runtime.source_lifecycle import SourceVersion, compare_sources, import_version, validate_version
from lib.axiom_runtime.sources import DocumentSourceAdapterV2, SourceError, SourceReference, document_source_adapter
from lib.axiom_runtime import source_jobs, source_case_context
from lib.explicit_requirement_blocks_v2 import extract_explicit_requirement_blocks_v2
import test_axiom_runtime_snapshots as snapshot_fixture
import test_axiom_runtime_recovery as recovery_fixture
from test_explicit_requirement_blocks_v2 import docx, paragraph, numbering


RAW = b'[SYN-L1-REQ-001] Retain these items:\n- alpha custody\n- beta receipt\n'


class SourceBlockVersionTests(unittest.TestCase):
    def test_exact_fifteen_actual_old_code_records_reopen_with_unchanged_v1_projection(self):
        fixtures = json.loads((ROOT/'tests/fixtures/documents-v1-block-replay.json').read_text())
        self.assertEqual(len(fixtures['records']), 15)
        for item in fixtures['records']:
            with self.subTest(source=item['name']):
                version = SourceVersion(base64.b64decode(item['original_base64']), item['import_json'])
                record = validate_version(version)
                self.assertEqual(record['adapter_id'], 'documents-v1')
                self.assertEqual(version.import_json, import_version(version.source, version.original_bytes).import_json)
                self.assertFalse(record['derivation_authorized'])

    def test_v2_preserves_all_structural_fragments_and_differs_explicitly_from_v1(self):
        source = SourceReference('SYNTHETIC', 'source.md', '1', 'candidate')
        old = import_version(source, RAW)
        new = import_version(source, RAW, DocumentSourceAdapterV2())
        self.assertEqual(old.as_dict()['parsed']['requirements'][0]['statement'], 'Retain these items:')
        self.assertEqual(new.as_dict()['parsed']['requirements'][0]['statement'],
                         'Retain these items:\n- alpha custody\n- beta receipt')
        self.assertEqual(old.source_digest, new.source_digest)
        self.assertNotEqual(old.import_json, new.import_json)
        structure = json.loads(new.as_dict()['parsed']['structured_json'])
        self.assertEqual(structure['profile'], 'explicit-declaration-blocks-v2')
        self.assertEqual([s['locator'] for s in structure['requirements'][0]['segments']],
                         ['line:1', 'line:2', 'line:3'])
        self.assertEqual(validate_version(SourceVersion(RAW, new.import_json)), new.as_dict())
        changed = compare_sources(old, new)
        self.assertEqual(changed['summary']['changed'], 1)
        self.assertFalse(changed['derivation_authorized'])
        self.assertEqual(changed['after']['adapter_id'], 'documents-v2')

    def test_actual_docx_parts_and_segment_custody_survive_canonical_record_reopen(self):
        raw = docx(paragraph('[SYN-L1-REQ-001] Retain:') +
            paragraph('alpha', number=1, level=0) + paragraph('beta', number=1, level=0), nums=numbering())
        source = SourceReference('SYNTHETIC', '/never-opened/source.docx', status='candidate')
        version = import_version(source, raw, DocumentSourceAdapterV2())
        structure = json.loads(version.as_dict()['parsed']['structured_json'])
        actual = extract_explicit_requirement_blocks_v2(raw, 'docx')
        self.assertEqual(structure['source_parts'], [part.__dict__ for part in actual.source_parts])
        self.assertEqual(structure['requirements'][0]['segments'], [s.__dict__ for s in actual.requirements[0].segments])
        self.assertEqual(validate_version(SourceVersion(raw, version.import_json)), version.as_dict())

    def test_finite_dispatch_and_tampered_parts_cannot_borrow_a_valid_profile(self):
        source = SourceReference('SYNTHETIC', 'source.md', status='candidate')
        version = import_version(source, RAW, DocumentSourceAdapterV2())
        for field in ('adapter_id', 'structured_json'):
            value = version.as_dict()
            if field == 'adapter_id': value[field] = 'documents-v1'
            else:
                structure = json.loads(value['parsed'][field])
                structure['requirements'][0]['segments'][1]['locator'] = 'line:999'
                value['parsed'][field] = json.dumps(structure, sort_keys=True, separators=(',', ':'))
            from lib.axiom_runtime.crypto import canonical_bytes
            with self.subTest(field=field), self.assertRaisesRegex(SourceError, 'projection_mismatch'):
                validate_version(SourceVersion(RAW, canonical_bytes(value).decode()))
        for identity in ('os.system', 'documents-v3', None, 2):
            with self.subTest(identity=identity), self.assertRaisesRegex(SourceError, 'verification_required'):
                document_source_adapter(identity)
        with self.assertRaisesRegex(SourceError, 'format_not_supported'):
            import_version(replace(source, source_path='source.pdf'), b'SYNTHETIC', DocumentSourceAdapterV2())

    def test_new_helper_loaded_body_and_alias_drift_refuse_before_context_observation(self):
        from lib import explicit_requirement_blocks_v2 as blocks
        baseline = source_case_context._helpers(None)
        self.assertIn('scripts/lib/explicit_requirement_blocks_v2.py', baseline)
        with patch.object(blocks, 'declaration', lambda _: None):
            with self.assertRaisesRegex(RuntimeFault, 'helper_reload_required'):
                source_case_context._helpers(None)
        import types
        detached = dict(vars(blocks)); detached['MAX_SOURCE_BYTES'] = 1
        changed = types.FunctionType(blocks._markdown.__code__, detached,
                                     blocks._markdown.__name__, blocks._markdown.__defaults__)
        with patch.object(blocks, '_markdown', changed):
            with self.assertRaisesRegex(RuntimeFault, 'helper_reload_required'):
                source_case_context._helpers(None)
        class FakePart:
            def __init__(self, role, part_name, sha256):
                self.role, self.part_name, self.sha256 = role, part_name, '0'*64
        for name, value in (('hashlib', object()), ('SourcePartV2', FakePart)):
            with self.subTest(alias=name), patch.object(blocks, name, value):
                with self.assertRaisesRegex(RuntimeFault, 'helper_reload_required'):
                    source_case_context._helpers(None)
        self.assertEqual(source_case_context._helpers(None), baseline)

    def test_signed_reader_feature_is_required_in_every_job_state_and_cannot_be_substituted(self):
        from lib.axiom_runtime.snapshots import (LINEAGE_CLOSURE_PROFILE, SOURCE_BLOCK_CLOSURE_PROFILE,
            DEFAULT_CLOSURE_PROFILES, declared_closure_profiles, require_closure_features)
        from lib.axiom_runtime.backups import BackupError
        old = {'required_closure_profiles': [LINEAGE_CLOSURE_PROFILE]}
        modern = {'required_closure_profiles': list(DEFAULT_CLOSURE_PROFILES)}
        for state in ('queued', 'awaiting_approval', 'running', 'failed', 'cancelled', 'succeeded'):
            for binding in ({'payload': {'source_adapter_id': 'documents-v2'}},
                            {'payload': {}, 'result': {'source': {'adapter_id': 'documents-v2'}}}):
                job = {'kind': 'intake_source', 'state': state, **binding}
                with self.subTest(state=state, binding=binding):
                    with self.assertRaisesRegex(BackupError, 'source_blocks_closure_feature_required'):
                        require_closure_features(old, job=job)
                    require_closure_features(modern, job=job)
        require_closure_features(old, job={'kind': 'intake_source', 'payload': {}, 'state': 'queued'})
        for profiles in ([], [SOURCE_BLOCK_CLOSURE_PROFILE], [SOURCE_BLOCK_CLOSURE_PROFILE, LINEAGE_CLOSURE_PROFILE],
                         [LINEAGE_CLOSURE_PROFILE, 'unknown'], [LINEAGE_CLOSURE_PROFILE]*2):
            with self.subTest(profiles=profiles), self.assertRaisesRegex(BackupError, 'unsupported'):
                declared_closure_profiles({'required_closure_profiles': profiles})


class SourceBlockJobTests(unittest.TestCase):
    def setUp(self):
        self.fixture = snapshot_fixture.NativeSnapshotTests(methodName='runTest')
        self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.config = self.fixture.config
        issuer = 'https://identity.example'
        self.repo = self.fixture.repo_id
        self.config['oidc'] = {'issuer': issuer, 'audience': 'axiom', 'jwks_url': issuer+'/jwks',
            'grants': {'operator': {self.repo: ['operator']}, 'reviewer': {self.repo: ['reviewer']}}}
        self.actor = principal_key(issuer, 'operator'); self.reviewer = principal_key(issuer, 'reviewer')
        self.app = create_runtime(self.config)
        self.addCleanup(self.close)
        self.counter = 0

    def close(self):
        if self.app is not None: self.app.close(); self.app = None

    def payload(self, raw=RAW):
        return {'source_id': 'SYNTHETIC', 'format': 'markdown', 'source_path': 'untrusted/source.md',
                'content_base64': base64.b64encode(raw).decode()}

    def run_job(self, kind, payload, *, historical=False, actor=None):
        actor = actor or self.actor; self.counter += 1
        prepared = deepcopy(payload) if historical else self.app.prepare_submission(kind, self.repo, payload, actor=actor)
        queued = self.app.jobs.submit(kind, self.repo, prepared, actor=actor, idempotency_key='SYNTHETIC-block-'+str(self.counter))
        actual = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(actual['id'], queued['id'])
        self.assertEqual(actual['state'], 'succeeded', actual.get('error'))
        return actual

    def test_pdf_worker_distinguishes_unavailable_parser_from_refused_input(self):
        class BrokenPdf:
            @staticmethod
            def PdfReader(path, *, strict):
                raise ValueError('SYNTHETIC private parser detail')

        for module, code in ((None, 'source_pdf_parser_unavailable'),
                             (BrokenPdf, 'source_extraction_failed')):
            with self.subTest(code=code):
                payload = {**self.payload(b'SYNTHETIC PDF fixture'), 'format': 'pdf',
                           'source_path': 'untrusted/source.pdf'}
                prepared = self.app.prepare_submission('intake_source', self.repo, payload, actor=self.actor)
                self.assertEqual(prepared['source_adapter_id'], 'documents-v1')
                queued = self.app.jobs.submit('intake_source', self.repo, prepared,
                    actor=self.actor, idempotency_key='SYNTHETIC-pdf-' + code)
                with patch.dict(sys.modules, {'pypdf': module}), patch.object(self.app.evidence, 'put') as put:
                    result = self.app.jobs.run_one(self.app.handlers)
                    put.assert_not_called()
                self.assertEqual(result['id'], queued['id'])
                self.assertEqual(result['state'], 'failed')
                self.assertEqual(result['error'], code)
                self.assertIsNone(result.get('result'))
                self.assertEqual(self.app.jobs.get(result['id']), result)
                source_jobs.validate_snapshot(self.app, result)

    def test_old_queued_payload_keeps_v1_new_preparation_pins_v2_and_pdf_pins_v1(self):
        old = self.run_job('intake_source', self.payload(), historical=True)
        new = self.run_job('intake_source', self.payload())
        self.assertNotIn('source_adapter_id', old['payload'])
        self.assertEqual(old['result']['source']['adapter_id'], 'documents-v1')
        self.assertEqual(new['payload']['source_adapter_id'], 'documents-v2')
        self.assertEqual(new['result']['source']['adapter_id'], 'documents-v2')
        for job in (old, new):
            _, version, _ = source_jobs.original(self.app, self.repo, job['id'])
            self.assertEqual(version.original_bytes, RAW)
            source_jobs.validate_snapshot(self.app, job)
        pdf = {**self.payload(), 'format': 'pdf', 'source_path': 'source.pdf'}
        self.assertEqual(self.app.prepare_submission('intake_source', self.repo, pdf, actor=self.actor)['source_adapter_id'], 'documents-v1')
        with self.assertRaisesRegex(RuntimeFault, 'submission_fields_invalid'):
            self.app.prepare_submission('intake_source', self.repo,
                {**self.payload(), 'source_adapter_id': 'documents-v1'}, actor=self.actor)
        with self.assertRaisesRegex(RuntimeFault, 'caller_forbidden'):
            source_jobs.prepare(self.app, 'intake_source', self.repo,
                {**self.payload(), 'source_adapter_id': 'documents-v1'}, actor=self.actor)

    def test_mixed_old_new_originals_delta_review_and_actual_signed_fresh_restore(self):
        old = self.run_job('intake_source', self.payload(), historical=True)
        new = self.run_job('intake_source', self.payload())
        compared = self.run_job('compare_sources', {'old_source_job_id': old['id'], 'new_source_job_id': new['id']})
        self.assertEqual(compared['result']['comparison']['summary']['changed'], 1)
        reviewed = self.run_job('record_source_review', {'comparison_job_id': compared['id'],
            'comparison_digest': compared['result']['comparison']['comparison_digest'],
            'decision': 'request_changes', 'rationale': 'SYNTHETIC candidate; owner decides separately.'}, actor=self.reviewer)
        self.assertFalse(reviewed['result']['review']['derivation_authorized'])
        self.close(); packet = self.fixture.seal(); self.fixture.restore(packet)
        with create_runtime(self.fixture.target()) as restored:
            for job in (old, new, compared, reviewed):
                self.assertEqual(restored.jobs.get(job['id']), job)
                source_jobs.validate_snapshot(restored, job)
            self.assertEqual(source_jobs.original(restored, self.repo, old['id'])[1].import_json,
                             json.dumps(old['result']['source'], sort_keys=True, separators=(',', ':'), ensure_ascii=False))
            self.assertEqual(source_jobs.original(restored, self.repo, new['id'])[1].as_dict(), new['result']['source'])
            self.assertEqual(source_jobs.comparison(restored, self.repo, compared['id'])[1], compared['result']['comparison'])

    def test_resigned_source_v2_without_declared_reader_feature_refuses_before_target(self):
        from lib.axiom_runtime import snapshots
        from lib.axiom_runtime.backups import BackupError, open_snapshot, seal_snapshot
        self.run_job('intake_source', self.payload())
        self.close(); packet = self.fixture.seal()
        raw = open_snapshot(packet, self.fixture.context, encryption_key=self.fixture.backup_key, verifier=self.fixture.signer)
        old = deepcopy(self.fixture.context)
        old['required_closure_profiles'] = [snapshots.LINEAGE_CLOSURE_PROFILE]
        resigned = seal_snapshot(raw, old, encryption_key=self.fixture.backup_key,
            signer=self.fixture.signer, key_id='backup-test', private_key_path=self.fixture.private)
        target = self.fixture.target('missing-parser-feature')
        with self.assertRaisesRegex(BackupError, 'source_blocks_closure_feature_required'):
            snapshots.restore_runtime(target, resigned, expected_context=old,
                encryption_key=self.fixture.backup_key, verifier=self.fixture.signer)
        self.assertFalse(Path(target['state_root']).exists())


class SourceBlockQueueTests(unittest.TestCase):
    def test_actual_signed_queue_restores_gated_and_resumes_each_pinned_parser(self):
        f = recovery_fixture.QueueRecoveryTests(methodName='runTest')
        f.setUp(); self.addCleanup(f.doCleanups)
        payload = {'source_id': 'SYNTHETIC', 'format': 'markdown',
                   'content_base64': base64.b64encode(RAW).decode()}
        first = f.app.jobs.submit('intake_source', f.repo_id, payload, actor=f.actor, idempotency_key='old-v1')
        prepared = f.app.prepare_submission('intake_source', f.repo_id, payload, actor=f.actor)
        second = f.app.jobs.submit('intake_source', f.repo_id, prepared, actor=f.actor, idempotency_key='new-v2')
        packet = f.capture(); f.restore(packet)
        from lib.axiom_runtime.snapshots import SOURCE_BLOCK_CLOSURE_PROFILE
        self.assertIn(SOURCE_BLOCK_CLOSURE_PROFILE, f.context['required_closure_profiles'])
        with create_runtime(f.target()) as restored:
            with self.assertRaisesRegex(RuntimeFault, 'recovery_resume_required'):
                restored.jobs.run_one(restored.handlers)
        f.resume()
        with create_runtime(f.target()) as restored:
            for _ in range(2):
                result = restored.jobs.run_one(restored.handlers)
                self.assertEqual(result['state'], 'succeeded', result.get('error'))
            old, new = restored.jobs.get(first['id']), restored.jobs.get(second['id'])
            self.assertEqual(old['payload'], payload)
            self.assertEqual(old['result']['source']['adapter_id'], 'documents-v1')
            self.assertEqual(new['payload']['source_adapter_id'], 'documents-v2')
            self.assertEqual(new['result']['source']['adapter_id'], 'documents-v2')
            self.assertEqual(new['result']['source']['parsed']['requirements'][0]['statement'],
                             'Retain these items:\n- alpha custody\n- beta receipt')


if __name__ == '__main__': unittest.main()
