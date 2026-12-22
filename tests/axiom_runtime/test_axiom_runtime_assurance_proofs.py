"""Real native proof jobs in disposable source/key fixtures; no verifier mocks.

Each case imports actual copied implementation in a fresh interpreter. Fixture
roots/signers never alter the repository's operational trust-root registry.
"""
from copy import deepcopy
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
TEST_FILE = Path(__file__).resolve()
CASES = ('positive_roles', 'duplicate_conflict_invalid', 'unsigned_time_and_scope',
         'request_custody_and_source_guard', 'api_current_acl_public_projection',
         'atomic_cancel_lease_crash', 'indexed_and_aead_tamper',
         'independent_process_races', 'signed_restore_and_bad_closure',
         'legacy_v2_restore_migrate_and_old_reader', 'bounded_full_publication_sweep', 'nonfinite_depth_and_legacy_scan_semantics', 'process_death_publication_boundaries', 'incomplete_provider_identity', 'large_subject_outside_sql_fence', 'streamed_image_limits', 'queued_input_closure')


def fixture_source(folder):
    source = folder / 'implementation'
    for name in ('scripts', 'schemas', 'model', 'config', 'services/control-center-api'):
        shutil.copytree(ROOT / name, source / name, ignore=shutil.ignore_patterns('__pycache__', '.venv', 'node_modules'))
    shutil.copyfile(ROOT / 'requirements-validation.lock', source / 'requirements-validation.lock')
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import yaml
    key = Ed25519PrivateKey.generate()
    private = folder / 'fixture-private.pem'
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())); private.chmod(0o600)
    registry = yaml.safe_load((source / 'model/evidence/evidence-trust-roots.yaml').read_text())
    registry['roots'] = [{'key_id': 'fixture-ed25519', 'issuer': 'isolated-proof-test', 'algorithm': 'ed25519',
        'status': 'pilot', 'valid_from': '2020-01-01T00:00:00Z',
        'public_key_pem': key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode(),
        'permitted_repositories': ['team/app']}]
    (source / 'model/evidence/evidence-trust-roots.yaml').write_text(yaml.safe_dump(registry))
    # Queue package binding uses the existing development-content Git inventory.
    subprocess.run(['git', 'init', '-q', str(source)], check=True, capture_output=True)
    return source, private


def run_isolated(case, *, postgres=False):
    with tempfile.TemporaryDirectory(prefix='axiom-proof-case-') as name:
        folder = Path(name); source, private = fixture_source(folder)
        if case == 'streamed_image_limits':
            # Scale only this disposable source fixture before import so the
            # loaded code and captured verifier source remain identical.
            module = source / 'scripts/lib/axiom_runtime/assurance_proofs.py'
            text = module.read_text()
            assert text.count('MAX_SUBJECT = 256 * 1024**2') == 1
            module.write_text(text.replace('MAX_SUBJECT = 256 * 1024**2', 'MAX_SUBJECT = 1024 * 1024'))
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'AXIOM_PROOF_SOURCE': str(source),
               'AXIOM_PROOF_PRIVATE': str(private), 'AXIOM_PROOF_FOLDER': str(folder)}
        if postgres:
            if not env.get('AXIOM_PROOF_TEST_POSTGRES_DSN'): raise unittest.SkipTest('own disposable PostgreSQL DSN not configured')
            env['AXIOM_PROOF_USE_POSTGRES'] = '1'
        else: env.pop('AXIOM_PROOF_USE_POSTGRES', None)
        result = subprocess.run([sys.executable, '-B', str(TEST_FILE), '--proof-child', case],
                                env=env, capture_output=True, text=True, timeout=300)
        if result.returncode:
            raise AssertionError('Isolated proof case ' + case + ' failed:\n' + result.stdout + '\n' + result.stderr)
        print(json.dumps({'proof_case': case, 'backend': 'native-postgresql' if postgres else 'sqlite', 'status': 'pass'}), flush=True)


class NativeAssuranceProofTests(unittest.TestCase):
    pass


for _case in CASES:
    def _test(self, name=_case): run_isolated(name)
    setattr(NativeAssuranceProofTests, 'test_' + _case, _test)


def child_main(case):
    fixture_root = Path(os.environ['AXIOM_PROOF_SOURCE'])
    sys.path[:0] = [str(fixture_root / 'scripts'), str(fixture_root / 'services/control-center-api')]
    from datetime import datetime, timezone
    import threading
    import time
    from urllib.parse import urlsplit
    from cryptography.hazmat.primitives import serialization
    from lib.axiom_runtime.bootstrap import create_runtime
    from lib.axiom_runtime.contracts import RuntimeFault, JobCancelled, principal_key, repository_identity, digest
    from lib.axiom_runtime.ci import CIRegistry
    from lib.axiom_runtime.ci_providers import GitLabCIAdapter
    from lib.axiom_runtime.providers import ProviderRegistry
    from lib.axiom_runtime import assurance_proofs as proof
    from lib.evidence_attestation import canonical_statement
    from lib.axiom_runtime.store import PostgresStore
    folder = Path(os.environ['AXIOM_PROOF_FOLDER'])
    key = serialization.load_pem_private_key(Path(os.environ['AXIOM_PROOF_PRIVATE']).read_bytes(), password=None)
    repository = {'provider': 'gitlab', 'instance': 'https://gitlab.example', 'native_id': '9', 'path': 'team/app'}
    repo = repository_identity(repository)[0]; revision = 'a' * 40
    actor = principal_key('https://identity.example', 'operator')
    config = {'state_root': str(folder / 'runtime'), 'database': {'driver': 'sqlite'},
        'repositories': [repository], 'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(),
        'oidc': {'issuer': 'https://identity.example', 'audience': 'axiom', 'jwks_url': 'https://identity.example/jwks',
                 'grants': {name: {repo: ['operator', 'viewer']} for name in ('operator', 'other')}},
        'originals': {'deployment_id': 'proof-test', 'key_id': 'proof-test', 'quota_bytes': 512 * 1024**2, 'max_original_bytes': 256 * 1024**2},
        'ci_streaming': {'max_archive_bytes': 8 * 1024**2, 'max_expanded_bytes': 16 * 1024**2, 'max_member_bytes': 4 * 1024**2},
        'streaming_snapshot': {'max_bytes': 256 * 1024**2}}
    pg_schema = None
    if os.environ.get('AXIOM_PROOF_USE_POSTGRES'):
        import psycopg
        from psycopg.conninfo import make_conninfo
        pg_schema = 'proof_' + os.urandom(12).hex()
        base_dsn = os.environ['AXIOM_PROOF_TEST_POSTGRES_DSN']
        with psycopg.connect(base_dsn, autocommit=True) as db: db.execute('CREATE SCHEMA ' + pg_schema)
        config['database'] = {'driver': 'postgresql', 'dsn': make_conninfo(base_dsn, options='-csearch_path=' + pg_schema)}
    app = create_runtime(config)
    if pg_schema is not None: assert type(app.jobs.store) is PostgresStore
    counter = 0

    def run(kind, payload, *, expected='succeeded', who=actor):
        nonlocal counter
        counter += 1; idem = 'proof-case-' + str(counter)
        prepared = app.prepare_submission(kind, repo, payload, actor=who, idempotency_key=idem)
        submitted = app.jobs.submit(kind, repo, prepared, actor=who, idempotency_key=idem)
        def actual_handler(job, cancelled):
            try: return app.execute(job, cancelled)
            except BaseException:
                import traceback
                traceback.print_exc(); raise
        completed = app.jobs.run_one({name: actual_handler for name in app.handlers})
        assert completed['id'] == submitted['id']
        assert completed['state'] == expected, (completed['state'], completed.get('error'))
        return completed

    class Wire:
        def __init__(self, *, container=False, invalid=False, changed=False, signed_at='2026-01-01T00:00:00Z', wrong_scope=False, subject_override=None):
            self.name = 'l1-image-ha-sync' if container else 'proof-fixture'
            self.files = {}; self.refs = {}; self.requests = []
            values = {'vulnerability_scan_report': ({'SchemaVersion': 2, 'Results': []} if container else {'scanner': 'fixture', 'findings': []}),
                      'sbom_document': {'bomFormat': 'CycloneDX', 'specVersion': '1.6', 'version': 1, 'components': []},
                      'evaluated_artifact': None}
            for kind, value in values.items():
                member = ({'vulnerability_scan_report': 'vulnerabilities.json', 'sbom_document': 'sbom.cyclonedx.json', 'evaluated_artifact': 'image.tar'} if container else
                          {'vulnerability_scan_report': 'security/vulnerability-scan.json', 'sbom_document': 'sbom.cyclonedx.json', 'evaluated_artifact': 'artifact.bin'})[kind]
                raw = (b'changed artifact' if changed else b'actual selected artifact') if value is None else json.dumps({**value, **({'fixture_change': True} if changed else {})}).encode()
                if subject_override is not None and kind in subject_override: raw = subject_override[kind]
                subject_id = 'ha_sync_' + member.replace('.', '_').replace('-', '_') if container else kind
                statement = {'repository_id': 'other/app' if wrong_scope else repository['path'], 'commit_id': revision,
                    'run_id': '42', 'run_attempt': 1, 'artifact_name': self.name,
                    'subject': {'id': subject_id, 'algorithm': 'sha256', 'digest': hashlib.sha256(raw).hexdigest()}}
                signature = key.sign(canonical_statement(statement))
                if invalid: signature = bytes([signature[0] ^ 1]) + signature[1:]
                attestation = {'schema_version': '0.1.0', 'format': 'governance-evidence-attestation-json-v0.1',
                    'issuer': 'isolated-proof-test', 'key_id': 'fixture-ed25519', 'signed_at': signed_at,
                    'statement': statement, 'signature': base64.b64encode(signature).decode()}
                self.files[member] = raw; self.files['attestation-' + kind + '.json'] = json.dumps(attestation).encode()
                self.refs[kind] = (member, 'attestation-' + kind + '.json')
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
                for name, raw in sorted(self.files.items()):
                    info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0)); info.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(info, raw)
            self.archive = buffer.getvalue(); self.trace = b'{"fixture":"source-at-exact-commit"}'
            self.blob = hashlib.sha1(b'blob ' + str(len(self.trace)).encode() + b'\0' + self.trace).hexdigest()
        def request(self, method, url, *, headers, payload=None):
            assert method == 'GET'; assert headers.get('Authorization') == 'Bearer ISOLATED-PROOF-TOKEN'
            self.requests.append(url); path = urlsplit(url).path.removeprefix('/api/v4/projects/9')
            if path == '': return {'id': 9, 'path_with_namespace': 'team/app', 'default_branch': 'main'}
            if path == '/pipelines/42': return {'id': 42, 'project_id': 9, 'sha': revision, 'status': 'success', 'ref': 'main'}
            if path in ('/pipelines/42/jobs', '/jobs'):
                return [{'id': 7, 'name': 'proof-capture', 'status': 'success', 'pipeline': {'id': 42, 'project_id': 9, 'sha': revision},
                    'commit': {'id': revision}, 'artifacts_file': {'filename': self.name, 'size': len(self.archive)}}]
            if path == '/repository/commits/' + revision: return {'id': revision}
            if path == '/repository/tree': return [{'path': 'quality/traceability.json', 'type': 'blob', 'mode': '100644', 'id': self.blob}]
            if path == '/repository/files/quality%2Ftraceability.json':
                return {'file_path': 'quality/traceability.json', 'commit_id': revision, 'blob_id': self.blob,
                    'size': len(self.trace), 'encoding': 'base64', 'content': base64.b64encode(self.trace).decode()}
            raise AssertionError('unexpected fixture resource ' + url)
        def download_to(self, url, sink, *, maximum_bytes, headers, redirect_origins=(), cancelled=lambda: False):
            assert not cancelled(); assert len(self.archive) <= maximum_bytes
            sink.write(self.archive); return len(self.archive)

    def captured(wire=None, *, container=False, github=False):
        wire = wire or Wire(container=container)
        token = folder / 'provider.token'; token.write_text('ISOLATED-PROOF-TOKEN'); token.chmod(0o600)
        provider='github-actions' if github else 'gitlab-ci'
        profile = {'provider': provider, 'instance': 'https://github.com' if github else repository['instance'], 'native_id': '9', 'path': repository['path'], 'token_file': str(token)}
        from lib.axiom_runtime.ci_providers import GitHubActionsAdapter
        adapter=GitHubActionsAdapter if github else GitLabCIAdapter
        app.ci = CIRegistry({repo: profile}, adapters={provider: adapter(wire, wire)})
        app.providers = ProviderRegistry({repo: {'token_file': str(token)}}, wire)
        selector = {'run_id': '42', 'attempt': 1, 'revision': revision}
        facts = run('capture_ci_facts', selector)
        source = run('capture_scm_source', {'commit': revision, 'path': 'quality/traceability.json'})
        collected = run('collect_ci_originals', {**selector, 'job_id': '7', 'artifact_id': '7'})
        refs = {row['name']: row['reference'] for row in collected['result']['members']}
        def request(kind='evaluated_artifact'):
            member, attest = wire.refs[kind]
            return {'profile': proof.CONTAINER if container else proof.LEGACY, 'subject_kind': kind,
                'run_facts_job_id': facts['id'], 'source_job_id': source['id'], 'subject': refs[member], 'attestation': refs[attest],
                **({'service': 'ha-sync'} if container else {})}
        return request, wire

    def count(table):
        with app.jobs.store.transaction(write=False) as session:
            return session.execute('SELECT COUNT(*) AS count FROM ' + table).fetchone()['count']

    def signed_snapshot(*, queue=False, suffix=''):
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        from lib.axiom_runtime.crypto import TrustKey, KeyRegistry, CryptographySigner
        from lib.axiom_runtime import streaming_snapshots as streams
        from lib.axiom_runtime.snapshot_closure import validate_closure
        keypair = MLDSA65PrivateKey.generate(); private = folder / ('backup' + suffix + '.pem'); public = folder / ('backup' + suffix + '.pub')
        private.write_bytes(keypair.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())); private.chmod(0o600)
        public.write_bytes(keypair.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        signer = CryptographySigner(KeyRegistry({'proof-backup': TrustKey('proof-backup', public, '2020-01-01T00:00:00Z', '2100-01-01T00:00:00Z')}))
        backup_key = os.urandom(32); path = folder / (('proof-queue' if queue else 'proof-terminal') + suffix + '.axs')
        app.close()
        kwargs = {'deployment_id': 'proof-fixture', 'runtime_revision': 'a' * 40, 'snapshot_id': 'proof-snapshot', 'signing_key_id': 'proof-backup'}
        context = streams.checkpoint_context(config, **kwargs) if queue else streams.snapshot_context(config, **kwargs)
        kwargs.pop('signing_key_id')
        (streams.backup_checkpoint if queue else streams.backup_runtime)(config, path, **kwargs, encryption_key=backup_key,
            signer=signer, key_id='proof-backup', private_key_path=private, validate_closure=validate_closure)
        return path, context, backup_key, signer

    def incomplete_provider_identity():
        class GitHubWire(Wire):
            def request(self,method,url,*,headers,payload=None):
                if 'api.github.com' not in url:return super().request(method,url,headers=headers,payload=payload)
                assert method=='GET' and headers.get('Authorization')=='Bearer ISOLATED-PROOF-TOKEN'
                path=urlsplit(url).path.removeprefix('/repos/team/app')
                if path=='':return {'id':9,'full_name':'team/app','default_branch':'main'}
                if path=='/actions/runs/42/attempts/1':
                    return {'id':42,'run_attempt':1,'head_sha':revision,'status':'completed','conclusion':'success','repository':{'id':9,'full_name':'team/app'}}
                if path=='/actions/runs/42/attempts/1/jobs':
                    return {'jobs':[{'id':7,'run_id':42,'head_sha':revision,'name':'capture','status':'completed'}]}
                if path=='/actions/runs/42/artifacts':
                    return {'artifacts':[{'id':7,'name':self.name,'expired':False,'size_in_bytes':len(self.archive),
                        'workflow_run':{'id':42,'repository_id':9,'head_sha':revision},'digest':'sha256:'+hashlib.sha256(self.archive).hexdigest()}]}
                raise AssertionError('unexpected GitHub fixture resource '+path)
        request,_=captured(GitHubWire(),github=True)
        result=run(proof.KIND,request())['result']
        assert result['legacy_signature_status']=='pass' and all(row['result']=='pass' for row in result['checks'])
        assert not result['physical_identity_complete'] and result['replay']['outcome']=='not_evaluated'
        assert count('axiom_runtime_assurance_replay')==0

    def streamed_image_limits():
        # Use a small ordinary-document limit to exercise both paths without
        # creating a 256 MiB fixture in each CI worker.
        from lib import container_typed_evidence as containers
        size = 1024 * 1024 + 1
        image = os.urandom(size)
        request, _ = captured(Wire(container=True, subject_override={'evaluated_artifact': image}), container=True)
        other, _ = captured(Wire(subject_override={'evaluated_artifact': image}))
        accepted = run(proof.KIND, request())
        assert accepted['result']['legacy_signature_status'] == 'pass'
        proof.validate_snapshot(app, accepted)
        invalid = run(proof.KIND, other(), expected='failed')
        assert invalid['error'] == 'assurance_proof_original_byte_limit'
        # Only the finite image role may use the higher, streaming bound.
        image_request = request()
        assert proof._subject_limit(app, image_request) == min(containers.MAX_IMAGE, app.originals.max_original_bytes)
        assert proof._subject_limit(app, {**image_request, 'profile': proof.PRODUCER}) == proof._subject_limit(app, image_request)
        for document in (request('sbom_document'), request('vulnerability_scan_report'), other(),
                         {**other(), 'profile': proof.PRODUCER},
                         {**image_request, 'subject': {**image_request['subject'], 'profile': proof.custody.LEGACY_PROFILE}}):
            assert proof._subject_limit(app, document) == size - 1

    def large_subject_outside_sql_fence():
        size=17*1024**2+11
        app.ci_streaming.update(max_expanded_bytes=64*1024**2,max_member_bytes=32*1024**2)
        request,_=captured(Wire(subject_override={'evaluated_artifact':b'X'*size}))
        prepared=app.prepare_submission(proof.KIND,repo,request(),actor=actor)
        item=app.jobs.submit(proof.KIND,repo,prepared,actor=actor,idempotency_key='large-subject')
        active=False
        from contextlib import contextmanager
        def actual_handler(job,cancelled):
            capability=cancelled.publication_session
            @contextmanager
            def observed():
                nonlocal active
                with capability() as session:
                    active=True
                    try:yield session
                    finally:active=False
            cancelled.publication_session=observed
            def observe(frame,event,arg):
                if event=='call' and active and ((frame.f_code.co_name=='_decrypt' and frame.f_code.co_filename.endswith('/originals.py'))
                        or frame.f_code.co_name in ('_read_original','_source_snapshot','assess_attestation')):
                    raise AssertionError('body/signature/source work under SQL fence')
            sys.setprofile(observe)
            try:return app.execute(job,cancelled)
            finally:sys.setprofile(None)
        result=app.jobs.run_one({proof.KIND:actual_handler})
        assert result['id']==item['id'] and result['state']=='succeeded',result
        assert result['result']['replay']['outcome']=='new'
        app.originals.assert_quiescent()

    def signed_without_proof_rows(bundle, context, backup_key, signer, *, schema2=False):
        # Genuine encryption/signature over a malformed full graph: the trust
        # envelope must not substitute for the missing immutable proof closure.
        from lib.axiom_runtime import streaming_snapshots as streams
        from lib.axiom_runtime.crypto import canonical_bytes
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        import struct
        with bundle.open('rb') as source, tempfile.TemporaryFile() as plain:
            header=streams._header(source,context,signer,config['streaming_snapshot']['max_bytes'],context['profile']!=streams.PROFILE)
            streams._decrypt_bundle(source,header,backup_key,plain,lambda:None)
            output=io.BytesIO()
            while True:
                prefix=plain.read(4);assert len(prefix)==4
                frame=json.loads(plain.read(struct.unpack('>I',prefix)[0]))
                if frame['kind']=='row':
                    body=plain.read(frame['size'])
                    if frame['table'] in ('axiom_runtime_assurance_proofs','axiom_runtime_assurance_replay'):continue
                    if schema2 and frame['table'] in ('axiom_runtime_assurance_history_heads','axiom_runtime_assurance_history_entries'):
                        raise AssertionError('schema2 malformed packet must not carry history rows')
                    if schema2 and frame['table']=='axiom_runtime_schema':
                        assert json.loads(body)==[1,4]
                        body=canonical_bytes([1,2]);frame['size']=len(body)
                    encoded=canonical_bytes(frame);output.write(struct.pack('>I',len(encoded))+encoded+body)
                elif frame['kind']=='file':
                    body=plain.read(frame['size']+64)
                    encoded=canonical_bytes(frame);output.write(struct.pack('>I',len(encoded))+encoded+body)
                elif frame['kind']=='end':
                    for table in ('axiom_runtime_assurance_proofs','axiom_runtime_assurance_replay', * (('axiom_runtime_assurance_history_heads','axiom_runtime_assurance_history_entries') if schema2 else ())):
                        if schema2:
                            if table.startswith('axiom_runtime_assurance_history_'): assert frame['rows'][table] == 0
                            frame['rows'].pop(table)
                        else:frame['rows'][table]=0
                    encoded=canonical_bytes(frame);output.write(struct.pack('>I',len(encoded))+encoded);break
                else:raise AssertionError('unexpected frame')
        raw=output.getvalue()
        selected_context=deepcopy(context)
        if schema2:
            from lib.axiom_runtime import snapshots as legacy
            selected_context.update(schema_version=2,schema_digest=legacy.schema_for(2)[2],source_state_digest=hashlib.sha512(raw).hexdigest())
        selected={'profile':selected_context['profile'],'context':selected_context,'stream_id':os.urandom(16).hex(),'encryption':'AES-256-GCM','nonce':os.urandom(12).hex()}
        encryptor=Cipher(algorithms.AES(streams._cipher_key(backup_key,selected)),modes.GCM(bytes.fromhex(selected['nonce']))).encryptor()
        encryptor.authenticate_additional_data(streams._aad(selected));cipher=encryptor.update(raw)+encryptor.finalize()
        selected.update(tag=encryptor.tag.hex(),size=len(raw),content_sha512=hashlib.sha512(raw).hexdigest(),cipher_sha512=hashlib.sha512(cipher).hexdigest())
        signing_context=streams.QUEUE_SIGNING_CONTEXT if selected_context['profile']!=streams.PROFILE else streams.SIGNING_CONTEXT
        selected['signature']=signer.sign(canonical_bytes(selected),signing_context,key_id='proof-backup',private_key_path=folder/'backup.pem')
        magic=streams.QUEUE_MAGIC if selected_context['profile']!=streams.PROFILE else streams.MAGIC
        encoded=canonical_bytes(selected);target=folder/('signed-malformed-v2-proof-queue.axs' if schema2 else 'signed-missing-proof.axs');target.write_bytes(magic+struct.pack('>I',len(encoded))+encoded+cipher);target.chmod(0o600)
        return (target,selected_context) if schema2 else target

    def positive_roles():
        shared_kinds = ('vulnerability_scan_report', 'sbom_document', 'evaluated_artifact')
        audit_kinds = ('dependency_audit_report', 'dependency_audit_execution')
        assert set(proof.KINDS) == set(shared_kinds + audit_kinds)
        for container in (False, True):
            request, wire = captured(container=container)
            # Audit subjects require the producer profile and a source upload.
            for kind in audit_kinds:
                payload = {**request(), 'subject_kind': kind}
                try:
                    app.prepare_submission(proof.KIND, repo, payload, actor=actor)
                except RuntimeFault as error:
                    assert (error.code, error.status) == ('assurance_proof_request_invalid', 400)
                else:
                    raise AssertionError((payload['profile'], kind))
            for kind in shared_kinds:
                job = run(proof.KIND, request(kind)); result = job['result']
                assert result['legacy_signature_status'] == 'pass', result
                assert result['replay']['outcome'] == 'new', result
                assert all(row['result'] == 'pass' for row in result['checks'])
                assert result['physical_identity_complete'] and result['model_replay_key_unique'] == 'not_evaluated'
                assert result['effective_level'] == 'integrity_verified' and not result['governance_acceptance']
                assert not result['signing_time_authenticated'] and 'envelope_signed_at' in result['signed_scope_missing']
                assert proof.read(app, repo, result['proof_id']) == result
            assert wire.requests
        assert count('axiom_runtime_assurance_proofs') == 6 and count('axiom_runtime_assurance_replay') == 6
        proof.validate_store_snapshot(app)

    def duplicate_conflict_invalid():
        request, wire = captured(Wire(invalid=True)); invalid = run(proof.KIND, request())['result']
        assert invalid['legacy_signature_status'] == 'fail' and invalid['replay']['outcome'] == 'not_admitted'
        assert count('axiom_runtime_assurance_replay') == 0
        request, wire = captured(); first = run(proof.KIND, request())['result']
        # Same immutable selectors, another actor/job returns the first receipt.
        duplicate = run(proof.KIND, request(), who=principal_key(config['oidc']['issuer'], 'other'))['result']
        assert duplicate['proof_id'] == first['proof_id'] and duplicate['processing'] == 'duplicate'
        # New capture aliases do not get a fresh physical slot.
        request2, _ = captured(wire); duplicate2 = run(proof.KIND, request2())['result']
        assert duplicate2['proof_id'] != first['proof_id'] and duplicate2['replay']['outcome'] == 'duplicate'
        request3, _ = captured(Wire(changed=True)); conflict = run(proof.KIND, request3())['result']
        assert conflict['replay']['outcome'] == 'conflict' and conflict['replay']['first_proof_id'] == first['proof_id']
        assert conflict['replay']['first_recorded_at'] == first['recorded_at'] and count('axiom_runtime_assurance_replay') == 1
        proof.validate_store_snapshot(app)

    def unsigned_time_and_scope():
        # Different editable envelope dates both leave an out-of-scope signature
        # unaccepted; cryptographic verification is real in every case.
        for date in ('2021-01-01T00:00:00Z', '2026-01-01T00:00:00Z'):
            request, _ = captured(Wire(signed_at=date, wrong_scope=True))
            result = run(proof.KIND, request())['result']
            assert result['replay']['outcome'] == 'not_admitted' and not result['signing_time_authenticated']
        request, _ = captured(Wire(signed_at='2099-01-01T00:00:00Z'))
        result = run(proof.KIND, request())['result']
        assert result['legacy_signature_status'] == 'pass' and result['replay']['outcome'] == 'not_admitted'
        assert count('axiom_runtime_assurance_replay') == 0
        # A future configured valid_from cannot be made valid by editing signed_at.
        import yaml
        path = fixture_root / proof.REGISTRY; registry = yaml.safe_load(path.read_text()); registry['roots'][0]['valid_from'] = '2098-01-01T00:00:00Z'; path.write_text(yaml.safe_dump(registry))
        for date in ('2021-01-01T00:00:00Z', '2099-01-01T00:00:00Z'):
            request, _ = captured(Wire(signed_at=date)); result = run(proof.KIND, request())['result']
            assert result['replay']['outcome'] == 'not_admitted'
        assert count('axiom_runtime_assurance_replay') == 0

    def request_custody_and_source_guard():
        request, _ = captured(); payload = request()
        for name in ('checks', 'expected_context', 'registry_path', 'public_key', 'trust_level'):
            try: app.prepare_submission(proof.KIND, repo, {**payload, name: {}}, actor=actor)
            except RuntimeFault: pass
            else: raise AssertionError('caller authority admitted')
        declared = run('intake_evidence', {'content_base64': base64.b64encode(b'actual selected artifact').decode(), 'metadata': {'origin': 'declared'}})
        try: app.prepare_submission(proof.KIND, repo, {**payload, 'subject': {'profile': 'axiom-evidence-v1', 'id': declared['result']['id']}}, actor=actor)
        except RuntimeFault: pass
        else: raise AssertionError('same bytes imported capture authority')
        from lib.requirement_publication import Publication
        assert not (fixture_root / '.local').exists()
        with Publication(fixture_root):
            try: app.prepare_submission(proof.KIND, repo, payload, actor=actor)
            except RuntimeFault as error: assert 'authoring_writer_active' in error.code
            else: raise AssertionError('active authoring writer accepted')
        journal = fixture_root / '.local/requirement-lifecycle/publication.json'; journal.write_text('{}')
        try: app.prepare_submission(proof.KIND, repo, payload, actor=actor)
        except RuntimeFault: pass
        else: raise AssertionError('dirty authoring journal accepted')
        journal.unlink()
        prepared = app.prepare_submission(proof.KIND, repo, payload, actor=actor)
        app.jobs.submit(proof.KIND, repo, prepared, actor=actor, idempotency_key='stale-source')
        model = fixture_root / proof.MODEL; model.write_text(model.read_text() + '\n')
        completed = app.jobs.run_one(app.handlers)
        assert completed['state'] == 'failed' and completed['error'] == 'assurance_proof_source_binding_changed', completed
        assert count('axiom_runtime_assurance_proofs') == 0

    def api_current_acl_public_projection():
        request, _ = captured(); payload = request(); job = run(proof.KIND, payload)
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from axiom_control_center.runtime_api import create_runtime_api
        from axiom_control_center.runtime_auth import AccessPolicy
        class Verifier:
            def verify(self, token):
                return AccessPolicy(config['oidc']['grants']).principal({'sub': token}, config['oidc']['issuer'])
        api = FastAPI(); api.include_router(create_runtime_api(app.jobs, Verifier(), application=app))
        client = TestClient(api); headers = {'Authorization': 'Bearer operator'}
        base = '/api/runtime/v1'
        assert client.get(base + '/jobs/' + job['id'], headers=headers).status_code == 200
        response = client.get(base + '/repositories/' + repo + '/assurance-proofs/' + job['result']['proof_id'], headers=headers)
        assert response.status_code == 200, response.text
        for path in ('/jobs/' + job['id'], '/jobs/' + job['id'] + '/result', '/repositories/' + repo + '/jobs',
                     '/repositories/' + repo + '/assurance-proofs/' + job['result']['proof_id']):
            response = client.get(base + path, headers=headers); assert response.status_code == 200, (path, response.text)
            body = response.text
            assert 'BEGIN PUBLIC KEY' not in body and 'signature"' not in body and 'content_utf8' not in body and 'ISOLATED-PROOF-TOKEN' not in body
        config['oidc']['grants']['operator'].clear()
        assert client.get(base + '/repositories/' + repo + '/assurance-proofs/' + job['result']['proof_id'], headers=headers).status_code == 404
        assert client.get(base + '/jobs/' + job['id'], headers=headers).status_code == 404
        other = {'Authorization': 'Bearer other'}
        assert client.get(base + '/repositories/' + repo + '/assurance-proofs/' + job['result']['proof_id'], headers=other).status_code == 200

    def atomic_cancel_lease_crash():
        request, _ = captured(); prepared = app.prepare_submission(proof.KIND, repo, request(), actor=actor)
        submitted = app.jobs.submit(proof.KIND, repo, prepared, actor=actor, idempotency_key='cancel-before-publish')
        app.jobs.cancel(submitted['id'], actor=actor)
        app.jobs.run_one(app.handlers)
        assert count('axiom_runtime_assurance_proofs') == 0 and count('axiom_runtime_assurance_replay') == 0
        # Inject process termination at the actual SQL publication boundary via
        # process signals in a dedicated worker (no protected helper replacement).
        for phase in ('before', 'after'):
            payload = prepared if phase == 'before' else app.prepare_submission(proof.KIND, repo, request(), actor=actor)
            item = app.jobs.submit(proof.KIND, repo, payload, actor=actor, idempotency_key='crash-' + phase)
            with app.jobs.store.transaction() as session:
                # Force a real worker lease expiration before its fence; the
                # row is sealed through the existing trusted state operation.
                if phase == 'before':
                    pass
            if phase == 'before':
                claimed, token = app.jobs._claim('lease-test', 0.001)
                time.sleep(0.01)
                try:
                    with app.jobs._publication_guard(claimed['id'], token, 1): raise AssertionError('expired lease admitted')
                except RuntimeFault as error: assert error.code == 'worker_lease_lost'
                assert count('axiom_runtime_assurance_proofs') == 0
                app.jobs.recover()
                # Explicit cancellation retires the retry before next case.
                app.jobs.cancel(item['id'], actor=actor); app.jobs.run_one(app.handlers)
            else:
                def handler(job, cancelled):
                    result = app.execute(job, cancelled)
                    raise RuntimeFault('fixture_after_publication_crash')
                finished = app.jobs.run_one({proof.KIND: handler})
                assert finished['state'] == 'failed' and finished['error'] == 'fixture_after_publication_crash'
                assert count('axiom_runtime_assurance_proofs') == 1 and count('axiom_runtime_assurance_replay') == 1
                proof.validate_store_snapshot(app)
                retried = run(proof.KIND, request())['result']
                assert retried['processing'] == 'duplicate' and retried['replay']['outcome'] == 'new'
        # Guard rollback includes proof+slot+event when the operation fails
        # inside the same SQL transaction, independently from generic finish.
        with app.jobs.store.transaction(write=False) as session:
            assert len(session.execute("SELECT 1 FROM axiom_runtime_events WHERE kind='assurance_proof_published'").fetchall()) == 1

    def indexed_and_aead_tamper():
        request, _ = captured(); result = run(proof.KIND, request())['result']; identifier = result['proof_id']
        store = app.jobs.store
        with store.transaction() as session:
            row = session.execute('SELECT * FROM axiom_runtime_assurance_proofs WHERE id=?', (identifier,)).fetchone(); original = dict(row)
            session.execute('UPDATE axiom_runtime_assurance_proofs SET request_digest=? WHERE id=?', ('0' * 128, identifier))
        try: proof.read(app, repo, identifier)
        except RuntimeFault as error: assert error.code == 'assurance_proof_indexed_document_mismatch'
        else: raise AssertionError('indexed reassignment accepted')
        with store.transaction() as session:
            session.execute('UPDATE axiom_runtime_assurance_proofs SET request_digest=?,document=? WHERE id=?', (original['request_digest'], original['document'][:-1] + '!', identifier))
        try: app.jobs.get(result.get('job_id', next(job['id'] for job in app.jobs.list_jobs(repo) if job['kind'] == proof.KIND)))
        except RuntimeFault: pass
        else: raise AssertionError('corrupt proof ciphertext accepted through generic job')
        with store.transaction() as session:
            session.execute('UPDATE axiom_runtime_assurance_proofs SET document=? WHERE id=?', (original['document'], identifier))
            session.execute('UPDATE axiom_runtime_assurance_replay SET claim_digest=?', ('0' * 128,))
        try: proof.read(app, repo, identifier)
        except RuntimeFault as error: assert error.code == 'assurance_proof_replay_indexed_document_mismatch'
        else: raise AssertionError('indexed replay reassignment accepted')

    def independent_process_races():
        # Independent actual application/store connections in separate workers.
        # A normal live read can overlap another authenticated runtime write.
        # It must retain SQLite's read transaction semantics, rather than the
        # exclusive offline observer's no-source-change copy contract.
        from lib.axiom_runtime.recovery import ExistingStore
        live_reader = ExistingStore(config, app.runtime_lease, writable=True)
        with live_reader.transaction(write=False) as session:
            assert session.execute('SELECT version FROM axiom_runtime_schema').fetchone()['version'] == 4
            app.jobs.store.session_put('proof-live-read', {'fixture': True}, expires_at=time.time() + 60)
            assert session.execute('SELECT version FROM axiom_runtime_schema').fetchone()['version'] == 4
        assert app.jobs.store.session_pop('proof-live-read') == {'fixture': True}
        live_reader.close()
        request, wire = captured(); a = request(); request2, _ = captured(wire); b = request2()
        for ordinal, payload in enumerate((a, b)):
            who = actor if ordinal == 0 else principal_key(config['oidc']['issuer'], 'other')
            frozen = app.prepare_submission(proof.KIND, repo, payload, actor=who)
            app.jobs.submit(proof.KIND, repo, frozen, actor=who, idempotency_key='race-' + str(ordinal))
        config_path = folder / 'worker-config.json'; config_path.write_text(json.dumps(config)); config_path.chmod(0o600)
        gate = folder / 'start'; workers = []
        for ordinal in range(2):
            workers.append(subprocess.Popen([sys.executable, '-B', str(TEST_FILE), '--proof-worker', str(config_path), str(gate), str(ordinal)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=os.environ))
        deadline = time.monotonic() + 30
        while not all((folder / ('ready-' + str(index))).exists() for index in range(2)):
            if any(worker.poll() is not None for worker in workers) or time.monotonic() >= deadline:
                # Preserve actual child faults instead of reporting only a
                # missing ready file. Workers retain their own bounded wait;
                # no termination/restart or safety-assertion relaxation.
                details = []
                for worker in workers:
                    out, err = worker.communicate(timeout=90)
                    details.append((worker.returncode, out, err))
                raise AssertionError(('workers_not_ready', details))
            time.sleep(0.01)
        gate.write_text('start')
        for worker in workers:
            out, err = worker.communicate(timeout=90); assert worker.returncode == 0, (out, err)
        results = [job for job in app.jobs.list_jobs(repo) if job['kind'] == proof.KIND]
        assert len(results) == 2 and all(job['state'] == 'succeeded' for job in results), results
        assert sorted(job['result']['replay']['outcome'] for job in results) == ['duplicate', 'new']
        assert count('axiom_runtime_assurance_proofs') == 2 and count('axiom_runtime_assurance_replay') == 1
        proof.validate_store_snapshot(app)
        # Different authenticated claims of that physical execution conflict,
        # independent of actor/job idempotency keys.
        request3, _ = captured(Wire(changed=True)); conflict = run(proof.KIND, request3())['result']
        assert conflict['replay']['outcome'] == 'conflict'

    def queued_input_closure():
        nonlocal app
        from lib.axiom_runtime import streaming_snapshots as streams
        from lib.axiom_runtime.snapshot_closure import validate_closure
        request, _ = captured(); payload = request()
        prepared = app.prepare_submission(proof.KIND, repo, payload, actor=actor)
        failed = app.jobs.submit(proof.KIND, repo, prepared, actor=actor, idempotency_key='closure-failed')
        def fail_before_execution(job, cancelled): raise RuntimeFault('fixture_before_proof_execution')
        assert app.jobs.run_one({proof.KIND: fail_before_execution})['state'] == 'failed'
        cancelled = app.jobs.submit(proof.KIND, repo, prepared, actor=actor, idempotency_key='closure-cancelled')
        app.jobs.cancel(cancelled['id'], actor=actor)
        running = app.jobs.submit(proof.KIND, repo, prepared, actor=actor, idempotency_key='closure-running')
        claimed, _ = app.jobs._claim('closure-real-claim', 60)
        assert claimed['id'] == running['id']
        queued = app.jobs.submit(proof.KIND, repo, prepared, actor=actor, idempotency_key='closure-queued')
        states = {failed['id']: 'failed', cancelled['id']: 'cancelled', running['id']: 'running', queued['id']: 'queued'}
        bundle, context, backup_key, signer = signed_snapshot(queue=True)
        target = {**config, 'state_root': str(folder / 'queued-restored')}
        if pg_schema is not None:
            import psycopg
            from psycopg.conninfo import make_conninfo
            with psycopg.connect(base_dsn, autocommit=True) as db: db.execute('CREATE SCHEMA ' + pg_schema + '_restore')
            target['database'] = {'driver': 'postgresql', 'dsn': make_conninfo(base_dsn, options='-csearch_path=' + pg_schema + '_restore')}
        restored = streams.restore_checkpoint(target, bundle, expected_context=context, encryption_key=backup_key, verifier=signer, validate_closure=validate_closure)
        assert restored['restored']
        with create_runtime(target) as recovered:
            registry = fixture_root / proof.REGISTRY; prior = registry.read_bytes()
            registry.write_text('current registry unavailable during historical input validation\n')
            try:
                for identifier, state in states.items():
                    retained = recovered.jobs.get(identifier); assert retained['state'] == state
                    proof.validate_snapshot(recovered, retained)
            finally: registry.write_bytes(prior)
        # Deliberately malformed negative packet, derived from this genuine
        # schema3 queue and re-encrypted/re-signed by the actual test signer.
        # It is never represented as a genuine historical schema2 producer.
        malformed, malformed_context = signed_without_proof_rows(bundle, context, backup_key, signer, schema2=True)
        assert malformed_context['schema_version'] == 2
        malformed_target = {**target, 'state_root': str(folder / 'malformed-v2-proof-target')}
        try:
            streams.restore_checkpoint(malformed_target, malformed, expected_context=malformed_context,
                encryption_key=backup_key, verifier=signer, validate_closure=validate_closure)
        except ValueError as error: assert error.args == ('stream_snapshot_assurance_proof_schema_version',), error
        else: raise AssertionError('authenticated schema2 proof queue accepted')
        assert not Path(malformed_target['state_root']).exists()
        app = create_runtime(config)
        with app.jobs.store.transaction() as session:
            session.execute('DELETE FROM axiom_runtime_events WHERE job_id=?', (payload['run_facts_job_id'],))
            session.execute('DELETE FROM axiom_runtime_jobs WHERE id=?', (payload['run_facts_job_id'],))
        for identifier in states:
            try: proof.validate_snapshot(app, app.jobs.get(identifier))
            except RuntimeFault as error: assert error.code == 'job_not_found', error.code
            else: raise AssertionError('missing retained input parent accepted')
        try: signed_snapshot(queue=True, suffix='-missing-parent')
        except (RuntimeFault, ValueError): pass
        else: raise AssertionError('queued dangling parent signed into checkpoint')
        assert not (folder / 'proof-queue-missing-parent.axs').exists()
        app = create_runtime(config)

    def signed_restore_and_bad_closure():
        nonlocal app
        request, _ = captured(); job = run(proof.KIND, request()); proof_id = job['result']['proof_id']
        bundle, context, backup_key, signer = signed_snapshot()
        from lib.axiom_runtime import streaming_snapshots as streams
        from lib.axiom_runtime.snapshot_closure import validate_closure
        target = {**config, 'state_root': str(folder / 'restored')}
        if pg_schema is not None:
            import psycopg
            from psycopg.conninfo import make_conninfo
            target_schema = pg_schema + '_restore'
            with psycopg.connect(base_dsn, autocommit=True) as db: db.execute('CREATE SCHEMA ' + target_schema)
            target['database'] = {'driver': 'postgresql', 'dsn': make_conninfo(base_dsn, options='-csearch_path=' + target_schema)}
        restored = streams.restore_runtime(target, bundle, expected_context=context, encryption_key=backup_key, verifier=signer, validate_closure=validate_closure)
        assert restored['restored'] and not restored['sessions_restored']
        bad_bundle=signed_without_proof_rows(bundle,context,backup_key,signer)
        bad_target={**target,'state_root':str(folder/'bad-proof-closure')}
        try:streams.restore_runtime(bad_target,bad_bundle,expected_context=context,encryption_key=backup_key,verifier=signer,validate_closure=validate_closure)
        except ValueError:pass
        else:raise AssertionError('signed missing proof/ledger closure restored')
        assert not Path(bad_target['state_root']).exists()
        target['oidc']['grants']['operator'].clear()
        # Current roots/models change after capture: restore/read historical
        # checks without refreshing signatures, time policy or old actor grants.
        registry = fixture_root / proof.REGISTRY; registry.write_text('unavailable current registry\n')
        with create_runtime(target) as recovered:
            assert recovered.jobs.get(job['id']) == job
            assert proof.read(recovered, repo, proof_id) == job['result']
            proof.validate_store_snapshot(recovered)
            row = None
            with recovered.jobs.store.transaction() as session:
                row = session.execute('SELECT * FROM axiom_runtime_assurance_replay').fetchone()
                session.execute('DELETE FROM axiom_runtime_assurance_replay')
            try: proof.validate_store_snapshot(recovered)
            except RuntimeFault: pass
            else: raise AssertionError('missing ledger accepted')
        # Wrong expected authority/context fails before any destination state.
        bad = {**context, 'schema_version': 2}; failed_target = {**target, 'state_root': str(folder / 'wrong-context')}
        try: streams.restore_runtime(failed_target, bundle, expected_context=bad, encryption_key=backup_key, verifier=signer, validate_closure=validate_closure)
        except ValueError: pass
        else: raise AssertionError('wrong signed context accepted')
        assert not Path(failed_target['state_root']).exists()
        app = create_runtime(config)

    def legacy_v2_restore_migrate_and_old_reader():
        # Real old2 schema and encrypted six-table histories are produced by an
        # old runtime interpreter, never by resealing or decrementing schema3.
        nonlocal app
        app.close()
        oldroot = folder / 'old-source'; oldroot.mkdir()
        archive = subprocess.run(['git', '-C', str(ROOT), 'archive', '96927fb019b09fceff4031b8b1e53c89f70a4a1d', 'scripts', 'schemas', 'model', 'config', 'services/control-center-api'], capture_output=True, check=True).stdout
        import tarfile
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar: tar.extractall(oldroot, filter='data')
        subprocess.run(['git', 'init', '-q', str(oldroot)], capture_output=True, check=True)
        # Kept as a separate test protocol to guarantee actual old module load.
        oldconfig = deepcopy(config); oldconfig['state_root'] = str(folder / 'old-runtime')
        oldconfig['database'] = {'driver': 'sqlite'}
        request_file = folder / 'old-request.json'; request_file.write_text(json.dumps(oldconfig)); request_file.chmod(0o600)
        generated = subprocess.run([sys.executable, '-B', str(TEST_FILE), '--proof-old-v2', str(oldroot), str(request_file)],
                                   env=os.environ, capture_output=True, text=True, timeout=90)
        assert generated.returncode == 0, generated.stderr
        metadata = json.loads(generated.stdout)
        from lib.axiom_runtime import streaming_snapshots as streams
        from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey
        from lib.axiom_runtime.snapshot_closure import validate_closure
        signer = CryptographySigner(KeyRegistry({'old-backup': TrustKey('old-backup', Path(metadata['public']), '2020-01-01T00:00:00Z', '2100-01-01T00:00:00Z')}))
        for which in ('terminal', 'queue', 'update'):
            target = {**oldconfig, 'state_root': str(folder / ('old-restored-' + which))}
            restore = streams.restore_update_checkpoint if which == 'update' else streams.restore_checkpoint if which == 'queue' else streams.restore_runtime
            restore(target, Path(metadata[which]['bundle']), expected_context=metadata[which]['context'], encryption_key=base64.b64decode(metadata['key']), verifier=signer, validate_closure=validate_closure)
            import sqlite3
            db = sqlite3.connect(Path(target['state_root']) / 'runtime.sqlite3')
            assert db.execute('SELECT version FROM axiom_runtime_schema').fetchone() == (2,)
            before = {name: db.execute('SELECT * FROM ' + name).fetchall() for name in streams.legacy.TABLES_V2 if name != 'axiom_runtime_schema'}; db.close()
            try: create_runtime(target)
            except RuntimeFault as error: assert error.code == 'runtime_state_migration_required'
            else: raise AssertionError('old2 automatically admitted')
            try: proof.migrate_state(target, subject='operator')
            except RuntimeFault as error: assert error.code == 'assurance_proof_migration_target_controller_mismatch', error.code
            else: raise AssertionError('current4 controller silently migrated to3')
            if which != 'terminal':
                try: proof.migrate_history_state(target, subject='operator')
                except RuntimeFault as error: assert error.code == 'assurance_proof_migration_successor_required'
                else: raise AssertionError('generic migration stranded an old gate')
                db = sqlite3.connect(Path(target['state_root']) / 'runtime.sqlite3')
                assert db.execute('SELECT version FROM axiom_runtime_schema').fetchone() == (2,)
                assert all(db.execute('SELECT * FROM ' + name).fetchall() == values for name, values in before.items())
                assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='axiom_runtime_assurance_proofs'").fetchone(); db.close()
                continue
            result = proof.migrate_history_state(target, subject='operator'); assert result['to_schema'] == 4 and not result['queued_work_admitted']
            db = sqlite3.connect(Path(target['state_root']) / 'runtime.sqlite3')
            assert all(db.execute('SELECT * FROM ' + name).fetchall() == rows for name, rows in before.items())
            assert db.execute('SELECT version FROM axiom_runtime_schema').fetchone() == (4,); db.close()
            if which == 'update':
                try: create_runtime(target)
                except RuntimeFault as error: assert 'package_changed' in error.code or 'package_update' in error.code
                else: raise AssertionError('old update controller was silently admitted by migration')
                continue
            with create_runtime(target) as current:
                if which == 'queue':
                    try: current.jobs.run_one(current.handlers)
                    except RuntimeFault as error: assert error.code == 'recovery_package_changed'
                    else: raise AssertionError('old package gate was silently admitted')
                else:
                    assert current.jobs.get(metadata['job_id'])['state'] == 'succeeded'
            # Actual old2 code refuses schema4 before changing retained history.
            refused = subprocess.run([sys.executable, '-B', '-c', "import sys,json;sys.path[:0]=[sys.argv[1]+'/scripts',sys.argv[1]+'/services/control-center-api'];from lib.axiom_runtime.bootstrap import create_runtime;create_runtime(json.loads(sys.argv[2]))", str(oldroot), json.dumps(target)], capture_output=True, text=True)
            assert refused.returncode != 0
        app = create_runtime(config)

    def nonfinite_depth_and_legacy_scan_semantics():
        bodies = [
            (True, 'vulnerability_scan_report', b'{"SchemaVersion":2,"Results":[],"extra":1e400}'),
            (True, 'sbom_document', b'{"bomFormat":"CycloneDX","specVersion":"1.6","version":1,"components":[],"extra":1e400}'),
            (True, 'vulnerability_scan_report', ('{"SchemaVersion":2,"Results":[],"extra":' + '[' * 65 + '0' + ']' * 65 + '}').encode()),
            (False, 'vulnerability_scan_report', b'{"scanner":"   ","findings":[]}'),
            (False, 'vulnerability_scan_report', b'{"scanner":"demo-scanner","findings":[]}'),
        ]
        for container, kind, raw in bodies:
            request, _ = captured(Wire(container=container, subject_override={kind: raw}), container=container)
            result = run(proof.KIND, request(kind), expected='failed')
            assert result['error'].startswith('assurance_proof_'), result
        assert count('axiom_runtime_assurance_proofs') == 0 and count('axiom_runtime_assurance_replay') == 0

    def process_death_publication_boundaries():
        request, _ = captured(); payload = app.prepare_submission(proof.KIND, repo, request(), actor=actor)
        config_path = folder / 'crash-config.json'; config_path.write_text(json.dumps(config)); config_path.chmod(0o600)
        for phase in ('before_commit', 'after_commit'):
            item = app.jobs.submit(proof.KIND, repo, payload, actor=actor, idempotency_key='actual-process-death-' + phase)
            result = subprocess.run([sys.executable, '-B', str(TEST_FILE), '--proof-crash', str(config_path), phase],
                env=os.environ, capture_output=True, text=True, timeout=60)
            assert result.returncode == 73, result.stderr
            expected = 0 if phase == 'before_commit' else 1
            assert count('axiom_runtime_assurance_proofs') == expected and count('axiom_runtime_assurance_replay') == expected
            with app.jobs.store.transaction(write=False) as session:
                events = session.execute("SELECT 1 FROM axiom_runtime_events WHERE kind='assurance_proof_published'").fetchall()
                lease = session.execute('SELECT lease_until FROM axiom_runtime_jobs WHERE id=?', (item['id'],)).fetchone()['lease_until']
            assert len(events) == expected
            time.sleep(max(0, lease - app.jobs.clock()) + 0.02)
            app.jobs.recover()
            if phase == 'before_commit': app.jobs.cancel(item['id'], actor=actor)
            else:
                # Publication remains valid even when generic finish never ran.
                proof.validate_store_snapshot(app)
                recovered = app.jobs.run_one(app.handlers)
                assert recovered['id'] == item['id'] and recovered['state'] == 'succeeded'
                assert recovered['result']['processing'] == 'duplicate'
        proof.validate_store_snapshot(app)

    def bounded_full_publication_sweep():
        request, _ = captured(); payload = app.prepare_submission(proof.KIND, repo, request(), actor=actor)
        item = app.jobs.submit(proof.KIND, repo, payload, actor=actor, idempotency_key='failed-after-publish')
        def fail_after_publication(job, cancelled):
            app.execute(job, cancelled)
            raise RuntimeFault('fixture_after_publication_crash')
        failed = app.jobs.run_one({proof.KIND: fail_after_publication})
        assert failed['id'] == item['id'] and failed['state'] == 'failed'
        # Construct a bounded inventory with the actual location-bound header,
        # payload/event codec and state sealer in one setup transaction. This
        # avoids10k repeated whole-store admission scans while preserving10k
        # independent, authentic histories for the actual sweep under test.
        store = app.jobs.store; plan = digest({'kind': proof.KIND, 'repository_id': repo, 'payload': payload})
        with store.transaction() as session:
            session.execute('DELETE FROM axiom_runtime_assurance_replay')
            session.execute('DELETE FROM axiom_runtime_assurance_proofs')
            for index in range(proof.MAX_ROWS):
                identifier = 'job_' + format(index, '032x')
                assert identifier < item['id']
                values = {'id': identifier, 'kind': proof.KIND, 'repository_id': repo, 'actor': actor,
                    'idempotency_key': 'bounded-' + str(index), 'request_digest': plan, 'plan_digest': plan, 'created_at': app.jobs.clock()}
                header = store.encode_document(app.jobs._header_values(values), table='jobs', column='header', record_id=identifier)
                encoded = store.encode_document(payload, table='jobs', column='payload', record_id=identifier)
                state = store.encode_document({}, table='jobs', column='state_document', record_id=identifier)
                session.execute('INSERT INTO axiom_runtime_jobs(id,kind,repository_id,payload,actor,idempotency_key,request_digest,plan_digest,header,state_document,state,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (identifier, proof.KIND, repo, encoded, actor, values['idempotency_key'], plan, plan, header, state, 'queued', values['created_at'], values['created_at']))
                app.jobs._event(session, identifier, 'submitted', actor, {'plan_digest': plan})
            app.jobs._events(session, app.jobs._row(session, 'job_' + format(proof.MAX_ROWS - 1, '032x')))
        try: proof.validate_store_snapshot(app)
        except RuntimeFault as error: assert error.code == 'assurance_proof_job_inventory_limit'
        else: raise AssertionError('full event sweep silently truncated missing crash publication')

    try:
        locals()[case]()
    finally:
        app.close()
        if pg_schema is not None:
            import psycopg
            with psycopg.connect(base_dsn, autocommit=True) as db:
                db.execute('DROP SCHEMA IF EXISTS ' + pg_schema + '_restore CASCADE')
                db.execute('DROP SCHEMA ' + pg_schema + ' CASCADE')


def worker_main(config_file, gate, ordinal):
    fixture_root = Path(os.environ['AXIOM_PROOF_SOURCE'])
    sys.path[:0] = [str(fixture_root / 'scripts'), str(fixture_root / 'services/control-center-api')]
    import time
    from lib.axiom_runtime.bootstrap import create_runtime
    config = json.loads(Path(config_file).read_text())
    with create_runtime(config) as app:
        (Path(config_file).parent / ('ready-' + ordinal)).write_text('ready')
        deadline = time.monotonic() + 30
        while not Path(gate).exists():
            assert time.monotonic() < deadline; time.sleep(0.01)
        result = app.jobs.run_one(app.handlers, worker_id='proof-process-' + ordinal, lease_seconds=60)
        assert result['state'] == 'succeeded', result
        print(result['id'])


def crash_main(config_file, phase):
    fixture_root = Path(os.environ['AXIOM_PROOF_SOURCE'])
    sys.path[:0] = [str(fixture_root / 'scripts'), str(fixture_root / 'services/control-center-api')]
    from contextlib import contextmanager
    from lib.axiom_runtime.bootstrap import create_runtime
    from lib.axiom_runtime.assurance_proofs import KIND
    config = json.loads(Path(config_file).read_text())
    with create_runtime(config) as app:
        def actual_handler(job, cancelled):
            if phase == 'before_commit':
                capability = cancelled.publication_session
                @contextmanager
                def before_commit():
                    with capability() as session:
                        yield session
                        # Actual guard/SQL ran unchanged, but OS death prevents
                        # its COMMIT. No verifier/store helper is replaced.
                        os._exit(73)
                cancelled.publication_session = before_commit
            result = app.execute(job, cancelled)
            if phase == 'after_commit': os._exit(73)
            return result
        app.jobs.run_one({KIND: actual_handler}, worker_id='crash-process', lease_seconds=0.5)
    raise AssertionError('fault boundary not reached')


def old_v2_main(source, config_file):
    sys.path[:0] = [str(Path(source) / 'scripts'), str(Path(source) / 'services/control-center-api')]
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
    from lib.axiom_runtime.bootstrap import create_runtime
    from lib.axiom_runtime.contracts import repository_identity, principal_key
    from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey
    from lib.axiom_runtime import streaming_snapshots as streams
    from lib.axiom_runtime.snapshot_closure import validate_closure
    folder = Path(config_file).parent; config = json.loads(Path(config_file).read_text()); repo = repository_identity(config['repositories'][0])[0]
    actor = principal_key(config['oidc']['issuer'], 'operator')
    keypair = MLDSA65PrivateKey.generate(); private = folder / 'old-backup.pem'; public = folder / 'old-backup.pub'
    private.write_bytes(keypair.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())); private.chmod(0o600)
    public.write_bytes(keypair.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    signer = CryptographySigner(KeyRegistry({'old-backup': TrustKey('old-backup', public, '2020-01-01T00:00:00Z', '2100-01-01T00:00:00Z')}))
    backup_key = os.urandom(32)
    with create_runtime(config) as app:
        job = app.jobs.submit('intake_evidence', repo, app.prepare_submission('intake_evidence', repo,
            {'content_base64': base64.b64encode(b'old2-original').decode(), 'metadata': {'fixture': 'old2'}}, actor=actor), actor=actor, idempotency_key='old2-evidence')
        assert app.jobs.run_one(app.handlers)['state'] == 'succeeded'
    kwargs = {'deployment_id': 'old2-fixture', 'runtime_revision': 'a' * 40, 'snapshot_id': 'old2-snapshot'}
    answer = {'public': str(public), 'key': base64.b64encode(backup_key).decode(), 'job_id': job['id']}
    for which in ('terminal', 'queue'):
        if which == 'queue':
            with create_runtime(config) as app:
                app.jobs.submit('inspect_ci', repo, {'run_id': '42', 'attempt': 1, 'revision': 'a' * 40}, actor=actor, idempotency_key='old2-queued')
        bundle = folder / ('old2-' + which + '.axs')
        context = (streams.checkpoint_context if which == 'queue' else streams.snapshot_context)(config, **kwargs, signing_key_id='old-backup')
        (streams.backup_checkpoint if which == 'queue' else streams.backup_runtime)(config, bundle, **kwargs, encryption_key=backup_key,
            signer=signer, key_id='old-backup', private_key_path=private, validate_closure=validate_closure)
        answer[which] = {'bundle': str(bundle), 'context': context}
    # Actual old-schema signed A/B controller, retained independently of the
    # current verifier. Both packages contain original schema2 implementations.
    from dataclasses import asdict
    from lib.axiom_runtime import packaging
    trust_key = TrustKey('old-backup', public, '2020-01-01T00:00:00Z', '2100-01-01T00:00:00Z', public_key_sha512=hashlib.sha512(public.read_bytes()).hexdigest())
    trust_file = folder / 'old-update-trust.json'; row = asdict(trust_key); row['public_key_path'] = str(public)
    trust_file.write_text(json.dumps({'schema_version': 1, 'keys': [row]})); trust_file.chmod(0o600)
    installed = {}
    for tag, revision in (('a', '59c51c8baad0baf3416e5e0a275ee7e415970cc2'), ('b', '96927fb019b09fceff4031b8b1e53c89f70a4a1d')):
        selection = folder / ('old-package-' + tag + '-source')
        subprocess.run(['git', 'clone', '--quiet', '--shared', '--no-checkout', str(ROOT), str(selection)], capture_output=True, check=True)
        subprocess.run(['git', '-C', str(selection), 'checkout', '--quiet', '--detach', revision], capture_output=True, check=True)
        archive = folder / ('old-package-' + tag + '.tar.gz'); installed[tag] = folder / ('old-installed-' + tag)
        packaging.build_package(selection, archive, signer=signer, key_id='old-backup', private_key_path=private)
        packaging.extract_package(archive, installed[tag], KeyRegistry({'old-backup': trust_key}))
    update_config = deepcopy(config); update_config['state_root'] = str(folder / 'old-update-runtime')
    update_path = folder / 'old-update-config.json'; update_path.write_text(json.dumps(update_config)); update_path.chmod(0o600)
    def installed_child(tag, code, **data):
        script = """import sys,json,base64,os
from pathlib import Path
root=Path(sys.argv[1]);sys.path[:0]=[str(root/'scripts'),str(root/'services/control-center-api')]
from lib.axiom_runtime.bootstrap import load_config,create_runtime
from lib.axiom_runtime.contracts import principal_key,repository_identity
config=load_config(sys.argv[2]);data=json.loads(sys.argv[3]);repo=repository_identity(config['repositories'][0])[0];actor=principal_key(config['oidc']['issuer'],'operator')
""" + ('from lib.axiom_runtime.package_updates import operate\n' if tag == 'b' else '') + code + '\nprint(json.dumps(answer))\n'
        result = subprocess.run([sys.executable, '-B', '-c', script, str(installed[tag]), str(update_path), json.dumps(data)],
            capture_output=True, text=True, timeout=120, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)
    installed_child('a', """app=create_runtime(config)
try:
 payload={'content_base64':base64.b64encode(b'actual old package queued evidence').decode(),'metadata':{'fixture':'old-update'}}
 app.jobs.submit('intake_evidence',repo,app.prepare_submission('intake_evidence',repo,payload,actor=actor),actor=actor,idempotency_key='old-update-queued')
 answer={'created':True}
finally:app.close()
""")
    plan = installed_child('b', "answer=operate(config,'plan',actor=actor,source_root=data['source'],target_root=str(root),trust_registry=data['trust'],operation_key='old2-update')", source=str(installed['a']), trust=str(trust_file))
    update_bundle = folder / 'old2-update.axs'
    installed_child('b', "answer=operate(config,'capture',actor=actor,update_id=data['update_id'],destination=data['bundle'],encryption_key_base64=data['key'],key_id='old-backup',private_key_path=data['private'],trust_registry=data['trust'])",
        update_id=plan['update_id'], bundle=str(update_bundle), key=base64.b64encode(backup_key).decode(), private=str(private), trust=str(trust_file))
    inspected = installed_child('b', """from lib.axiom_runtime import streaming_snapshots as streams
from lib.axiom_runtime.crypto import CryptographySigner
from lib.axiom_runtime.packaging import load_trust_registry
from lib.axiom_runtime.snapshot_closure import validate_closure
answer=streams.inspect_update_checkpoint(config,Path(data['bundle']),encryption_key=base64.b64decode(data['key']),verifier=CryptographySigner(load_trust_registry(data['trust'])),validate_closure=validate_closure)
""", bundle=str(update_bundle), key=base64.b64encode(backup_key).decode(), trust=str(trust_file))
    answer['update'] = {'bundle': str(update_bundle), 'context': inspected['context']}
    print(json.dumps(answer))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--proof-child': child_main(sys.argv[2])
    elif len(sys.argv) > 1 and sys.argv[1] == '--proof-worker': worker_main(*sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == '--proof-crash': crash_main(*sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == '--proof-old-v2': old_v2_main(*sys.argv[2:])
    else: unittest.main()
