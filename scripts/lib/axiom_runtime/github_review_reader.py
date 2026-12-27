"""Public GitHub.com reviews via a dedicated, least-privilege GitHub App.

No repository mutations. Each observation mints its own repository-bound token
and revokes it before exposing a summary. No actor, body or credential leaves
the reader. Deployment settings must never come from the browser or a job.
"""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from lib.portable.adapters import NoRedirect
from lib.portable_intake.operations import branch
from .contracts import RuntimeFault, canonical_json, repository_identity
from .http_deadlines import _DeadlineHTTPSHandler
from .permissions import read_private_configuration
from .providers import MAX_RESPONSE_BYTES, ProviderRegistry, _strict_json
from .scm_reviews import _positive_id, _selector

_API = 'https://api.github.com'
_PERMISSIONS = {'metadata': 'read', 'pull_requests': 'read'}
_LIMIT = 5


def _require(condition):
    if not condition:
        raise RuntimeFault('github_review_response_invalid', 502)


def validate_github_review_settings(repository, settings):
    """Check deployment configuration without touching a key or the network."""
    try:
        _, identity = repository_identity(repository)
        if (identity['provider'] != 'github' or repository['instance'] != 'https://github.com'
                or not re.fullmatch(r'[1-9][0-9]{0,18}', identity['native_id'])
                or not _positive_id(int(identity['native_id']))
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}', repository['path'])
                or repository['path'].split('/')[1] in ('.', '..')
                or type(settings) is not dict
                or set(settings) != {'app_id', 'installation_id', 'private_key_file', 'target_branch'}
                or not _positive_id(settings['app_id']) or not _positive_id(settings['installation_id'])
                or type(settings['private_key_file']) is not str
                or not Path(settings['private_key_file']).is_absolute()
                or '\x00' in settings['private_key_file']
                or len(branch(settings['target_branch'])) > 512):
            raise ValueError()
    except (KeyError, ValueError, TypeError):
        raise RuntimeFault('github_review_configuration_invalid') from None


def _sign(settings):
    # PyJWT is pinned in the runtime image, not required by offline validators.
    import jwt
    path = Path(settings['private_key_file'])
    before = path.lstat()
    key = read_private_configuration(path, maximum_bytes=16384)
    after = path.lstat()
    if not before.st_nlink == after.st_nlink == 1 or not before.st_ino == after.st_ino or before.st_dev != after.st_dev:
        raise ValueError()
    now = int(time.time())
    return jwt.encode({'iss': str(settings['app_id']), 'iat': now - 60, 'exp': now + 240}, key, algorithm='RS256')


def _request(method, path, token, deadline, payload=None):
    """Only token issuance/revocation may use methods other than GET."""
    if method == 'POST':
        _require(re.fullmatch(r'/app/installations/[1-9][0-9]*/access_tokens', path))
    elif method == 'DELETE':
        _require(path == '/installation/token')
    else:
        _require(method == 'GET' and path.startswith('/') and not path.startswith('//'))

    def check():
        if time.monotonic() >= deadline:
            raise RuntimeFault('github_review_timeout', 504)

    check()
    headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
               'X-GitHub-Api-Version': '2022-11-28', 'Content-Type': 'application/json',
               'User-Agent': 'axiom-runtime/2'}
    request = Request(_API + path, method=method, headers=headers,
                      data=canonical_json(payload).encode() if payload is not None else None)
    client = build_opener(NoRedirect, ProxyHandler({}), _DeadlineHTTPSHandler(check, deadline))
    with client.open(request, timeout=min(10, max(.001, deadline - time.monotonic()))) as response:
        _require(response.status == {'GET': 200, 'POST': 201, 'DELETE': 204}[method])
        if method != 'DELETE':
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            _require(len(raw) <= MAX_RESPONSE_BYTES)
            return _strict_json(raw)


def _issue(repository, settings, deadline):
    try:
        signed = _sign(settings)
    except Exception:
        raise RuntimeFault('github_review_key_unavailable', 503) from None
    owner = repository['path'].split('/')[0]
    app = _request('GET', '/app', signed, deadline)
    _require(_positive_id(app['id']) and app['id'] == settings['app_id']
             and app['owner']['login'] == owner and app['permissions'] == _PERMISSIONS)
    installation = _request('GET', '/repos/' + repository['path'] + '/installation', signed, deadline)
    iid = settings['installation_id']
    _require(_positive_id(installation['id']) and installation['id'] == iid
             and _positive_id(installation['app_id']) and installation['app_id'] == app['id']
             and installation['account']['login'] == owner and installation['suspended_at'] is None
             and installation['repository_selection'] == 'selected' and installation['permissions'] == _PERMISSIONS)
    return _request('POST', f'/app/installations/{iid}/access_tokens', signed, deadline,
                    {'repository_ids': [int(repository['native_id'])], 'permissions': _PERMISSIONS})


def _check_repo(row, repository):
    _require(_positive_id(row['id']) and row['id'] == int(repository['native_id'])
             and row['full_name'] == repository['path'] and row['private'] is False)


def _targets(repository, branch_name, token, deadline):
    query = urlencode(dict(state='open', base=branch_name, sort='updated', direction='desc', per_page=_LIMIT + 1))
    rows = _request('GET', '/repos/' + repository['path'] + '/pulls?' + query, token, deadline)
    _require(type(rows) is list and len(rows) <= _LIMIT + 1)
    result = []
    seen = set()
    for row in rows[:_LIMIT]:
        base, head = row['base'], row['head']
        _check_repo(base['repo'], repository)
        _require(base['ref'] == branch_name and row['state'] == 'open' and type(row['draft']) is bool
                 and _positive_id(row['number']) and row['number'] not in seen)
        seen.add(row['number'])
        if head['repo'] is None or head['repo']['id'] != base['repo']['id']:
            continue  # Deleted source or fork. Do not query another repository.
        _check_repo(head['repo'], repository)
        selector = _selector(dict(change_id=row['number'], source_branch=head['ref'],
                                  revision=head['sha'], base_revision=base['sha']))
        result.append((selector, row['draft']))
    return result, len(result) != len(rows)


def _observe(repository, settings, token, deadline):
    repo_id, _ = repository_identity(repository)
    scope = _request('GET', '/installation/repositories?per_page=2', token, deadline)
    _require(type(scope['total_count']) is int and scope['total_count'] == 1)
    only, = scope['repositories']
    _check_repo(only, repository)
    target = settings['target_branch']
    selected, partial = _targets(repository, target, token, deadline)
    rows = []
    with tempfile.NamedTemporaryFile(mode='w', encoding='ascii') as credential:
        credential.write(token)
        credential.flush()
        registry = ProviderRegistry({repo_id: {'token_file': credential.name, 'target_branch': target}})
        for selector, draft in selected:
            out = registry.review_observation(repository, selector, cancelled=lambda: time.monotonic() >= deadline)
            change, reviews = out['change'], out['reviews']
            _require(change['state'] == 'open' and change['draft'] is draft and out['repository_id'] == repo_id)
            rows.append(dict(number=selector['change_id'], head=selector['revision'], base=selector['base_revision'],
                             draft=draft, states=dict(Counter(r['native_state'] for r in reviews['observations'])),
                             participants=reviews['latest_bound_approval_participants']))
    if (selected, partial) != _targets(repository, target, token, deadline):
        raise RuntimeFault('github_review_selection_changed', 409)
    return dict(repository_id=repo_id, checked_at=datetime.now(timezone.utc).isoformat(), partial=partial, rows=rows)


def read_github_reviews(repository, settings):
    """Fetch a bounded observation. Never return stale data or an approval."""
    validate_github_review_settings(repository, settings)
    deadline = time.monotonic() + 120
    try:
        issued = _issue(repository, settings, deadline)
        token = issued['token']
        _require(type(token) is str and re.fullmatch(r'[!-~]{1,16384}', token))
        try:
            _require(issued['permissions'] == _PERMISSIONS)
            return _observe(repository, settings, token, deadline)
        finally:
            # Give revocation its own budget even after cancellation or timeout.
            try:
                _request('DELETE', '/installation/token', token, time.monotonic() + 15)
            except Exception:
                raise RuntimeFault('github_review_revocation_unconfirmed', 503) from None
    except RuntimeFault:
        raise
    except Exception:
        raise RuntimeFault('github_review_unavailable', 502) from None
