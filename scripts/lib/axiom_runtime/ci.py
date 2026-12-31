"""Provider-neutral CI observation port and trusted adapter composition.

A CI status is an observation, never a governance assessment or evidence Trust.
SCM identity selects a deployment mapping; it does not select the CI backend.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass
import re
import hashlib
from typing import Protocol

from .contracts import JobCancelled, RuntimeFault, label, repository_identity
from .ci_artifacts import CIArtifact, CICatalog, CIJob, MAX_ARCHIVE_BYTES, https_origin, streaming_timeout, verified_members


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
    revision_role: str = 'unknown'


class CIAdapter(Protocol):
    """Implemented only by trusted composition, never loaded from request data."""

    def inspect(self, profile: dict, selector: dict, *, cancelled) -> CIObservation: ...
    def catalog(self, profile: dict, selector: dict, *, cancelled) -> CICatalog: ...
    def download(self, profile: dict, artifact: CIArtifact, *, cancelled) -> bytes: ...


class CIRegistry:
    def __init__(self, config, transport=None, *, adapters=None):
        if type(config) is not dict:
            raise RuntimeFault('ci_configuration_invalid', 503)
        self.config = deepcopy(config)
        if adapters is None:
            from .ci_providers import builtin_adapters
            adapters = builtin_adapters(transport)
        self.adapters = dict(adapters)

    def _composition(self, repository):
        repository_id, _ = repository_identity(repository)
        if repository_id not in self.config:
            raise RuntimeFault('ci_adapter_not_configured', 503)
        profile = deepcopy(self.config[repository_id])
        if (type(profile) is not dict or set(profile) - {
                'provider', 'instance', 'native_id', 'path', 'token_file', 'artifact_origins', 'stream_timeout_seconds'}
                or not {'provider', 'instance', 'native_id', 'path', 'token_file'} <= profile.keys()
                or type(profile.get('provider')) is not str):
            raise RuntimeFault('ci_configuration_invalid', 503)
        for field in ('provider', 'instance', 'native_id', 'path'):
            label(profile[field], maximum=2048, code='ci_configuration_invalid')
        adapter = self.adapters.get(profile['provider'])
        if adapter is None:
            raise RuntimeFault('ci_provider_unsupported', 503)
        if 'stream_timeout_seconds' in profile:
            streaming_timeout(profile['stream_timeout_seconds'])
        origins = profile.get('artifact_origins', [])
        if type(origins) is not list or len(origins) > 16:
            raise RuntimeFault('ci_download_origins_invalid', 503)
        for origin in origins:
            https_origin(origin, origin_only=True)
        return repository_id, profile, adapter

    @staticmethod
    def _observation(result, profile, selector):
        if type(result) is not CIObservation:
            raise RuntimeFault('ci_adapter_result_invalid', 502)
        observation = asdict(result)
        validate_selector({key: observation[key] for key in selector})
        if (any(observation[field] != profile[field] for field in ('provider', 'instance', 'native_id', 'path'))
                or any(observation[field] != selector[field] for field in selector)
                or result.revision_role not in ('source', 'tested', 'unknown')
                or result.state not in ('queued', 'running', 'completed', 'unknown')
                or result.conclusion not in (None, 'success', 'failure', 'cancelled', 'skipped', 'unknown')
                or result.state != 'completed' and result.conclusion is not None):
            raise RuntimeFault('ci_observation_binding_invalid', 502)
        for field in ('provider_status', 'reference', 'attempt_semantics'):
            label(observation[field], maximum=2048, code='ci_adapter_result_invalid')
        if result.provider_conclusion is not None:
            label(result.provider_conclusion, maximum=128, code='ci_adapter_result_invalid')
        return observation

    def inspect(self, repository, selector, *, cancelled=lambda: False):
        selector = validate_selector(selector)
        repository_id, profile, adapter = self._composition(repository)
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
        result = adapter.inspect(profile, selector, cancelled=cancelled)
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
        observation = self._observation(result, profile, selector)
        return {'schema_version': 1, 'repository_id': repository_id, 'ci': observation,
                'capabilities': {'inspect_run': True, 'artifacts': callable(getattr(adapter, 'download', None)), 'profile_facts': callable(getattr(adapter, 'profile_facts', None)), 'dispatch': False},
                'provenance': 'provider_observed', 'governance_assessment': False,
                'blocking_authorized': False}

    def _catalog(self, adapter, profile, selector, cancelled):
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
        if not callable(getattr(adapter, 'catalog', None)):
            raise RuntimeFault('ci_catalog_unsupported', 503)
        result = adapter.catalog(profile, selector, cancelled=cancelled)
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
        if (type(result) is not CICatalog or type(result.jobs) is not tuple or type(result.artifacts) is not tuple
                or len(result.jobs) > 1000 or len(result.artifacts) > 1000):
            raise RuntimeFault('ci_catalog_invalid', 502)
        self._observation(result.observation, profile, selector)
        jobs, artifacts = set(), set()
        for job in result.jobs:
            if type(job) is not CIJob:
                raise RuntimeFault('ci_catalog_invalid', 502)
            for field in (job.id, job.name, job.status):
                label(field, maximum=512, code='ci_catalog_invalid')
            if job.id in jobs:
                raise RuntimeFault('ci_catalog_duplicate', 502)
            jobs.add(job.id)
        for artifact in result.artifacts:
            if (type(artifact) is not CIArtifact or artifact.run_id != selector['run_id']
                    or artifact.revision != selector['revision'] or type(artifact.expired) is not bool
                    or artifact.job_id is not None and artifact.job_id not in jobs
                    or artifact.digest is not None and (type(artifact.digest) is not str
                        or not re.fullmatch('sha256:[a-f0-9]{64}', artifact.digest))):
                raise RuntimeFault('ci_artifact_binding_invalid', 502)
            label(artifact.id, maximum=128, code='ci_catalog_invalid')
            label(artifact.name, maximum=512, code='ci_catalog_invalid')
            if artifact.id in artifacts:
                raise RuntimeFault('ci_catalog_duplicate', 502)
            artifacts.add(artifact.id)
        return result

    def catalog(self, repository, selector, *, cancelled=lambda: False):
        selector = validate_selector(selector)
        repository_id, profile, adapter = self._composition(repository)
        result = self._catalog(adapter, profile, selector, cancelled)
        return {'schema_version': 1, 'repository_id': repository_id,
                'ci': asdict(result.observation), 'jobs': [asdict(job) for job in result.jobs],
                'artifacts': [asdict(artifact) for artifact in result.artifacts],
                'provenance': 'provider_observed', 'governance_assessment': False, 'blocking_authorized': False}

    def profile_facts(self, repository, selector, *, cancelled=lambda: False,
                      required_successful_job=None, required_successful_jobs=None, required_artifacts=None):
        selector = validate_selector(selector)
        repository_id, profile, adapter = self._composition(repository)
        # Scope the checks to all reads of this request, including the final catalog.
        if required_successful_jobs is not None:
            if required_successful_job is not None or type(required_successful_jobs) is not tuple or not required_successful_jobs:
                raise RuntimeFault('ci_job_success_unconfirmed', 409)
            bind = getattr(adapter, 'for_successful_jobs', None)
            if not callable(bind):
                raise RuntimeFault('ci_job_success_unsupported', 503)
            adapter = bind(required_successful_jobs)
        elif required_successful_job is not None:
            bind = getattr(adapter, 'for_successful_job', None)
            if not callable(bind):
                raise RuntimeFault('ci_job_success_unsupported', 503)
            adapter = bind(required_successful_job)
        if required_artifacts is not None:
            bind = getattr(adapter, 'for_required_artifacts', None)
            if not callable(bind):
                raise RuntimeFault('ci_artifact_confirmation_unsupported', 503)
            adapter = bind(required_artifacts)
        method = getattr(adapter, 'profile_facts', None)
        if not callable(method):
            raise RuntimeFault('ci_profile_facts_unsupported', 503)
        try:
            result = method(profile, selector, cancelled=cancelled)
        except (RuntimeFault, JobCancelled):
            raise
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):
            raise RuntimeFault('ci_profile_facts_invalid', 502) from None
        if (type(result) is not dict or type(result.get('schema_version')) is not int or result.get('schema_version') != 1
                or result.get('governance_assessment') is not False
                or result.get('blocking_authorized') is not False):
            raise RuntimeFault('ci_profile_facts_invalid', 502)
        label(result.get('profile'), maximum=128, code='ci_profile_facts_invalid')
        if result.get('repository_id', repository_id) != repository_id:
            raise RuntimeFault('ci_profile_facts_context_mismatch', 409)
        from .ci_profile_facts import _bounded
        result = _bounded(result)
        observation = self._observation(self._catalog(adapter, profile, selector, cancelled).observation, profile, selector)
        if result.get('ci') != observation:
            raise RuntimeFault('ci_profile_facts_context_mismatch', 409)
        return {**result, 'repository_id': repository_id}

    def collect_streaming(self, repository, selector, sink, *, job_id, artifact_id, limits, cancelled=lambda: False):
        from .archive_streaming import verify_archive
        selector = validate_selector(selector)
        limits.validate()
        label(job_id, maximum=128, code='ci_job_id_invalid')
        label(artifact_id, maximum=128, code='ci_artifact_id_invalid')
        repository_id, profile, adapter = self._composition(repository)
        before = self._catalog(adapter, profile, selector, cancelled)
        selected = [value for value in before.artifacts if value.id == artifact_id]
        selected_jobs = [value for value in before.jobs if value.id == job_id]
        if len(selected) != 1 or len(selected_jobs) != 1:
            raise RuntimeFault('ci_selection_not_found', 404)
        artifact, job = selected[0], selected_jobs[0]
        if artifact.expired: raise RuntimeFault('ci_artifact_expired', 410)
        if artifact.job_id is not None and artifact.job_id != job_id:
            raise RuntimeFault('ci_artifact_job_mismatch', 409)
        if before.observation.state != 'completed' or job.status not in ('completed', 'success', 'failed', 'canceled', 'skipped'):
            raise RuntimeFault('ci_capture_requires_completed_run_job', 409)
        method = getattr(adapter, 'download_to', None)
        if not callable(method): raise RuntimeFault('ci_streaming_download_unsupported', 503)
        sink.seek(0, 2)
        if sink.tell() != 0: raise RuntimeFault('ci_streaming_empty_sink_required', 503)
        count = method(profile, artifact, sink, maximum_bytes=limits.max_archive_bytes, cancelled=cancelled)
        sink.flush(); sink.seek(0, 2)
        if type(count) is not int or count != sink.tell() or count > limits.max_archive_bytes:
            raise RuntimeFault('ci_archive_byte_limit', 413)
        verified = verify_archive(sink, limits=limits, cancelled=cancelled)
        if artifact.digest is not None and artifact.digest != verified['archive_sha256']:
            raise RuntimeFault('ci_archive_provider_digest_mismatch', 422)
        after = self._catalog(adapter, profile, selector, cancelled)
        if before != after: raise RuntimeFault('ci_capture_changed', 409)
        linked = artifact.job_id == job_id
        metadata = {'ci': asdict(before.observation), 'requested_job': asdict(job),
            'artifact': asdict(artifact), 'archive_sha256': verified['archive_sha256'],
            'binding': {'run_revision': 'provider_observed',
                'artifact_job': 'provider_observed' if linked else 'unavailable',
                'artifact_attempt': before.observation.attempt_semantics if linked else 'unavailable'},
            'producer_provenance': 'unverified', 'governance_assessment': False, 'blocking_authorized': False}
        return verified, metadata

    def collect(self, repository, selector, *, job_id, artifact_id, cancelled=lambda: False):
        selector = validate_selector(selector)
        label(job_id, maximum=128, code='ci_job_id_invalid')
        label(artifact_id, maximum=128, code='ci_artifact_id_invalid')
        repository_id, profile, adapter = self._composition(repository)
        before = self._catalog(adapter, profile, selector, cancelled)
        selected = [artifact for artifact in before.artifacts if artifact.id == artifact_id]
        selected_jobs = [job for job in before.jobs if job.id == job_id]
        if len(selected) != 1 or len(selected_jobs) != 1:
            raise RuntimeFault('ci_selection_not_found', 404)
        artifact, job = selected[0], selected_jobs[0]
        if artifact.expired:
            raise RuntimeFault('ci_artifact_expired', 410)
        if artifact.job_id is not None and artifact.job_id != job_id:
            raise RuntimeFault('ci_artifact_job_mismatch', 409)
        if before.observation.state != 'completed' or job.status not in ('completed', 'success', 'failed', 'canceled', 'skipped'):
            raise RuntimeFault('ci_capture_requires_completed_run_job', 409)
        if not callable(getattr(adapter, 'download', None)):
            raise RuntimeFault('ci_artifact_download_unsupported', 503)
        raw = adapter.download(profile, artifact, cancelled=cancelled)
        if type(raw) is not bytes or len(raw) > MAX_ARCHIVE_BYTES:
            raise RuntimeFault('ci_archive_byte_limit', 413)
        calculated = 'sha256:' + hashlib.sha256(raw).hexdigest()
        if artifact.digest is not None and artifact.digest != calculated:
            raise RuntimeFault('ci_archive_provider_digest_mismatch', 422)
        members = verified_members(raw, cancelled=cancelled)
        after = self._catalog(adapter, profile, selector, cancelled)
        # A terminal run may still change its conclusion or revision role.
        # Bind the receipt to the same observation and selected entries on
        # both reads, while allowing unrelated catalog entries to change.
        if (after.observation != before.observation
                or artifact not in after.artifacts or job not in after.jobs):
            raise RuntimeFault('ci_capture_changed', 409)
        # GitHub's artifact API has no job/run-attempt identity. Do not infer it
        # from a caller-selected job, upload-step name or overlapping timestamps.
        linked = artifact.job_id == job_id
        metadata = {'ci': asdict(before.observation), 'requested_job': asdict(job),
                    'artifact': asdict(artifact), 'archive_sha256': calculated,
                    'binding': {'run_revision': 'provider_observed',
                                'artifact_job': 'provider_observed' if linked else 'unavailable',
                                'artifact_attempt': before.observation.attempt_semantics if linked else 'unavailable'},
                    'producer_provenance': 'unverified', 'governance_assessment': False,
                    'blocking_authorized': False}
        return raw, members, metadata
