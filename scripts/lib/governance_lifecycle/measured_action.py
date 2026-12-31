"""Private, unapproved review requests for the measured DevSecOps scan."""
from copy import deepcopy

from lib import control_evidence_assurance, evidence_trust, measured_security

from .contracts import ContractError, canonical_digest, finding_id, observation_identity, require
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
    start, end = (evidence_trust.scan_time_key(draft['run'][k]) for k in ('created_at', 'updated_at'))
    observed = evidence_trust.scan_time_key(observed_at)
    require(start and end and observed and start <= end <= observed, 'Invalid scan timeline')
    for value in produced.values():
        instant = evidence_trust.scan_time_key(value)
        require(instant and start <= instant <= end, 'Scan is not current')
        check = evidence_trust.evaluate_freshness(policy, produced_at=value, evaluated_at=observed_at)
        require(check['result'] == 'pass', 'Scan is not current')
    return canonical_digest(policy), policy['policy_status']


def _delivery(draft):
    """Project a verified case without treating its local assessment as a producer event."""
    run = draft['run']
    require(draft['profile'] == 'axiom-v2.1-measured-case-draft/1'
            and draft['criterion'] == 'AX21-O19-C3-FULL' and draft['granularity'] == 'control'
            and draft['control_id'] == CONTROL and draft['assessment'] == 'findings'
            and draft['repository'] == measured_security.REPOSITORY
            and draft['workflow_path'] == measured_security.WORKFLOW
            and run['event'] == 'push' and run['branch'] == 'main'
            and type(run['attempt']) is int and run['attempt'] == 1
            and all(type(draft[k]) is int and draft[k] > 0 for k in ('repository_native_id', 'workflow_id')),
            'Unexpected scan subject')
    # The runtime verified the exact provider path and native ID before normalization.
    key = {'repository_id': draft['repository'].lower(), 'domain': 'devsecops',
           'rule_id': CONTROL, 'finding_type': 'vulnerability_scan_findings', 'resource': 'repository'}
    finding = {'fingerprint_version': '1', 'key': key, 'finding_id': finding_id(key)}
    context = {'kind': 'measured_scan_push', 'repository_id': key['repository_id'],
               'repository_native_id': draft['repository_native_id'], 'commit': run['commit'],
               'producer': {'workflow_id': draft['workflow_id'], 'path': draft['workflow_path']},
               'run_id': run['id'], 'attempt': run['attempt']}
    identity = observation_identity({'finding': finding, 'body': {'source_context': context}})
    # evidence_binding covers the run and original source hashes, including the manifests.
    content = {k: draft[k] for k in ('evidence_binding', 'evidence', 'assessment',
                                     'image_scan_entries_by_severity', 'application_dependency_entries')}
    return finding, {'source_context': context, 'delivery_key': identity,
                     'content_digest': canonical_digest(content)}


class ScanDeliveryConflict(ContractError):
    """The same provider run was supplied with inconsistent identities or content."""


def _comparison(current, previous):
    _, prior = _delivery(previous)
    left, right = prior['source_context'], current['source_context']
    require(left['repository_native_id'] == right['repository_native_id']
            and left['producer'] == right['producer'], 'Different scan producer')
    if left['run_id'] == right['run_id']:
        if prior != current:
            raise ScanDeliveryConflict('Conflicting scan delivery')
        relation = 'same_delivery'
    else:
        relation = 'different_run'
    return {'relation': relation, 'assessment_job_id': previous['assessment_job_id'],
            'assessment_digest': previous['assessment_digest'], 'delivery': prior,
            'historical_only': True}


def review_request(draft, produced, *, observed_at, provider_digest, previous=None):
    policy_digest, policy_status = check_scan(draft, produced, observed_at=observed_at)
    finding, delivery = _delivery(draft)
    request = {
        'profile': 'axiom-v2.1-measured-action-request/2', 'criterion': draft['criterion'],
        'finding': finding,
        'body': {'kind': 'review_scan_findings', 'case': deepcopy(draft), 'delivery': delivery,
                 'comparison': _comparison(delivery, previous) if previous is not None else None,
                 'manifest_times': dict(produced), 'provider_facts_digest': provider_digest,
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
