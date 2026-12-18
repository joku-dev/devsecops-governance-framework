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
        from copy import deepcopy
        import json, os
        fixture = consolidated_fixture.ConsolidatedJobsTests(methodName='runTest'); fixture.setUp()
        try:
            cutoff = history_source(fixture.base)
            original = fixture.base.captured(full=True)
            parent_request = {**original, 'profile': links.MEASURED, 'history_capture_job_id': cutoff['id'],
                'proof_jobs': {}, 'producer_context_jobs': {}}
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
            if os.environ.get('AXIOM_JOINED_TEST_EXPORT'):
                output = Path(os.environ['AXIOM_JOINED_TEST_EXPORT']); output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text(json.dumps({'classification': 'ACTUAL_COMMON_WORKERS_SPARSE_PROOFS_SYNTHETIC_PROVIDERS_NO_119_ATTESTATION_CREDIT',
                    'repository_id': fixture.repo, 'contracts': links.contracts(fixture.app, fixture.repo),
                    'capture_result': cutoff['result'], 'measured_job': parent,
                    'joined_job': {'id': job['id'], 'repository_id': fixture.repo, 'kind': job['kind'], 'state': job['state'], 'result': job['result']}}, indent=2) + '\n')
            fixture.app.originals.assert_quiescent()
        finally: fixture.doCleanups()
