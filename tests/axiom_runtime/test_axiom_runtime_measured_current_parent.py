"""SYNTHETIC bounded derived-artifact contracts, not full parent qualification.

Actual encrypted OriginalStore reads complement the real measured/consolidated
regressions in test_axiom_runtime_native_measured_result_intake.py.
"""
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib.axiom_runtime import native_report_jobs as jobs
from lib.axiom_runtime.contracts import RuntimeFault, digest
from lib.axiom_runtime.originals import OriginalStore


class MeasuredCurrentParentContracts(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.store = OriginalStore(Path(temporary.name) / 'originals', b's' * 32,
            quota_bytes=4 * 1024**2, deployment_id='synthetic-parent-contract', key_id='synthetic-key')
        self.addCleanup(self.store.close)
        self.application = SimpleNamespace(originals=self.store)
        self.binding = {'profile': jobs.PROFILE,
            'parent': {'job_id': 'job_' + '2' * 32, 'result_digest': 'a' * 128},
            'publication': {'private_json_bytes': 1024, 'private_text_bytes': 1024,
                'public_file_bytes': 1024, 'public_total_bytes': 2048, 'description': 'SYNTHETIC recorded report'}}
        self.job = {'id': 'job_' + '1' * 32, 'repository_id': 'repo'}
        self.manifest = {'binding': self.binding, 'export_id': digest(self.binding), 'artifacts': {}}
        self.receipts = {}; self.raw = {'assessment.json': b'{"synthetic":true}', 'report.md': b'SYNTHETIC retained report\n'}
        for name, raw in self.raw.items():
            with self.store.begin('repo', maximum_bytes=len(raw), attempt_id='synthetic-' + name,
                    actor='synthetic-actor', idempotency_key='synthetic-' + name,
                    check=lambda: None, publish_guard=nullcontext) as upload:
                upload.write(raw); facts = upload.finish()
            receipt = self.store.publish_staged('repo', facts['staged_id'],
                jobs._metadata(self.job, self.manifest['export_id'], name, self.binding),
                expectedfacts=facts, check=lambda: None, publish_guard=nullcontext)
            self.receipts[name] = receipt
            self.manifest['artifacts'][name] = jobs._artifact_projection(receipt)

    def test_returned_verified_receipt_is_rebound_for_both_private_bodies(self):
        original = self.store.read_verified
        for name in self.raw:
            with self.subTest(artifact=name):
                self.assertEqual(jobs._read_artifact(self.application, self.job, name, self.manifest), self.raw[name])
                def changed(*args, **kwargs):
                    raw, receipt = original(*args, **kwargs); receipt = deepcopy(receipt)
                    receipt['metadata']['artifact_name'] = 'SYNTHETIC-wrong-slot'
                    return raw, receipt
                with patch.object(self.store, 'read_verified', new=changed), self.assertRaisesRegex(
                        RuntimeFault, 'native_report_artifact_receipt_changed'):
                    jobs._read_artifact(self.application, self.job, name, self.manifest)

    def test_ciphertext_change_at_verified_read_is_not_a_valid_metadata_only_result(self):
        original = self.store.read_verified
        for name in self.raw:
            with self.subTest(artifact=name):
                path = self.store.root / 'objects' / (self.receipts[name]['object_id'] + '.blob')
                before = path.read_bytes(); reached = []
                def changed(*args, **kwargs):
                    reached.append(True); path.write_bytes(before[:-1] + bytes([before[-1] ^ 1]))
                    return original(*args, **kwargs)
                try:
                    with patch.object(self.store, 'read_verified', new=changed), self.assertRaises(RuntimeFault):
                        jobs._read_artifact(self.application, self.job, name, self.manifest)
                    self.assertEqual(reached, [True])
                finally:
                    path.write_bytes(before)

    def test_manifest_wrapper_forwards_modes_without_accepting_a_parent(self):
        manifest, parent, actual = object(), object(), object(); check = lambda: False
        for live, full in ((False, False), (False, True), (True, False), (True, True)):
            with self.subTest(live=live, full=full), patch.object(jobs, '_validate_completed_with_parent',
                    return_value=(manifest, parent, actual)) as loader:
                self.assertIs(jobs._validate_completed(self.application, self.job,
                    check=check, live=live, verify_originals=full), manifest)
                loader.assert_called_once_with(self.application, self.job,
                    check=check, live=live, verify_originals=full)
        with self.assertRaises(TypeError):
            jobs._validate_completed_with_parent(self.application, self.job, parent=parent)

    def test_authority_mutation_refused_before_parent_and_body_reads(self):
        binding = self.binding; manifest = {key: False for key in jobs.reports.AUTHORITY_FLAGS}
        manifest.update(schema_version=1, profile=jobs.PROFILE, classification='derived_report',
            export_id=digest(binding), parent=binding['parent'], binding=binding,
            artifacts=self.manifest['artifacts'], public_manifest=[], descriptor={})
        job = {**self.job, 'payload': {'evaluation_job_id': binding['parent']['job_id'], 'export_profile': jobs.PROFILE,
            'parent_result_digest': binding['parent']['result_digest'], 'export_binding': binding},
            'result': {'evaluation_job_id': binding['parent']['job_id'], 'description': binding['publication']['description'],
                'action': 'create_candidate_change', 'plan': {}, 'automatic_execution_supported': True,
                'parent_result_digest': binding['parent']['result_digest'], 'native_export': manifest}}
        for flag in jobs.reports.AUTHORITY_FLAGS:
            with self.subTest(flag=flag):
                changed = deepcopy(job); changed['result']['native_export'][flag] = True
                with patch.object(jobs, '_parent', side_effect=AssertionError('invalid manifest parent read')), \
                        patch.object(self.store, 'read_verified', side_effect=AssertionError('invalid manifest body read')), \
                        self.assertRaisesRegex(RuntimeFault, 'native_report_manifest_invalid'):
                    jobs._validate_completed_with_parent(self.application, changed, verify_originals=True)
