"""Bounded SCM review observations for the native operator. No approval effects."""
from datetime import datetime, timezone
import re

from lib.portable_intake.assurance import capture_reviews
from lib.portable_intake.operations import SCM, branch
from .contracts import JobCancelled, RuntimeFault, repository_identity


def _positive_id(value):
    return type(value) is int and 0 < value < 2**63


def _revision(value):
    return type(value) is str and re.fullmatch('[a-f0-9]{40}', value) and value != '0' * 40


def _selector(value):
    if (type(value) is not dict or set(value) != {'change_id', 'source_branch', 'revision', 'base_revision'}
            or not _positive_id(value['change_id']) or not _revision(value['revision'])
            or not _revision(value['base_revision']) or type(value['source_branch']) is not str
            or len(value['source_branch']) > 512):
        raise RuntimeFault('scm_review_selector_invalid')
    try:
        branch(value['source_branch'])
    except ValueError:
        raise RuntimeFault('scm_review_selector_invalid') from None
    return dict(value)


class _GitHubReviewReader:
    """Constrain the portable observer to one repository and one pinned PR."""

    def __init__(self, client, profile, selector, target):
        self.client, self.base = client, client.base
        self.profile, self.selector, self.target = profile, selector, target
        self.route = SCM(profile, client).route
        self.pull = self.route + '/pulls/' + str(selector['change_id'])
        self.change = None
        self.revisions = []
        self.actor_types = {}

    def _repository(self, value):
        if (not _positive_id(value['id']) or str(value['id']) != self.profile['native_id']
                or value['full_name'] != self.profile['path']):
            raise RuntimeFault('scm_review_repository_changed', 409)

    def get(self, path):
        if path == self.route:
            data = self.client.get(path)
            self._repository(data)
            return data
        if path != self.pull:
            raise RuntimeFault('scm_review_path_invalid')
        data = self.client.get(path)
        head, base = data['head'], data['base']
        self._repository(head['repo'])
        self._repository(base['repo'])
        expected = f"{self.profile['instance']}/{self.profile['path']}/pull/{self.selector['change_id']}"
        if (not _positive_id(data['number']) or data['number'] != self.selector['change_id']
                or data['html_url'] != expected or head['ref'] != self.selector['source_branch']
                or head['sha'] != self.selector['revision'] or base['ref'] != self.target
                or base['sha'] != self.selector['base_revision']):
            raise RuntimeFault('scm_review_change_mismatch', 409)
        if (data['state'] not in ('open', 'closed') or type(data['draft']) is not bool
                or type(data['merged']) is not bool or data['merged'] != (data['merged_at'] is not None)
                or data['merged'] and data['state'] != 'closed'):
            raise RuntimeFault('scm_review_response_invalid', 502)
        change = {**SCM(self.profile, self.client).normalize(data),
                  'base_revision': base['sha'], 'draft': data['draft']}
        if self.change is not None and self.change != change:
            raise RuntimeFault('scm_review_change_drift', 409)
        self.change = change
        return data

    def pages(self, path, *, limit):
        if path != self.pull + '/reviews' or limit != 10:
            raise RuntimeFault('scm_review_path_invalid')
        rows = self.client.pages(path, limit=limit)
        seen = set()
        self.revisions = []
        self.actor_types = {}
        for row in rows:
            actor = row['user']
            if (not _positive_id(row['id']) or row['id'] in seen or not _positive_id(actor['id'])
                    or actor['type'] not in ('User', 'Bot', 'Organization', 'Mannequin')
                    or row['pull_request_url'] != self.base + self.pull
                    or row['state'] not in ('APPROVED', 'CHANGES_REQUESTED', 'COMMENTED', 'DISMISSED', 'PENDING')
                    or row['commit_id'] is not None and not _revision(row['commit_id'])):
                raise RuntimeFault('scm_review_response_invalid', 502)
            # Subject normalization includes kind and collapses some native types.
            # One immutable actor must never split into two review participants.
            if self.actor_types.setdefault(actor['id'], actor['type']) != actor['type']:
                raise RuntimeFault('scm_review_response_invalid', 502)
            seen.add(row['id'])
            self.revisions.append(row['commit_id'])
        return rows


def observe(registry, repository, selector, *, cancelled):
    from .providers import ProviderHTTPError, _Client
    selector = _selector(selector)
    repo_id, profile, config, target, _, _ = registry._selection(repository)
    if profile['provider'] != 'github':
        raise RuntimeFault('scm_review_provider_unsupported', 503)
    if cancelled():
        raise JobCancelled(cleanup_confirmed=True)
    client = _Client(profile, config, registry.transport, cancelled)
    reader = _GitHubReviewReader(client, profile, selector, target)

    def capture():
        result = capture_reviews(profile, reader, str(selector['change_id']), selector['revision'])
        for row, commit in zip(result['observations'], reader.revisions, strict=True):
            row['observed_revision'] = commit
        return result

    try:
        result = capture()
        first_types = reader.actor_types
        if result != capture() or first_types != reader.actor_types:
            raise RuntimeFault('scm_review_observation_drift', 409)
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
    except (JobCancelled, RuntimeFault):
        raise
    except ProviderHTTPError as error:
        raise RuntimeFault('scm_review_http_' + str(error.status), 404 if error.status == 404 else 502) from None
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        raise RuntimeFault('scm_review_response_invalid', 502) from None
    return {'profile': 'scm-review-observation-v1', 'repository_id': repo_id,
            'change': reader.change, 'reviews': result, 'observed_at': datetime.now(timezone.utc).isoformat(),
            'independent_review_verified': False, 'blocking_authorized': False}


def operator_observation(config, repository_id, subject, selector):
    from .bootstrap import configured_policy, load_config
    from .providers import ProviderRegistry

    def authorized(current):
        user = configured_policy(current).principal({'sub': subject}, current['oidc']['issuer'])
        if not user.permits(repository_id, 'operator'):
            raise RuntimeFault('operator_authority_required', 403)
        repository, = [r for r in current['repositories'] if repository_identity(r)[0] == repository_id]
        return repository, current.get('integrations', {}).get(repository_id), user.actor

    repository, integration, actor = authorized(config)
    result = ProviderRegistry(config.get('integrations', {})).review_observation(repository, selector)
    if authorized(load_config(config['_config_path'])) != (repository, integration, actor):
        raise RuntimeFault('scm_review_configuration_changed', 409)
    return result
