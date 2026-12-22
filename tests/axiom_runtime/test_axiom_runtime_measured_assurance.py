"""Actual94/105 original verification, shared V1 parity and conservative scope."""
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import shutil
import tempfile

import yaml
import tarfile
import unittest
from unittest.mock import patch

from jsonschema import Draft202012Validator, ValidationError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import test_measured_l1 as legacy_fixture
from test_oci_image_archive import oci_image, packed
from lib import control_evidence_assurance as assurance, container_typed_evidence as containers
from lib.axiom_runtime import measured_assurance as service
from lib.axiom_runtime.contracts import RuntimeFault, JobCancelled

AT = '2026-09-16T10:06:00Z'
REPO = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '9', 'path': 'joku-dev/ha-CPsWMS'}


def encoded(value): return json.dumps(value).encode()


def image_original(service_name, *, layer=None):
    layer = ('actual synthetic layer for ' + service_name).encode() if layer is None else layer
    config = encoded({'config': {'Labels': {'org.opencontainers.image.revision': 'a' * 40, 'service': service_name}},
                      'rootfs': {'diff_ids': ['sha256:' + hashlib.sha256(layer).hexdigest()]}})
    config_hash = hashlib.sha256(config).hexdigest()
    files = {config_hash + '.json': config, 'layer.tar': layer,
             'manifest.json': encoded([{'Config': config_hash + '.json', 'Layers': ['layer.tar']}])}
    target = io.BytesIO()
    with tarfile.open(fileobj=target, mode='w') as archive:
        for name, raw in files.items():
            info = tarfile.TarInfo(name); info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
    return 'sha256:' + config_hash, target.getvalue()


def fixture(*, full=False, oci=False):
    legacy = legacy_fixture.MeasuredL1Tests(); legacy.setUp()
    legacy.run.update(name='L1 Measured Evidence', html_url='https://github.com/joku-dev/ha-CPsWMS/actions/runs/42')
    extra = {}
    if full:
        declarations = {}
        for name in service.measured_security.SERVICES:
            group = 'image-' + name; raw = legacy.bundles[group][0]
            if oci:
                descriptor = oci_image(layers=(('synthetic OCI original for '+name).encode(),))
                image_id, original = descriptor['image_id'], packed(descriptor['files'])
            else:
                image_id, original = image_original(name)
            subject = json.loads(raw['subject.json']); subject.update(image_id=image_id, archive_sha256=hashlib.sha256(original).hexdigest())
            if oci: subject['archive_config_digest'] = descriptor['config_digest']
            sbom = json.loads(raw['sbom.cyclonedx.json']); sbom['specVersion'] = '1.6'
            sbom['metadata']['component']['properties'][0]['value'] = image_id
            scan = json.loads(raw['vulnerabilities.json']); scan['Metadata']['ImageID'] = image_id
            raw.update({'subject.json': encoded(subject), 'image-metadata.json': encoded({'Id': image_id}),
                'sbom.cyclonedx.json': encoded(sbom), 'vulnerabilities.json': encoded(scan),
                'image.tar': original, 'trivy-version.log': b'Version: 0.70.0\n',
                'trivy-version.execution.json': encoded({'exit_code': 0, 'execution_ok': True})})
            for execution in ('archive', 'sbom', 'vulnerabilities'):
                value = {'exit_code': 0, 'execution_ok': True}
                if execution in ('sbom', 'vulnerabilities'):
                    value['command'] = ['trivy', 'image', '--image-src', 'docker']
                    if execution == 'sbom': value['command'] += ['--format', 'cyclonedx']
                    value['command'].append(image_id)
                raw[execution + '.execution.json'] = encoded(value)
            legacy.report['images'][name]['image_id'] = image_id; legacy.images[name] = image_id
            legacy.seal(group)
            manifest = json.loads(raw['manifest.json']); manifest['context']['observed_at'] = '2026-09-16T10:01:00Z'
            raw['manifest.json'] = encoded(manifest)
            declarations[name] = {'artifact_name': 'l1-' + group, 'image_id': image_id,
                'archive_sha256': subject['archive_sha256'],
                'sbom_sha256': hashlib.sha256(raw['sbom.cyclonedx.json']).hexdigest(), 'sbom_component_count': 1}
        deployment = json.loads(legacy.bundles['runtime'][0]['deployment.json'])
        for container, name in zip(deployment['containers'], ('query-api', 'neo4j')):
            container['build_config_digest'] = legacy.images[name]
        legacy.change('runtime', 'deployment.json', deployment)
        extra['report/typed-evidence-manifest.json'] = encoded({'profile': containers.PROFILE,
            'enforcement': 'report-only', 'context': legacy.context, 'images': declarations})
    data = {'report/l1-coverage.json': encoded(legacy.report),
            'repository/quality/traceability.json': encoded(legacy.trace), **extra}
    for group, (raw, _) in legacy.bundles.items():
        for name, value in raw.items(): data[group + '/' + name] = value
    context = {'profile': service.PROFILE, 'scope': 'container_verified' if full else 'selected_measured',
        'repository': deepcopy(REPO), 'run': deepcopy(legacy.run), 'report_artifact': legacy.report_artifact,
        'artifacts': {group: artifact for group, (_, artifact) in legacy.bundles.items()}, 'roles': {},
        'confidence': {'run': {'receipt_ref': {'profile': 'axiom-evidence-v1', 'id': 'f' * 32},
            'capture_job_id': 'job_' + 'e' * 32, 'capture_result_digest': 'd' * 128,
            'observed_facts': {'profile': 'github-actions-run-facts-v1', 'captured_at': AT, 'run': deepcopy(legacy.run),
                'ci': {'provider': 'github-actions', 'instance': REPO['instance'], 'native_id': '9', 'path': REPO['path'],
                    'run_id': '42', 'attempt': 1, 'revision': 'a' * 40, 'state': 'completed', 'revision_role': 'source'},
                'artifacts': [legacy.report_artifact, *(artifact for _, artifact in legacy.bundles.values())]}},
            'traceability': {}, 'typed': [], 'checks': {}}, 'baseline_run': None}
    inputs = {}
    for index, (role, raw) in enumerate(sorted(data.items()), 1):
        large = role in service.LARGE_ROLES
        facts = {'reference': {'profile': 'axiom-original-stream-v1' if large else 'axiom-evidence-v1', 'id': f'{index:032x}'},
            'content_digest': {'algorithm': 'sha512', 'value': hashlib.sha512(raw).hexdigest()},
            'sha256': hashlib.sha256(raw).hexdigest(), 'size_bytes': len(raw), 'receipt_digest': hashlib.sha512(role.encode()).hexdigest(),
            'verification': {'content': 'not_checked', 'signature': 'unsigned', 'provenance': 'unverified'},
            'custody': {'binding': {'artifact_attempt': 'unavailable'}}}
        context['roles'][role] = facts
        if large:
            @contextmanager
            def original(value=raw):
                with io.BytesIO(value) as stream: yield stream
            inputs[role] = service.OriginalInput(facts, open_reader=original)
        else: inputs[role] = service.OriginalInput(facts, content=raw)
    trace = data['repository/quality/traceability.json']
    context['confidence']['traceability'] = {'receipt_ref': context['roles']['repository/quality/traceability.json']['reference'],
        'commit': legacy.run['head_sha'], 'git_blob_sha1': hashlib.sha1(b'blob ' + str(len(trace)).encode() + b'\0' + trace, usedforsecurity=False).hexdigest(),
        'content_sha512': hashlib.sha512(trace).hexdigest()}
    return inputs, context, legacy


class MeasuredAssuranceTests(unittest.TestCase):
    def assess(self, inputs, context, **kwargs):
        binding = service.prepare_measured(inputs, context)
        return service.assess_measured(inputs, context, expected_binding=binding, verified_at=AT, **kwargs)['measured_result']

    def test_selected94_actual_originals_and_both16_rows_match_v1_technical_effect(self):
        inputs, context, legacy = fixture()
        result = self.assess(inputs, context)
        self.assertEqual(94, result['coverage']['original_count'])
        self.assertEqual(16, len(result['measured_assessment']['controls']))
        self.assertEqual(16, len(result['control_assurance']['controls']))
        self.assertEqual(legacy.normalized(), result['measured_assessment'])
        self.assertEqual('not_evaluated', result['container_evidence']['status'])
        self.assertFalse(result['coverage']['full_container_branch_executed'])
        self.assertEqual('/measured_assessment', result['control_assurance']['source_assessment']['result_pointer'])
        rows = {row['control_id']: row for row in result['control_assurance']['controls']}
        self.assertEqual('missing', rows['DSCB-L1-REQ-013']['coverage'])
        self.assertEqual('missing', rows['DSCB-L1-REQ-014']['coverage'])
        self.assertEqual('partial', rows['DSCB-L1-REQ-016']['coverage'])
        for row in rows.values(): self.assertNotEqual('pass', row['provenance'])
        self.assertFalse(result['official_compliance_result']); self.assertFalse(result['production_approval'])
        self.assertFalse(result['risk_acceptance']); self.assertFalse(result['coverage']['full_baseline_assessment'])

    def test_full105_verifies_all_five_config_and_layers_and_joins_real_typed_rows(self):
        inputs, context, legacy = fixture(full=True)
        with patch.object(containers, 'build_typed_trust_capture', side_effect=AssertionError('Legacy fake custody forbidden')):
            result = self.assess(inputs, context)
        self.assertEqual(105, result['coverage']['original_count'])
        self.assertTrue(result['coverage']['full_container_branch_executed'])
        self.assertEqual(legacy.normalized(), result['measured_assessment'])
        typed = result['container_evidence']['typed']
        self.assertEqual({'sbom', 'vulnerability_scan'}, set(typed))
        for item in typed.values():
            self.assertEqual(5, len(item['observations']['container_images']))
            self.assertTrue(all(image['image_layers_verified'] == 1 for image in item['observations']['container_images']))
            self.assertNotIn('capture', item['trust'])
            self.assertEqual('integrity_verified', item['trust']['effective_level'])
        rows = {row['control_id']: row for row in result['control_assurance']['controls']}
        for control, kind in [('DSCB-L1-REQ-006', 'sbom'), ('DSCB-L1-REQ-009', 'vulnerability_scan')]:
            self.assertEqual('/container_evidence/typed/' + kind, rows[control]['evidence'][0]['typed_result_pointer'])
            self.assertEqual('not_evaluated', rows[control]['provenance'])
        self.assertEqual('findings', rows['DSCB-L1-REQ-010']['assessment'])
        # Verified image subjects cannot bind the additional source dependency
        # SBOM/audit in mixed Controls005/010 or inherit the image-only result.
        self.assertEqual('not_evaluated', rows['DSCB-L1-REQ-005']['freshness']['result'])
        self.assertNotIn('typed_result_pointer', rows['DSCB-L1-REQ-005']['evidence'][0])
        self.assertNotIn('typed_result_pointer', rows['DSCB-L1-REQ-010']['evidence'][0])
        self.assertEqual('missing', rows['DSCB-L1-REQ-013']['coverage'])

    def scan_result(self, full, **clocks):
        # Synthetic producer claims, sealed as originals before preparation.
        inputs, context, _ = fixture(full=full)
        for group in ['source', *('image-' + name for name in service.measured_security.SERVICES)]:
            role = group + '/manifest.json'
            manifest = json.loads(inputs[role].content)
            value = clocks.get(group, '2026-09-16T10:01:00Z')
            if value is None:
                manifest['context'].pop('observed_at', None)
            else:
                manifest['context']['observed_at'] = value
            data = encoded(manifest)
            facts = context['roles'][role]
            facts.update(content_digest={'algorithm': 'sha512', 'value': hashlib.sha512(data).hexdigest()},
                         sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data))
            inputs[role] = service.OriginalInput(facts, content=data)
        result = self.assess(inputs, context)
        rows = {row['control_id'][-3:]: row for row in result['control_assurance']['controls']}
        self.assertEqual('findings', rows['010']['assessment'])
        self.assertNotIn('typed_result_pointer', rows['010']['evidence'][0])
        self.assertEqual('report-only', result['enforcement'])
        for flag in ('blocking_authorized', 'official_compliance_result', 'production_approval',
                     'risk_acceptance', 'governance_acceptance'):
            self.assertFalse(result[flag])
        if full:
            self.assertEqual('pass', rows['006']['freshness']['result'])
            typed = result['container_evidence']['typed']['vulnerability_scan']
            check = next(c for c in typed['trust']['checks'] if c['id'] == 'freshness_evaluated')
            for key in ('result', 'produced_at'):
                self.assertEqual(check[key], rows['009']['freshness'][key])
        return rows['009']['freshness'], rows['010']['freshness'], result, context

    def test_scan_window_includes_boundary_and_retains_precise_oldest_image(self):
        from lib.axiom_runtime.assurance_join_jobs import _base_rows

        oldest = '2026-09-15T12:06:00.0000001+02:00'
        clocks = {'image-' + name: '2026-09-15T10:06:00.0000009Z' for name in service.measured_security.SERVICES}
        clocks['image-' + list(service.measured_security.SERVICES)[-1]] = oldest
        for full in (False, True):
            images, mixed, result, context = self.scan_result(full, source='2026-09-15T10:06:00Z', **clocks)
            self.assertEqual(('pass', oldest), (images['result'], images['produced_at']))
            self.assertEqual(('pass', '2026-09-15T10:06:00Z'), (mixed['result'], mixed['produced_at']))
            if full:
                role = 'image-query-api/vulnerabilities.json'
                for digit, expected in (('1', 'pass'), ('2', 'fail')):
                    joined = _base_rows('assess_measured', role, {'measured_result': result}, context,
                                        context['roles'][role], 'not_evaluated', AT[:-1] + '.000000' + digit + 'Z')
                    self.assertEqual(expected, joined['freshness_evaluated'])

    def test_scan_invalid_manifest_time_cannot_borrow_freshness(self):
        for full in (False, True):
            for group in ('source', 'image-query-api'):
                for value in (None, 'invalid', 123, '2026-09-16T10:00:00', '2026-09-16T10:00:00+00:60'):
                    with self.subTest(full=full, group=group, value=value):
                        if full and group != 'source':
                            with self.assertRaises(RuntimeFault) as raised:
                                self.scan_result(full, **{group: value})
                            self.assertEqual('measured_evidence_invalid', raised.exception.code)
                            continue
                        images, mixed, _, _ = self.scan_result(full, **{group: value})
                        self.assertEqual('pass' if group == 'source' else 'not_evaluated', images['result'])
                        self.assertEqual('not_evaluated', mixed['result'])
                        self.assertIsNone(mixed['produced_at'])

    def test_scan_future_or_expired_manifest_fails_even_with_missing_peer(self):
        from lib.axiom_runtime.assurance_join_jobs import _base_rows

        for full in (False, True):
            for value in ('2026-09-16T10:06:00.0000001Z', '2026-09-15T10:05:59.9999999Z'):
                for group in ('source', 'image-query-api'):
                    with self.subTest(full=full, group=group, value=value):
                        clocks = {group: value}
                        if group != 'source':
                            clocks['source'] = None
                        images, mixed, result, context = self.scan_result(full, **clocks)
                        self.assertEqual(('fail', value), (mixed['result'], mixed['produced_at']))
                        self.assertEqual('pass' if group == 'source' else 'fail', images['result'])
                        if full and group != 'source':
                            role = 'image-query-api/vulnerabilities.json'
                            joined = _base_rows('assess_measured', role, {'measured_result': result}, context,
                                                context['roles'][role], 'not_evaluated', '2026-09-16T10:07:00Z')
                            self.assertEqual('fail', joined['freshness_evaluated'])

    def test_full105_fractional_expiry_reaches_typed_control_and_join(self):
        from lib.axiom_runtime.assurance_join_jobs import _base_rows

        inputs, context, legacy = fixture(full=True)
        binding = service.prepare_measured(inputs, context)
        at = '2026-09-17T10:01:00.000001Z'
        base = service.assess_measured(inputs, context, expected_binding=binding, verified_at=at)
        result = base['measured_result']
        self.assertEqual(legacy.normalized(), result['measured_assessment'])
        typed = result['container_evidence']['typed']
        self.assertEqual('2026-09-16T10:01:00Z', typed['vulnerability_scan']['produced_at'])
        rows = {row['control_id']: row for row in result['control_assurance']['controls']}
        for kind, control, expected in (('vulnerability_scan', '009', 'fail'), ('sbom', '006', 'pass')):
            checks = {row['id']: row['result'] for row in typed[kind]['trust']['checks']}
            self.assertEqual(expected, checks['freshness_evaluated'])
            self.assertEqual(expected, rows['DSCB-L1-REQ-' + control]['freshness']['result'])
            self.assertEqual('integrity_verified', typed[kind]['trust']['effective_level'])
        role = next(name for name in inputs if name.endswith('/vulnerabilities.json') and name.startswith('image-'))
        # A fresh join must check the original timestamp even if a prior check passed.
        earlier = service.assess_measured(inputs, context, expected_binding=binding,
                                          verified_at='2026-09-17T10:01:00Z')
        original = deepcopy(earlier)
        checked = earlier['measured_result']['container_evidence']['typed']['vulnerability_scan']['trust']['checks']
        self.assertEqual('pass', next(row['result'] for row in checked if row['id'] == 'freshness_evaluated'))
        joined = _base_rows('assess_measured', role, earlier, context, context['roles'][role], 'not_evaluated', at)
        self.assertEqual(original, earlier)
        self.assertEqual('fail', joined['freshness_evaluated'])
        self.assertFalse(result['official_compliance_result'])
        self.assertFalse(result['production_approval'])

    def test_full105_oci_originals_use_the_shared_verifier_without_inventing_custody(self):
        inputs, context, legacy = fixture(full=True, oci=True)
        with patch.object(containers, 'build_typed_trust_capture', side_effect=AssertionError('Legacy fake custody forbidden')):
            result = self.assess(inputs, context)
        self.assertEqual(105, result['coverage']['original_count'])
        self.assertTrue(result['coverage']['full_container_branch_executed'])
        self.assertEqual(legacy.normalized(), result['measured_assessment'])
        for item in result['container_evidence']['typed'].values():
            self.assertEqual(5, len(item['observations']['container_images']))
            self.assertTrue(all(image['image_layers_verified'] == 1 for image in item['observations']['container_images']))
            self.assertNotIn('capture', item['trust'])
            self.assertEqual('integrity_verified', item['trust']['effective_level'])
        self.assertFalse(result['official_compliance_result'])
        self.assertFalse(result['production_approval'])
        self.assertFalse(result['risk_acceptance'])

    def test_missing_extra_duplicate_alias_and_wrong_reference_profiles_are_rejected(self):
        inputs, context, _ = fixture()
        for mode in ('missing', 'extra', 'alias', 'profile'):
            changed_inputs, changed = dict(inputs), deepcopy(context)
            if mode == 'missing': changed_inputs.pop(next(iter(changed_inputs)))
            if mode == 'extra': changed_inputs['unknown/file'] = next(iter(changed_inputs.values()))
            if mode == 'alias':
                left, right = list(changed['roles'])[:2]; changed['roles'][right]['reference'] = changed['roles'][left]['reference']
                changed_inputs[right] = service.OriginalInput(changed['roles'][right], content=inputs[right].content)
            if mode == 'profile':
                role = next(iter(changed['roles'])); changed['roles'][role]['reference']['profile'] = 'request-code'
                changed_inputs[role] = service.OriginalInput(changed['roles'][role], content=inputs[role].content)
            with self.subTest(mode=mode), self.assertRaises(RuntimeFault): service.prepare_measured(changed_inputs, changed)

    def test_wrong_profile_branch_event_provider_attempt_and_independent_artifact_facts_fail(self):
        for field, value in [('head_branch', 'feature'), ('event', 'pull_request'), ('event', 'workflow_dispatch'),
                             ('path', 'other.yml'), ('conclusion', 'failure'), ('run_attempt', 2)]:
            inputs, context, _ = fixture(); context['run'][field] = value
            with self.subTest(field=field), self.assertRaises(RuntimeFault): service.prepare_measured(inputs, context)
        inputs, context, _ = fixture(); context['confidence']['run']['observed_facts']['ci']['provider'] = 'gitlab-ci'
        with self.assertRaisesRegex(RuntimeFault, 'measured_native_run_facts_invalid'): service.prepare_measured(inputs, context)
        inputs, context, _ = fixture(); context['confidence']['run']['observed_facts']['artifacts'][0]['name'] = 'unrelated'
        with self.assertRaises(RuntimeFault): service.prepare_measured(inputs, context)

    def test_artifact_metadata_cannot_diverge_from_run_facts_or_verified_zip(self):
        for changed in ({'digest': 'sha256:' + 'a' * 64}, {'size_in_bytes': 123},
                        {'size_in_bytes': True}, {'verified_zip_sha256': 'b' * 64}):
            inputs, context, _ = fixture()
            report = context['report_artifact']
            report.update(digest='sha256:' + 'c' * 64, size_in_bytes=1)
            context['confidence']['run']['observed_facts']['artifacts'][0] = deepcopy(report)
            report.update(changed)
            with self.subTest(changed=changed), self.assertRaisesRegex(RuntimeFault, 'measured_artifact_facts_invalid'):
                service.prepare_measured(inputs, context)

    def test_worker_recomputes_bytes_before_join_and_rejects_bad_traceability_gitblob(self):
        inputs, context, _ = fixture(); role = 'source/installed-tools.log'
        original = inputs[role]; inputs[role] = service.OriginalInput(original.receipt_facts, content=b'X' * len(original.content))
        binding = service.prepare_measured(inputs, context)
        with self.assertRaisesRegex(RuntimeFault, 'measured_original_digest_mismatch'):
            service.assess_measured(inputs, context, expected_binding=binding, verified_at=AT)
        inputs, context, _ = fixture(); context['confidence']['traceability']['git_blob_sha1'] = 'b' * 40
        with self.assertRaisesRegex(RuntimeFault, 'measured_traceability_binding_mismatch'): self.assess(inputs, context)

    def test_prepared_receipt_or_context_or_budget_drift_is_not_accepted(self):
        inputs, context, _ = fixture(); binding = service.prepare_measured(inputs, context)
        for field in ('receipt', 'runfacts', 'budget'):
            changed = deepcopy(context); adapted = dict(inputs); kwargs = {}
            if field == 'receipt':
                role = next(iter(changed['roles'])); changed['roles'][role]['receipt_digest'] = 'f' * 128
                adapted[role] = service.OriginalInput(changed['roles'][role], content=inputs[role].content)
            if field == 'runfacts': changed['confidence']['run']['capture_result_digest'] = 'f' * 128
            if field == 'budget': kwargs['small_byte_budget'] = 128 * 1024**2
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeFault, 'measured_binding_changed'):
                service.assess_measured(adapted, changed, expected_binding=binding, verified_at=AT, **kwargs)

    def test_unresolved_checks_cannot_mint_provenance_replay_or_attestation(self):
        inputs, context, _ = fixture(full=True)
        for name in service.evidence_trust.CHECK_IDS:
            context['confidence']['checks'][name] = {'result': 'pass', 'evidence_refs': ['unresolved-evidence-reference']}
        result = self.assess(inputs, context)
        for row in result['confidence']['checks']: self.assertNotEqual('pass', row['result'])
        for typed in result['container_evidence']['typed'].values():
            checks = {row['id']: row['result'] for row in typed['trust']['checks']}
            self.assertEqual('not_evaluated', checks['commit_matches_run'])
            self.assertEqual('not_evaluated', checks['artifact_belongs_to_run'])
            self.assertEqual('not_evaluated', checks['replay_key_unique'])
            self.assertEqual('not_evaluated', checks['attestation_signature_valid'])

    def test_reopened_large_original_cannot_change_after_initial_validation(self):
        inputs, context, _ = fixture(full=True); role = 'image-neo4j/image.tar'; original = inputs[role]; calls = 0
        @contextmanager
        def changed():
            nonlocal calls
            calls += 1
            with original.open_reader() as stream: data = stream.read()
            if calls > 1: data = b'X' + data[1:]
            with io.BytesIO(data) as stream: yield stream
        inputs[role] = service.OriginalInput(original.receipt_facts, open_reader=changed)
        with self.assertRaisesRegex(RuntimeFault, 'measured_evidence_invalid'): self.assess(inputs, context)

    def test_registry_checks_detect_postimport_role_and_service_mutation(self):
        raw = service._read('scripts/lib/measured_l1.py')
        self.assertTrue(service._registry_matches(raw)[1])
        inputs, context, _ = fixture()
        with patch.dict(service.measured_l1.FILES, {'source': ('changed-role.json',)}):
            self.assertFalse(service._registry_matches(raw)[1])
            with self.assertRaisesRegex(RuntimeFault, 'measured_helper_reload_required'): service.prepare_measured(inputs, context)
        with patch.object(service.measured_security, 'SERVICES', ('different-service',)):
            self.assertFalse(service._registry_matches(raw)[1])
        for name in ('CONTAINER_ROLES', 'LARGE_ROLES'):
            with self.subTest(registry=name), patch.object(service, name, frozenset({'changed/role'})):
                self.assertFalse(service._registry_matches(raw)[1])
                with self.assertRaisesRegex(RuntimeFault, 'measured_helper_reload_required'):
                    service.prepare_measured(inputs, context)

    def test_pax_and_gnu_extension_budgets_are_checked_before_parser_allocations(self):
        for kind in (tarfile.XHDTYPE, tarfile.GNUTYPE_LONGNAME):
            header = tarfile.TarInfo('metadata'); header.type = kind; header.size = 2048
            source = io.BytesIO(header.tobuf() + b'X' * 2048 + b'\0' * 1024)
            with self.subTest(kind=kind), patch.object(containers, 'MAX_TAR_METADATA_BYTES', 1024):
                with self.assertRaisesRegex(ValueError, 'Tar extension metadata exceeds'):
                    containers.verify_docker_archive(None, 'sha256:' + 'a' * 64, reader=source)
                self.assertLessEqual(source.tell(), 512)
        header = tarfile.TarInfo('metadata'); header.type = tarfile.GNUTYPE_LONGNAME; header.size = 700
        block = header.tobuf() + b'a' * 699 + b'\0' + b'\0' * 324
        source = io.BytesIO(block + block + b'\0' * 1024)
        with patch.object(containers, 'MAX_TAR_METADATA_BYTES', 1024), self.assertRaisesRegex(ValueError, 'Tar extension metadata exceeds'):
            containers.verify_docker_archive(None, 'sha256:' + 'a' * 64, reader=source)
        self.assertLessEqual(source.tell(), len(block) + 512)

    def test_streaming_reader_has_hard_original_boundary_and_checks_cancellation(self):
        image_id, data = image_original('fixture')
        class Bounded(io.BytesIO):
            def read(self, size=-1):
                self.assert_size(size)
                return super().read(size)
            def assert_size(self, size):
                if not 0 <= size <= 1024**2: raise AssertionError('unbounded read')
        self.assertEqual(1, containers.verify_docker_archive(None, image_id, 'a' * 40, reader=Bounded(data)))
        with self.assertRaises(containers.ContainerVerificationCancelled):
            containers.verify_docker_archive(None, image_id, reader=io.BytesIO(data), cancelled=lambda: True)
        inputs, context, _ = fixture()
        with self.assertRaises(JobCancelled) as raised: service.assess_measured(inputs, context, verified_at=AT, cancelled=lambda: True)
        self.assertTrue(raised.exception.cleanup_confirmed)

    def test_stream_profile_preserves_v1_small_roles_above16mib_and_pins_host_budget(self):
        inputs, context, legacy = fixture(); role = 'source/installed-tools.log'
        large_log = b'L' * (17 * 1024**2)
        legacy.change('source', 'installed-tools.log', large_log)
        for changed_role in (role, 'source/manifest.json'):
            raw = legacy.bundles['source'][0][changed_role.split('/', 1)[1]]
            facts = deepcopy(context['roles'][changed_role]); facts['sha256'] = hashlib.sha256(raw).hexdigest()
            facts['content_digest']['value'] = hashlib.sha512(raw).hexdigest(); facts['size_bytes'] = len(raw)
            if changed_role == role:
                facts['reference']['profile'] = 'axiom-original-stream-v1'
                @contextmanager
                def opened():
                    with io.BytesIO(large_log) as stream: yield stream
                inputs[changed_role] = service.OriginalInput(facts, open_reader=opened)
            else: inputs[changed_role] = service.OriginalInput(facts, content=raw)
            context['roles'][changed_role] = facts
        result = self.assess(inputs, context)
        self.assertEqual(len(large_log), result['originals'][role]['size_bytes'])
        self.assertEqual(service.SMALL_LIMIT, result['binding']['budgets']['small_per_original'])
        facts = deepcopy(context['roles'][role]); facts['reference']['profile'] = 'axiom-evidence-v1'
        context['roles'][role] = facts; inputs[role] = service.OriginalInput(facts, open_reader=opened)
        with self.assertRaises(RuntimeFault): service.prepare_measured(inputs, context)
        inputs, context, _ = fixture()
        for index, role in enumerate(list(inputs)[:2]):
            facts = deepcopy(context['roles'][role]); facts['size_bytes'] = 20 * 1024**2
            facts['reference']['profile'] = 'axiom-original-stream-v1'
            context['roles'][role] = facts
            @contextmanager
            def not_opened():
                raise AssertionError('budget must fail before reading originals')
                yield
            inputs[role] = service.OriginalInput(facts, open_reader=not_opened)
        with self.assertRaisesRegex(RuntimeFault, 'measured_small_aggregate_budget_exceeded'):
            service.prepare_measured(inputs, context, small_byte_budget=32 * 1024**2)

    def test_model_lru_and_prepared_schema_sources_are_checked_again(self):
        inputs, context, _ = fixture()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in service.SOURCE_FILES:
                target = root / name; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, target)
            with patch.object(service, 'ROOT', root), \
                    patch.object(service.evidence_trust, 'TRUST_MODEL_PATH', root / 'model/evidence/evidence-trust-model.yaml'), \
                    patch.object(assurance, 'PROFILE_PATH', root / 'model/evidence/control-evidence-assurance-profile.yaml'), \
                    patch.object(assurance, 'POLICY_PATH', root / 'model/evidence/evidence-freshness-policies.yaml'), \
                    patch.object(assurance, 'EVIDENCE_TYPES_PATH', root / 'model/evidence/evidence-types.yaml'):
                service.evidence_trust._trust_levels.cache_clear(); service.evidence_trust._trust_levels()
                path = root / 'model/evidence/evidence-trust-model.yaml'; model = yaml.safe_load(path.read_text())
                model['trust_levels'][1]['required_checks'].append('baseline_ref_resolved')
                path.write_text(yaml.safe_dump(model))
                result = self.assess(inputs, context)
                complete = [row for row in result['control_assurance']['controls'] if row['coverage'] == 'complete']
                self.assertTrue(complete)
                self.assertTrue(all(row['effective_level'] == 'unverified' for row in complete))
                binding = service.prepare_measured(inputs, context)
                schema = root / service.SCHEMA; schema.write_bytes(schema.read_bytes() + b'\n ')
                with self.assertRaisesRegex(RuntimeFault, 'measured_binding_changed'):
                    service.assess_measured(inputs, context, expected_binding=binding, verified_at=AT)

    def test_native_schema_rejects_approval_and_fake_repository_source_file(self):
        inputs, context, _ = fixture(); result = self.assess(inputs, context)
        validator = Draft202012Validator(json.loads((ROOT / service.SCHEMA).read_text()))
        changed = deepcopy(result); changed['production_approval'] = True
        with self.assertRaises(ValidationError): validator.validate(changed)
        changed = deepcopy(result); changed['control_assurance']['source_assessment']['source_file'] = 'status/fake.json'
        with self.assertRaises(ValidationError): validator.validate(changed)


if __name__ == '__main__': unittest.main()
