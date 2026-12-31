"""Read public review metadata and exact checkout SCM source with a CI token.

No SCM writes, artifact upload, operator configuration, package or raw-data export.
The disposable worker state is removed; only fixed-schema checks are printed.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'services/control-center-api'))
from lib.portable.adapters import NoRedirect
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.ci import CIRegistry
from lib.axiom_runtime.ci_providers import ReadClient
from lib.axiom_runtime.ci_profile_facts import MAX_FACT_BYTES
from lib.axiom_runtime.contracts import RuntimeFault, principal_key, repository_identity
from lib.axiom_runtime.providers import HTTPSJSONTransport, ProviderRegistry

SCM_PATH = '.github/workflows/axiom-runtime.yml'
SCM_BYTES = 128 * 1024
SCM_FAILURES = frozenset({
    'github_scm_checkout_invalid', 'github_scm_checkout_changed', 'github_scm_tree_mismatch',
    'github_scm_capture_failed', 'github_scm_original_mismatch', 'github_scm_authority_invalid',
    'github_scm_negative_reason_mismatch', 'github_scm_negative_retention_changed',
    'github_scm_read_only_required', 'scm_source_tree_path_missing', 'scm_source_blob_mismatch',
    'scm_source_response_invalid', 'scm_source_http_401', 'scm_source_http_403',
})

NEGATIVE_REASONS = {
    'wrong_revision': 'ci_run_binding_mismatch',
    'absent_artifact': 'ci_selection_not_found',
    'invalid_credential': 'ci_provider_http_401',
}
PUBLIC_FAILURE_REASONS = frozenset({
    'github_qualification_custody_mismatch',
    'github_qualification_requires_repository_runner', 'github_qualification_token_required',
    'github_qualification_completed_public_metadata_fixture_unavailable',
    'github_qualification_expected_signed_redirect', 'github_qualification_storage_origin_unrecognized',
    'github_qualification_capture_failed', 'github_qualification_authority_boundary_failed',
    'github_qualification_negative_execution_invalid', 'github_qualification_negative_unexpected_success',
    'github_qualification_negative_reason_mismatch', 'github_qualification_negative_catalog_changed',
    'github_qualification_negative_evidence_changed', 'github_qualification_negative_evidence_invalid',
    'ci_run_binding_mismatch', 'ci_selection_not_found', 'ci_provider_http_401',
    'ci_provider_http_403', 'ci_provider_http_429', 'ci_provider_pagination_limit',
    'provider_deadline_exceeded', 'provider_transport_failed',
})


def failure_summary(error):
    """Project only finite diagnostics; unexpected exceptions cannot expose inputs."""
    reason = (error.code if isinstance(error, RuntimeFault) and type(error.code) is str
              and error.code in PUBLIC_FAILURE_REASONS | SCM_FAILURES else 'github_qualification_unexpected_failure')
    return {'qualification_status': 'failed', 'reason': reason}


def evidence_snapshot(root):
    """Private disposable evidence bytes/entries, never projected into the summary."""
    snapshot = {}
    for path in root.rglob('*'):
        if len(snapshot) >= 10000:
            raise RuntimeFault('github_qualification_negative_evidence_invalid')
        info = path.lstat()
        if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)) or info.st_size > 16 * 1024**2:
            raise RuntimeFault('github_qualification_negative_evidence_invalid')
        digest = hashlib.sha512(path.read_bytes()).hexdigest() if path.is_file() else None
        snapshot[path.relative_to(root).as_posix()] = (info.st_ino, info.st_mode, digest)
    return snapshot


def checkout_source(root=ROOT):
    """Fixed tracked path at actual HEAD, not the selected artifact producer."""
    def git(*args):
        value = subprocess.run(['git', *args], cwd=root, capture_output=True, timeout=10)
        if value.returncode or len(value.stdout) > SCM_BYTES:
            raise RuntimeFault('github_scm_checkout_invalid')
        return value.stdout
    try:
        commit = git('rev-parse', '--verify', 'HEAD').decode().strip()
        tree = git('rev-parse', 'HEAD^{tree}').decode().strip()
        row = git('ls-tree', '-z', commit, '--', SCM_PATH)
        mode, kind, tail = row.split(b' ', 2)
        blob, path = tail.split(b'\t', 1)
        if (mode not in (b'100644', b'100755') or kind != b'blob' or path != SCM_PATH.encode() + b'\0'
                or not all(re.fullmatch('[a-f0-9]{40}', value) for value in (commit, tree, blob.decode()))):
            raise ValueError()
        size = int(git('cat-file', '-s', blob.decode()).decode().strip())
        if not 0 < size <= SCM_BYTES:
            raise ValueError()
        tracked = git('cat-file', 'blob', blob.decode())
        if len(tracked) != size:
            raise ValueError()
        descriptor = os.open(Path(root) / SCM_PATH, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, 'rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError()
            raw = stream.read(SCM_BYTES + 1)
            after = os.fstat(stream.fileno())
        stable = lambda info: (info.st_dev, info.st_ino, info.st_size, info.st_mode, info.st_mtime_ns, info.st_ctime_ns)
        if (stable(before) != stable(after) or raw != tracked
                or len(raw) > SCM_BYTES
                or hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() != blob.decode()):
            raise ValueError()
        missing = 'axiom-scm-qualification-absent-' + commit
        if git('ls-tree', '-z', commit, '--', missing):
            raise ValueError()
        return {'commit': commit, 'tree': tree, 'blob': blob.decode(), 'raw': raw, 'missing': missing}
    except RuntimeFault:
        raise
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError):
        raise RuntimeFault('github_scm_checkout_invalid') from None


class CheckoutSCMWitness(HTTPSJSONTransport):
    """Preserve _Client cancellation dispatch; small-file response budget stays 4 MiB.

    scm_sources expands only exact HTTPSJSONTransport to 48 MiB. This subclass
    deliberately retains its delegate's ordinary 4 MiB limit; workflow <=128 KiB.
    """
    def __init__(self, delegate, repository, checkout):
        super().__init__()
        self.delegate = delegate
        self.commit_path = '/repos/' + repository['path'] + '/git/commits/' + checkout['commit']
        self.tree, self.commit, self.commit_reads = checkout['tree'], checkout['commit'], 0

    def request(self, method, url, *, headers, payload=None, cancelled=lambda: False):
        parsed = urlsplit(url)
        if (method != 'GET' or payload is not None or parsed.scheme != 'https'
                or parsed.hostname != 'api.github.com' or parsed.port not in (None, 443)
                or parsed.username is not None or parsed.password is not None):
            raise RuntimeFault('github_scm_read_only_required')
        arguments = {'headers': headers, 'payload': payload}
        if isinstance(self.delegate, HTTPSJSONTransport):
            arguments['cancelled'] = cancelled
        value = self.delegate.request(method, url, **arguments)
        if parsed.path == self.commit_path:
            self.commit_reads += 1
            if (type(value) is not dict or value.get('sha') != self.commit
                    or type(value.get('tree')) is not dict or value['tree'].get('sha') != self.tree):
                raise RuntimeFault('github_scm_tree_mismatch')
        return value


def qualify_scm_source(app, repository, actor, checkout_root=ROOT):
    """Real queue/provider/original path; transport is SYN only in explicit tests."""
    from lib.axiom_runtime import provider_fact_jobs
    identity, normalized = repository_identity(repository)
    if normalized['provider'] != 'github' or normalized['instance'] != 'https://github.com':
        raise RuntimeFault('github_scm_authority_invalid')
    checkout = checkout_source(checkout_root)
    registry = app.provider_registry()
    witness = CheckoutSCMWitness(registry.transport, repository, checkout)
    previous = app.providers
    app.providers = ProviderRegistry(registry.config, witness)
    try:
        job = read_job(app, identity, actor, 'capture_scm_source',
            {'commit': checkout['commit'], 'path': SCM_PATH}, 'qualify-checkout-workflow-source')
        if job.get('state') != 'succeeded':
            raise RuntimeFault('github_scm_capture_failed')
        if witness.commit_reads != 1:
            raise RuntimeFault('github_scm_tree_mismatch')
        result = job['result']
        expected = {'schema_version': 1, 'profile': 'scm-original-v1', 'repository_id': identity,
            'repository': normalized, 'commit': checkout['commit'], 'path': SCM_PATH,
            'git_blob_sha1': checkout['blob'], 'content_sha512': 'sha512:' + hashlib.sha512(checkout['raw']).hexdigest(),
            'sha256': 'sha256:' + hashlib.sha256(checkout['raw']).hexdigest(), 'size_bytes': len(checkout['raw']),
            'custody': 'provider_observed_repository_commit_blob', 'producer_attestation': 'not_verified',
            'governance_assessment': False, 'blocking_authorized': False}
        if (result.get('profile') != 'scm-source-capture-v1' or result.get('repository_id') != identity
                or result.get('source_facts') != expected or result.get('authority') != 'provider_observed'
                or result.get('producer_attestation') != 'not_verified'
                or any(result.get(key) is not False or result['source_facts'].get(key) is not False
                       for key in ('governance_assessment', 'blocking_authorized'))):
            raise RuntimeFault('github_scm_authority_invalid')
        provider_fact_jobs.validate_snapshot(app, job)
        reference = result['original_reference']
        raw, receipt = app.originals.read_verified(identity, reference['id'], maximum_bytes=SCM_BYTES)
        if (raw != checkout['raw'] or receipt['verification'] !=
                {'content': 'sha512_verified', 'signature': 'unsigned', 'provenance': 'not_established'}
                or receipt['metadata'] != provider_fact_jobs.metadata(job, source_facts=expected)
                or receipt['stage_facts']['actor'] != actor):
            raise RuntimeFault('github_scm_original_mismatch')
        before_originals = evidence_snapshot(app.originals.root)
        before_evidence = evidence_snapshot(app.evidence.root)
        negative = read_job(app, identity, actor, 'capture_scm_source',
            {'commit': checkout['commit'], 'path': checkout['missing']}, 'qualify-absent-checkout-source')
        if (negative.get('state') != 'failed' or negative.get('result') is not None
                or negative.get('error') != 'scm_source_tree_path_missing'):
            raise RuntimeFault('github_scm_negative_reason_mismatch')
        if witness.commit_reads != 2:
            raise RuntimeFault('github_scm_tree_mismatch')
        if (evidence_snapshot(app.originals.root) != before_originals
                or evidence_snapshot(app.evidence.root) != before_evidence):
            raise RuntimeFault('github_scm_negative_retention_changed')
        if checkout_source(checkout_root) != checkout:
            raise RuntimeFault('github_scm_checkout_changed')
        return {'checkout_commit': checkout['commit'], 'checkout_tree': checkout['tree'],
            'workflow_git_blob_sha1': checkout['blob'], 'size_bytes': len(raw),
            'checkout_bytes_verified': True, 'provider_tree_verified': True,
            'original_verified': True, 'authority': 'provider_observed', 'producer_attestation': 'not_verified',
            'governance_assessment': False, 'blocking_authorized': False,
            'absent_path_rejected': True, 'absent_path_reason': 'scm_source_tree_path_missing',
            'negative_originals_and_evidence_unchanged': True}
    finally:
        app.providers = previous


def read_job(app, identity, actor, kind, payload, key):
    prepared = app.prepare_submission(kind, identity, payload)
    submitted = app.jobs.submit(kind, identity, prepared, idempotency_key=key, actor=actor)
    result = app.jobs.run_one(app.handlers)
    if (type(result) is not dict or result.get('id') != submitted['id']
            or result.get('repository_id') != identity or result.get('kind') != kind):
        raise RuntimeFault('github_qualification_negative_execution_invalid')
    return result


def require_failed_read(result, case):
    if result.get('state') == 'succeeded':
        raise RuntimeFault('github_qualification_negative_unexpected_success')
    if (result.get('state') != 'failed' or result.get('error') != NEGATIVE_REASONS[case]
            or result.get('result') is not None):
        raise RuntimeFault('github_qualification_negative_reason_mismatch')
    return {'rejected': True, 'reason': NEGATIVE_REASONS[case]}


def qualify_negative_reads(app, repository, profile, selector, job_id, artifact_id, actor, root):
    """Actual provider reads in CI; local deterministic tests use explicit SYN doubles."""
    identity = repository_identity(repository)[0]
    before = evidence_snapshot(app.evidence.root)
    checks = {}
    wrong = {**selector, 'revision': ('0' if selector['revision'][0] != '0' else '1') + selector['revision'][1:]}
    result = read_job(app, identity, actor, 'collect_ci',
        {**wrong, 'job_id': job_id, 'artifact_id': artifact_id}, 'negative-wrong-revision')
    checks['wrong_revision'] = require_failed_read(result, 'wrong_revision')

    result = read_job(app, identity, actor, 'catalog_ci', selector, 'negative-actual-catalog')
    if result.get('state') != 'succeeded' or type(result.get('result')) is not dict:
        raise RuntimeFault('github_qualification_negative_catalog_changed')
    catalog = result['result']
    if (not any(row['id'] == job_id and row['status'] == 'completed' for row in catalog['jobs'])
            or not any(row['id'] == artifact_id for row in catalog['artifacts'])):
        raise RuntimeFault('github_qualification_negative_catalog_changed')
    known = {row['id'] for row in catalog['artifacts']}
    absent = next(str(value) for value in range(1, len(known) + 2) if str(value) not in known)
    result = read_job(app, identity, actor, 'collect_ci',
        {**selector, 'job_id': job_id, 'artifact_id': absent}, 'negative-absent-artifact')
    checks['absent_artifact'] = require_failed_read(result, 'absent_artifact')

    invalid = root / 'SYNTHETIC-NeverLive-invalid-token'
    descriptor = os.open(invalid, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            stream.write('SYNTHETIC-NeverLive-not-a-GitHub-credential')
        invalid_profile = {**profile, 'token_file': str(invalid)}
        prepared = app.prepare_submission('inspect_ci', identity, dict(selector))
        try:
            CIRegistry({identity: invalid_profile}).inspect(repository, prepared)
        except RuntimeFault as error:
            if error.code != NEGATIVE_REASONS['invalid_credential']:
                raise RuntimeFault('github_qualification_negative_reason_mismatch') from None
        else:
            raise RuntimeFault('github_qualification_negative_unexpected_success')
        checks['invalid_credential'] = {'rejected': True, 'reason': NEGATIVE_REASONS['invalid_credential']}
    finally:
        invalid.unlink()
    if evidence_snapshot(app.evidence.root) != before:
        raise RuntimeFault('github_qualification_negative_evidence_changed')
    return {'negative_checks': checks, 'negative_evidence_unchanged': True}


def completed_fixture(reader, route, catalog_for):
    """Select at most ten real artifacts, never a still-running producer.

    Uploaded artifacts can become visible before their producing run/job ends.
    Skipping an ineligible fixture does not retry or relabel that provider run.
    """
    rows = reader.get(route + '/actions/artifacts?name=agent-review-status&per_page=10')['artifacts']
    for selected in rows[:10]:
        if not (selected['name'] == 'agent-review-status' and selected['expired'] is False
                and re.fullmatch(r'sha256:[a-f0-9]{64}', selected.get('digest') or '')
                and type(selected['size_in_bytes']) is int and 0 < selected['size_in_bytes'] <= 65536):
            continue
        run_id = str(selected['workflow_run']['id'])
        run = reader.get(route + '/actions/runs/' + quote(run_id, safe=''))
        if run['status'] != 'completed':
            continue
        selector = {'run_id': run_id, 'attempt': run['run_attempt'], 'revision': run['head_sha']}
        catalog = catalog_for(selector)
        if catalog['ci']['state'] != 'completed':
            continue
        job = next((row for row in catalog['jobs'] if row['status'] == 'completed'), None)
        artifact = next((row for row in catalog['artifacts']
            if row['id'] == str(selected['id']) and row['expired'] is False
            and row['digest'] == selected['digest']), None)
        if job is not None and artifact is not None:
            return selected, selector, job
    raise RuntimeFault('github_qualification_completed_public_metadata_fixture_unavailable')


def capture_ci_custody(app, identity, actor, selector, job_id, artifact_id):
    """Use one selector for three separate worker jobs. IDs stay private."""
    ids = []
    for kind in ('collect_ci', 'capture_ci_facts', 'collect_ci_originals'):
        payload = dict(selector)
        if kind != 'capture_ci_facts':
            payload.update(job_id=job_id, artifact_id=artifact_id)
        job = read_job(app, identity, actor, kind, payload, 'qualify-' + kind.replace('_', '-'))
        if job.get('state') != 'succeeded':
            raise RuntimeFault('github_qualification_capture_failed')
        ids.append(job['id'])
    return ids


def verify_ci_custody(app, identity, actor, selector, job_id, selected, ids):
    """Reopen recorded results without remote reads. Never infer an upload job."""
    from lib.axiom_runtime import ci_original_jobs, provider_fact_jobs
    from lib.axiom_runtime.application import strict_json
    from lib.axiom_runtime.ci_artifacts import verified_members

    def require(condition):
        if not condition:
            raise RuntimeFault('github_qualification_custody_mismatch')

    def original(reference, limit):
        raw, receipt = app.originals.read_verified(identity, reference['id'], maximum_bytes=limit)
        require(receipt['stage_facts']['actor'] == actor and receipt['verification'] == {
            'content': 'sha512_verified', 'signature': 'unsigned', 'provenance': 'not_established'})
        return raw

    evidence_job, facts_job, stream_job = [app.jobs.get(key) for key in ids]
    for job, kind in zip((evidence_job, facts_job, stream_job),
                         ('collect_ci', 'capture_ci_facts', 'collect_ci_originals')):
        require(job['kind'] == kind and job['repository_id'] == identity and job['actor'] == actor
                and job['state'] == 'succeeded' and job['result']['repository_id'] == identity
                and job['result']['governance_assessment'] is False
                and job['result']['blocking_authorized'] is False)
    provider_fact_jobs.validate_snapshot(app, facts_job)
    ci_original_jobs.validate_snapshot(app, stream_job)
    evidence, observed, stream = (job['result'] for job in (evidence_job, facts_job, stream_job))
    facts = strict_json(original(observed['original_reference'], MAX_FACT_BYTES))
    ci, run = facts['ci'], facts['run']
    require(observed['authority'] == 'provider_observed'
            and observed['producer_attestation'] == 'not_verified'
            and observed['observed_profile'] == facts['profile']
            and ci['revision_role'] == 'source' and ci['attempt_semantics'] == 'specific_run_attempt'
            and str(run['id']) == selector['run_id'] and run['head_sha'] == selector['revision']
            and type(run['run_attempt']) is int and run['run_attempt'] == selector['attempt']
            and run['status'] == 'completed' and str(run['repository']['id']) == ci['native_id']
            and run['repository']['full_name'] == ci['path'])
    require(facts['repository_id'] == identity and facts['profile'] == 'github-actions-run-facts-v1'
            and observed['ci'] == ci and ci['provider'] == 'github-actions' and ci['state'] == 'completed'
            and all(ci[k] == selector[k] for k in ('run_id', 'attempt', 'revision'))
            and facts['artifact_job'] == facts['artifact_attempt'] == 'unavailable'
            and facts['tested_checkout'] == facts['producer_attestation'] == 'not_verified'
            and facts['governance_assessment'] is False and facts['blocking_authorized'] is False)
    acquisition = evidence['acquisition']
    artifact = acquisition['artifact']
    require(acquisition['requested_job']['id'] == job_id
            and acquisition['requested_job']['status'] == 'completed'
            and [j for j in facts['jobs'] if j['id'] == job_id] == [acquisition['requested_job']]
            and artifact['id'] == str(selected['id']) and artifact['job_id'] is None
            and artifact['digest'] == selected['digest'] and artifact['name'] == selected['name']
            and artifact['expired'] is False)
    matches = [a for a in facts['artifacts'] if str(a['id']) == artifact['id']]
    require(len(matches) == 1 and matches[0]['digest'] == artifact['digest']
            and matches[0]['name'] == artifact['name'] and matches[0]['expired'] is False
            and matches[0]['size_in_bytes'] == selected['size_in_bytes'])
    source = matches[0]['workflow_run']
    require(str(source['id']) == selector['run_id'] and source['head_sha'] == selector['revision']
            and str(source['repository_id']) == ci['native_id'])
    for job in (evidence_job, stream_job):
        info = job['result']['acquisition']
        require(info['capture_job_id'] == job['id'] and info['ci'] == ci
                and info['requested_job'] == acquisition['requested_job'] and info['artifact'] == artifact
                and info['archive_sha256'] == selected['digest'] and info['producer_provenance'] == 'unverified'
                and info['governance_assessment'] is False and info['blocking_authorized'] is False
                and info['binding'] == {'run_revision': 'provider_observed',
                    'artifact_job': 'unavailable', 'artifact_attempt': 'unavailable'})

    raw, receipt = app.evidence.get(identity, evidence['archive_evidence_id'])
    require(0 < len(raw) == selected['size_in_bytes'] <= 65536
            and receipt['verification']['provenance'] == 'unverified'
            and receipt['metadata'] == ci_original_jobs.archive_metadata(acquisition)
            and 'sha256:' + hashlib.sha256(raw).hexdigest() == selected['digest']
            and raw == original(stream['archive_reference'], 65536))
    expected = dict(verified_members(raw))
    members = {row['name']: row['reference'] for row in stream['members']}
    require(len(expected) == len(stream['members']) == len(evidence['members'])
            and expected.keys() == members.keys() == {row['name'] for row in evidence['members']})
    for row in evidence['members']:
        name = row['name']
        content, receipt = app.evidence.get(identity, row['evidence_id'])
        require(receipt['metadata'] == {**acquisition, 'role': 'archive_member', 'member': name,
                                        'archive_evidence_id': evidence['archive_evidence_id']}
                and receipt['verification']['provenance'] == 'unverified'
                and row['content_digest'] == receipt['content_digest']
                and row['verification'] == receipt['verification']
                and content == expected[name] == original(members[name], MAX_FACT_BYTES))
    return {'member_count': len(expected), 'provider_digest_checked': True,
            'ci_facts_reopened': True, 'streamed_originals_reopened': True,
            'requested_job_id': job_id, 'tested_checkout': 'not_verified',
            'artifact_job_binding': 'unavailable', 'artifact_attempt_binding': 'unavailable',
            'producer_provenance': 'unverified', 'governance_assessment': False}


def qualify():
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('GITHUB_REPOSITORY') != 'joku-dev/devsecops-governance-framework':
        raise RuntimeFault('github_qualification_requires_repository_runner')
    token = os.environ.pop('AXIOM_TEST_GITHUB_TOKEN', '')
    if not token:
        raise RuntimeFault('github_qualification_token_required')
    with tempfile.TemporaryDirectory(prefix='axiom-ci-artifact-test-') as temporary:
        root = Path(temporary)
        secret = root / 'token'; secret.touch(mode=0o600); secret.write_text(token)
        profile = {'provider': 'github-actions', 'instance': 'https://github.com',
            'native_id': '1301369468', 'path': 'joku-dev/devsecops-governance-framework', 'token_file': str(secret)}
        from lib.axiom_runtime.providers import HTTPSJSONTransport
        reader = ReadClient(profile, HTTPSJSONTransport(), lambda: False, github=True)
        route = '/repos/' + profile['path']
        repository = {'provider': 'github', 'instance': profile['instance'], 'native_id': profile['native_id'], 'path': profile['path']}
        identity = repository_identity(repository)[0]
        selected, selector, job = completed_fixture(reader, route,
            lambda value: CIRegistry({identity: profile}).catalog(repository, value))
        # Operator test profile: learn one exact signed-storage origin from the
        # authenticated GitHub API, restricted here to Azure's public blob domain.
        # This fixture provisioning is outside the runtime's trust decision.
        download = reader.base + route + '/actions/artifacts/' + str(selected['id']) + '/zip'
        try:
            with build_opener(NoRedirect, ProxyHandler({})).open(Request(download, headers=reader.headers), timeout=30):
                raise RuntimeFault('github_qualification_expected_signed_redirect')
        except HTTPError as error:
            try:
                location = urlsplit(error.headers.get('Location', ''))
                if (error.code != 302 or location.scheme != 'https' or location.username is not None
                        or location.password is not None or location.port not in (None, 443)
                        or not re.fullmatch(r'[a-z0-9-]+\.blob\.core\.windows\.net', location.hostname or '')):
                    raise RuntimeFault('github_qualification_storage_origin_unrecognized') from None
                profile['artifact_origins'] = ['https://' + location.netloc]
            finally:
                error.close()
        issuer = 'https://ephemeral-ci-test.invalid'
        config = {'state_root': str(root / 'state'), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(), 'repositories': [repository],
            'ci_integrations': {identity: profile}, 'integrations': {identity: {'token_file': str(secret)}},
            'ci_streaming': {'max_archive_bytes': 65536, 'max_expanded_bytes': MAX_FACT_BYTES,
                             'max_member_bytes': MAX_FACT_BYTES, 'max_members': 256},
            'originals': {'quota_bytes': 16 * 1024**2, 'max_original_bytes': MAX_FACT_BYTES,
                'deployment_id': 'github-scm-qualification', 'key_id': 'ephemeral-runtime-key'},
            'oidc': {'issuer': issuer, 'audience': 'test',
            'jwks_url': issuer + '/jwks', 'grants': {'ephemeral-test-operator': {identity: ['operator']}}}}
        actor = principal_key(issuer, 'ephemeral-test-operator')
        app = create_runtime(config)
        try:
            ids = capture_ci_custody(app, identity, actor, selector, job['id'], str(selected['id']))
            before = evidence_snapshot(app.originals.root)
            negatives = qualify_negative_reads(app, repository, profile, selector, job['id'], str(selected['id']),
                actor, root)
            if before != evidence_snapshot(app.originals.root):
                raise RuntimeFault('github_qualification_negative_evidence_changed')
            scm = qualify_scm_source(app, repository, actor)
        finally:
            app.close()
        app = create_runtime(config)
        try:
            custody = verify_ci_custody(app, identity, actor, selector, job['id'], selected, ids)
            print(json.dumps({'qualification_status': 'passed', 'provider': 'github-actions',
                'source_run_id': selector['run_id'], 'source_attempt': selector['attempt'],
                'source_revision': selector['revision'], 'artifact_id': str(selected['id']),
                'scm_source': scm, **custody, **negatives}))
        finally:
            app.close()


if __name__ == '__main__':
    try:
        qualify()
    except Exception as error:
        # No request URLs, response bodies, local paths or credential values.
        print(json.dumps(failure_summary(error)))
        raise SystemExit(1)
