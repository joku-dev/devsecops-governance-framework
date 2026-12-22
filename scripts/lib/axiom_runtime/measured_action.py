"""Refresh the selected GitHub case before preparing a private review request."""
from datetime import datetime, timezone
import re

from lib.governance_lifecycle.measured_action import ScanDeliveryConflict, check_scan, review_request
from lib.portable_intake.operations import SCM

from . import measured_case, measured_jobs
from .ci_providers import GitHubActionsAdapter, ReadClient
from .contracts import RuntimeFault, digest
from .providers import ProviderHTTPError, _Client


def _now():
    return datetime.now(timezone.utc).isoformat()


def _current_source(application, repo, draft, retained, check):
    repository = application.jobs.repository(repo)
    scm_registry, ci_registry = application.provider_registry(), application.ci_registry()
    _, source, config, _, _, _ = scm_registry._selection(repository)
    _, profile, adapter = ci_registry._composition(repository)
    if (profile['provider'] != 'github-actions' or not isinstance(adapter, GitHubActionsAdapter)
            or any(profile[k] != source[k] for k in ('instance', 'path', 'native_id'))
            or source['path'] != draft['repository'] or source['provider'] != 'github'
            or source['instance'] != 'https://github.com'
            or source['native_id'] != str(draft['repository_native_id'])):
        raise RuntimeFault('measured_action_target_mismatch', 409)
    client = _Client(source, config, scm_registry.transport, cancelled=check)
    scm = SCM(source, client)
    ci = ReadClient(profile, adapter.transport, check, github=True)
    route = scm.route + '/actions/workflows/' + str(draft['workflow_id']) + '/runs?branch=main&event=push&per_page=1'
    run = retained['run']

    def boundary():
        # An attempt-specific query alone would continue to return a superseded attempt.
        rows = ci.get(route).get('workflow_runs')
        if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
            raise RuntimeFault('measured_action_run_unavailable', 409)
        latest = rows[0]
        keys = ('id', 'workflow_id', 'run_attempt', 'event', 'head_branch', 'head_sha',
                'status', 'conclusion', 'path', 'created_at', 'updated_at')
        if (digest([latest[k] for k in keys]) != digest([run[k] for k in keys])
                or any(type(latest[k]['id']) is not int or latest[k]['id'] != draft['repository_native_id']
                       or latest[k]['full_name'] != source['path'] for k in ('repository', 'head_repository'))):
            raise RuntimeFault('measured_action_run_superseded', 409)
        scm.check_identity()
        ref = client.get(scm.route + '/git/ref/heads/main')
        if (ref['ref'] != 'refs/heads/main' or ref['object']['type'] != 'commit'
                or ref['object']['sha'] != draft['run']['commit']):
            raise RuntimeFault('measured_action_main_changed', 409)

    boundary()
    selector = {'run_id': draft['run']['id'], 'attempt': 1, 'revision': draft['run']['commit']}
    live = ci_registry.profile_facts(repository, selector, cancelled=check)
    # Only the capture clock and the storage envelope differ between reads.
    def project(facts):
        return {k: v for k, v in facts.items() if k not in ('captured_at', 'repository')}

    if digest(project(live)) != digest(project(retained)):
        raise RuntimeFault('measured_action_facts_changed', 409)
    artifacts = {str(row['id']): row for row in live['artifacts']}
    for ref, evidence in draft['evidence'].items():
        row = artifacts[evidence['artifact_id']]
        if (row['expired'] is not False or row['name'] != 'l1-' + ref.split('/')[0]
                or not re.fullmatch('sha256:[0-9a-f]{64}', row['digest'])
                or type(row['size_in_bytes']) is not int or row['size_in_bytes'] <= 0):
            raise RuntimeFault('measured_action_artifact_invalid', 409)
    boundary()
    return digest(project(live))


def prepare_action(application, repo, job_id, *, subject, expected_digest=None, compare_job_id=None):
    """Read-only preflight. Return no actionable credential, consent or state transition."""
    def check():
        application.assert_operating_lease()
        return False

    draft, job, facts = measured_case._verified_case(application, repo, job_id, subject=subject)
    try:
        times = {}
        for ref in draft['evidence']:
            role = ref.split('/')[0] + '/manifest.json'
            manifest = measured_jobs._read_fact(application, repo, job['payload']['originals'][role], check)
            times[ref] = manifest['context']['observed_at']
        # Reject historical or incomplete evidence before contacting either provider.
        check_scan(draft, times, observed_at=_now())
        previous = None
        if compare_job_id is not None:
            if not compare_job_id or compare_job_id == job_id:
                raise RuntimeFault('measured_action_comparison_invalid', 409)
            previous = measured_case.prepare_case(application, repo, compare_job_id, subject=subject)
        measured_case.require_operator(application.operator_configuration(), repo, subject)
        binding = _current_source(application, repo, draft, facts, check)
        measured_case.require_operator(application.operator_configuration(), repo, subject)
        result = review_request(draft, times, observed_at=_now(), provider_digest=binding, previous=previous)
        if expected_digest is not None and result['request_digest'] != expected_digest:
            raise RuntimeFault('measured_action_request_changed', 409)
        check()
        return result
    except RuntimeFault:
        raise
    except ScanDeliveryConflict:
        raise RuntimeFault('measured_action_delivery_conflict', 409) from None
    except ProviderHTTPError:
        raise RuntimeFault('measured_action_provider_unavailable', 503) from None
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
        raise RuntimeFault('measured_action_input_invalid', 409) from None
