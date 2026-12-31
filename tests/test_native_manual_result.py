"""Synthetic pure protocol contracts; runtime tests own genuine parent proofs."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib import native_manual_result as core
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json, digest, repository_identity
from lib.portable_intake.candidate_index import project_native_manual


def synthetic_record(*, status='pass', message='private original message'):
    repository = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '42', 'path': 'team/service'}
    repo = repository_identity(repository)[0]
    controls = [{'control_id': identifier, 'status': status} for identifier in core.CONTROL_IDS]
    summary = {'total_controls': 16, **{s: 16 if s == status else 0 for s in core.STATUSES},
        'applicable_controls': 0 if status == 'not_applicable' else 16, 'tested_controls': 16 if status in ('pass', 'fail') else 0}
    binding = {'domain': 'devsecops', 'profile': 'released-l1', 'selected_item_count': 16,
        'baseline': deepcopy(core.BASELINE), 'authority': 'released_snapshot', 'revision': 'a' * 40,
        'input_digest': 'b' * 128, 'source_digest': 'c' * 128}
    evaluation = {'binding': binding, 'controls': [{**row, 'message': message} for row in controls],
        'summary': summary, 'decision': 'findings' if status == 'fail' else 'no_findings_in_declared_input'}
    parent = {'id': 'job_' + '1' * 32, 'result': {'evaluation': evaluation}}
    bound = {'result_digest': digest(parent['result']), 'result_content_digest': {'algorithm': 'sha512', 'value': digest(parent['result'])},
        'input': {'reference': {'profile': 'axiom-evidence-v1', 'id': '2' * 32}, 'content_digest': {'algorithm': 'sha512', 'value': 'd' * 128},
            'size_bytes': 3, 'receipt_digest': 'e' * 128}}
    public = {'export_profile': 'governance-domain-native-report-v1', 'domain': 'devsecops', 'source_profile': 'released-l1',
        'parent_result_digest': bound['result_digest'], 'evaluation_digest': digest(evaluation), 'input_binding_digest': binding['input_digest'],
        'result_content_digest': bound['result_content_digest'], 'export_id': 'f' * 128, 'controls': controls, 'summary': summary, 'repository': repository}
    report = {'id': 'job_' + '3' * 32, 'repository_id': repo, 'updated_at': '2026-12-01T10:00:00+00:00',
        'payload': {'export_binding': {'synthetic': True}}, 'result': {'native_export': {'export_id': 'f' * 128}}}
    return core.build_record(report=report, parent=parent, parent_binding=bound, projection=public,
        projection_sha512=hashlib.sha512((canonical_json(public) + '\n').encode()).hexdigest())


class NativeManualResultTests(unittest.TestCase):
    def test_exact_released16_preserves_all_statuses_and_no_authority(self):
        for status in core.STATUSES:
            record = synthetic_record(status=status)
            self.assertEqual(len(record['assessment']['controls']), 16)
            self.assertEqual(record['assessment']['summary'][status], 16)
            self.assertTrue(all(value in (False, None) for value in record['authority'].values()))
            self.assertNotIn('trust', record)

    def test_identity_excludes_actor_but_full_result_changes_conflict(self):
        old, new = synthetic_record(), synthetic_record(message='different original result')
        self.assertEqual(old['processing_key'], new['processing_key'])
        self.assertNotEqual(old['source']['semantic_digest'], new['source']['semantic_digest'])
        conflict = core.build_conflict(old, new)
        self.assertNotEqual(conflict['existing_record_digest'], conflict['incoming_record_digest'])
        with self.assertRaises(RuntimeFault): core.build_conflict(old, old)

    def test_private_prose_cannot_enter_record_or_public_index(self):
        canary = 'TOKEN-private-path-secret'
        record = synthetic_record(message=canary)
        self.assertNotIn(canary, canonical_json(record))
        altered = deepcopy(record); altered['private_prose'] = canary
        with self.assertRaises(RuntimeFault): core.validate_record(altered)
        entry = core.project_record(record, {'profile': 'axiom-evidence-v1', 'id': '4' * 32,
            'content_digest': {'algorithm': 'sha512', 'value': digest(record)}, 'receipt_digest': '5' * 128}, 'job_' + '6' * 32)
        page = project_native_manual([entry], repository_id=record['repository_id'])
        self.assertEqual(page['scope'], 'retained_manual_candidates'); self.assertFalse(page['official_latest'])
        self.assertNotIn(canary, canonical_json(page))

    def test_duplicate_controls_baseline_authority_and_summary_must_be_exact(self):
        for change in ('control', 'baseline', 'summary', 'authority', 'digest'):
            value = synthetic_record()
            if change == 'control': value['assessment']['controls'][0] = deepcopy(value['assessment']['controls'][1])
            if change == 'baseline': value['source']['baseline']['id'] = 'working46'
            if change == 'summary': value['assessment']['summary']['pass'] = True
            if change == 'authority': value['authority']['official_latest'] = True
            if change == 'digest': value['source']['evaluation_digest'] = '0' * 128
            with self.subTest(change=change), self.assertRaises(RuntimeFault): core.validate_record(value)

    def test_local_attempts_bind_phase_actor_claimtime_without_fake_ci(self):
        job = {'id': 'job_' + '7' * 32, 'repository_id': synthetic_record()['repository_id'], 'actor': 'oidc:actual-operator', 'attempt': 2}
        started = core.build_attempt(job=job, processing_key='8' * 64, claim_time='2026-12-01T10:00:01+00:00', phase='started')
        finished = core.build_attempt(job=job, processing_key='8' * 64, claim_time=started['claim_time'], phase='finished', outcome='duplicate')
        self.assertEqual(started['claim_time'], finished['claim_time']); self.assertIsNone(started['outcome'])
        self.assertNotIn('producer_run_id', finished)
        with self.assertRaises(RuntimeFault): core.build_attempt(job=job, processing_key='8' * 64, claim_time=started['claim_time'], phase='started', outcome='recorded')

    def test_aggregate_budget_refuses_before_serialization_and_history_bound(self):
        with patch.object(core, 'canonical_json', side_effect=AssertionError('serialized oversize')):
            with self.assertRaisesRegex(RuntimeFault, 'byte_limit'): core.encoded({'a': ['x' * 20000] * 8}, 128 * 1024)
        value = synthetic_record(); value['assessment']['controls'].append(deepcopy(value['assessment']['controls'][0]))
        with self.assertRaises(RuntimeFault): core.validate_record(value)
