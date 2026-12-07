"""Read-only GitHub Actions and GitLab CI wire adapters.

Provider-specific routes, credentials and status vocabulary stay at this boundary.
Only fixed deployment origins receive credentials; no provider URLs from jobs or
responses are followed. Transport enforces HTTPS, no redirects and bounded reads.
"""
from __future__ import annotations

import re
from urllib.parse import quote, urlsplit

from .ci import CIObservation
from .contracts import JobCancelled, RuntimeFault, label
from .providers import HTTPSJSONTransport, ProviderHTTPError, _token_file


def _native_id(value):
    if type(value) is int and value > 0:
        return str(value)
    if type(value) is str and re.fullmatch(r'[1-9][0-9]{0,31}', value):
        return value
    raise RuntimeFault('ci_provider_identity_invalid', 502)


def _profile(profile):
    try:
        origin = urlsplit(profile['instance'])
        if (origin.scheme != 'https' or not origin.hostname or origin.username is not None
                or origin.password is not None or origin.path or origin.query or origin.fragment
                or origin.port == 0 or profile['instance'] != 'https://' + origin.netloc
                or any(char.isspace() for char in profile['instance'])
                or '\\' in profile['instance'] or '%' in profile['instance']):
            raise ValueError()
        _native_id(profile['native_id'])
        parts = profile['path'].split('/')
        if (len(parts) < 2 or any(not re.fullmatch(r'[A-Za-z0-9_.-]+', part) or part in ('.', '..') for part in parts)):
            raise ValueError()
    except (ValueError, KeyError, TypeError):
        raise RuntimeFault('ci_configuration_invalid', 503) from None


class ReadClient:
    def __init__(self, profile, transport, cancelled, *, github=False):
        _profile(profile)
        self.transport, self.cancelled = transport, cancelled
        instance = profile['instance']
        self.base = ('https://api.github.com' if instance == 'https://github.com' else instance + '/api/v3') if github else instance + '/api/v4'
        self.headers = {'Authorization': 'Bearer ' + _token_file(profile['token_file']),
                        'Accept': 'application/json', 'User-Agent': 'axiom-runtime/2'}
        if github:
            self.headers.update({'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'})

    def get(self, route):
        if self.cancelled():
            raise JobCancelled(cleanup_confirmed=True)
        try:
            value = self.transport.request('GET', self.base + route, headers=self.headers)
        except ProviderHTTPError as error:
            raise RuntimeFault('ci_provider_http_' + str(error.status), 503) from None
        if type(value) is not dict:
            raise RuntimeFault('ci_provider_response_invalid', 502)
        return value


class GitHubActionsAdapter:
    def __init__(self, transport):
        self.transport = transport

    def inspect(self, profile, selector, *, cancelled):
        _native_id(selector['run_id'])
        if len(profile['path'].split('/')) != 2:
            raise RuntimeFault('ci_configuration_invalid', 503)
        client = ReadClient(profile, self.transport, cancelled, github=True)
        route = '/repos/' + '/'.join(quote(part, safe='') for part in profile['path'].split('/'))
        try:
            repository = client.get(route)
            if (_native_id(repository['id']) != profile['native_id'] or repository['full_name'] != profile['path']):
                raise RuntimeFault('ci_repository_mismatch', 409)
            run = client.get(route + '/actions/runs/' + selector['run_id'] + '/attempts/' + str(selector['attempt']))
            if (_native_id(run['id']) != selector['run_id'] or type(run['run_attempt']) is not int
                    or run['run_attempt'] != selector['attempt'] or run['head_sha'] != selector['revision']
                    or _native_id(run['repository']['id']) != profile['native_id']
                    or run['repository']['full_name'] != profile['path']):
                raise RuntimeFault('ci_run_binding_mismatch', 409)
            status, conclusion = run['status'], run['conclusion']
            label(status, maximum=128, code='ci_provider_status_invalid')
            if conclusion is not None:
                label(conclusion, maximum=128, code='ci_provider_status_invalid')
            if status != 'completed' and conclusion is not None:
                raise RuntimeFault('ci_provider_state_inconsistent', 502)
            state = {'queued': 'queued', 'requested': 'queued', 'waiting': 'queued', 'pending': 'queued',
                     'in_progress': 'running', 'completed': 'completed'}.get(status, 'unknown')
            final = None if state != 'completed' else {
                'success': 'success', 'failure': 'failure', 'timed_out': 'failure',
                'startup_failure': 'failure', 'cancelled': 'cancelled', 'skipped': 'skipped'
            }.get(conclusion, 'unknown')
        except (KeyError, TypeError):
            raise RuntimeFault('ci_provider_response_invalid', 502) from None
        return CIObservation(profile['provider'], profile['instance'], profile['native_id'], profile['path'],
            **selector, state=state, conclusion=final, provider_status=status,
            reference=profile['instance'] + '/' + profile['path'] + '/actions/runs/' + selector['run_id'] + '/attempts/' + str(selector['attempt']),
            attempt_semantics='specific_run_attempt', provider_conclusion=conclusion)


class GitLabCIAdapter:
    def __init__(self, transport):
        self.transport = transport

    def inspect(self, profile, selector, *, cancelled):
        _native_id(selector['run_id'])
        # GitLab exposes the current pipeline state, not numbered historical
        # workflow attempts. Never label an arbitrary retry as a fresh attempt.
        if selector['attempt'] != 1:
            raise RuntimeFault('ci_attempt_unsupported')
        client = ReadClient(profile, self.transport, cancelled)
        route = '/projects/' + quote(profile['native_id'], safe='')
        try:
            project = client.get(route)
            if (_native_id(project['id']) != profile['native_id'] or project['path_with_namespace'] != profile['path']):
                raise RuntimeFault('ci_repository_mismatch', 409)
            run = client.get(route + '/pipelines/' + selector['run_id'])
            if (_native_id(run['id']) != selector['run_id'] or _native_id(run['project_id']) != profile['native_id']
                    or run['sha'] != selector['revision']):
                raise RuntimeFault('ci_run_binding_mismatch', 409)
            status = label(run['status'], maximum=128, code='ci_provider_status_invalid')
            terminal = {'success': 'success', 'failed': 'failure', 'canceled': 'cancelled', 'skipped': 'skipped'}
            state = 'completed' if status in terminal else {
                'created': 'queued', 'waiting_for_resource': 'queued', 'preparing': 'queued',
                'pending': 'queued', 'manual': 'queued', 'scheduled': 'queued', 'running': 'running'
            }.get(status, 'unknown')
        except (KeyError, TypeError):
            raise RuntimeFault('ci_provider_response_invalid', 502) from None
        return CIObservation(profile['provider'], profile['instance'], profile['native_id'], profile['path'],
            **selector, state=state, conclusion=terminal.get(status), provider_status=status,
            reference=profile['instance'] + '/' + profile['path'] + '/-/pipelines/' + selector['run_id'],
            attempt_semantics='current_pipeline_snapshot', provider_conclusion=status if state == 'completed' else None)


def builtin_adapters(transport=None):
    transport = transport or HTTPSJSONTransport()
    return {'github-actions': GitHubActionsAdapter(transport), 'gitlab-ci': GitLabCIAdapter(transport)}
