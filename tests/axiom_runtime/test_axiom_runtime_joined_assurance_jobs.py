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
import time
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
TEST = Path(__file__).resolve()
sys.path.insert(0, str(ROOT / 'tests/axiom_runtime'))
from test_axiom_runtime_assurance_proofs import fixture_source


# Bound the two halves of this integration scenario independently. A stalled
# child gets no extension. Only a verified delivery starts the second phase.
PHASE_SECONDS = 180


def verification_deadline(folder, started):
    try:
        delivered = float((folder / 'delivery-verified').read_text())
    except (OSError, ValueError):
        return None
    if not started <= delivered <= started + PHASE_SECONDS:
        return None
    return delivered + PHASE_SECONDS


def run_joined_child(args, folder):
    started = time.monotonic()
    with subprocess.Popen(args, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'},
                          text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        try:
            try:
                stdout, stderr = process.communicate(timeout=PHASE_SECONDS)
            except subprocess.TimeoutExpired:
                deadline = verification_deadline(folder, started)
                if deadline is None:
                    raise AssertionError('No verified joined delivery within 180 seconds') from None
                try:
                    stdout, stderr = process.communicate(timeout=max(0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    raise AssertionError('Joined history and revocation checks exceeded 180 seconds') from None
        except BaseException:
            process.kill()
            process.communicate()
            raise
        if process.returncode:
            raise AssertionError(f'Joined child exited with {process.returncode}\n{stdout}\n{stderr}')
        finished = time.monotonic()
        deadline = verification_deadline(folder, started)
        if deadline is None or finished > deadline:
            raise AssertionError('Missing or late joined delivery or history check')
        durations = {'joined_delivery_seconds': round(deadline - PHASE_SECONDS - started, 3),
                     'joined_history_seconds': round(finished - deadline + PHASE_SECONDS, 3)}
        return stdout, durations


class JoinedStandaloneJobTests(unittest.TestCase):
    def test_actual_standalone_higher_trust_and_per_role_current_policy(self):
        with tempfile.TemporaryDirectory(prefix='axiom-producer-proof-') as name:
            folder = Path(name); source, private = fixture_source(folder)
            import shutil
            shutil.copytree(ROOT / 'releases/l1/v1.1.3', source / 'releases/l1/v1.1.3')
            args = [sys.executable, '-B', str(TEST), '--joined-child', str(source), str(private), str(folder)]
            stdout, durations = run_joined_child(args, folder)
            print(json.dumps(durations), flush=True)
            print(stdout.strip(), flush=True)

    def test_only_timely_verified_delivery_changes_the_deadline(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            self.assertIsNone(verification_deadline(folder, 100))
            marker = folder / 'delivery-verified'
            for value in ('', 'invalid', 'nan', 'inf', '99', '280.01'):
                with self.subTest(value=value):
                    marker.write_text(value)
                    self.assertIsNone(verification_deadline(folder, 100))
            marker.write_text('180')
            self.assertEqual(verification_deadline(folder, 100), 360)
            marker.write_text('280')
            self.assertEqual(verification_deadline(folder, 100), 460)

    def test_timeout_only_uses_remaining_history_budget_and_reaps_stalled_child(self):
        for stage in ('before-delivery', 'after-delivery', 'completed'):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as name, \
                    patch.object(subprocess, 'Popen') as popen, \
                    patch.object(time, 'monotonic', side_effect=[100, 280, 310]):
                folder = Path(name)
                process = popen.return_value.__enter__.return_value
                process.returncode = 0
                timeout = subprocess.TimeoutExpired(['synthetic'], 180)
                if stage != 'before-delivery':
                    (folder / 'delivery-verified').write_text('160')
                if stage == 'completed':
                    process.communicate.side_effect = [timeout, ('done', '')]
                    stdout, durations = run_joined_child(['synthetic'], folder)
                    self.assertEqual('done', stdout)
                    self.assertEqual({'joined_delivery_seconds': 60, 'joined_history_seconds': 150}, durations)
                    process.kill.assert_not_called()
                else:
                    process.communicate.side_effect = ([timeout] * (1 if stage == 'before-delivery' else 2)
                                                       + [('', '')])
                    with self.assertRaisesRegex(AssertionError, '180 seconds'):
                        run_joined_child(['synthetic'], folder)
                    process.kill.assert_called_once_with()
                    process.communicate.assert_called_with()
                waits = [call.kwargs['timeout'] for call in process.communicate.call_args_list if call.kwargs]
                self.assertEqual([180] if stage == 'before-delivery' else [180, 60], waits)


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
            'assertion_roles': ['build_execution', 'scan_execution'], 'subject_roles': ['evaluated_artifact', 'vulnerability_scan_report']}]}]}
    resource = folder / 'independent-producer-authority.json'; resource.write_text(json.dumps(authority)); resource.chmod(0o600)
    config = {'state_root': str(folder / 'runtime'), 'database': {'driver': 'sqlite'}, 'repositories': [repository],
        'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(), 'producer_context_authority': {'resource': str(resource)},
        'oidc': {'issuer': 'https://identity.example', 'audience': 'axiom', 'jwks_url': 'https://identity.example/jwks', 'grants': {'operator': {repo: ['operator', 'viewer']}, 'reviewer': {repo: ['reviewer', 'viewer']}}},
        'originals': {'deployment_id': 'producer-proof-fixture', 'key_id': 'producer-proof-fixture', 'quota_bytes': 512 * 1024**2, 'max_original_bytes': 16 * 1024**2},
        'ci_streaming': {'max_archive_bytes': 8 * 1024**2, 'max_expanded_bytes': 16 * 1024**2, 'max_member_bytes': 4 * 1024**2}}
    def archive(files):
        sink = io.BytesIO()
        with zipfile.ZipFile(sink, 'w', compression=zipfile.ZIP_DEFLATED) as zipped:
            for name, body in sorted(files.items()): zipped.writestr(name, body)
        return sink.getvalue()
    from datetime import datetime, timezone
    subject = b'SYNTHETIC exact consumed build artifact'
    scan = json.dumps({'scanner': {'name': 'trivy', 'version': 'SYNTHETIC'},
        'produced_at': datetime.now(timezone.utc).isoformat(), 'findings': [], 'artifact': 'artifact.bin'}).encode()
    subject_archive = archive({'artifact.bin': subject, 'security/vulnerability-scan.json': scan})
    statement = {'profile': producer.PROFILE, 'algorithm': 'ed25519', 'statement': {
        'issuer': 'SYNTHETIC-producer', 'key_id': 'SYNTHETIC-key', 'issued_at': '2026-01-01T00:00:00Z',
        'repository': repository, 'ci': {'provider': 'github-actions', 'instance': 'https://github.com', 'workflow_id': workflow,
            'run_id': '42', 'job_id': '7', 'attempt': 1, 'attempt_semantics': 'specific_run_attempt'},
        'source_revision': source_revision, 'tested_checkout': {'commit': tested_revision, 'kind': 'git_commit'},
        'artifact': {'id': '7', 'name': 'SYNTHETIC-build', 'sha256': hashlib.sha256(subject_archive).hexdigest()},
        'subjects': [{'role': 'evaluated_artifact', 'subject_id': 'evaluated_artifact', 'sha256': hashlib.sha256(subject).hexdigest(), 'service': None}],
        'assertion_role': 'build_execution'}}
    statement['signature'] = base64.b64encode(key.sign(producer.signing_bytes(statement))).decode()
    scan_statement = json.loads(json.dumps(statement))
    scan_statement['statement']['subjects'] = [{'role': 'vulnerability_scan_report', 'subject_id': 'vulnerability_scan_report',
        'sha256': hashlib.sha256(scan).hexdigest(), 'service': None}]
    scan_statement['statement']['assertion_role'] = 'scan_execution'
    scan_statement['signature'] = base64.b64encode(key.sign(producer.signing_bytes(scan_statement))).decode()
    context_archive = archive({'producer-context.json': json.dumps(statement).encode(),
        'scan-context.json': json.dumps(scan_statement).encode()})
    from test_axiom_runtime_providers import WireProvider
    publication = WireProvider(repository, 'SYNTHETIC-TOKEN')
    class Wire:
        def __init__(self): self.archives = {'7': subject_archive, '8': context_archive}
        def request(self, method, url, *, headers, payload=None):
            assert headers['Authorization'] == 'Bearer SYNTHETIC-TOKEN'
            path = urlsplit(url).path.removeprefix('/repos/team/app')
            identity = path.rsplit('/', 1)[-1]
            if (method != 'GET' or path.startswith(('/git/ref/', '/contents/', '/pulls', '/compare/'))
                    or path.startswith('/git/commits/') and identity in publication.commits
                    or path.startswith('/git/trees/') and identity in publication.trees
                    or path.startswith('/git/blobs/') and identity in publication.blobs):
                return publication.request(method, url, headers=headers, payload=payload)
            if path == '': return {'id': 9, 'full_name': 'team/app', 'default_branch': 'main'}
            if path == '/git/ref/heads/main': return {'ref': 'refs/heads/main', 'object': {'type': 'commit', 'sha': source_revision}}
            if path.startswith('/contents/axiom-candidates/'):
                from lib.axiom_runtime.providers import ProviderHTTPError
                raise ProviderHTTPError(404)
            if path == '/actions/runs/42/attempts/1':
                return {'id': 42, 'run_attempt': 1, 'head_sha': source_revision, 'event': 'pull_request', 'path': workflow, 'name': 'SYNTHETIC scanner workflow',
                    'status': 'completed', 'conclusion': 'success', 'repository': {'id': 9, 'full_name': 'team/app'},
                    'referenced_workflows': [{'path': 'joku-dev/devsecops-governance-framework/.github/workflows/devsecops-baseline-l1-v1.1.3.yml@l1-baseline-v1.1.3',
                        'ref': 'refs/tags/l1-baseline-v1.1.3', 'sha': 'e' * 40}]}
            if path == '/actions/runs/42/attempts/1/jobs':
                return {'jobs': [{'id': i, 'run_id': 42, 'head_sha': source_revision, 'name': 'SYNTHETIC', 'status': 'completed'} for i in (7, 8)]}
            if path == '/actions/runs/42/artifacts':
                return {'artifacts': [{'id': int(i), 'name': 'SYNTHETIC-build' if i == '7' else 'SYNTHETIC-context', 'expired': False,
                    'size_in_bytes': len(raw), 'digest': 'sha256:' + hashlib.sha256(raw).hexdigest(),
                    'workflow_run': {'id': 42, 'repository_id': 9, 'head_sha': source_revision}} for i, raw in self.archives.items()]}
            raw = b'{"SYNTHETIC":"consumed tested commit"}'
            blob = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
            tree = 'd' * 40
            if path == '/git/commits/' + tested_revision: return {'sha': tested_revision, 'tree': {'sha': tree}}
            if path == '/git/trees/' + tree: return {'sha': tree, 'truncated': False, 'tree': [{'path': 'consumed.json', 'mode': '100644', 'type': 'blob', 'sha': blob}]}
            if path == '/git/blobs/' + blob: return {'sha': blob, 'size': len(raw), 'encoding': 'base64', 'content': base64.b64encode(raw).decode()}
            raise AssertionError('unexpected actual adapter fixture resource ' + url)
        def download(self, url, *, maximum_bytes=8 * 1024**2, headers, redirect_origins=(), cancelled=lambda: False):
            sink = io.BytesIO(); self.download_to(url, sink, maximum_bytes=maximum_bytes, headers=headers, redirect_origins=redirect_origins, cancelled=cancelled); return sink.getvalue()
        def download_to(self, url, sink, *, maximum_bytes, headers, redirect_origins=(), cancelled=lambda: False):
            identity = urlsplit(url).path.split('/')[-2]; body = self.archives[identity]
            assert len(body) <= maximum_bytes and not cancelled(); sink.write(body); return len(body)
    wire = Wire(); token = folder / 'provider.token'; token.write_text('SYNTHETIC-TOKEN'); token.chmod(0o600)
    history_source = folder / 'legacy-cutoff'; history_source.mkdir()
    (history_source / 'README.md').write_text('SYNTHETIC genuinely empty signed cutoff\n')
    git_key = folder / 'source-signer'; git_key.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH, serialization.NoEncryption())); git_key.chmod(0o600)
    allowed = folder / 'allowed-signers'; allowed.write_bytes(b'SYNTHETIC ' + key.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH) + b'\n'); allowed.chmod(0o600)
    def git(*args): return subprocess.check_output(['git', '-C', str(history_source), *args], stderr=subprocess.PIPE).decode().strip()
    git('init', '-q'); git('add', '.')
    git('-c', 'user.name=SYNTHETIC', '-c', 'user.email=SYNTHETIC@example.invalid', '-c', 'gpg.format=ssh', '-c', 'user.signingkey=' + str(git_key), 'commit', '-q', '-S', '-m', 'SYNTHETIC complete empty cutoff')
    config['assurance_history'] = {'sources': [{'source_id': 'SYNTHETIC-cutoff', 'revision': git('rev-parse', 'HEAD'),
        'kind': 'git', 'root': str(history_source), 'allowed_signers_file': str(allowed)}]}
    pg_mapping = None
    if os.environ.get('AXIOM_JOINED_USE_POSTGRES'):
        from schema4_postgres_fixture import load
        pg_mapping = load(empty=True)
        config['database'] = {'driver':'postgresql','dsn':pg_mapping.dsn('main')}
    app = create_runtime(config)
    if pg_mapping is not None:
        from lib.axiom_runtime.store import PostgresStore
        assert type(app.jobs.store) is PostgresStore and app.jobs.store.schema_version == 4
    profile = {'provider': 'github-actions', 'instance': 'https://github.com', 'native_id': '9', 'path': 'team/app', 'token_file': str(token)}
    app.ci = CIRegistry({repo: profile}, adapters={'github-actions': GitHubActionsAdapter(wire, wire)})
    app.providers = ProviderRegistry({repo: {'token_file': str(token)}}, wire)
    counter = 0
    def run(kind, payload):
        nonlocal counter
        counter += 1; idem = 'producer-case-' + str(counter)
        try: prepared = app.prepare_submission(kind, repo, payload, actor=actor, idempotency_key=idem)
        except RuntimeFault as error:
            if error.code == 'assurance_proof_helper_reload_required':
                from lib.axiom_runtime.evidence_assurance import _loaded_matches_source
                invalid = []
                for name, module in tuple(sys.modules.items()):
                    filename = getattr(module, '__file__', None)
                    if filename is not None:
                        try: relative = Path(filename).resolve().relative_to(source.resolve()).as_posix()
                        except ValueError: continue
                        if relative in proof._LOADED_CODE and not _loaded_matches_source(module, (source / relative).read_bytes()): invalid.append(name)
                print('ACTUAL_SOURCE_BODY_GUARD_DIAGNOSTIC ' + json.dumps(invalid), flush=True)
            raise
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
        from lib.axiom_runtime import assurance_links as links, assurance_history as history
        cutoff = run('capture_assurance_history', {'source_id': 'SYNTHETIC-cutoff', 'revision': config['assurance_history']['sources'][0]['revision']})
        selector = {'run_id': '42', 'attempt': 1, 'revision': source_revision}
        facts = run('capture_ci_facts', selector)
        scm = run('capture_scm_source', {'commit': tested_revision, 'path': 'consumed.json'})
        collected = [run('collect_ci', {**selector, 'job_id': i, 'artifact_id': i}) for i in ('7', '8')]
        members = [{row['name']: {'profile': 'axiom-evidence-v1', 'id': row['evidence_id']} for row in job['result']['members']} for job in collected]
        proof_jobs = {}
        for role, subject_kind, member, context_member in (
                ('scan', 'vulnerability_scan_report', 'security/vulnerability-scan.json', 'scan-context.json'),
                ('subject', 'evaluated_artifact', 'artifact.bin', 'producer-context.json')):
            request = {'profile': proof.PRODUCER, 'subject_kind': subject_kind, 'run_facts_job_id': facts['id'],
                'source_job_id': scm['id'], 'subject': members[0][member], 'attestation': members[1][context_member]}
            verified = run(proof.KIND, request)
            assert all(row['result'] == 'pass' for row in verified['result']['checks']), verified
            proof_jobs[role] = verified['id']
        payload = {'profile': links.STANDALONE, 'scan_evidence_id': members[0]['security/vulnerability-scan.json']['id'],
            'subject_evidence_id': members[0]['artifact.bin']['id'], 'revision': tested_revision,
            'run_facts_job_id': facts['id'], 'source_job_id': scm['id'], 'history_capture_job_id': cutoff['id'],
            'proof_jobs': {}, 'producer_context_jobs': proof_jobs}
        # Even without a proof selector, a new joined assessment must compare
        # its fact capture with the actual retained archive in the EvidenceStore.
        wire.archives['7'] = subject_archive + b'SYNTHETIC-other-observation'
        other = run('capture_ci_facts', selector)
        wire.archives['7'] = subject_archive
        changed = {**payload, 'run_facts_job_id': other['id'], 'producer_context_jobs': {}}
        try:
            app.prepare_submission('verify_evidence', repo, changed, actor=actor,
                                   idempotency_key='conflicting-standalone-archive')
        except RuntimeFault as error:
            assert error.code == 'measured_job_observed_archive_mismatch', error.code
        else:
            raise AssertionError('conflicting standalone archive accepted')
        result = run('verify_evidence', payload)
        linked = result['result']['verification']['typed_result']['linked_assurance']
        assert linked['evidence_trust'] == 'attested', linked
        assert linked['profile'] == 'axiom-native-linked-assurance-v2'
        assert all(row['effective_level'] == 'attested' and row['replay']['check']['result'] == 'pass' for row in linked['roles']), linked
        assert len(linked['replay_groups']) == 1 and linked['replay_groups'][0]['decision']['reservation_eligible'], linked
        assert all(row['decision']['raw_v1_check']['reason'] == 'No prior replay key or incompatible digest reuse was found.' for row in linked['replay_groups'])
        assert linked['history']['sequence'] < result['result']['assurance_history']['sequence']
        assert all(value is False for value in linked['authority'].values())
        from lib.axiom_runtime import assurance_join_jobs as joins, assurance_history_jobs as history_jobs
        joins.validate_snapshot(app, result)
        retained = history.validate_store_snapshot(app,
            validate_children=lambda e, m, c: history_jobs.validate_entry_children(app, e, m, c))
        assert retained.sequence == result['result']['assurance_history']['sequence']
        report = run('prepare_proposal', {'evaluation_job_id': result['id'], 'export_profile': links.REPORT})
        received = run('intake_native_result', {'profile': links.MANUAL, 'report_job_id': report['id']})
        redelivered = run('intake_native_result', {'profile': links.MANUAL, 'report_job_id': report['id']})
        assert received['result']['outcome'] == 'recorded' and redelivered['result']['outcome'] == 'duplicate'
        assert received['result']['record'] == redelivered['result']['record']
        from lib.axiom_runtime import native_result_intake as intake
        page = intake.history(app, repo, profile=links.MANUAL)
        assert len(page['entries']) == 1 and page['entries'][0]['recorded_projection']['linked_assurance'] == linked, page
        intake.validate_snapshot(app, received)
        plan = report['result']['plan']
        assert plan['version'] == 2 and plan['profile'] == 'axiom-native-joined-report-plan-v1'
        assert plan['native_origin']['report_job_id'] == report['id'] and not publication.writes
        from lib.axiom_runtime.contracts import MutationNotStarted
        try: app.provider_registry().apply(repository, plan)
        except MutationNotStarted as error: assert error.code == 'proposal_joined_origin_required', error.code
        else: raise AssertionError('unbound JSON plan2 bypassed native origin')
        assert not publication.writes
        prepared_apply = app.prepare_submission('apply_proposal', repo, {'proposal_job_id': report['id']}, actor=actor)
        applied = app.jobs.submit('apply_proposal', repo, prepared_apply, actor=actor, idempotency_key='genuine-native-plan2-apply')
        assert app.jobs.run_one(app.handlers) is None
        assert app.jobs.get(applied['id'])['state'] == 'awaiting_approval' and not publication.writes
        # Actual authenticated HTTP read of the prepared source-bound Plan2.
        # The server binds the sealed apply payload's proposal_job_id; public
        # generic API includes bounded prepared payloads; the current TS client
        # intentionally ignores them and trusts this server-authenticated link.
        sys.path.insert(0, str(source / 'services/control-center-api/tests'))
        from test_runtime_api import SigningFixture, request
        from fastapi import FastAPI
        from axiom_control_center.runtime_api import RuntimeRequestBoundary, create_runtime_api
        from axiom_control_center.runtime_auth import AccessPolicy, JwtAccessVerifier
        signing = SigningFixture()
        verifier = JwtAccessVerifier(issuer=config['oidc']['issuer'], audience=config['oidc']['audience'],
            jwks_url=config['oidc']['jwks_url'], policy=AccessPolicy(config['oidc']['grants']), jwks_loader=signing.jwks)
        http = FastAPI(); http.include_router(create_runtime_api(app.jobs, verifier, application=app))
        http.add_middleware(RuntimeRequestBoundary)
        def api(path, subject='reviewer'):
            token = None if subject is None else signing.token(subject=subject, issuer=config['oidc']['issuer'], audience=config['oidc']['audience'])
            return request(http, path, token=token)
        before_review = app.jobs.get(applied['id']); before_events = app.jobs.events(applied['id'])
        response = api('/jobs/' + applied['id'] + '/proposal-review')
        assert response.status_code == 200, response.text
        proposal_review = response.json()
        assert proposal_review['version'] == 2 and proposal_review['profile'] == plan['profile']
        assert proposal_review['job_id'] == applied['id'] and proposal_review['repository_id'] == repo
        assert proposal_review['proposal_job_id'] == report['id'] and proposal_review['approval_plan_digest'] == applied['plan_digest']
        from lib.axiom_runtime.contracts import digest
        assert proposal_review['native_origin_digest'] == digest(plan['native_origin'])
        assert proposal_review['approval_allowed'] is True and proposal_review['provider_refreshed'] is False
        assert len(proposal_review['files']) == 2
        for item, planned in zip(proposal_review['files'], plan['files']):
            assert item['path'] == planned['path'] and item['sha512'] == planned['sha512']
            assert item['content_utf8'].encode() == base64.b64decode(planned['content_base64'])
        public_apply = api('/jobs/' + applied['id'])
        assert public_apply.status_code == 200, public_apply.text
        reviewed_apply_job = public_apply.json()['job']
        assert reviewed_apply_job['payload']['proposal_job_id'] == report['id']
        assert str(resource) not in public_apply.text and config['evidence_key_base64'] not in public_apply.text
        assert api('/jobs/' + applied['id'] + '/proposal-review', None).status_code == 401
        assert api('/jobs/' + applied['id'] + '/proposal-review', 'foreign').status_code == 404
        verifier.policy = AccessPolicy({'reviewer': {}})
        assert api('/jobs/' + applied['id'] + '/proposal-review').status_code == 404
        verifier.policy = AccessPolicy(config['oidc']['grants'])
        assert app.jobs.get(applied['id']) == before_review and app.jobs.events(applied['id']) == before_events and not publication.writes
        reviewer = principal_key('https://identity.example', 'reviewer')
        app.jobs.approve(applied['id'], actor=reviewer, plan_digest=applied['plan_digest'])
        delivered = app.jobs.run_one(app.handlers)
        assert delivered['id'] == applied['id'] and delivered['state'] == 'succeeded', delivered
        assert delivered['result']['verified'] and delivered['result']['draft'] and not delivered['result']['merged']
        assert publication.writes and publication.branches['main'] == publication.base
        from lib.axiom_runtime import native_report_jobs
        native_report_jobs.validate_snapshot(app, report)
        (folder / 'delivery-verified').write_text(str(time.monotonic()))
        # Historical semantics do not consult today's producer root or source.
        authority['roots'][0]['status'] = 'revoked'; resource.write_text(json.dumps(authority))
        joins.validate_snapshot(app, result)
        diagnostic = run('verify_evidence', payload)
        dl = diagnostic['result']['verification']['typed_result']['linked_assurance']
        assert dl['evidence_trust'] == 'integrity_verified', dl
        assert all(g['decision']['raw_v1_check']['result'] == 'pass' and not g['decision']['reservation_eligible'] for g in dl['replay_groups'] if g['category'] == 'ci_v1_aggregate')
        view = history.validate_store_snapshot(app, validate_children=lambda e,m,c:history_jobs.validate_entry_children(app,e,m,c))
        entry = history.find_publication(view, diagnostic['id'])
        raw, _ = history_jobs._read_retained(app, repo, entry['payload']['context_reference'], 24*1024**2, lambda:False)
        tampered = json.loads(raw)
        for rows in tampered['proofs'].values():
            for row in rows:
                current = row['current_policy']
                changed = producer.CurrentPolicyRecord(**{**current, 'checks':tuple(producer.Check(c['id'],'pass',c['reason']) for c in current['checks']), 'eligible':True, 'record_digest':''})
                row['current_policy'] = producer.to_dict(producer._seal(changed))
        try: joins._historical_proofs(app, diagnostic, tampered, None)
        except RuntimeFault as error: assert error.code == 'assurance_join_historical_current_policy_semantics_invalid', error.code
        else: raise AssertionError('recorded raw revoked policy accepted fabricated passing checks')
        retained = history.validate_store_snapshot(app, validate_children=lambda e,m,c:history_jobs.validate_entry_children(app,e,m,c))
        joins.validate_snapshot(app, result)
        if os.environ.get('AXIOM_JOINED_TEST_EXPORT'):
            export = Path(os.environ['AXIOM_JOINED_TEST_EXPORT']); export.parent.mkdir(parents=True, exist_ok=True)
            export.write_text(json.dumps({'classification': 'ACTUAL_COMMON_WORKER_SYNTHETIC_PROVIDER_AND_ROOT_FIXTURE',
                'repository_id': repo, 'contracts': links.contracts(app, repo), 'capture_result': cutoff['result'],
                'proof_results': [app.jobs.get(identifier)['result'] for identifier in proof_jobs.values()],
                'report_job': report, 'intake_job': received, 'intake_history': page, 'applied_job': delivered,
                'proposal_review': proposal_review, 'reviewed_apply_job': reviewed_apply_job,
                'joined_job': {'id': result['id'], 'repository_id': repo, 'kind': result['kind'], 'state': result['state'], 'result': result['result']}}, indent=2) + '\n')
        # Genuine external authority drift while actual body receipt publication
        # waits on its real filesystem lock: no production helper is mocked.
        import fcntl, threading
        authority['roots'][0]['status'] = 'active'; resource.write_text(json.dumps(authority))
        prepared = app.prepare_submission('verify_evidence', repo, payload, actor=actor)
        queued = app.jobs.submit('verify_evidence', repo, prepared, actor=actor, idempotency_key='authority-drift')
        receipt_dir = app.evidence._receipts(repo, create=False)
        lock = os.open('.write.lock', os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), dir_fd=receipt_dir)
        before_blobs = set((app.evidence.root / 'blobs').iterdir()); answers = []
        fcntl.flock(lock, fcntl.LOCK_EX)
        thread = threading.Thread(target=lambda: answers.append(app.jobs.run_one({'verify_evidence': app.execute})))
        try:
            thread.start(); deadline = time.monotonic() + 30
            while time.monotonic() < deadline and set((app.evidence.root / 'blobs').iterdir()) == before_blobs:
                time.sleep(.005)
            assert set((app.evidence.root / 'blobs').iterdir()) != before_blobs, 'worker did not reach actual retained body'
            assert thread.is_alive(), 'actual receipt lock did not hold worker at intended boundary'
            # SQLite remains usable while filesystem publication is blocked.
            with app.jobs.store.transaction(write=False) as session:
                assert session.execute('SELECT COUNT(*) AS n FROM axiom_runtime_assurance_history_entries').fetchone()['n'] == retained.sequence
            authority['roots'][0]['status'] = 'revoked'; resource.write_text(json.dumps(authority))
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN); os.close(lock); os.close(receipt_dir)
        thread.join(timeout=30); assert not thread.is_alive() and len(answers) == 1
        assert answers[0]['id'] == queued['id'] and answers[0]['state'] == 'failed', answers
        assert answers[0]['error'] == 'assurance_join_current_authority_changed_before_publication', answers
        assert history.read_view(app).sequence == retained.sequence
        joins.validate_snapshot(app, result)
        # Refresh after a joined publication. The captured SQL projection
        # must reconstruct every child even when the live entry is cached.
        refreshed = run('capture_assurance_history', {
            'source_id': 'SYNTHETIC-cutoff',
            'revision': config['assurance_history']['sources'][0]['revision']})
        history_jobs.validate_snapshot(app, refreshed)
        joins.validate_snapshot(app, result)
        assert history.read_view(app).sequence == retained.sequence + 1
        print(json.dumps({'actual_standalone_joined_worker': 'pass', 'trust': linked['evidence_trust'],
            'per_role_proofs': len(proof_jobs), 'backend': app.jobs.store.dialect,
            'scope': 'SYNTHETIC independently configured roots/providers; actual released baseline bytes; no operational authority'}))
    finally:
        app.close()
        if pg_mapping is not None: pg_mapping.clean(('main',))


if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] == '--joined-child':
    child(*(Path(value) for value in sys.argv[2:]))
