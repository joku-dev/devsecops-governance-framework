"""Read-only GitHub Actions and GitLab CI wire adapters.

Provider-specific routes, credentials and status vocabulary stay at this boundary.
Only fixed deployment origins receive credentials; API routes are constructed
locally. JSON redirects are refused. Binary redirects require explicit origins,
drop credentials and retain bounded reads and TLS verification.
"""
from __future__ import annotations

from copy import copy
from functools import partial
import re
from urllib.parse import quote, urlsplit

from .ci import CIObservation
from .ci_artifacts import CIArtifact, CICatalog, CIJob, HTTPSArtifactTransport
from .contracts import JobCancelled, RuntimeFault, label
from .providers import HTTPSJSONTransport, ProviderHTTPError, _token_file


def _streaming_method(transport, profile):
    if type(transport) is HTTPSArtifactTransport:
        return partial(transport.download_to, stream_timeout_seconds=profile.get('stream_timeout_seconds', 300))
    method = getattr(transport, 'download_to', None)
    if not callable(method):
        raise RuntimeFault('ci_streaming_download_unsupported', 503)
    return method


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

    def get(self, route, *, expected=dict):
        if self.cancelled():
            raise JobCancelled(cleanup_confirmed=True)
        try:
            value = self.transport.request('GET', self.base + route, headers=self.headers,
                **({'cancelled': self.cancelled} if isinstance(self.transport, HTTPSJSONTransport) else {}))
        except ProviderHTTPError as error:
            raise RuntimeFault('ci_provider_http_' + str(error.status), 503) from None
        if type(value) is not expected:
            raise RuntimeFault('ci_provider_response_invalid', 502)
        return value


    def pages(self, route, *, field=None):
        rows = []
        for page in range(1, 11):
            value = self.get(route + ('&' if '?' in route else '?') + 'per_page=100&page=' + str(page),
                             expected=dict if field else list)
            batch = value.get(field) if field else value
            if type(batch) is not list or len(batch) > 100 or any(type(row) is not dict for row in batch):
                raise RuntimeFault('ci_provider_page_invalid', 502)
            rows.extend(batch)
            if len(batch) < 100:
                return rows
        raise RuntimeFault('ci_provider_pagination_limit', 502)


class GitHubActionsAdapter:
    def __init__(self, transport, artifact_transport=None):
        self.transport = transport
        self.artifact_transport = artifact_transport or HTTPSArtifactTransport()
        self._required_jobs = {}
        self._required_artifacts = {}

    def for_required_artifacts(self, artifacts):
        """Bind witnessed IDs to (name, provider digest, byte count) for this issuance only."""
        if not artifacts or type(artifacts) is not dict:
            raise RuntimeFault('producer_upload_artifact_mismatch')
        scoped = copy(self)
        scoped._required_artifacts = artifacts.copy()
        return scoped

    def for_successful_job(self, job):
        """Keep the signing precondition off the shared adapter and stored CI records."""
        return self.for_successful_jobs((job,))

    def for_successful_jobs(self, jobs):
        if not jobs or any(type(job) is not CIJob or type(job.id) is not str for job in jobs):
            raise RuntimeFault('ci_job_success_unconfirmed', 409)
        scoped = copy(self)
        scoped._required_jobs = {job.id: job for job in jobs}
        if len(scoped._required_jobs) != len(jobs):
            raise RuntimeFault('ci_job_success_unconfirmed', 409)
        return scoped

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
            attempt_semantics='specific_run_attempt', provider_conclusion=conclusion,
            revision_role='source' if run.get('event') in ('push', 'pull_request', 'workflow_dispatch', 'schedule') else 'unknown')


    def catalog(self, profile, selector, *, cancelled):
        observation = self.inspect(profile, selector, cancelled=cancelled)
        client = ReadClient(profile, self.transport, cancelled, github=True)
        route = '/repos/' + '/'.join(quote(part, safe='') for part in profile['path'].split('/'))
        jobs, artifacts = [], []
        try:
            confirmed = set()
            for row in client.pages(route + '/actions/runs/' + selector['run_id'] + '/attempts/' + str(selector['attempt']) + '/jobs', field='jobs'):
                # The endpoint selects the attempt. A job may omit its own
                # attempt, but cannot contradict it or supply a non-integer.
                if (_native_id(row['run_id']) != selector['run_id'] or row['head_sha'] != selector['revision']
                        or ('run_attempt' in row and (type(row['run_attempt']) is not int
                                                     or row['run_attempt'] != selector['attempt']))):
                    raise RuntimeFault('ci_job_binding_mismatch', 409)
                job = CIJob(_native_id(row['id']), row['name'], row['status'])
                if job.id in self._required_jobs:
                    if (job.id in confirmed or job != self._required_jobs[job.id]
                            or job.status != 'completed' or row.get('conclusion') != 'success'):
                        raise RuntimeFault('ci_job_success_unconfirmed', 409)
                    confirmed.add(job.id)
                jobs.append(job)
            if confirmed != self._required_jobs.keys():
                raise RuntimeFault('ci_job_success_unconfirmed', 409)
            pending = self._required_artifacts.copy()
            for row in client.pages(route + '/actions/runs/' + selector['run_id'] + '/artifacts', field='artifacts'):
                run = row['workflow_run']
                if (_native_id(run['id']) != selector['run_id'] or _native_id(run['repository_id']) != profile['native_id']
                        or run['head_sha'] != selector['revision']):
                    raise RuntimeFault('ci_artifact_binding_mismatch', 409)
                identity = _native_id(row['id'])
                if identity in self._required_artifacts:
                    actual = (row.get('name'), row.get('digest'), row.get('size_in_bytes'))
                    if (row.get('expired') is not False or type(actual[2]) is not int
                            or pending.pop(identity, None) != actual):
                        raise RuntimeFault('producer_upload_artifact_mismatch')
                artifacts.append(CIArtifact(identity, row['name'], None,
                    selector['run_id'], selector['revision'], row['expired'], row.get('digest')))
            if pending:
                raise RuntimeFault('producer_upload_artifact_mismatch')
        except (KeyError, TypeError):
            raise RuntimeFault('ci_provider_response_invalid', 502) from None
        return CICatalog(observation, tuple(jobs), tuple(artifacts))

    def profile_facts(self, profile, selector, *, cancelled):
        from .ci_profile_facts import github_facts
        return github_facts(self, profile, selector, cancelled=cancelled)

    def download_to(self, profile, artifact, sink, *, maximum_bytes, cancelled):
        method = _streaming_method(self.artifact_transport, profile)
        client = ReadClient(profile, self.transport, cancelled, github=True)
        route = '/repos/' + '/'.join(quote(part, safe='') for part in profile['path'].split('/'))
        return method(client.base + route + '/actions/artifacts/' + quote(artifact.id, safe='') + '/zip',
            sink, maximum_bytes=maximum_bytes, headers=client.headers,
            redirect_origins=profile.get('artifact_origins', []), cancelled=cancelled)

    def download(self, profile, artifact, *, cancelled):
        client = ReadClient(profile, self.transport, cancelled, github=True)
        route = '/repos/' + '/'.join(quote(part, safe='') for part in profile['path'].split('/'))
        return self.artifact_transport.download(client.base + route + '/actions/artifacts/' + quote(artifact.id, safe='') + '/zip',
            headers=client.headers, redirect_origins=profile.get('artifact_origins', []), cancelled=cancelled)


class GitLabCIAdapter:
    def __init__(self, transport, artifact_transport=None):
        self.transport = transport
        self.artifact_transport = artifact_transport or HTTPSArtifactTransport()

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
            attempt_semantics='current_pipeline_snapshot', provider_conclusion=status if state == 'completed' else None,
            revision_role='tested')


    def catalog(self, profile, selector, *, cancelled):
        observation = self.inspect(profile, selector, cancelled=cancelled)
        client = ReadClient(profile, self.transport, cancelled)
        route = '/projects/' + quote(profile['native_id'], safe='')
        jobs, artifacts = [], []
        try:
            for row in client.pages(route + '/pipelines/' + selector['run_id'] + '/jobs?include_retried=true'):
                run = row['pipeline']
                if (_native_id(run['id']) != selector['run_id'] or _native_id(run['project_id']) != profile['native_id']
                        or run['sha'] != selector['revision'] or row['commit']['id'] != selector['revision']):
                    raise RuntimeFault('ci_job_binding_mismatch', 409)
                job_id = _native_id(row['id'])
                jobs.append(CIJob(job_id, row['name'], row['status']))
                archive = row.get('artifacts_file')
                if archive:
                    if type(archive) is not dict or type(archive.get('size')) is not int or archive['size'] < 0:
                        raise RuntimeFault('ci_provider_response_invalid', 502)
                    artifacts.append(CIArtifact(job_id, archive['filename'], job_id,
                        selector['run_id'], selector['revision'], False))
        except (KeyError, TypeError):
            raise RuntimeFault('ci_provider_response_invalid', 502) from None
        return CICatalog(observation, tuple(jobs), tuple(artifacts))

    def profile_facts(self, profile, selector, *, cancelled):
        from .ci_profile_facts import gitlab_facts
        return gitlab_facts(self, profile, selector, cancelled=cancelled)

    def download_to(self, profile, artifact, sink, *, maximum_bytes, cancelled):
        method = _streaming_method(self.artifact_transport, profile)
        client = ReadClient(profile, self.transport, cancelled)
        return method(client.base + '/projects/' + quote(profile['native_id'], safe='')
            + '/jobs/' + quote(artifact.job_id, safe='') + '/artifacts', sink,
            maximum_bytes=maximum_bytes, headers=client.headers,
            redirect_origins=profile.get('artifact_origins', []), cancelled=cancelled)

    def download(self, profile, artifact, *, cancelled):
        client = ReadClient(profile, self.transport, cancelled)
        return self.artifact_transport.download(client.base + '/projects/' + quote(profile['native_id'], safe='')
            + '/jobs/' + quote(artifact.job_id, safe='') + '/artifacts', headers=client.headers,
            redirect_origins=profile.get('artifact_origins', []), cancelled=cancelled)


def builtin_adapters(transport=None):
    transport = transport or HTTPSJSONTransport()
    return {'github-actions': GitHubActionsAdapter(transport), 'gitlab-ci': GitLabCIAdapter(transport)}
