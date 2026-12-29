"""Actual pinned OPA domain parity, scope boundaries and source-bound failures."""
from copy import deepcopy
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib.axiom_runtime import assessments as service
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault
from control_evaluation import generate_control_evaluation_report

OPA = Path(os.environ.get('AXIOM_RUNTIME_TEST_OPA', str(ROOT / '.venv-validation/bin/opa')))
REPOSITORY = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '42', 'path': 'team/service'}
REVISION = 'a' * 40


def bundle(domain='devsecops', profile='repository-model', *, findings=False):
    name = 'release-candidate' if domain == 'devsecops' else 'architecture-release-candidate' + ('-findings' if findings else '')
    payload = json.loads((ROOT / ('policies/example-input.' + name + '.json')).read_text())
    payload['target_repository'] = {'path': REPOSITORY['path'], 'commit': REVISION}
    if domain == 'devsecops':
        payload.update(contract_version='1.0', required_platform_level='PRA-Level 1' if profile == 'released-l1' else 'PRA-Level 3')
        payload['repository']['repository_id'] = REPOSITORY['path']
        payload['pipeline']['commit_id'] = REVISION
        payload.update(traceability={'requirements_linked': True, 'testcases_linked': True, 'reports_linked': True},
            source_control={'approved_vcs': True, 'identifiable_authors': True, 'review_records_present': True},
            static_analysis={'performed': True, 'findings_reviewed': True},
            operations={'deployed_versions_recorded': True, 'security_events_recorded': True},
            release_approval={'approved': True, 'approver': 'DECLARED-TEST-APPROVER', 'approved_artifact_only': True})
    elif not findings:
        for item in payload['architecture']['marker_assessments']: item['score'] = 5
        ids = {item['id'] for item in payload['architecture']['marker_assessments']}
        for identity in ('B5', 'P11'):
            if identity not in ids: payload['architecture']['marker_assessments'].append({'id': identity, 'score': 5})
        for field in ('runtime_evidence', 'review_evidence', 'exception_evidence', 'feedback_evidence'):
            payload['architecture'][field]['exists'] = True
    return {'schema_version': 1, 'domain': domain, 'profile': profile, 'repository': deepcopy(REPOSITORY),
            'revision': REVISION, 'payload': payload}


@unittest.skipUnless(OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class DomainAssessmentTests(unittest.TestCase):
    def prepare(self, value): return service.prepare_assessment(value, REPOSITORY, opa=OPA)
    def assess(self, value): return service.assess(value, REPOSITORY, opa=OPA, expected_binding=self.prepare(value))

    def test_released_l1_processes_all16_controls_and_preserves_no_authority(self):
        result = self.assess(bundle(profile='released-l1'))
        evaluation = result['evaluation']
        self.assertEqual(evaluation['summary']['total_controls'], 16)
        self.assertEqual(evaluation['summary']['pass'], 16)
        self.assertEqual({row['control_id'] for row in evaluation['controls']}, {f'DSCB-L1-REQ-{number:03}' for number in range(1, 17)})
        self.assertEqual(evaluation['binding']['baseline']['id'], 'l1-baseline-v1.1.3')
        self.assertEqual(evaluation['binding']['opa']['version'], '1.18.2')
        self.assertIsNone(evaluation['release_gate'], 'A policy absent from the released package must not come from current source')
        self.assertFalse(evaluation['full_baseline_assessment'])
        self.assertFalse(result['governance_acceptance'])
        self.assertFalse(result['blocking_authorized'])
        self.assertEqual((result['provenance'], result['evidence_trust']), ('declared_input', 'unverified'))

    def test_current_full_model_preserves_v1_controls_and_summary_exactly(self):
        value = bundle()
        value['payload']['artifact']['signature']['exists'] = True
        self.check_signing_parity(value, False)

    def test_unsigned_l3_without_optional_signing_metadata(self):
        self.check_signing_parity(bundle(), True)

    def test_only_unsigned_l3_release_candidates_add_a_native_signature_finding(self):
        for level in (1, 2, 3):
            for release in (False, True):
                for declared in (False, True):
                    for protected in (False, True):
                        with self.subTest(level=level, release=release, declared=declared, protected=protected):
                            value = bundle()
                            payload = value['payload']
                            payload.update(required_platform_level=f'PRA-Level {level}', release_candidate=release)
                            payload['artifact']['signature']['exists'] = declared
                            payload.setdefault('signing', {})['keys_protected'] = protected
                            self.check_signing_parity(value, level == 3 and release and not declared)

    def check_signing_parity(self, value, extra_finding):
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {'PATH': str(OPA.parent) + os.pathsep + os.environ.get('PATH', '')}):
            path = Path(temporary) / 'input.json'; path.write_text(json.dumps(value['payload']))
            legacy = generate_control_evaluation_report(path)
            response = self.assess(value)
            result = response['evaluation']
        self.assertFalse(response['blocking_authorized'])
        self.assertFalse(response['governance_acceptance'])
        self.assertEqual(result['requested_enforcement'], 'report-only')
        expected = deepcopy(legacy)
        # A keys-only denial used to fail 007 as well. GCR-332 separates it.
        signing = legacy['policy_results']['artifact_signing']['deny_messages']
        if (value['payload']['required_platform_level'] in ('PRA-Level 2', 'PRA-Level 3')
                and signing and all(m.startswith('DSCB-L2-REQ-008: ') for m in signing)):
            control, = [c for c in expected['controls'] if c['control_id'] == 'DSCB-L2-REQ-007']
            self.assertEqual(control['status'], 'fail')
            control.update(status='pass', message='Mapped policy `artifact_signing` returned 0 denials for DSCB-L2-REQ-007.')
            expected['summary']['pass'] += 1
            expected['summary']['fail'] -= 1
        if extra_finding:
            message = 'DSCB-L2-REQ-007: Software artifacts must be cryptographically signed before release.'
            self.assertEqual(legacy['policy_results']['artifact_signing'],
                             {'status': 'pass', 'deny_count': 0, 'deny_messages': []})
            expected['policy_results']['artifact_signing'] = {
                'status': 'fail', 'deny_count': 1, 'deny_messages': [message]}
            control, = [c for c in expected['controls'] if c['control_id'] == 'DSCB-L2-REQ-007']
            self.assertEqual(control['status'], 'pass')
            control.update(status='fail', message='Mapped policy `artifact_signing` returned 1 deny messages.')
            expected['summary']['pass'] -= 1
            expected['summary']['fail'] += 1
            self.assertIn({'policy_id': 'artifact_signing', 'message': message}, result['findings'])
        for key in ('summary', 'controls', 'policy_results'):
            self.assertEqual(result[key], expected[key])
        self.assertEqual(result['summary']['total_controls'], 46)
        if value['payload']['required_platform_level'] == 'PRA-Level 3':
            self.assertEqual(result['summary']['not_tested'], 11)
            self.assertEqual(result['summary']['not_applicable'], 5 if value['payload']['release_candidate'] else 7)
        self.assertIsNone(result['binding']['baseline'])
        self.assertEqual(result['binding']['authority'], 'repository_source_snapshot_not_released_baseline')
        self.assertIsNotNone(result['release_gate'])

    def test_repository_inventory_is_bound_and_checked_before_opa(self):
        import yaml

        with tempfile.TemporaryDirectory() as temporary, patch.object(service, 'ROOT', Path(temporary)):
            root = Path(temporary)
            for name in (*service.HELPERS, 'schemas/governance-run-input.schema.json'):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, root / name)
            directory = root / 'model/controls'
            shutil.copytree(ROOT / 'model/controls', directory)
            shutil.copytree(ROOT / 'policies/opa', root / 'policies/opa')
            path = directory / 'dscb-l1.yaml'
            roster = directory / 'control-coverage.yaml'
            before = path.read_bytes()
            coverage = roster.read_bytes()
            original = self.prepare(bundle())
            self.assertEqual(original['selected_item_count'], 46)
            roster.write_bytes(coverage + b'\n# SYNTHETIC changed inventory source\n')
            with self.assertRaisesRegex(RuntimeFault, 'assessment_binding_changed'):
                service.assess(bundle(), REPOSITORY, opa=OPA, expected_binding=original)
            roster.write_bytes(coverage)
            for case in ('extra', 'empty', 'wrong_level', 'missing', 'duplicate', 'substitution',
                         'wrong_roster', 'duplicate_roster', 'short_both'):
                with self.subTest(case=case), patch.object(service, '_opa_identity') as opa:
                    model = yaml.safe_load(before)
                    rows = model['requirements']
                    index = yaml.safe_load(coverage)
                    extra = directory / 'dscb-extra.yaml'
                    if case == 'extra':
                        extra.write_bytes(before)
                    elif case == 'empty':
                        rows.clear()
                    elif case == 'wrong_level':
                        model['level'] = 'L3'
                    elif case == 'missing':
                        rows.pop()
                    elif case == 'duplicate':
                        rows[1] = rows[0]
                    elif case == 'substitution':
                        rows[0]['id'] = 'DSCB-L1-REQ-999'
                    elif case == 'wrong_roster':
                        index['coverage'][0]['control_id'] = 'DSCB-L1-REQ-999'
                    elif case == 'duplicate_roster':
                        index['coverage'].append(index['coverage'][0])
                    else:
                        removed = rows.pop()['id']
                        index['coverage'] = [r for r in index['coverage'] if r['control_id'] != removed]
                    path.write_text(yaml.safe_dump(model))
                    roster.write_text(yaml.safe_dump(index))
                    with self.assertRaisesRegex(RuntimeFault, 'assessment_model_invalid') as raised:
                        self.prepare(bundle())
                    self.assertEqual(raised.exception.status, 503)
                    opa.assert_not_called()
                    extra.unlink(missing_ok=True)
            path.write_bytes(before)
            roster.write_bytes(coverage)
            self.assertEqual(self.prepare(bundle()), original)

    def test_shared_denials_keep_policy_totals_and_only_fail_the_named_controls(self):
        value = bundle()
        payload = value['payload']
        payload['required_platform_level'] = 'PRA-Level 2'
        payload['platform'] = {'central_identity_management': False, 'privileged_access': True, 'mfa_enforced': True}
        payload['artifact']['signature']['exists'] = True
        payload['signing'] = {'keys_protected': False}
        payload['infrastructure']['iac_repository']['version_controlled'] = False
        payload['pipeline']['security_thresholds_exceeded'] = True
        payload['vulnerabilities'] = [
            {'id': 'SYNTHETIC DSCB-L1-REQ-009: embedded text', 'severity': 'critical'},
            {'id': 'SYNTHETIC-second', 'severity': 'critical'},
        ]
        payload['evidence']['vulnerability_scan']['max_severity'] = 'critical'
        result = self.assess(value)
        evaluation = result['evaluation']
        rows = {r['control_id']: r['status'] for r in evaluation['controls']}
        for name, failing, passing in (
            ('vulnerability_gate', 'DSCB-L1-REQ-010', 'DSCB-L1-REQ-009'),
            ('pipeline_security_gates', 'DSCB-L2-REQ-012', 'DSCB-L2-REQ-011'),
            ('artifact_signing', 'DSCB-L2-REQ-008', 'DSCB-L2-REQ-007'),
            ('access_control', 'DSCB-L2-REQ-003', 'DSCB-L2-REQ-004'),
            ('iac', 'DSCB-L2-REQ-010', 'DSCB-L2-REQ-009'),
        ):
            with self.subTest(policy=name):
                self.assertEqual((rows[failing], rows[passing]), ('fail', 'pass'))
                policy = evaluation['policy_results'][name]
                self.assertEqual(policy['status'], 'fail')
                self.assertEqual(policy['deny_count'], 2 if name == 'vulnerability_gate' else 1)
                self.assertEqual(policy['deny_messages'], [
                    row['message'] for row in evaluation['findings'] if row.get('policy_id') == name])
                self.assertNotIn(passing, [row.get('control_id') for row in evaluation['findings']])
        self.assertEqual(evaluation['summary']['fail'], list(rows.values()).count('fail'))
        self.assertEqual(evaluation['release_gate']['status'], 'findings')
        self.assertFalse(result['blocking_authorized'])

    def test_shared_policy_reverse_and_simultaneous_denials(self):
        value = bundle()
        payload = value['payload']
        payload['evidence']['vulnerability_scan']['exists'] = False
        payload['pipeline']['security_gates']['enforced'] = False
        for both in (False, True):
            with self.subTest(both=both):
                if both:
                    payload['vulnerabilities'] = [{'id': 'SYNTHETIC-CRITICAL', 'severity': 'critical'}]
                    payload['pipeline']['security_thresholds_exceeded'] = True
                evaluation = self.assess(value)['evaluation']
                rows = {r['control_id']: r['status'] for r in evaluation['controls']}
                for first, second in (('DSCB-L1-REQ-009', 'DSCB-L1-REQ-010'),
                                      ('DSCB-L2-REQ-011', 'DSCB-L2-REQ-012')):
                    self.assertEqual(rows[first], 'fail')
                    self.assertEqual(rows[second], 'fail' if both else 'pass')

    def test_unknown_or_malformed_denial_cannot_clear_a_shared_failure(self):
        known = 'DSCB-L2-REQ-008: test key protection'
        for extra in ('no ID', 'DSCB-L2-REQ-008:', 'DSCB-L2-REQ-008:  ', 'DSCB-L2-REQ-0080: test',
                      'DSCB-L2-REQ-012: unrelated policy', 'prefix DSCB-L2-REQ-008: test'):
            with self.subTest(extra=extra):
                results = {'artifact_signing': {'status': 'fail', 'deny_messages': [known, extra], 'deny_count': 2}}
                self.assertEqual(service._control_policies('DSCB-L2-REQ-007', deepcopy(results)), results)

    def test_real_missing_traceability_operations_and_critical_scan_fail_correct_controls(self):
        value = bundle(profile='released-l1')
        value['payload']['traceability']['testcases_linked'] = False
        value['payload']['operations']['security_events_recorded'] = False
        value['payload']['vulnerabilities'] = [{'id': 'SYNTHETIC-CRITICAL', 'severity': 'critical'}]
        value['payload']['evidence']['vulnerability_scan']['max_severity'] = 'critical'
        result = self.assess(value)['evaluation']
        rows = {item['control_id']: item for item in result['controls']}
        self.assertEqual(rows['DSCB-L1-REQ-001']['status'], 'fail')
        self.assertEqual(rows['DSCB-L1-REQ-016']['status'], 'fail')
        self.assertEqual(rows['DSCB-L1-REQ-010']['status'], 'fail')
        self.assertEqual(result['decision'], 'findings')
        self.assertTrue(result['findings'])

    def test_nonrelease_run_keeps_release_controls_not_applicable(self):
        value = bundle(profile='released-l1')
        value['payload']['release_candidate'] = False
        value['payload']['run_context'] = {'release_context': False, 'purpose': 'branch_validation', 'event': 'push'}
        result = self.assess(value)['evaluation']
        rows = {item['control_id']: item for item in result['controls']}
        self.assertEqual(rows['DSCB-L1-REQ-013']['status'], 'not_applicable')
        self.assertEqual(rows['DSCB-L1-REQ-014']['status'], 'not_applicable')

    def test_both_architecture_profiles_execute_all_four_gates_without_individual_requirement_claim(self):
        for profile in ('released-l1', 'repository-model'):
            with self.subTest(profile=profile):
                result = self.assess(bundle('architecture', profile))['evaluation']
                self.assertEqual(result['summary']['gate_count'], 4)
                self.assertEqual(result['summary']['passed'], 4)
                self.assertTrue(result['scope_coverage']['all_v1_gates_executed'])
                self.assertEqual(result['scope_coverage']['individually_assessed_requirements'], 0)
                self.assertTrue(all(row['status'] == 'not_individually_assessed' for row in result['requirements']))
                self.assertFalse(result['full_baseline_assessment'])
                if profile == 'released-l1': self.assertEqual(result['binding']['baseline']['id'], 'architecture-baseline-l1-v0.1.0')

    def test_architecture_findings_remediations_and_advice_equal_actual_v1_report(self):
        value = bundle('architecture', findings=True)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); input_path = root / 'input.json'; output = root / 'result.json'
            input_path.write_text(json.dumps(value['payload']))
            env = dict(os.environ, PATH=str(OPA.parent) + os.pathsep + os.environ.get('PATH', ''))
            legacy_run = subprocess.run([sys.executable, str(ROOT / 'scripts/generate_architecture_governance_report.py'),
                '--input', str(input_path), '--output-json', str(output), '--output-md', str(root / 'result.md')],
                capture_output=True, timeout=60, env=env)
            self.assertEqual(legacy_run.returncode, 0, legacy_run.stderr)
            legacy = json.loads(output.read_text())
        result = self.assess(value)['evaluation']
        for field in ('gates', 'detailed_evidence', 'advisories', 'summary'): self.assertEqual(result[field], legacy[field], field)
        self.assertEqual(result['summary']['finding_count'], 12)
        self.assertEqual(result['summary']['with_findings'], 3)
        self.assertTrue(any(gate['remediations'] for gate in result['gates']))

    def test_envelope_and_v1_payload_identity_contradictions_are_refused(self):
        for domain in ('devsecops', 'architecture'):
            for change in ('repository', 'revision', 'payload_commit', 'payload_repository'):
                value = bundle(domain)
                if change == 'repository': value['repository']['native_id'] = '999'
                elif change == 'revision': value['revision'] = 'b' * 40
                elif change == 'payload_commit': value['payload']['target_repository']['commit'] = 'b' * 40
                elif domain == 'devsecops': value['payload']['repository']['repository_id'] = 'other/service'
                else: value['payload']['target_repository']['path'] = 'other/service'
                with self.subTest(domain=domain, change=change), self.assertRaises(RuntimeFault): self.prepare(value)

    def test_live_run_context_cannot_disagree_with_domain_or_pipeline(self):
        for profile in ('released-l1', 'repository-model'):
            original = bundle(profile=profile)
            original['payload']['pipeline'].update(pipeline_run_id='123', event='push')
            original['payload']['run_context'] = {
                'repository_id': REPOSITORY['path'], 'commit_id': REVISION,
                'event': 'push', 'run_id': '123', 'run_attempt': '1'}
            binding = self.prepare(original)
            for field, value in (('repository_id', 'other/repository'), ('commit_id', 'b' * 40),
                                 ('run_id', '999'), ('event', 'pull_request')):
                changed = deepcopy(original)
                changed['payload']['run_context'][field] = value
                with self.subTest(profile=profile, field=field), patch.object(service, '_opa_identity') as opa:
                    with self.assertRaisesRegex(RuntimeFault, 'assessment_run_context_mismatch'):
                        self.prepare(changed)
                    with self.assertRaisesRegex(RuntimeFault, 'assessment_run_context_mismatch'):
                        service.assess(changed, REPOSITORY, opa=OPA, expected_binding=binding)
                    opa.assert_not_called()
                    # Historical custody verifies retained bytes under the recorded contract.
                    self.assertEqual(service._admit(changed, REPOSITORY)[0], changed)

    def test_optional_context_does_not_create_new_pipeline_claims(self):
        value = bundle(profile='released-l1')
        value['payload']['run_context'] = {'event': 'push', 'run_id': '123'}
        for key in ('event', 'pipeline_run_id'):
            value['payload']['pipeline'].pop(key, None)
        baseline = deepcopy(value)
        result = self.assess(value)
        self.assertEqual(value, baseline)
        self.assertEqual(result['evidence_trust'], 'unverified')
        self.assertFalse(result['blocking_authorized'])

    def test_invalid_profiles_fields_schemas_markers_and_json_fail_before_opa(self):
        values = []
        for key, changed in [('domain', ['architecture']), ('profile', 'arbitrary-code'), ('schema_version', True), ('revision', 'short')]:
            value = bundle(); value[key] = changed; values.append(value)
        value = bundle(); value['handler'] = 'arbitrary'; values.append(value)
        value = bundle(); value['payload']['required_platform_level'] = 'unknown'; values.append(value)
        value = bundle('architecture'); value['payload']['architecture']['marker_assessments'].append(deepcopy(value['payload']['architecture']['marker_assessments'][0])); values.append(value)
        value = bundle(); value['payload']['anything'] = float('nan'); values.append(value)
        with patch.object(service, '_opa_identity') as opa_identity:
            for value in values:
                with self.subTest(value=value), self.assertRaises(RuntimeFault): self.prepare(value)
            opa_identity.assert_not_called()

    def test_profile_model_and_opa_binding_drift_are_refused(self):
        value = bundle(); frozen = self.prepare(value)
        for key in ('source_digest', 'input_digest', 'profile', 'selected_item_count', 'opa'):
            wrong = deepcopy(frozen); wrong[key] = 'changed'
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeFault, 'assessment_binding_changed'):
                service.assess(value, REPOSITORY, opa=OPA, expected_binding=wrong)
        value['payload']['operations']['security_events_recorded'] = False
        with self.assertRaisesRegex(RuntimeFault, 'assessment_binding_changed'):
            service.assess(value, REPOSITORY, opa=OPA, expected_binding=frozen)

    def test_release_manifest_and_content_tampering_are_refused_without_editing_package(self):
        original = service._read
        for domain, model in (('devsecops', 'dscb-l1.yaml'), ('architecture', 'arch-l1.yaml')):
            value = bundle(domain, 'released-l1')
            for target, code in (('checksums.sha256', 'assessment_baseline_manifest_mismatch'),
                                 (model, 'assessment_baseline_content_mismatch')):
                def altered(path):
                    raw = original(path)
                    return raw + b'altered' if path.name == target else raw

                with self.subTest(domain=domain, target=target), patch.object(service, '_read', side_effect=altered):
                    with self.assertRaises(RuntimeFault) as raised:
                        self.prepare(value)
                    self.assertEqual((raised.exception.code, raised.exception.status), (code, 503))

    def test_release_identity_and_malformed_manifest_have_distinct_errors(self):
        for domain, (relative, identity, expected) in service.RELEASES.copy().items():
            value = bundle(domain, 'released-l1')
            wrong_identity = (relative, 'synthetic-wrong-id', expected)
            with self.subTest(domain=domain, case='identity'), patch.dict(service.RELEASES, {domain: wrong_identity}):
                with self.assertRaises(RuntimeFault) as raised:
                    self.prepare(value)
                self.assertEqual(raised.exception.code, 'assessment_baseline_identity_mismatch')
                self.assertEqual(raised.exception.status, 503)

            # Pin deliberately malformed bytes in memory to reach the parser after digest verification.
            malformed = b'synthetic row without a checksum separator'
            pinned = (relative, identity, hashlib.sha256(malformed).hexdigest())
            with self.subTest(domain=domain, case='syntax'), patch.dict(service.RELEASES, {domain: pinned}), \
                    patch.object(service, '_read', return_value=malformed):
                with self.assertRaises(RuntimeFault) as raised:
                    self.prepare(value)
                self.assertEqual(raised.exception.code, 'assessment_baseline_manifest_invalid')
                self.assertEqual(raised.exception.status, 503)

    def test_unpinned_opa_is_never_executed_and_cancellation_prevents_work(self):
        with tempfile.TemporaryDirectory() as temporary:
            fake = Path(temporary) / 'opa'; fake.write_text('#!/bin/sh\nexit 0\n'); fake.chmod(0o700)
            with patch.object(service.subprocess, 'Popen') as process, self.assertRaisesRegex(RuntimeFault, 'assessment_opa_checksum_mismatch'):
                service.prepare_assessment(bundle(), REPOSITORY, opa=fake)
            process.assert_not_called()
        with self.assertRaises(JobCancelled) as raised:
            service.assess(bundle(), REPOSITORY, opa=OPA, cancelled=lambda: True)
        self.assertTrue(raised.exception.cleanup_confirmed)

    def test_actual_child_is_terminated_when_cancelled_or_timed_out(self):
        children = []
        original = subprocess.Popen
        def start(*args, **kwargs):
            child = original(*args, **kwargs); children.append(child); return child
        began = time.monotonic()
        with patch.object(service.subprocess, 'Popen', side_effect=start), self.assertRaises(JobCancelled) as raised:
            service._process([sys.executable, '-c', 'import time; time.sleep(30)'],
                cancelled=lambda: time.monotonic() - began > .15, timeout=5)
        self.assertTrue(raised.exception.cleanup_confirmed)
        self.assertIsNotNone(children[0].poll())
        with self.assertRaisesRegex(RuntimeFault, 'assessment_opa_timeout'):
            service._process([sys.executable, '-c', 'import time; time.sleep(30)'], cancelled=lambda: False, timeout=.1)


if __name__ == '__main__': unittest.main()
