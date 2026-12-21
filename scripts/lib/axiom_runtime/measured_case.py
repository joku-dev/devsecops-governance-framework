"""Local read of an authenticated measured job for the selected O19 case."""
from jsonschema.exceptions import ValidationError

from lib import measured_security
from lib.governance_lifecycle.measured_case import scan_case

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


def _project(job, facts):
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
    draft = scan_case(assessment)
    draft.update(repository_native_id=REPOSITORY_ID, workflow_id=WORKFLOW_ID, workflow_path=run['path'],
                 assessment_job_id=job['id'], assessment_digest=assessment['result_digest'],
                 run_facts_job_id=job['payload']['run_facts_job_id'], scope=assessment['scope'],
                 artifact_job_binding='unavailable', artifact_attempt_binding='unavailable')
    return draft


def _verified_case(application, repo, job_id, *, subject):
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
        draft = _project(job, facts)
    except RuntimeFault:
        raise
    except (ValueError, KeyError, TypeError, ValidationError):
        raise RuntimeFault('measured_case_input_invalid', 409) from None
    require_operator(application.operator_configuration(), repo, subject)
    check()
    return draft, job, facts


def prepare_case(application, repo, job_id, *, subject):
    return _verified_case(application, repo, job_id, subject=subject)[0]
