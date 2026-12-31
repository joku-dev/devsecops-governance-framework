"""Small recorded O19 diagnostic projection; no action or freshness authority."""
from datetime import datetime
import re
from lib.axiom_runtime.contracts import RuntimeFault
from lib.governance_lifecycle.measured_case import SCAN_REFS


def project(draft, job):
    def require(value):
        if not value:
            raise RuntimeFault('measured_case_summary_invalid', 409)
    try:
        require(draft['assessment_job_id'] == job['id'])
        require(draft['control_id'] == 'DSCB-L1-REQ-010' and draft['assessment'] == 'findings')
        require(draft['enforcement'] == 'report_only' and draft['producer_provenance'] == 'unverified')
        flags = ('action_authorized', 'closure_authorized', 'blocking_authorized', 'risk_acceptance', 'official_state')
        require(all(draft[k] is False for k in flags))
        require(set(draft['evidence']) == SCAN_REFS and len(SCAN_REFS) == 6)
        run = draft['run']; identifier = run['id']
        require(type(identifier) in (str, int) and re.fullmatch('[1-9][0-9]{0,19}', str(identifier)))
        require(type(run['attempt']) is int and run['attempt'] == 1)
        require(type(run['commit']) is str and re.fullmatch('[a-f0-9]{40}', run['commit']))
        require(type(draft['assessment_digest']) is str and re.fullmatch('[a-f0-9]{128}', draft['assessment_digest']))
        freshness = draft['historical_freshness']
        require(freshness['result'] in ('pass', 'fail', 'not_evaluated'))
        require(type(freshness['maximum_age_seconds']) is int and freshness['maximum_age_seconds'] == 86400)
        times = {}
        for k in ('produced_at', 'evaluated_at'):
            value = freshness[k]
            if value is not None:
                require(type(value) is str and len(value) <= 64)
                require(datetime.fromisoformat(value.replace('Z', '+00:00')).tzinfo is not None)
            times[k] = value
        return dict(profile='axiom-measured-case-summary-v1', job_id=job['id'], repository_id=job['repository_id'],
            run_id=str(identifier), attempt=1, revision=run['commit'], control_id=draft['control_id'],
            assessment='findings', assessment_digest=draft['assessment_digest'], required_scan_refs=6,
            recorded_freshness=dict(result=freshness['result'], maximum_age_seconds=86400, **times),
            enforcement='report_only', current_freshness='not_evaluated', producer_provenance='unverified',
            **{k: False for k in flags})
    except RuntimeFault:
        raise
    except (KeyError, ValueError, TypeError, AttributeError):
        raise RuntimeFault('measured_case_summary_invalid', 409) from None
