"""Local read of an authenticated measured job for the selected O19 case."""
from jsonschema.exceptions import ValidationError

from lib import evidence_trust, measured_security
from lib.governance_lifecycle.measured_case import CONTROL, scan_case, scan_summary

from . import assurance_join_jobs, measured_jobs, provider_fact_jobs
from .bootstrap import configured_policy
from .contracts import RuntimeFault, digest, repository_identity

REPOSITORY_ID = 1236254434
WORKFLOW_ID = 359811014


def require_operator(config, repo, subject):
    principal = configured_policy(config).principal({'sub': subject}, config['oidc']['issuer'])
    if not principal.permits(repo, 'operator'):
        raise RuntimeFault('operator_authority_required', 403)
    target = {'provider': 'github', 'instance': 'https://github.com',
              'native_id': str(REPOSITORY_ID), 'path': measured_security.REPOSITORY}
    if repo != repository_identity(target)[0] or not any(
            repository_identity(r)[0] == repo and r['path'] == target['path'] for r in config['repositories']):
        raise RuntimeFault('measured_case_repository_mismatch', 409)


def _project(job, facts, *, comparison=False):
    assessment = job['result']['assessment']['measured_result']
    run = facts['run']
    measured = assessment['measured_assessment']['run']
    measured_security.check_run(run, measured_security.REPOSITORY, measured['id'])
    if (facts['profile'] != 'github-actions-run-facts-v1' or facts['repository_id'] != job['repository_id']
            or assessment['repository']['id'] != job['repository_id']
            or any(type(run.get(key)) is not int for key in ('id', 'workflow_id', 'run_attempt'))
            or type(measured['attempt']) is not int
            or any(type(run[key]['id']) is not int or run[key]['id'] != REPOSITORY_ID
                   or run[key]['full_name'] != measured_security.REPOSITORY
                   for key in ('repository', 'head_repository'))
            or run.get('workflow_id') != WORKFLOW_ID or run['run_attempt'] != 1
            or measured['attempt'] != 1 or measured['commit'] != run['head_sha']
            or measured['event'] != 'push' or measured['branch'] != 'main'):
        raise RuntimeFault('measured_case_producer_mismatch', 409)
    if assessment['result_digest'] != digest({k: v for k, v in assessment.items() if k != 'result_digest'}):
        raise RuntimeFault('measured_case_result_changed', 409)
    if comparison:
        if (run['id'] <= 0 or measured['id'] != str(run['id'])
                or any(measured[k] != run[k] for k in ('created_at', 'updated_at'))):
            raise RuntimeFault('measured_case_producer_mismatch', 409)
        return dict(scan_summary(assessment), assessment_job_id=job['id'],
                    assessment_digest=assessment['result_digest'], scope=assessment['scope'])
    draft = scan_case(assessment)
    draft.update(repository_native_id=REPOSITORY_ID, workflow_id=WORKFLOW_ID, workflow_path=run['path'],
                 assessment_job_id=job['id'], assessment_digest=assessment['result_digest'],
                 run_facts_job_id=job['payload']['run_facts_job_id'], scope=assessment['scope'],
                 artifact_job_binding='unavailable', artifact_attempt_binding='unavailable')
    return draft


def _verified_case(application, repo, job_id, *, subject, comparison=False):
    """Recheck the stored assessment, parents and original bytes before disclosure."""
    def check():
        application.assert_operating_lease()
        return False

    require_operator(application.operator_configuration(), repo, subject)
    job = measured_jobs._parent(application, repo, job_id, measured_jobs.KIND)
    if assurance_join_jobs.is_joined(job['kind'], job['payload']):
        # Require the published history entry and its entire proof graph.
        assurance_join_jobs.validate_snapshot(application, job, check=check)
    else:
        measured_jobs.validate_snapshot(application, job, check=check)
    _, _, facts, _ = measured_jobs._fact_parent(
        application, repo, job['payload']['run_facts_job_id'], provider_fact_jobs.CI_KIND, check, read=True)
    try:
        draft = _project(job, facts, comparison=comparison)
    except RuntimeFault:
        raise
    except (ValueError, KeyError, TypeError, ValidationError):
        raise RuntimeFault('measured_case_input_invalid', 409) from None
    require_operator(application.operator_configuration(), repo, subject)
    check()
    return draft, job, facts


def prepare_case(application, repo, job_id, *, subject):
    return _verified_case(application, repo, job_id, subject=subject)[0]


def compare_scans(application, repo, job_id, *, subject, previous_job_id):
    """Read two explicit, non-overlapping push runs. No action or provider call."""
    if not previous_job_id or not job_id or previous_job_id == job_id:
        raise RuntimeFault('measured_scan_comparison_invalid', 409)
    previous, first, _ = _verified_case(application, repo, previous_job_id, subject=subject, comparison=True)
    current, second, _ = _verified_case(application, repo, job_id, subject=subject, comparison=True)
    left, right = previous['run'], current['run']
    bounds = [evidence_trust.scan_time_key(run[key])
              for run in (left, right) for key in ('created_at', 'updated_at')]
    if (left['id'] == right['id'] or not all(bounds)
            or not bounds[0] <= bounds[1] < bounds[2] <= bounds[3]):
        raise RuntimeFault('measured_scan_order_unconfirmed', 409)
    # A slow verification of the second graph must not silently change the selection.
    for expected, selected in ((previous_job_id, first), (job_id, second)):
        if selected['id'] != expected or application.jobs.get(expected) != selected:
            raise RuntimeFault('measured_scan_selection_changed', 409)
    require_operator(application.operator_configuration(), repo, subject)
    application.assert_operating_lease()
    relation = {('findings', 'measured'): 'findings_to_zero',
                ('measured', 'findings'): 'zero_to_findings',
                ('findings', 'findings'): 'findings_in_both',
                ('measured', 'measured'): 'zero_in_both'}
    return {'profile': 'axiom-v2.1-measured-scan-comparison/1', 'repository_id': repo,
            'repository': measured_security.REPOSITORY, 'repository_native_id': REPOSITORY_ID,
            'workflow_id': WORKFLOW_ID, 'workflow_path': measured_security.WORKFLOW,
            'control_id': CONTROL, 'granularity': 'control', 'enforcement': 'report_only',
            'previous': previous, 'current': current,
            'relation': relation[(previous['assessment'], current['assessment'])],
            'current_freshness': 'not_evaluated', 'producer_provenance': 'unverified',
            'official_state': False, 'blocking_authorized': False, 'action_authorized': False,
            'risk_acceptance': False, 'closure_authorized': False, 'reopening_authorized': False}
