"""Actual complete native family joins; synthetic provider original fixtures.

No mocked technical engine/protected helper. Sparse proof maps explicitly retain
unknown issuer/replay context rather than inventing acceptance or freshness.
"""
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import unittest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import test_axiom_runtime_measured_jobs as measured_fixture
import test_axiom_runtime_consolidated_jobs as consolidated_fixture
from lib.axiom_runtime import assurance_links as links, assurance_join_jobs as joins


def actual_job(fixture, kind, payload):
    fixture.counter += 1; key = 'joined-family-' + str(fixture.counter)
    prepared = fixture.app.prepare_submission(kind, fixture.repo, payload, actor=fixture.actor, idempotency_key=key)
    submitted = fixture.app.jobs.submit(kind, fixture.repo, prepared, actor=fixture.actor, idempotency_key=key)
    def handler(job, cancelled):
        try: return fixture.app.execute(job, cancelled)
        except BaseException:
            import traceback
            traceback.print_exc(); raise
    job = fixture.app.jobs.run_one({k: handler for k in fixture.app.handlers})
    fixture.assertEqual(job['id'], submitted['id']); fixture.assertEqual(job['state'], 'succeeded', job['error'])
    return job


def history_source(fixture):
    root = fixture.folder / 'SYNTHETIC-complete-cutoff'; root.mkdir()
    (root / 'README.md').write_text('SYNTHETIC finite genuinely empty historical source\n')
    key = Ed25519PrivateKey.generate(); private = fixture.folder / 'source-key'
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH, serialization.NoEncryption())); private.chmod(0o600)
    allowed = fixture.folder / 'allowed-signers'; allowed.write_bytes(b'SYNTHETIC ' + key.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH) + b'\n'); allowed.chmod(0o600)
    def git(*args): return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.PIPE).decode().strip()
    git('init', '-q'); git('add', '.')
    git('-c', 'user.name=SYNTHETIC', '-c', 'user.email=SYNTHETIC@example.invalid', '-c', 'gpg.format=ssh', '-c', 'user.signingkey=' + str(private), 'commit', '-q', '-S', '-m', 'SYNTHETIC complete empty cutoff')
    fixture.config['assurance_history'] = {'sources': [{'source_id': 'SYNTHETIC-cutoff', 'revision': git('rev-parse', 'HEAD'),
        'kind': 'git', 'root': str(root), 'allowed_signers_file': str(allowed)}]}
    return actual_job(fixture, 'capture_assurance_history', {'source_id': 'SYNTHETIC-cutoff', 'revision': git('rev-parse', 'HEAD')})


def audit_inputs(fixture, *, full, invalid_execution=False):
    """SYNTHETIC source signatures and separate proof archive, real custody and jobs."""
    import base64
    import hashlib
    import io
    import json
    from unittest.mock import patch
    import zipfile
    from lib.axiom_runtime import assurance_proofs as proof, producer_context as producer

    key = Ed25519PrivateKey.generate()
    workflow = '.github/workflows/l1-measured-evidence.yml'
    scope = dict(scm_provider='github', scm_instance='https://github.com', native_repository_id='9',
                 repository_path=fixture.repository['path'], ci_provider='github-actions', ci_instance='https://github.com',
                 workflow_ids=[workflow], assertion_roles=['scan_execution'], subject_roles=list(producer.AUDIT_MEMBERS))
    root = dict(issuer='SYNTHETIC-audit', key_id='test', algorithm='ed25519', status='active',
                valid_from='2020-01-01T00:00:00Z', valid_until='2100-01-01T00:00:00Z', scopes=[scope],
                public_key_pem=key.public_key().public_bytes(serialization.Encoding.PEM,
                                                             serialization.PublicFormat.SubjectPublicKeyInfo).decode())
    resource = fixture.folder / 'audit-policy.json'
    resource.write_text(json.dumps(dict(profile=producer.AUTHORITY_PROFILE, roots=[root])))
    resource.chmod(0o600)
    fixture.config['producer_context_authority'] = {'resource': str(resource)}

    class AuditWire(measured_fixture.Wire):
        def __init__(self, legacy, inputs):
            raw, artifact = legacy.bundles['source']
            report = json.loads(raw['dependency-audit.json'])
            for row in report['dependencies']:
                row['version'] = '1.0'
            legacy.change('source', 'dependency-audit.json', report)
            legacy.change('source', 'dependency-audit.execution.json', dict(
                exit_code=0, execution_ok=True, command=['python', '-m', 'pip_audit', '--require-hashes', '--disable-pip',
                    '--format', 'json', '--output', 'dependency-audit.json', '-r', 'application-requirements.lock']))
            super().__init__(legacy, inputs)
            signed = io.BytesIO()
            with zipfile.ZipFile(signed, 'w') as archive:
                for kind, filename in producer.AUDIT_MEMBERS.items():
                    statement = dict(issuer=root['issuer'], key_id=root['key_id'], issued_at='2026-01-01T00:00:00Z',
                        repository=fixture.repository, source_revision='a'*40, tested_checkout=dict(commit='a'*40, kind='git_commit'),
                        ci=dict(provider='github-actions', instance='https://github.com', workflow_id=workflow, run_id='42',
                                job_id='7', attempt=1, attempt_semantics='specific_run_attempt'),
                        artifact=dict(id=str(artifact['id']), name='l1-source',
                                      sha256=hashlib.sha256(self.archives[str(artifact['id'])]).hexdigest()),
                        subjects=[dict(role=kind, subject_id=kind, sha256=hashlib.sha256(raw[filename]).hexdigest(), service=None)],
                        assertion_role='scan_execution')
                    env = dict(profile=producer.PROFILE, algorithm='ed25519', statement=statement)
                    signer = Ed25519PrivateKey.generate() if invalid_execution and kind == 'dependency_audit_execution' else key
                    env['signature'] = base64.b64encode(signer.sign(producer.signing_bytes(env))).decode()
                    archive.writestr(filename + '.proof', json.dumps(env))
            self.archives['901'] = signed.getvalue()
            self.artifacts.append(dict(artifact, id=901, name='SYNTHETIC-audit-proofs',
                size_in_bytes=len(self.archives['901']), digest='sha256:' + hashlib.sha256(self.archives['901']).hexdigest()))

    with patch.object(measured_fixture, 'Wire', AuditWire):
        base = fixture.captured(full=full)
    captured = actual_job(fixture, 'collect_ci_originals',
                          dict(run_id='42', attempt=1, revision='a'*40, job_id='7', artifact_id='901'))
    refs = {row['name']: row['reference'] for row in captured['result']['members']}
    selected = {}
    for kind, filename in producer.AUDIT_MEMBERS.items():
        name = 'source/' + filename
        job = actual_job(fixture, proof.KIND, dict(profile=proof.PRODUCER, subject_kind=kind,
            run_facts_job_id=base['run_facts_job_id'], source_job_id=base['source_job_id'],
            subject=base['originals'][name], attestation=refs[filename + '.proof']))
        expected = 'not_evaluated' if invalid_execution and kind == 'dependency_audit_execution' else 'new'
        fixture.assertEqual(job['result']['replay']['outcome'], expected)
        proof.validate_snapshot(fixture.app, job)
        selected[name] = job['id']
    return base, selected


class JoinedMeasuredFamilyTests(unittest.TestCase):
    def assert_unproved_linked2(self, linked):
        # Linked2 records reservations on authenticated aggregate groups.
        # Empty proof maps preserve missing issuer/current-policy evidence;
        # they never become first-slot eligibility through a DTO migration.
        self.assertTrue(linked['replay_groups'])
        self.assertTrue(all(not group['decision']['reservation_eligible']
                            for group in linked['replay_groups']))
        for role in linked['roles']:
            self.assertEqual(role['proof_diagnostics'], [])
            checks = {check['id']: check['result'] for check in role['model_checks']}
            self.assertEqual(checks['attestation_issuer_trusted'], 'not_evaluated')
            self.assertNotEqual(role['effective_level'], 'attested')
            self.assertEqual(checks['replay_key_unique'], role['replay']['check']['result'])

    def test_audit_origin_cannot_mix_jobs_or_uploads(self):
        from copy import deepcopy
        from lib.axiom_runtime.contracts import RuntimeFault
        from lib.axiom_runtime.assurance_links import AUDIT_ROLES
        selected = dict(zip(AUDIT_ROLES, ('report', 'execution')))
        payload = {'producer_context_jobs': selected}
        docs = {job: {'input': {'role': {'subject_kind': links.role_semantics(role)[0]}},
                      'verification': {'signed_ci_job_id': '7', 'expected_context': {
                          'artifact_id': '2', 'artifact_name': 'l1-source', 'artifact_sha256': 'a'*64}}}
                for role, job in selected.items()}
        joins._audit_pair(payload, docs)
        for field in ('signed_ci_job_id', 'artifact_id', 'artifact_sha256', 'artifact_name'):
            changed = deepcopy(docs)
            row = changed['execution']['verification']
            target = row if field == 'signed_ci_job_id' else row['expected_context']
            target[field] = 'other'
            with self.assertRaisesRegex(RuntimeFault, 'audit_origin_mismatch'):
                joins._audit_pair(payload, changed)

    def test_invalid_execution_downgrades_010_even_with_valid_report(self):
        fixture = measured_fixture.MeasuredJobsTests(methodName='runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        cutoff = history_source(fixture)
        base, selected = audit_inputs(fixture, full=False, invalid_execution=True)
        request = dict(base, profile=links.MEASURED, history_capture_job_id=cutoff['id'],
                       proof_jobs={}, producer_context_jobs=selected)
        job = actual_job(fixture, 'assess_measured', request)
        result = job['result']['assessment']['measured_result']
        checks = {r['role']: {c['id']: c['result'] for c in r['model_checks']} for r in result['linked_assurance']['roles']}
        self.assertEqual(checks['source/dependency-audit.json']['attestation_signature_valid'], 'pass')
        self.assertEqual(checks['source/dependency-audit.execution.json']['attestation_signature_valid'], 'fail')
        control = next(c for c in result['control_assurance']['controls'] if c['control_id'] == 'DSCB-L1-REQ-010')
        self.assertEqual(control['attestation'], 'fail')
        self.assertEqual(control['assessment'], 'findings')

    def test_paired_audit_jobs_and_retained_measured_assessment(self):
        from lib.axiom_runtime.contracts import RuntimeFault
        fixture = measured_fixture.MeasuredJobsTests(methodName='runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        cutoff = history_source(fixture)
        base, selected = audit_inputs(fixture, full=False)
        request = dict(base, profile=links.MEASURED, history_capture_job_id=cutoff['id'],
                       proof_jobs={}, producer_context_jobs=selected)
        report, execution = selected
        for bad in ({report: selected[report]}, {execution: selected[execution]},
                    {report: selected[report], execution: selected[report]}):
            with self.assertRaisesRegex(RuntimeFault, 'audit_pair_required'):
                joins._request('assess_measured', dict(request, producer_context_jobs=bad))
        with self.assertRaisesRegex(RuntimeFault, 'proof_role_original_mismatch'):
            actual_job(fixture, 'assess_measured', dict(request, producer_context_jobs={
                report: selected[execution], execution: selected[report]}))
        job = actual_job(fixture, 'assess_measured', request)
        result = job['result']['assessment']['measured_result']
        linked = result['linked_assurance']
        rows = {r['role']: r for r in linked['roles']}
        for role, identifier in selected.items():
            self.assertEqual(rows[role]['proof_job_ids'], [identifier])
            checks = {v['id']: v['result'] for v in rows[role]['model_checks']}
            for key in ('attestation_signature_valid', 'attestation_subject_matches', 'attestation_issuer_trusted'):
                self.assertEqual(checks[key], 'pass')
        control = next(c for c in result['control_assurance']['controls'] if c['control_id'] == 'DSCB-L1-REQ-010')
        self.assertEqual(len(control['evidence'][0]['evidence_refs']), 6)
        self.assertEqual(control['attestation'], 'not_evaluated')
        self.assertFalse(any(linked['authority'].values()))
        from lib.axiom_runtime import native_joined_reports
        saved, _ = native_joined_reports.parent(fixture.app, fixture.repo, job['id'], verify_originals=True)
        files = native_joined_reports.render(saved['result'], saved['kind'], fixture.app.jobs.repository(fixture.repo),
                                             '1'*128, parent_job=saved)
        for role in selected:
            self.assertIn(role.encode(), files['public']['report.md'])

    def test_complete94_and105_actual_originals_keep_unknowns_and_historical_roles(self):
        for full in (False, True):
            with self.subTest(full=full):
                fixture = measured_fixture.MeasuredJobsTests(methodName='runTest'); fixture.setUp()
                try:
                    cutoff = history_source(fixture)
                    base = fixture.captured(full=full)
                    request = {**base, 'profile': links.MEASURED, 'history_capture_job_id': cutoff['id'],
                        'proof_jobs': {}, 'producer_context_jobs': {}}
                    job = actual_job(fixture, 'assess_measured', request)
                    result = job['result']['assessment']['measured_result']; linked = result['linked_assurance']
                    self.assertEqual(len(linked['roles']), 105 if full else 94)
                    self.assertEqual(result['coverage']['original_count'], 105 if full else 94)
                    self.assertEqual(len(result['control_assurance']['controls']), 16)
                    self.assertEqual(len(linked['technical_summary']), 16)
                    self.assertEqual(linked['evidence_trust'], 'integrity_verified')
                    self.assert_unproved_linked2(linked)
                    self.assertTrue(all(value is False for value in linked['authority'].values()))
                    self.assertEqual(result['base_result']['profile'], measured_fixture.measured_assurance.PROFILE)
                    joins.validate_snapshot(fixture.app, job)
                    fixture.app.originals.assert_quiescent()
                finally: fixture.doCleanups()

    def test_staging_proof_uses_its_own_run_facts(self):
        from lib.axiom_runtime import assurance_proofs as proof
        fixture = consolidated_fixture.ConsolidatedJobsTests(methodName='runTest')
        fixture.setUp()
        try:
            cutoff = history_source(fixture.base)
            # A syntactically valid but untrusted synthetic statement must
            # remain reviewable without elevating the staging result.
            def signed_member(raw):
                import base64, hashlib, json
                from lib.evidence_attestation import canonical_statement
                role = sorted(set(raw) - {'compose'})[0]
                statement = {'repository_id': fixture.base.repository['path'], 'commit_id': 'b' * 40,
                    'run_id': '77', 'run_attempt': 2, 'artifact_name': 'synthetic-staging-evidence',
                    'subject': {'id': 'evaluated_artifact', 'algorithm': 'sha256',
                                'digest': hashlib.sha256(raw[role]).hexdigest()}}
                signature = Ed25519PrivateKey.generate().sign(canonical_statement(statement))
                document = {'schema_version': '0.1.0', 'format': 'governance-evidence-attestation-json-v0.1',
                    'issuer': 'SYNTHETIC-untrusted', 'key_id': 'synthetic-staging', 'signed_at': '2026-01-01T00:00:00Z',
                    'statement': statement, 'signature': base64.b64encode(signature).decode()}
                return {'SYNTHETIC-attestation.json': json.dumps(document).encode()}
            base, parent, acquisition = fixture.captured_archive(extra_members=signed_member)
            self.assertEqual('42', parent['result']['assessment']['measured_result']['measured_assessment']['run']['id'])
            facts = actual_job(fixture.base, 'capture_ci_facts',
                               {'run_id': '77', 'attempt': 2, 'revision': 'b' * 40})
            source = actual_job(fixture.base, 'capture_scm_source',
                                {'commit': 'b' * 40, 'path': 'deployment/staging/compose.yml'})
            signature = next(m['reference'] for m in acquisition['result']['members']
                             if m['name'] == 'stage/SYNTHETIC-attestation.json')
            role = sorted(base['staging_originals'])[0]
            selected = actual_job(fixture.base, proof.KIND, {
                'profile': proof.LEGACY, 'subject_kind': 'evaluated_artifact',
                'run_facts_job_id': facts['id'], 'source_job_id': source['id'],
                'subject': base['staging_originals'][role], 'attestation': signature})
            request = {**base, 'profile': links.CONSOLIDATED, 'history_capture_job_id': cutoff['id'],
                       'proof_jobs': {role: selected['id']}, 'producer_context_jobs': {}}
            job = actual_job(fixture.base, 'assess_consolidated', request)
            linked = job['result']['assessment']['consolidated_result']['linked_assurance']
            item = next(row for row in linked['roles'] if row['role'] == role)
            self.assertTrue(item['proof_diagnostics'])
            self.assertNotEqual('attested', item['effective_level'])
            self.assertTrue(all(value is False for value in linked['authority'].values()))
            joins.validate_snapshot(fixture.app, job)
        finally:
            fixture.doCleanups()

    def test_actual_consolidated14_distinct_staging_context_and_recorded_parent_remain(self):
        fixture = consolidated_fixture.ConsolidatedJobsTests(methodName='runTest'); fixture.setUp()
        try:
            cutoff = history_source(fixture.base)
            base, parent, acquisition = fixture.captured_archive()
            request = {**base, 'profile': links.CONSOLIDATED, 'history_capture_job_id': cutoff['id'],
                'proof_jobs': {}, 'producer_context_jobs': {}}
            job = actual_job(fixture.base, 'assess_consolidated', request)
            result = job['result']['assessment']['consolidated_result']; linked = result['linked_assurance']
            self.assertEqual(len(linked['roles']), 108)
            self.assertEqual(sum(row['role'].startswith('measured:') for row in linked['roles']), 94)
            self.assertEqual(len(linked['technical_summary']), 16)
            self.assertEqual(result['base_result']['measured_result'], parent['result']['assessment']['measured_result'])
            self.assert_unproved_linked2(linked)
            self.assertTrue(all(value is False for value in linked['authority'].values()))
            joins.validate_snapshot(fixture.app, job)
            fixture.app.originals.assert_quiescent()
        finally: fixture.doCleanups()

    def test_actual_joined105_parent_to119_consolidated_roles_no_reference_override(self):
        self.consolidate_parent(audit=False)

    def test_paired_audit_inherited_by_consolidation(self):
        self.consolidate_parent(audit=True)

    def consolidate_parent(self, *, audit):
        from copy import deepcopy
        import json, os
        fixture = consolidated_fixture.ConsolidatedJobsTests(methodName='runTest'); fixture.setUp()
        try:
            cutoff = history_source(fixture.base)
            original, selected = audit_inputs(fixture.base, full=True) if audit else (fixture.base.captured(full=True), {})
            parent_request = {**original, 'profile': links.MEASURED, 'history_capture_job_id': cutoff['id'],
                'proof_jobs': {}, 'producer_context_jobs': selected}
            parent = actual_job(fixture.base, 'assess_measured', parent_request); saved = deepcopy(parent)
            inner = parent['result']['assessment']['measured_result']
            raw = consolidated_fixture.fixture.original_bytes(inner['base_result'], verified_at=datetime.now(timezone.utc).isoformat())
            wire = consolidated_fixture.StagingArchiveWire(consolidated_fixture.SourceWire(fixture.base.wire, raw), raw)
            token = fixture.folder / 'provider.token'
            fixture.app.providers = consolidated_fixture.ProviderRegistry({fixture.repo: {'token_file': str(token)}}, wire)
            profile = {'provider': 'github-actions', 'instance': 'https://github.com', 'native_id': '9',
                'path': fixture.base.repository['path'], 'token_file': str(token)}
            fixture.app.ci = consolidated_fixture.CIRegistry({fixture.repo: profile}, adapters={
                'github-actions': consolidated_fixture.GitHubActionsAdapter(wire, wire)})
            acquired = actual_job(fixture.base, 'collect_ci_originals', {'run_id': '77', 'attempt': 2,
                'revision': 'b' * 40, 'job_id': '8', 'artifact_id': '900'})
            compose = actual_job(fixture.base, 'capture_scm_source', {'commit': 'a' * 40, 'path': 'deployment/staging/compose.yml'})
            request = {'profile': links.CONSOLIDATED, 'measured_job_id': parent['id'],
                'staging_originals': {member['name'].removeprefix('stage/'): member['reference'] for member in acquired['result']['members']},
                'compose_original': compose['result']['original_reference'], 'history_capture_job_id': cutoff['id'],
                'proof_jobs': {}, 'producer_context_jobs': {}}
            job = actual_job(fixture.base, 'assess_consolidated', request)
            result = job['result']['assessment']['consolidated_result']; linked = result['linked_assurance']
            self.assertEqual(len(linked['roles']), 119)
            self.assertEqual(sum(row['role'].startswith('measured:') for row in linked['roles']), 105)
            self.assertEqual(result['measured_result'], inner)
            self.assertEqual(fixture.app.jobs.get(parent['id']), saved)
            if audit:
                rows = {r['role']: r for r in linked['roles']}
                for role, identifier in selected.items():
                    self.assertEqual(rows['measured:' + role]['proof_job_ids'], [identifier])
            else:
                self.assert_unproved_linked2(linked)
            self.assertTrue(all(value is False for value in linked['authority'].values()))
            # The full history must authenticate this very job and its joined
            # parent. A second observation must not inherit the previous proof.
            from lib.axiom_runtime.contracts import RuntimeFault
            joins.validate_snapshot(fixture.app, job)
            changed = deepcopy(job)
            changed['attempt'] += 1
            with self.assertRaisesRegex(RuntimeFault, 'historical_job_changed'):
                joins.validate_snapshot(fixture.app, changed)
            if not audit and os.environ.get('AXIOM_JOINED_TEST_EXPORT'):
                output = Path(os.environ['AXIOM_JOINED_TEST_EXPORT']); output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text(json.dumps({'classification': 'ACTUAL_COMMON_WORKERS_SPARSE_PROOFS_SYNTHETIC_PROVIDERS_NO_119_ATTESTATION_CREDIT',
                    'repository_id': fixture.repo, 'contracts': links.contracts(fixture.app, fixture.repo),
                    'capture_result': cutoff['result'], 'measured_job': parent,
                    'joined_job': {'id': job['id'], 'repository_id': fixture.repo, 'kind': job['kind'], 'state': job['state'], 'result': job['result']}}, indent=2) + '\n')
            fixture.app.originals.assert_quiescent()
        finally: fixture.doCleanups()
