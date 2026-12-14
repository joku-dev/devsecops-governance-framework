"""Read an existing public review-metadata artifact with an ephemeral CI token.

No artifact upload, operator configuration, package, raw evidence or log export.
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
from lib.axiom_runtime.contracts import RuntimeFault, principal_key, repository_identity

NEGATIVE_REASONS = {
    'wrong_revision': 'ci_run_binding_mismatch',
    'absent_artifact': 'ci_selection_not_found',
    'invalid_credential': 'ci_provider_http_401',
}
PUBLIC_FAILURE_REASONS = frozenset({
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
              and error.code in PUBLIC_FAILURE_REASONS else 'github_qualification_unexpected_failure')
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
            'ci_integrations': {identity: profile}, 'oidc': {'issuer': issuer, 'audience': 'test',
            'jwks_url': issuer + '/jwks', 'grants': {'ephemeral-test-operator': {identity: ['operator']}}}}
        app = create_runtime(config)
        try:
            payload = app.prepare_submission('collect_ci', identity,
                {**selector, 'job_id': job['id'], 'artifact_id': str(selected['id'])})
            app.jobs.submit('collect_ci', identity, payload, idempotency_key='read-public-review-metadata',
                actor=principal_key(issuer, 'ephemeral-test-operator'))
            result = app.jobs.run_one(app.handlers)
            if result['state'] != 'succeeded':
                raise RuntimeFault('github_qualification_capture_failed')
            capture = result['result']
            raw, receipt = app.evidence.get(identity, capture['archive_evidence_id'])
            if (not raw or len(raw) > 65536 or receipt['verification']['provenance'] != 'unverified'
                    or capture['acquisition']['artifact']['digest'] != selected['digest']
                    or capture['acquisition']['binding']['artifact_job'] != 'unavailable'
                    or capture['acquisition']['binding']['artifact_attempt'] != 'unavailable'):
                raise RuntimeFault('github_qualification_authority_boundary_failed')
            for member in capture['members']:
                app.evidence.get(identity, member['evidence_id'])
            negatives = qualify_negative_reads(app, repository, profile, selector, job['id'], str(selected['id']),
                principal_key(issuer, 'ephemeral-test-operator'), root)
            print(json.dumps({'qualification_status': 'passed', 'provider': 'github-actions',
                'source_run_id': selector['run_id'], 'source_attempt': selector['attempt'],
                'source_revision': selector['revision'], 'artifact_id': str(selected['id']),
                'member_count': len(capture['members']), 'provider_digest_checked': True,
                'artifact_job_binding': 'unavailable', 'artifact_attempt_binding': 'unavailable',
                'producer_provenance': 'unverified', 'governance_assessment': False, **negatives}))
        finally:
            app.evidence.close(); app.jobs.store.close()


if __name__ == '__main__':
    try:
        qualify()
    except Exception as error:
        # No request URLs, response bodies, local paths or credential values.
        print(json.dumps(failure_summary(error)))
        raise SystemExit(1)
