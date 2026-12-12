"""Actual shared scanner semantics, receipt scope, source binding and failures."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from collect_vulnerability_scan_evidence import scan_observations
from lib import evidence_trust
from lib.axiom_runtime import evidence_assurance as service, ci_artifacts, evidence
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault, digest, repository_identity

REPOSITORY = {'provider': 'gitlab', 'instance': 'https://gitlab.example', 'native_id': '42',
              'path': 'parent/group/subgroup/service'}
REVISION = 'a' * 40
AT = '2026-12-10T10:00:00Z'


def fixture(*, payload=None):
    scan = payload if payload is not None else {'scanner': {'name': 'trivy', 'version': '1.2.3'},
        'produced_at': '2026-12-10T09:00:00Z', 'artifact': 'service:tested',
        'max_severity': 'high', 'findings': [{'id': 'SYNTHETIC-CVE-1', 'severity': 'HIGH'}]}
    inputs = {'scan': {'content': json.dumps(scan).encode(), 'name': 'vulnerability-scan.json'},
              'subject': {'content': b'original selected evaluated artifact\n', 'name': 'service.tar.gz'}}
    context = {'repository': deepcopy(REPOSITORY), 'revision': REVISION, 'receipts': {},
               'acquisitions': {'scan': None, 'subject': None}}
    for index, role in enumerate(service.ROLES, 1):
        context['receipts'][role] = {'evidence_id': str(index) * 32,
            'content_digest': {'algorithm': 'sha512', 'value': hashlib.sha512(inputs[role]['content']).hexdigest()},
            'receipt_digest': str(index) * 128,
            'verification': {'content': 'sha512_verified', 'signature': 'unsigned', 'provenance': 'unverified'}}
    return inputs, context


def acquisition(*, provider='gitlab-ci', role='tested', revision=REVISION, capture='c'):
    github = provider == 'github-actions'
    return {'capture_job_id': 'job_' + capture * 32, 'capture_result_digest': 'd' * 128,
        'archive_evidence_id': 'a' * 32, 'archive_receipt_digest': 'b' * 128,
        'member': 'security/vulnerability-scan.json', 'archive_sha256': 'sha256:' + 'e' * 64,
        'ci': {'provider': provider, 'instance': 'https://ci.example', 'native_id': '997',
            'path': 'different/ci/nested/project', 'run_id': '123', 'attempt': 1,
            'revision': revision, 'state': 'completed', 'conclusion': 'success',
            'provider_status': 'completed', 'reference': 'https://ci.example/run/123',
            'attempt_semantics': 'specific_run_attempt' if github else 'current_pipeline_snapshot',
            'revision_role': role},
        'artifact': {'id': '9', 'name': 'evidence', 'job_id': None if github else '7',
            'run_id': '123', 'revision': revision, 'expired': False, 'digest': None},
        'requested_job': {'id': '7', 'name': 'build', 'status': 'completed'},
        'binding': {'run_revision': 'provider_observed',
            'artifact_job': 'unavailable' if github else 'provider_observed',
            'artifact_attempt': 'unavailable' if github else 'current_pipeline_snapshot'}}


def captured(context, **kwargs):
    context['acquisitions']['scan'] = acquisition(**kwargs)
    context['acquisitions']['subject'] = acquisition(**kwargs)
    context['acquisitions']['subject']['member'] = 'dist/service.tar.gz'
    return context


class EvidenceAssuranceTests(unittest.TestCase):
    def verify(self, inputs, context, **kwargs):
        return service.verify(inputs, context, expected_binding=service.prepare_verification(inputs, context),
                              verified_at=kwargs.pop('verified_at', AT), **kwargs)

    def checks(self, result):
        return {row['id']: row for row in result['typed_result']['trust']['checks']}

    def source_view(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        for name in service.SOURCE_FILES:
            destination = root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, destination)
        return root

    def test_real_v1_observations_original_hashes_and_declared_integrity_only(self):
        inputs, context = fixture(); original = deepcopy(inputs)
        result = self.verify(inputs, context); typed = result['typed_result']
        expected = scan_observations(json.loads(inputs['scan']['content']), Path(inputs['subject']['name']))
        expected['subject_binding']['mode'] = 'selected_receipt_pair'
        self.assertEqual(expected, typed['observations'])
        self.assertEqual('integrity_verified', result['evidence_trust'])
        for role in service.ROLES:
            self.assertEqual(hashlib.sha256(inputs[role]['content']).hexdigest(), typed['originals'][role]['sha256'])
            self.assertEqual(hashlib.sha512(inputs[role]['content']).hexdigest(), typed['originals'][role]['sha512'])
            self.assertEqual(len(inputs[role]['content']), typed['originals'][role]['size_bytes'])
        for key in ('producer_run_resolved', 'commit_matches_run', 'artifact_belongs_to_run',
                    'baseline_ref_resolved', 'replay_key_unique', 'custody_recorded', 'attestation_signature_valid'):
            self.assertEqual('not_evaluated', self.checks(result)[key]['result'])
        self.assertEqual(original, inputs)
        self.assertNotIn('evaluation', result)
        self.assertFalse(typed['full_measured_assessment'])
        for key in ('governance_acceptance', 'blocking_authorized', 'production_approval', 'risk_acceptance'):
            self.assertIs(False, result[key])

    def test_nested_gitlab_and_independent_ci_identity_are_preserved(self):
        inputs, context = fixture(); captured(context)
        result = self.verify(inputs, context); typed = result['typed_result']
        self.assertEqual(REPOSITORY['path'], typed['repository']['path'])
        self.assertEqual(repository_identity(REPOSITORY)[0], typed['repository']['id'])
        self.assertEqual('shared_acquisition', typed['observations']['subject_binding']['mode'])
        self.assertFalse(typed['observations']['subject_binding']['scanner_attested'])
        checks = self.checks(result)
        for name in ('producer_run_resolved', 'commit_matches_run', 'artifact_belongs_to_run'):
            self.assertEqual('pass', checks[name]['result'])
        self.assertEqual('integrity_verified', result['evidence_trust'])
        self.assertEqual('unverified', typed['trust']['producer_provenance'])
        self.assertEqual('current_pipeline_snapshot', typed['receipt_context']['acquisitions']['scan']['binding']['artifact_attempt'])

    def test_source_head_never_proves_tested_revision_even_when_strings_match(self):
        for source_revision in (REVISION, 'b' * 40):
            with self.subTest(source=source_revision):
                inputs, context = fixture(); captured(context, provider='github-actions', role='source', revision=source_revision)
                result = self.verify(inputs, context)
                self.assertEqual('not_evaluated', self.checks(result)['commit_matches_run']['result'])
                self.assertEqual('not_evaluated', self.checks(result)['artifact_belongs_to_run']['result'])
                self.assertEqual(source_revision, result['typed_result']['receipt_context']['acquisitions']['scan']['ci']['revision'])
                self.assertIn('scan_artifact_attempt_not_provider_verified', result['typed_result']['scope_unknowns'])
        inputs, context = fixture(); captured(context, revision='b' * 40)
        with self.assertRaisesRegex(RuntimeFault, 'assurance_tested_revision_mismatch'):
            self.verify(inputs, context)

    def test_distinct_capture_receipts_do_not_gain_shared_acquisition_or_scanner_proof(self):
        inputs, context = fixture(); captured(context)
        context['acquisitions']['subject']['capture_job_id'] = 'job_' + 'f' * 32
        result = self.verify(inputs, context)
        self.assertEqual('selected_receipt_pair', result['typed_result']['observations']['subject_binding']['mode'])
        self.assertIn('common_acquisition_not_established', result['typed_result']['scope_unknowns'])
        context['acquisitions']['subject']['capture_job_id'] = context['acquisitions']['scan']['capture_job_id']
        context['acquisitions']['subject']['capture_result_digest'] = 'f' * 128
        with self.assertRaisesRegex(RuntimeFault, 'assurance_capture_binding_mismatch'):
            self.verify(inputs, context)

    def test_optimistic_scan_and_valid_receipt_signature_never_grant_authority(self):
        inputs, context = fixture()
        raw = json.loads(inputs['scan']['content'])
        raw.update(trust={'effective_level': 'attested', 'checks': [{'id': name, 'result': 'pass'} for name in evidence_trust.CHECK_IDS]},
            effective_level='attested', scanner_attested=True, production_approval=True, approved=True)
        inputs, context = fixture(payload=raw)
        for receipt in context['receipts'].values():
            receipt['verification'].update(signature='verified', algorithm='ML-DSA-65', provenance='not_established', key_id='test-only')
        result = self.verify(inputs, context)
        self.assertEqual('integrity_verified', result['evidence_trust'])
        self.assertEqual('verified', result['typed_result']['receipt_verification']['scan']['signature'])
        self.assertEqual('not_evaluated', self.checks(result)['attestation_signature_valid']['result'])
        self.assertFalse(result['typed_result']['observations']['subject_binding']['scanner_attested'])
        self.assertFalse(result['production_approval'])

    def test_findings_severity_is_recomputed_without_changing_original(self):
        inputs, context = fixture()
        raw = json.loads(inputs['scan']['content']); raw['max_severity'] = 'low'
        inputs, context = fixture(payload=raw); original = inputs['scan']['content']
        result = self.verify(inputs, context); observations = result['typed_result']['observations']
        self.assertEqual(1, observations['finding_count'])
        self.assertEqual(('low', 'high'), (observations['declared_max_severity'], observations['observed_max_severity']))
        self.assertFalse(observations['severity_consistent'])
        self.assertIn('scan_severity_mismatch', [row['code'] for row in result['typed_result']['findings']])
        self.assertEqual(original, inputs['scan']['content'])
        self.assertEqual('integrity_verified', result['evidence_trust'])

    def test_missing_stale_future_and_fractional_timestamps_preserve_integrity(self):
        for produced, expected in [(None, 'not_evaluated'), ('invalid', 'not_evaluated'),
                ('2026-12-09T10:00:00Z', 'pass'), ('2026-12-09T09:59:59Z', 'fail'),
                ('2026-12-10T10:00:01Z', 'fail'), ('2026-12-10T10:00:00.001Z', 'fail'),
                ('2026-12-09T09:59:59.999Z', 'fail')]:
            with self.subTest(produced=produced):
                inputs, context = fixture(); raw = json.loads(inputs['scan']['content'])
                if produced is None: raw.pop('produced_at')
                else: raw['produced_at'] = produced
                inputs, context = fixture(payload=raw)
                result = self.verify(inputs, context)
                self.assertEqual(expected, self.checks(result)['freshness_evaluated']['result'])
                self.assertEqual(produced, result['typed_result']['produced_at'])
                self.assertEqual('integrity_verified', result['evidence_trust'])
                self.assertEqual('declared_unattested', result['typed_result']['produced_at_provenance'])

    def test_originals_receipts_names_and_context_are_bound_before_execution(self):
        inputs, context = fixture(); binding = service.prepare_verification(inputs, context)
        mutations = []
        changed = deepcopy(inputs); changed['subject']['content'] += b'changed'; mutations.append((changed, context))
        changed = deepcopy(inputs); changed['subject']['name'] = 'renamed.bin'; mutations.append((changed, context))
        changed = deepcopy(context); changed['receipts']['scan']['receipt_digest'] = 'f' * 128; mutations.append((inputs, changed))
        changed = deepcopy(context); changed['revision'] = 'b' * 40; mutations.append((inputs, changed))
        for changed_inputs, changed_context in mutations:
            with self.subTest(change=changed_inputs['subject']['name']), self.assertRaises(RuntimeFault):
                service.verify(changed_inputs, changed_context, expected_binding=binding, verified_at=AT)
        self.assertEqual(binding, json.loads(json.dumps(binding)))

    def test_invalid_or_ambiguous_raw_scan_fails_with_stable_codes(self):
        for raw in (b'{"scanner":"trivy","scanner":"other","findings":[]}',
                    b'{"scanner":"trivy","findings":[],"unknown":NaN}', b'[]', b'not-json',
                    b'{"scanner":"placeholder","findings":[]}', b'{"scanner":"trivy","findings":[{"id":"X","severity":"BAD"}]}'):
            inputs, context = fixture(); inputs['scan']['content'] = raw
            context['receipts']['scan']['content_digest']['value'] = hashlib.sha512(raw).hexdigest()
            with self.subTest(raw=raw), self.assertRaisesRegex(RuntimeFault, '^assurance_scan_'):
                self.verify(inputs, context)

    def test_unsafe_display_names_oversized_originals_and_bad_context_fail_closed(self):
        inputs, context = fixture()
        for name in ('../scan.json', '/private/tmp/scan.json', 'C:\\scan.json', 'https://host/file', '.', 'a\n.json'):
            changed = deepcopy(inputs); changed['scan']['name'] = name
            with self.subTest(name=name), self.assertRaisesRegex(RuntimeFault, 'assurance_display_name_invalid'):
                service.prepare_verification(changed, context)
        changed = deepcopy(inputs); changed['subject']['content'] = b'0' * (service.MAX_ORIGINAL_BYTES + 1)
        with self.assertRaisesRegex(RuntimeFault, 'assurance_original_byte_limit'):
            service.prepare_verification(changed, context)
        for field in ('revision', 'receipts', 'acquisitions'):
            changed = deepcopy(context); changed[field] = None
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeFault, 'assurance_context_invalid'):
                service.prepare_verification(inputs, changed)
        changed = deepcopy(context); changed['receipts']['scan']['content_digest'] = {'algorithm': 'sha256', 'value': 'a' * 64}
        with self.assertRaisesRegex(RuntimeFault, 'assurance_receipt_binding_mismatch'):
            service.prepare_verification(inputs, changed)

    def test_helper_file_replacement_requires_process_reload(self):
        root = self.source_view(); inputs, context = fixture()
        with patch.object(service, 'ROOT', root), patch.object(evidence_trust, 'TRUST_MODEL_PATH', root / service.MODEL):
            binding = service.prepare_verification(inputs, context)
            path = root / service.CODE_FILES[2]; path.write_bytes(path.read_bytes() + b'\n# helper changed\n')
            with self.assertRaisesRegex(RuntimeFault, 'assurance_helper_reload_required'):
                service.verify(inputs, context, expected_binding=binding, verified_at=AT)

    def test_receipt_loader_and_parent_authentication_source_updates_break_queued_binding(self):
        required = {'evidence_assurance_jobs.py', 'evidence.py', 'ci_artifacts.py', 'crypto.py',
                    'jobs.py', 'store.py', 'application.py'}
        paths = {Path(name).name: name for name in service.CODE_FILES}
        self.assertTrue(required <= paths.keys())
        for helper in sorted(required):
            root = self.source_view(); inputs, context = fixture(); name = paths[helper]
            with self.subTest(helper=helper), patch.object(service, 'ROOT', root), patch.object(evidence_trust, 'TRUST_MODEL_PATH', root / service.MODEL):
                binding = service.prepare_verification(inputs, context)
                self.assertIn(name, binding['source_files'])
                path = root / name; path.write_bytes(path.read_bytes() + b'\n# intentional next package revision\n')
                with self.assertRaisesRegex(RuntimeFault, 'assurance_helper_reload_required'):
                    service.verify(inputs, context, expected_binding=binding, verified_at=AT)
                # A comment-only package update leaves actual function bodies
                # identical. Simulate its fresh process identity: old queued
                # bindings must still fail, even after the reload requirement.
                fresh_identity = hashlib.sha256(path.read_bytes()).hexdigest()
                with patch.dict(service._LOADED_CODE, {name: fresh_identity}):
                    with self.assertRaisesRegex(RuntimeFault, 'assurance_binding_changed'):
                        service.verify(inputs, context, expected_binding=binding, verified_at=AT)

    def test_preimported_helper_bodies_and_literal_globals_match_claimed_source(self):
        raw = (ROOT / 'scripts/lib/evidence_trust.py').read_bytes()
        self.assertTrue(service._loaded_matches_source(evidence_trust, raw))
        self.assertFalse(service._loaded_matches_source(evidence_trust,
            raw.replace(b'    return level\n', b'    return "attested"\n', 1)))
        self.assertFalse(service._loaded_matches_source(evidence_trust,
            raw.replace(b'COLLECTOR_VERSION = "0.1.0"', b'COLLECTOR_VERSION = "999.0.0"', 1)))
        archive_source = (ROOT / 'scripts/lib/axiom_runtime/ci_artifacts.py').read_bytes()
        self.assertFalse(service._loaded_matches_source(ci_artifacts,
            archive_source.replace(b'MAX_ARCHIVE_BYTES = 16 * 1024 * 1024', b'MAX_ARCHIVE_BYTES = 8 * 1024 * 1024', 1)))
        evidence_source = (ROOT / 'scripts/lib/axiom_runtime/evidence.py').read_bytes()
        self.assertFalse(service._loaded_matches_source(evidence,
            evidence_source.replace(b'max_bytes: int = 16 * 1024 * 1024', b'max_bytes: int = 8 * 1024 * 1024', 1)))
        self.assertFalse(service._loaded_matches_source(evidence,
            evidence_source.replace(b'directory: bool = False', b'directory: bool = True', 1)))

    def test_model_schema_and_freshness_drift_cannot_use_prepared_binding(self):
        for name in (service.MODEL, service.SCHEMA, service.FRESHNESS):
            root = self.source_view(); inputs, context = fixture()
            with self.subTest(source=name), patch.object(service, 'ROOT', root), patch.object(evidence_trust, 'TRUST_MODEL_PATH', root / service.MODEL):
                binding = service.prepare_verification(inputs, context)
                source = root / name
                source.write_bytes(source.read_bytes() + (b'\n ' if name.endswith('.json') else b'\n# versioned change\n'))
                with self.assertRaisesRegex(RuntimeFault, 'assurance_binding_changed'):
                    service.verify(inputs, context, expected_binding=binding, verified_at=AT)

    def test_trust_model_lru_is_fresh_and_cannot_promote_beyond_profile_scope(self):
        root = self.source_view(); inputs, context = fixture()
        with patch.object(service, 'ROOT', root), patch.object(evidence_trust, 'TRUST_MODEL_PATH', root / service.MODEL):
            evidence_trust._trust_levels.cache_clear(); evidence_trust._trust_levels()
            path = root / service.MODEL; model = yaml.safe_load(path.read_text())
            model['trust_levels'][1]['required_checks'].append('baseline_ref_resolved')
            path.write_text(yaml.safe_dump(model))
            self.assertEqual('unverified', self.verify(inputs, context)['evidence_trust'])
            for row in model['trust_levels']: row['required_checks'] = []
            path.write_text(yaml.safe_dump(model))
            with self.assertRaisesRegex(RuntimeFault, 'assurance_model_scope_unsupported'):
                self.verify(inputs, context)

    def test_model_changed_during_actual_derivation_is_rejected(self):
        root = self.source_view(); inputs, context = fixture()
        original = evidence_trust.derive_effective_level
        def changed(checks):
            path = root / service.MODEL; path.write_text(path.read_text() + '\n# changed during derivation\n')
            return original(checks)
        with patch.object(service, 'ROOT', root), patch.object(evidence_trust, 'TRUST_MODEL_PATH', root / service.MODEL), patch.object(evidence_trust, 'derive_effective_level', changed):
            with self.assertRaisesRegex(RuntimeFault, 'assurance_binding_changed'):
                self.verify(inputs, context)

    def test_source_schema_external_reference_and_symlink_are_rejected(self):
        root = self.source_view(); inputs, context = fixture()
        with patch.object(service, 'ROOT', root), patch.object(evidence_trust, 'TRUST_MODEL_PATH', root / service.MODEL):
            schema = root / service.SCHEMA; schema.write_text('{"$ref":"https://invalid.example/schema.json"}')
            with self.assertRaisesRegex(RuntimeFault, 'assurance_source_invalid'):
                service.prepare_verification(inputs, context)
            schema.write_text('{"$ref":"#/$defs/missing"}')
            with self.assertRaisesRegex(RuntimeFault, 'assurance_source_invalid'):
                service.prepare_verification(inputs, context)
            schema.unlink(); schema.symlink_to(ROOT / service.SCHEMA)
            with self.assertRaisesRegex(RuntimeFault, 'assurance_source_invalid'):
                service.prepare_verification(inputs, context)

    def test_cancelled_work_confirms_cleanup_and_invalid_server_times_fail(self):
        inputs, context = fixture()
        with self.assertRaises(JobCancelled) as raised:
            service.prepare_verification(inputs, context, cancelled=lambda: True)
        self.assertTrue(raised.exception.cleanup_confirmed)
        for at in (None, '', 'not-a-time', '2026-12-10T10:00:00'):
            with self.subTest(at=at), self.assertRaisesRegex(RuntimeFault, 'assurance_verification_time_invalid'):
                self.verify(inputs, context, verified_at=at)
        calls = 0
        def cancelled():
            nonlocal calls
            calls += 1
            return calls > len(service.SOURCE_FILES) + 2
        with self.assertRaises(JobCancelled) as raised:
            service.verify(inputs, context, verified_at=AT, cancelled=cancelled)
        self.assertTrue(raised.exception.cleanup_confirmed)


if __name__ == '__main__': unittest.main()
