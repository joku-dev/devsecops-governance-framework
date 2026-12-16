"""Actual new producer job through trusted adapters and separate signed context.

All endpoints, provider observations and roots are explicit SYNTHETIC fixtures.
The shared Ed25519 verifier, custody, stores, worker fence and SQL are real.
"""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
TEST = Path(__file__).resolve()
sys.path.insert(0, str(ROOT / 'tests/axiom_runtime'))
from test_axiom_runtime_assurance_proofs import fixture_source


class ProducerProofJobTests(unittest.TestCase):
    def test_actual_separate_context_source_tested_identity_and_historical_policy(self):
        self.isolated()

    def test_historical_context_reconstructed_from_actual_original_facts(self):
        self.isolated(historical=True)

    def isolated(self, *, historical=False):
        with tempfile.TemporaryDirectory(prefix='axiom-producer-proof-') as name:
            folder = Path(name); source, private = fixture_source(folder)
            result = subprocess.run([sys.executable, '-B', str(TEST), '--producer-child', str(source), str(private), str(folder)],
                env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'AXIOM_PRODUCER_HISTORICAL_CONTEXT_NEGATIVE':'1' if historical else '0'}, text=True, capture_output=True, timeout=180)
            self.assertEqual(result.returncode, 0, result.stdout + '\n' + result.stderr)
            print(result.stdout.strip(), flush=True)


def child(source, private, folder):
    sys.path[:0] = [str(source / 'scripts'), str(source / 'services/control-center-api')]
    from urllib.parse import urlsplit
    from cryptography.hazmat.primitives import serialization
    from lib.axiom_runtime.bootstrap import create_runtime
    from lib.axiom_runtime.contracts import repository_identity, principal_key, RuntimeFault
    from lib.axiom_runtime.ci import CIRegistry
    from lib.axiom_runtime.ci_providers import GitHubActionsAdapter
    from lib.axiom_runtime.providers import ProviderRegistry
    from lib.axiom_runtime import assurance_proofs as proof, producer_context as producer
    key = serialization.load_pem_private_key(private.read_bytes(), password=None)
    source_revision = 'a' * 40; tested_revision = 'b' * 40
    repository = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '9', 'path': 'team/app'}
    repo = repository_identity(repository)[0]; actor = principal_key('https://identity.example', 'operator')
    workflow = '.github/workflows/producer.yml'
    authority = {'profile': producer.AUTHORITY_PROFILE, 'roots': [{'issuer': 'SYNTHETIC-producer', 'key_id': 'SYNTHETIC-key',
        'algorithm': 'ed25519', 'status': 'active', 'valid_from': '2020-01-01T00:00:00Z', 'valid_until': '2100-01-01T00:00:00Z',
        'public_key_pem': key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode(),
        'scopes': [{'scm_provider': 'github', 'scm_instance': 'https://github.com', 'native_repository_id': '9', 'repository_path': 'team/app',
            'ci_provider': 'github-actions', 'ci_instance': 'https://github.com', 'workflow_ids': [workflow],
            'assertion_roles': ['build_execution'], 'subject_roles': ['evaluated_artifact']}]}]}
    resource = folder / 'independent-producer-authority.json'; resource.write_text(json.dumps(authority)); resource.chmod(0o600)
    config = {'state_root': str(folder / 'runtime'), 'database': {'driver': 'sqlite'}, 'repositories': [repository],
        'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(), 'producer_context_authority': {'resource': str(resource)},
        'oidc': {'issuer': 'https://identity.example', 'audience': 'axiom', 'jwks_url': 'https://identity.example/jwks', 'grants': {'operator': {repo: ['operator', 'viewer']}}},
        'originals': {'deployment_id': 'producer-proof-fixture', 'key_id': 'producer-proof-fixture', 'quota_bytes': 256 * 1024**2, 'max_original_bytes': 16 * 1024**2},
        'ci_streaming': {'max_archive_bytes': 8 * 1024**2, 'max_expanded_bytes': 16 * 1024**2, 'max_member_bytes': 4 * 1024**2}}
    def archive(files):
        sink = io.BytesIO()
        with zipfile.ZipFile(sink, 'w', compression=zipfile.ZIP_DEFLATED) as zipped:
            for name, body in sorted(files.items()): zipped.writestr(name, body)
        return sink.getvalue()
    subject = b'SYNTHETIC exact consumed build artifact'
    subject_archive = archive({'artifact.bin': subject})
    statement = {'profile': producer.PROFILE, 'algorithm': 'ed25519', 'statement': {
        'issuer': 'SYNTHETIC-producer', 'key_id': 'SYNTHETIC-key', 'issued_at': '2026-01-01T00:00:00Z',
        'repository': repository, 'ci': {'provider': 'github-actions', 'instance': 'https://github.com', 'workflow_id': workflow,
            'run_id': '42', 'job_id': '7', 'attempt': 1, 'attempt_semantics': 'specific_run_attempt'},
        'source_revision': source_revision, 'tested_checkout': {'commit': tested_revision, 'kind': 'git_commit'},
        'artifact': {'id': '7', 'name': 'SYNTHETIC-build', 'sha256': hashlib.sha256(subject_archive).hexdigest()},
        'subjects': [{'role': 'evaluated_artifact', 'subject_id': 'evaluated_artifact', 'sha256': hashlib.sha256(subject).hexdigest(), 'service': None}],
        'assertion_role': 'build_execution'}}
    statement['signature'] = base64.b64encode(key.sign(producer.signing_bytes(statement))).decode()
    context_archive = archive({'producer-context.json': json.dumps(statement).encode()})
    class Wire:
        def __init__(self): self.archives = {'7': subject_archive, '8': context_archive}
        def request(self, method, url, *, headers, payload=None):
            assert method == 'GET' and headers['Authorization'] == 'Bearer SYNTHETIC-TOKEN'
            path = urlsplit(url).path.removeprefix('/repos/team/app')
            if path == '': return {'id': 9, 'full_name': 'team/app', 'default_branch': 'main'}
            if path == '/actions/runs/42/attempts/1':
                return {'id': 42, 'run_attempt': 1, 'head_sha': source_revision, 'event': 'pull_request', 'path': workflow,
                    'status': 'completed', 'conclusion': 'success', 'repository': {'id': 9, 'full_name': 'team/app'}}
            if path == '/actions/runs/42/attempts/1/jobs':
                return {'jobs': [{'id': i, 'run_id': 42, 'head_sha': source_revision, 'name': 'SYNTHETIC', 'status': 'completed'} for i in (7, 8)]}
            if path == '/actions/runs/42/artifacts':
                return {'artifacts': [{'id': int(i), 'name': 'SYNTHETIC-build' if i == '7' else 'SYNTHETIC-context', 'expired': False,
                    'size_in_bytes': len(raw), 'digest': 'sha256:' + hashlib.sha256(raw).hexdigest(),
                    'workflow_run': {'id': 42, 'repository_id': 9, 'head_sha': source_revision}} for i, raw in self.archives.items()]}
            raw = b'{"SYNTHETIC":"consumed tested commit"}'
            blob = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
            tree = 'd' * 40
            if path in ('/git/commits/' + tested_revision, '/git/commits/' + 'c'*40): return {'sha': path.rsplit('/',1)[-1], 'tree': {'sha': tree}}
            if path == '/git/trees/' + tree: return {'sha': tree, 'truncated': False, 'tree': [{'path': 'consumed.json', 'mode': '100644', 'type': 'blob', 'sha': blob}]}
            if path == '/git/blobs/' + blob: return {'sha': blob, 'size': len(raw), 'encoding': 'base64', 'content': base64.b64encode(raw).decode()}
            raise AssertionError('unexpected actual adapter fixture resource ' + url)
        def download_to(self, url, sink, *, maximum_bytes, headers, redirect_origins=(), cancelled=lambda: False):
            identity = urlsplit(url).path.split('/')[-2]; body = self.archives[identity]
            assert len(body) <= maximum_bytes and not cancelled(); sink.write(body); return len(body)
    wire = Wire(); token = folder / 'provider.token'; token.write_text('SYNTHETIC-TOKEN'); token.chmod(0o600)
    app = create_runtime(config)
    profile = {'provider': 'github-actions', 'instance': 'https://github.com', 'native_id': '9', 'path': 'team/app', 'token_file': str(token)}
    app.ci = CIRegistry({repo: profile}, adapters={'github-actions': GitHubActionsAdapter(wire, wire)})
    app.providers = ProviderRegistry({repo: {'token_file': str(token)}}, wire)
    counter = 0
    def run(kind, payload):
        nonlocal counter
        counter += 1; idem = 'producer-case-' + str(counter)
        prepared = app.prepare_submission(kind, repo, payload, actor=actor, idempotency_key=idem)
        queued = app.jobs.submit(kind, repo, prepared, actor=actor, idempotency_key=idem)
        def handler(job, cancelled):
            try: return app.execute(job, cancelled)
            except BaseException:
                import traceback
                traceback.print_exc(); raise
        result = app.jobs.run_one({k: handler for k in app.handlers})
        assert result['id'] == queued['id'] and result['state'] == 'succeeded', result
        return result
    try:
        selector = {'run_id': '42', 'attempt': 1, 'revision': source_revision}
        facts = run('capture_ci_facts', selector)
        scm = run('capture_scm_source', {'commit': tested_revision, 'path': 'consumed.json'})
        collected = [run('collect_ci_originals', {**selector, 'job_id': i, 'artifact_id': i}) for i in ('7', '8')]
        request = {'profile': proof.PRODUCER, 'subject_kind': 'evaluated_artifact', 'run_facts_job_id': facts['id'],
            'source_job_id': scm['id'], 'subject': collected[0]['result']['members'][0]['reference'],
            'attestation': collected[1]['result']['members'][0]['reference']}
        # The fact job observes a different archive under the same ID/name.
        # Both separate acquisitions are valid in their own capture windows.
        for artifact_id in ('7', '8'):
            original = wire.archives[artifact_id]
            wire.archives[artifact_id] = original[:-1] + bytes([original[-1] ^ 1])
            other = run('capture_ci_facts', selector)
            wire.archives[artifact_id] = original
            changed = {**request, 'run_facts_job_id': other['id']}
            try:
                app.prepare_submission(proof.KIND, repo, changed, actor=actor,
                                       idempotency_key='conflicting-archive-' + artifact_id)
            except RuntimeFault as error:
                assert error.code == 'measured_job_observed_archive_mismatch', error.code
            else:
                raise AssertionError('conflicting proof archive accepted: ' + artifact_id)
        result = run(proof.KIND, request)
        assert all(row['result'] == 'pass' for row in result['result']['checks']), result['result']
        assert result['result']['replay']['outcome'] == 'new'
        with app.jobs.store.transaction(write=False) as session:
            value = proof._lookup(app, session, repo, result['result']['proof_id'])
        record = producer.verification_from_dict(value['verification']['producer_record'])
        assert record.context.source_revision == source_revision and record.context.tested_revision == tested_revision
        assert record.artifact_job_association == 'signed_scoped_assertion' and record.tested_revision_basis == 'signed_scoped_assertion'
        assert record.context.context_reference != record.context.subject_reference
        proof.validate_snapshot(app, result)
        if os.environ.get('AXIOM_PRODUCER_HISTORICAL_CONTEXT_NEGATIVE')=='1':
            # Genuine wrong consumed target is refused by the actual fresh verifier.
            changed_source=run('capture_scm_source',{'commit':'c'*40,'path':'consumed.json'})
            wrong_request={**request,'source_job_id':changed_source['id']}
            diagnosed=run(proof.KIND,wrong_request)
            with app.jobs.store.transaction(write=False) as session:
                bad=proof._lookup(app,session,repo,diagnosed['result']['proof_id'])
            assert bad['verification']['admissible'] is False
            assert next(row['result'] for row in bad['verification']['checks'] if row['id']=='context_matches')=='fail'
            # Re-sealed received material can recompute only UNSIGNED local fields;
            # the genuine producer envelope/signature and testedB assertion stay exact.
            from copy import deepcopy
            from dataclasses import replace
            from lib.axiom_runtime.contracts import digest
            forged=deepcopy(bad)
            changed_record=producer._seal(replace(record,context=replace(record.context,binding_sha512=digest(forged['input'])),
                verified_at=forged['recorded_at'],record_digest=''))
            verification=forged['verification']
            verification.update(checks=[{'id':row.id,'result':row.result} for row in changed_record.checks],
                legacy_signature_status='pass',expected_context=producer.to_dict(changed_record)['context'],
                physical_identity_complete=True,admissible=True,producer_record=producer.to_dict(changed_record),
                execution_key=digest(proof._producer_physical(forged['input'],verification['signed_ci_job_id'])))
            verification['claim_digest']=digest(proof._producer_claim(forged['input'],changed_record,verification['expected_subject']['digest']))
            forged['replay']={**value['replay'],'outcome':'duplicate'}
            assert changed_record.context.tested_revision=='b'*40 and forged['input']['producer_source']['commit']=='c'*40
            assert changed_record.raw_sha512==record.raw_sha512 and changed_record.statement_sha512==record.statement_sha512
            try:proof._historical(app,forged,lambda:None)
            except RuntimeFault as error:assert error.code=='assurance_proof_historical_producer_context_mismatch',error.code
            else:raise AssertionError('signed testedB accepted for immutable consumedC')
            mismatched=deepcopy(value)
            mismatched['verification']['expected_subject']['digest']='0'*64
            mismatched['verification']['claim_digest']=digest(proof._producer_claim(mismatched['input'],record,'0'*64))
            try:proof._historical(app,mismatched,lambda:None)
            except RuntimeFault as error:assert error.code=='assurance_proof_historical_producer_context_mismatch',error.code
            else:raise AssertionError('expected digest detached from original signed subject')
            print(json.dumps({'actual_historical_context_and_subject_digest_mismatch_refused':True,
                'fresh_actual_verifier_wrong_context_diagnostic':True,'original_signature_unchanged':True,
                'scope':'Real retained originals and source/facts; direct historical semantic-validator negatives, not a forged SQL witness'}),flush=True)
        # Authority revocation never rewrites an already recorded verification.
        authority['roots'][0]['status'] = 'revoked'; resource.write_text(json.dumps(authority))
        proof.validate_snapshot(app, result)
        denied = run(proof.KIND, request)
        assert denied['result']['replay']['outcome'] == 'not_evaluated'
        assert any(row['result'] == 'fail' for row in denied['result']['checks'])
        with app.jobs.store.transaction(write=False) as session:
            assert session.execute('SELECT COUNT(*) AS n FROM axiom_runtime_assurance_replay').fetchone()['n'] == 1
        # Request-shaped authority/context/clock fields cannot enter preparation.
        for field in ('expected_context', 'authority', 'evaluated_at'):
            try: app.prepare_submission(proof.KIND, repo, {**request, field: {}}, actor=actor)
            except RuntimeFault: pass
            else: raise AssertionError('caller trusted input admitted')
        print(json.dumps({'actual_new_producer_job': 'pass', 'source_tested_separate': True,
            'separate_context_artifact': True, 'historical_after_revocation': True, 'current_revoked_not_admitted': True,
            'backend': 'SQLite', 'scope': 'SYNTHETIC roots/providers; no operational authority or full joined assessment qualification'}))
    finally: app.close()


if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] == '--producer-child':
    child(*(Path(value) for value in sys.argv[2:]))
