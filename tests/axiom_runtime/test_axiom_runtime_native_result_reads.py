"""Real durable report parents; read-only view is not new raw-custody proof."""
from contextlib import ExitStack
from copy import deepcopy
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_axiom_runtime_domain_report_jobs as general
import test_axiom_runtime_native_report_jobs as ha
from lib.axiom_runtime import native_result_reads as reader, native_report_jobs as reports
from lib.axiom_runtime import native_reports, domain_reports, assessments
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json, digest
from lib.native_result_view import validate

OPA = Path(os.environ.get('AXIOM_RUNTIME_TEST_OPA', str(ROOT / '.venv-validation/bin/opa')))


@unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class NativeResultReadTests(unittest.TestCase):
    def fixture(self, kind='general'):
        f = general.GeneralReportFixture() if kind == 'general' else ha.NativeReportFixture()
        f.setUp(); self.addCleanup(f.doCleanups); return f

    def assert_saved(self, f, parent, report):
        before = {row['id']: (deepcopy(row), f.app.jobs.events(row['id'])) for row in f.app.jobs.list_jobs(f.repo)}
        dto = reader.read(f.app, report); validate(dto)
        saved = base64.b64decode(next(row['content_base64'] for row in report['result']['plan']['files'] if row['path'].endswith('/assessment.json')))
        self.assertEqual(saved, (canonical_json(dto['recorded_projection']) + '\n').encode())
        self.assertEqual(hashlib.sha512(saved).hexdigest(), dto['projection_sha512'])
        self.assertEqual(dto['report_result_digest'], digest(report['result']))
        self.assertEqual(dto['report_recorded_at'], report['updated_at']); self.assertEqual(dto['parent_job_id'], parent['id'])
        self.assertEqual(dto['repository_id'], f.repo); self.assertFalse(dto['official_latest'])
        self.assertEqual(dto['history_completeness'], 'not_established'); self.assertEqual(dto['replay_admission'], 'not_performed')
        self.assertEqual(before, {row['id']: (row, f.app.jobs.events(row['id'])) for row in f.app.jobs.list_jobs(f.repo)})
        return dto

    def test_actual_four_general_profiles_retain_all_decisions_gates_and_private_boundary(self):
        f = self.fixture()
        for domain in ('devsecops', 'architecture'):
            for profile in ('released-l1', 'repository-model'):
                with self.subTest(domain=domain, profile=profile):
                    parent = f.create_parent(domain, profile, findings=True); report = f.prepare_report(parent)
                    dto = self.assert_saved(f, parent, report); public = dto['recorded_projection']
                    if domain == 'devsecops':
                        self.assertEqual({row['control_id']: row['status'] for row in public['controls']},
                            {row['control_id']: row['status'] for row in parent['result']['evaluation']['controls']})
                        self.assertEqual(len(public['controls']), 16 if profile == 'released-l1' else 46)
                    else:
                        self.assertEqual(len(public['gates']), 4); self.assertTrue(any(row['remediation_ids'] for row in public['gates']))
                        self.assertTrue(all(row['status'] == 'not_individually_assessed' for row in public['requirements']))
                    for private in ('deny_messages', 'capture_job_id', 'content_base64', 'description', 'SYNTHETIC-CI-TOKEN'):
                        self.assertNotIn(private, canonical_json(dto))

    def test_actual_measured94_and_consolidated105_keep_full16_plus16_without_image_rehash(self):
        for kind, full in (('assess_measured', False), ('assess_consolidated', True)):
            with self.subTest(kind=kind):
                f = self.fixture('ha'); parent = f.create_parent(kind, full=full); report = f.prepare_report(parent)
                with patch.object(f.app.originals, 'verify_closure', side_effect=AssertionError('upstream original rehash')), \
                        patch.object(f.app.originals, 'open_verified', side_effect=AssertionError('upstream image opened')):
                    dto = self.assert_saved(f, parent, report)
                public = dto['recorded_projection']; self.assertEqual(len(public['technical']), 16); self.assertEqual(len(public['assurance']), 16)
                self.assertEqual(public['coverage']['measured_original_count'], 105 if full else 94)

    def test_historical_read_survives_revoked_mutation_policy_model_renderer_drift_and_same_id_rename(self):
        f = self.fixture(); parent, _ = f.create_ci_parent('architecture', 'repository-model', findings=True)
        report = f.prepare_report(parent); expected = reader.read(f.app, report)
        f.app.jobs.register_repository({**f.repository, 'path': 'team/renamed-native-service'})
        f.config['oidc']['grants'].clear(); f.app.providers.config[f.repo]['candidate_prefix'] = 'changed/'
        with ExitStack() as stack:
            for module, name in ((domain_reports, '_catalog'), (domain_reports, 'render'), (domain_reports, 'validate'),
                    (native_reports, 'render'), (native_reports, 'source_binding'), (assessments, 'assess')):
                stack.enter_context(patch.object(module, name, side_effect=AssertionError('current interpretation used')))
            stack.enter_context(patch.object(f.app, 'authorize', side_effect=AssertionError('mutation grant needed')))
            stack.enter_context(patch.object(f.app.providers, 'prepare', side_effect=AssertionError('provider contacted')))
            stack.enter_context(patch.object(f.app.evidence, 'get', side_effect=AssertionError('upstream raw rehash')))
            self.assertEqual(reader.read(f.app, report), expected)
        with self.assertRaises(RuntimeFault): reports.validate_apply(f.app, report)

    def test_nonreport_legacy_pending_and_changed_callers_never_fallback_or_supply_metadata(self):
        f = self.fixture(); parent = f.create_parent(); report = f.prepare_report(parent)
        legacy = f.run_job('prepare_proposal', {'evaluation_job_id': parent['id'], 'description': 'Legacy candidate'})
        pending = f.enqueue('prepare_proposal', {'evaluation_job_id': parent['id'], 'export_profile': domain_reports.PROFILE})
        for value in (parent, legacy, pending, {**report, 'state': 'failed'}):
            with self.subTest(kind=value['kind'], state=value['state']), self.assertRaises(RuntimeFault) as caught: reader.read(f.app, value)
            self.assertEqual(caught.exception.status, 409)
        supplied = deepcopy(report); supplied['updated_at'] = '2099-01-01T00:00:00Z'
        self.assertEqual(reader.read(f.app, supplied)['report_recorded_at'], report['updated_at'])
        for field in ('payload', 'result'):
            damaged = deepcopy(report); damaged[field].pop('export_profile' if field == 'payload' else 'native_export')
            with self.subTest(field=field), self.assertRaises(RuntimeFault): reader.read(f.app, damaged)
        foreign = deepcopy(report); foreign['repository_id'] = 'repo_' + '0' * 128
        with self.assertRaises(RuntimeFault): reader.read(f.app, foreign)

    def test_actual_private_cipher_missing_receipt_and_parent_mutation_fail(self):
        f = self.fixture(); parent = f.create_parent(); report = f.prepare_report(parent)
        reference = report['result']['native_export']['artifacts']['report.md']['reference']
        receipt = f.app.originals.get_receipt(f.repo, reference['id'])
        # Real ciphertext corruption; the reader still authenticates derived bytes.
        path = f.app.originals.root / 'objects' / (receipt['object_id'] + '.blob')
        raw = path.read_bytes(); path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        with self.assertRaises(RuntimeFault): reader.read(f.app, report)
        path.write_bytes(raw)
        input_id = parent['payload']['evidence_id']
        receipt_path = f.app.evidence.root / 'receipts' / f.app.evidence._repo(f.repo) / (input_id + '.receipt')
        withheld = f.folder / 'withheld-input.receipt'
        receipt_path.rename(withheld)
        try:
            with self.assertRaises(RuntimeFault): reader.read(f.app, report)
        finally:
            withheld.rename(receipt_path)
        self.assert_saved(f, parent, report)
        get = f.app.jobs.get
        def changed(identifier):
            value = get(identifier)
            if identifier == parent['id']: value = deepcopy(value); value['result']['evaluation']['summary']['pass'] += 1
            return value
        with patch.object(f.app.jobs, 'get', side_effect=changed), self.assertRaises(RuntimeFault): reader.read(f.app, report)

    def test_public_manifest_corruption_and_wrong_instance_refused_after_real_report(self):
        f = self.fixture(); parent = f.create_parent(); report = f.prepare_report(parent)
        get = f.app.jobs.get
        for mutation in ('public_bytes', 'private_manifest', 'parent_digest'):
            damaged = deepcopy(report)
            if mutation == 'public_bytes': damaged['result']['plan']['files'][0]['content_base64'] = base64.b64encode(b'{}\n').decode()
            elif mutation == 'private_manifest': damaged['result']['native_export']['artifacts']['assessment.json']['receipt_digest'] = '0' * 128
            else: damaged['result']['native_export']['parent']['result_digest'] = '0' * 128
            with self.subTest(mutation=mutation), patch.object(f.app.jobs, 'get', side_effect=lambda i: deepcopy(damaged) if i == report['id'] else get(i)), self.assertRaises(RuntimeFault):
                reader.read(f.app, damaged)
