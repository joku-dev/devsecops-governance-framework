"""Check retained CI custody and known context claims without promoting Trust."""
from __future__ import annotations

from .contracts import RuntimeFault


def verify_acquired_context(bundle, receipt, jobs):
    metadata = receipt.get('metadata', {})
    if metadata.get('origin') != 'ci_artifact_acquisition':
        return {'origin': 'declared_input', 'producer_provenance': 'unverified'}
    try:
        capture = jobs.get(metadata['capture_job_id'])
        if (capture['kind'] != 'collect_ci' or capture['state'] != 'succeeded'
                or capture['repository_id'] != receipt['repository_id']):
            raise RuntimeFault('evaluation_ci_capture_incomplete', 409)
        result = capture['result']
        members = [member for member in result['members'] if member['evidence_id'] == receipt['id']]
        if len(members) != 1 or members[0]['content_digest'] != receipt['content_digest']:
            raise RuntimeFault('evaluation_ci_custody_mismatch', 409)
        expected = {**result['acquisition'], 'role': 'archive_member', 'member': members[0]['name'],
                    'archive_evidence_id': result['archive_evidence_id']}
        if metadata != expected:
            raise RuntimeFault('evaluation_ci_custody_mismatch', 409)
        observed, binding = metadata['ci'], metadata['binding']
        if type(bundle) is not dict:
            raise RuntimeFault('evaluation_bundle_invalid')
        context = bundle.get('context')
        if context is not None:
            ci, revision = context['ci'], context['revision']
            for field in ('provider', 'instance', 'run_id'):
                if ci.get(field) != observed[field]:
                    raise RuntimeFault('evaluation_ci_context_mismatch', 409)
            if binding['artifact_job'] == 'provider_observed':
                if ci.get('job_id') != metadata['artifact']['job_id']:
                    raise RuntimeFault('evaluation_ci_job_mismatch', 409)
            if binding['artifact_attempt'] != 'unavailable':
                if ci.get('attempt') != observed['attempt']:
                    raise RuntimeFault('evaluation_ci_attempt_mismatch', 409)
        else:
            # Domain envelopes declare a tested revision. A CI source head is
            # not evidence that a PR merge checkout tested that same commit.
            revision = {'tested': bundle.get('revision')}
        payload = bundle.get('payload', {})
        if type(payload) is not dict:
            raise RuntimeFault('evaluation_ci_context_invalid', 409)
        pipeline = payload.get('pipeline', {})
        if type(pipeline) is not dict:
            raise RuntimeFault('evaluation_ci_context_invalid', 409)
        if 'pipeline_run_id' in pipeline and pipeline['pipeline_run_id'] != observed['run_id']:
            raise RuntimeFault('evaluation_ci_payload_run_mismatch', 409)
        if 'commit_id' in pipeline and revision.get('tested') is not None and pipeline['commit_id'] != revision['tested']:
            raise RuntimeFault('evaluation_ci_payload_revision_mismatch', 409)
        repository = payload.get('repository', {})
        if type(repository) is not dict:
            raise RuntimeFault('evaluation_ci_context_invalid', 409)
        if 'repository_id' in repository and repository['repository_id'] != jobs.repository(receipt['repository_id'])['path']:
            raise RuntimeFault('evaluation_ci_payload_repository_mismatch', 409)
        role = observed.get('revision_role', 'unknown')
        if role in ('source', 'tested') and revision.get(role) is not None:
            if revision[role] != observed['revision']:
                raise RuntimeFault('evaluation_ci_revision_mismatch', 409)
        return {'origin': 'provider_observed_acquisition', 'revision_role': role,
                'artifact_job': binding['artifact_job'], 'artifact_attempt': binding['artifact_attempt'],
                'producer_provenance': 'unverified'}
    except RuntimeFault:
        raise
    except (KeyError, TypeError, AttributeError):
        raise RuntimeFault('evaluation_ci_context_invalid', 409) from None
