"""Private, unapproved review requests for the measured DevSecOps scan."""
from lib import control_evidence_assurance, evidence_trust

from .contracts import canonical_digest, finding_id, require
from .measured_case import CONTROL, SCAN_REFS


def check_scan(draft, produced, *, observed_at):
    """Use every manifest clock. A combined historical minimum can hide missing times."""
    require(draft['control_id'] == CONTROL and draft['assessment'] == 'findings'
            and draft['enforcement'] == 'report_only' and set(draft['evidence']) == set(produced) == SCAN_REFS
            and all(draft[k] is False for k in ('action_authorized', 'closure_authorized',
                    'official_state', 'risk_acceptance', 'blocking_authorized')), 'Invalid scan draft')
    policy = evidence_trust.load_freshness_policy(
        control_evidence_assurance.POLICY_PATH, 'freshness-vulnerability-scan-24h')
    require(policy['evaluation_mode'] == 'max_age' and policy['maximum_age_seconds'] == 86400
            and draft['historical_freshness']['policy_id'] == policy['id'], 'Unexpected scan policy')
    parse = evidence_trust._parse_timestamp
    start, end = (parse(draft['run'][k]) for k in ('created_at', 'updated_at'))
    require(start and end and start <= end <= parse(observed_at), 'Invalid scan timeline')
    for value in produced.values():
        check = evidence_trust.evaluate_freshness(policy, produced_at=value, evaluated_at=observed_at)
        require(check['result'] == 'pass' and start <= parse(value) <= end, 'Scan is not current')
    return canonical_digest(policy), policy['policy_status']


def review_request(draft, produced, *, observed_at, provider_digest):
    policy_digest, policy_status = check_scan(draft, produced, observed_at=observed_at)
    key = {'repository_id': draft['repository'], 'domain': 'devsecops',
           'rule_id': CONTROL, 'resource': 'repository'}
    request = {
        'profile': 'axiom-v2.1-measured-action-request/1', 'criterion': draft['criterion'],
        'finding': {'key': key, 'finding_id': finding_id(key)},
        'body': {'kind': 'review_scan_findings', 'case': draft,
                 'manifest_times': produced, 'provider_facts_digest': provider_digest,
                 'freshness_policy_digest': policy_digest},
        'enforcement': 'report_only', 'official_state': False, 'latest_eligible': False,
        'consent': 'absent', 'role_binding': 'unconfirmed', 'producer_provenance': 'unverified',
        'action_authorized': False, 'closure_authorized': False, 'blocking_authorized': False,
        'risk_acceptance': False,
    }
    # Observation time is transient. A later check of identical facts must reproduce the request.
    return {'request': request, 'request_digest': canonical_digest(request),
            'checked_at': observed_at, 'provider_state': 'observed', 'scan_freshness': 'pass',
            'policy_status': policy_status, 'status': 'awaiting_review'}
