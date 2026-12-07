"""Provider-neutral CI observation port and trusted adapter composition.

A CI status is an observation, never a governance assessment or evidence Trust.
SCM identity selects a deployment mapping; it does not select the CI backend.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass
import re
from typing import Protocol

from .contracts import JobCancelled, RuntimeFault, label, repository_identity


def validate_selector(value):
    if type(value) is not dict or set(value) != {'run_id', 'attempt', 'revision'}:
        raise RuntimeFault('ci_selector_invalid')
    if (type(value['run_id']) is not str or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', value['run_id'])
            or type(value['attempt']) is not int or not 1 <= value['attempt'] <= 1000000
            or type(value['revision']) is not str or not re.fullmatch(r'[a-f0-9]{40}|[a-f0-9]{64}', value['revision'])):
        raise RuntimeFault('ci_selector_invalid')
    return dict(value)


@dataclass(frozen=True)
class CIObservation:
    provider: str
    instance: str
    native_id: str
    path: str
    run_id: str
    attempt: int
    revision: str
    state: str
    conclusion: str | None
    provider_status: str
    reference: str
    attempt_semantics: str
    provider_conclusion: str | None = None


class CIAdapter(Protocol):
    """Implemented only by trusted composition, never loaded from request data."""

    def inspect(self, profile: dict, selector: dict, *, cancelled) -> CIObservation: ...


class CIRegistry:
    def __init__(self, config, transport=None, *, adapters=None):
        if type(config) is not dict:
            raise RuntimeFault('ci_configuration_invalid', 503)
        self.config = deepcopy(config)
        if adapters is None:
            from .ci_providers import builtin_adapters
            adapters = builtin_adapters(transport)
        self.adapters = dict(adapters)

    def inspect(self, repository, selector, *, cancelled=lambda: False):
        selector = validate_selector(selector)
        repository_id, _ = repository_identity(repository)
        if repository_id not in self.config:
            raise RuntimeFault('ci_adapter_not_configured', 503)
        profile = deepcopy(self.config[repository_id])
        if (type(profile) is not dict or set(profile) != {'provider', 'instance', 'native_id', 'path', 'token_file'}
                or type(profile.get('provider')) is not str):
            raise RuntimeFault('ci_configuration_invalid', 503)
        for field in ('provider', 'instance', 'native_id', 'path'):
            label(profile[field], maximum=2048, code='ci_configuration_invalid')
        adapter = self.adapters.get(profile['provider'])
        if adapter is None:
            raise RuntimeFault('ci_provider_unsupported', 503)
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
        result = adapter.inspect(profile, selector, cancelled=cancelled)
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
        if type(result) is not CIObservation:
            raise RuntimeFault('ci_adapter_result_invalid', 502)
        observation = asdict(result)
        validate_selector({key: observation[key] for key in selector})
        if (any(observation[field] != profile[field] for field in ('provider', 'instance', 'native_id', 'path'))
                or any(observation[field] != selector[field] for field in selector)
                or result.state not in ('queued', 'running', 'completed', 'unknown')
                or result.conclusion not in (None, 'success', 'failure', 'cancelled', 'skipped', 'unknown')
                or result.state != 'completed' and result.conclusion is not None):
            raise RuntimeFault('ci_observation_binding_invalid', 502)
        for field in ('provider_status', 'reference', 'attempt_semantics'):
            label(observation[field], maximum=2048, code='ci_adapter_result_invalid')
        if result.provider_conclusion is not None:
            label(result.provider_conclusion, maximum=128, code='ci_adapter_result_invalid')
        return {'schema_version': 1, 'repository_id': repository_id, 'ci': observation,
                'capabilities': {'inspect_run': True, 'artifacts': False, 'dispatch': False},
                'provenance': 'provider_observed', 'governance_assessment': False,
                'blocking_authorized': False}
