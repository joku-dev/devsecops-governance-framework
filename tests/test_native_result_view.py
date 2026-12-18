"""Synthetic DTOs test a presentation protocol, never assessment acceptance."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib import native_result_view as view
from lib.axiom_runtime.contracts import repository_identity


def candidate():
    """Explicitly synthetic already-recorded public projection; no real parent."""
    projection = {'schema_version': 1, 'record_type': 'axiom-domain-assessment-candidate',
        'export_profile': 'governance-domain-native-report-v1', 'export_id': 'a' * 128,
        'source_kind': 'assess_evidence', 'domain': 'devsecops', 'source_profile': 'released-l1',
        'repository': {'provider': 'github', 'instance': 'https://github.com', 'native_id': '42', 'path': 'team/synthetic'},
        'revision': 'b' * 40, 'context_authority': 'declared_input', 'source_evidence_trust': 'unverified',
        'parent_result_digest': 'c' * 128, 'result_content_digest': {'algorithm': 'sha512', 'value': 'c' * 128},
        'evaluation_digest': 'd' * 128, 'input_binding_digest': 'e' * 128,
        'baseline': {'id': 'l1-baseline-v1.1.3', 'authority': 'released_snapshot', 'source_digest': 'f' * 128},
        'controls': [{'control_id': 'DSCB-L1-REQ-' + str(i).zfill(3), 'status': 'not_tested'} for i in range(1, 17)],
        'policies': [], 'release_gate': None, 'gates': [], 'advice': [], 'requirements': [],
        'summary': {'total_controls': 16, 'pass': 0, 'fail': 0, 'not_tested': 16, 'not_applicable': 0,
            'applicable_controls': 16, 'tested_controls': 0}, 'enforcement': 'report-only',
        **{key: False for key in ('governance_acceptance', 'blocking_authorized', 'official_compliance_result',
             'production_approval', 'risk_acceptance', 'producer_authority', 'freshness_renewed')}}
    return {'schema_version': 1, 'profile': view.PROFILE, 'classification': 'recorded_native_candidate',
        'repository_id': repository_identity(projection['repository'])[0], 'report_job_id': 'job_' + '1' * 32,
        'parent_job_id': 'job_' + '2' * 32, 'report_recorded_at': '2026-12-11T12:00:00Z',
        'report_result_digest': '3' * 128, 'projection_sha512': hashlib.sha512(view.projection_bytes(projection)).hexdigest(),
        'recorded_projection': projection, 'verification_scope': 'retained_parent_and_report_bytes',
        'replay_admission': 'not_performed', 'history_completeness': 'not_established',
        **{key: False for key in ('official_latest', 'governance_acceptance', 'blocking_authorized', 'freshness_renewed')}}


class NativeResultViewTests(unittest.TestCase):
    def test_valid_record_uses_exact_v1_byte_contract_and_has_no_new_authority(self):
        value = candidate(); before = deepcopy(value)
        self.assertIsNone(view.validate(value)); self.assertEqual(value, before)
        raw = json.dumps(value['recorded_projection'], sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode() + b'\n'
        self.assertEqual(hashlib.sha512(raw).hexdigest(), value['projection_sha512'])
        self.assertEqual(view.project_candidates([value]), [value]); self.assertFalse(value['official_latest'])

    def test_unknown_private_fields_flags_schema_and_repository_identity_refused(self):
        for mutation in ('private', 'trust', 'scope', 'digest', 'id', 'instance', 'depth', 'duplicate_control', 'missing_control'):
            value = candidate()
            if mutation == 'private': value['operator'] = 'SECRET'
            elif mutation == 'trust': value['freshness_renewed'] = True
            elif mutation == 'scope': value['recorded_projection']['private_details'] = 'SECRET'
            elif mutation == 'digest': value['projection_sha512'] = '0' * 128
            elif mutation == 'id': value['repository_id'] = 'repo_' + '0' * 128
            elif mutation == 'instance': value['recorded_projection']['repository']['instance'] = 'https://other.invalid'
            elif mutation == 'depth':
                nested = []; value['extra'] = nested
                for _ in range(34): child = []; nested.append(child); nested = child
            elif mutation == 'duplicate_control': value['recorded_projection']['controls'][1] = deepcopy(value['recorded_projection']['controls'][0])
            else: value['recorded_projection']['controls'].pop()
            if mutation in ('instance', 'duplicate_control', 'missing_control'):
                value['projection_sha512'] = hashlib.sha512(view.projection_bytes(value['recorded_projection'])).hexdigest()
            with self.subTest(mutation=mutation), self.assertRaises(view.NativeResultViewError): view.validate(value)

    def test_path_rename_does_not_change_native_identity(self):
        value = candidate(); value['recorded_projection']['repository']['path'] = 'renamed/path'
        value['projection_sha512'] = hashlib.sha512(view.projection_bytes(value['recorded_projection'])).hexdigest()
        view.validate(value)

    def test_deduplicate_first_identical_and_reject_conflicting_record_without_latest_selection(self):
        first = candidate(); duplicate = deepcopy(first); later = deepcopy(first)
        later['report_job_id'] = 'job_' + '4' * 32; later['report_recorded_at'] = '2026-12-12T12:00:00Z'
        records = [first, later, duplicate]; before = deepcopy(records)
        result = view.project_candidates(records)
        self.assertEqual(result, [first, later]); self.assertIs(result[0], first); self.assertEqual(records, before)
        conflict = deepcopy(first); conflict['report_result_digest'] = '9' * 128
        with self.assertRaisesRegex(view.NativeResultViewError, 'duplicate_conflict'):
            view.project_candidates([first, conflict])

    def test_count_bytes_aggregate_preflight_and_invalid_json_fail_before_unsafe_work(self):
        with self.assertRaisesRegex(view.NativeResultViewError, 'record_limit'): view.project_candidates([candidate()] * 21)
        self.assertEqual(view.project_candidates([]), [])
        with patch.object(view.json, 'dumps', side_effect=AssertionError('serialized unbounded input')):
            with self.assertRaisesRegex(view.NativeResultViewError, 'byte_limit'):
                view.encoded({'small_individually': ['x' * 70000, 'y' * 70000]})
        for value in (float('nan'), {'x': object()}, {1: 'bad'}, {'x': '\ud800'}, {'x': 1 << (view.RECORD_BYTES * 4)}):
            with self.subTest(type=type(value).__name__), self.assertRaises(view.NativeResultViewError): view.encoded(value)
        # Aggregate guard remains explicit even though20x136KiB <3MiB today.
        with patch.object(view, 'TOTAL_BYTES', len(view.encoded(candidate())) - 1):
            with self.assertRaisesRegex(view.NativeResultViewError, 'total_byte_limit'): view.project_candidates([candidate()])

    def test_structural_schema_registry_never_loads_catalog_or_renderer(self):
        with patch('lib.axiom_runtime.domain_reports._catalog', side_effect=AssertionError('current model used')), \
                patch('lib.axiom_runtime.domain_reports.validate', side_effect=AssertionError('current validator used')), \
                patch('lib.axiom_runtime.native_reports.validate', side_effect=AssertionError('current validator used')):
            view.validate(candidate())
