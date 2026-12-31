"""Prepare one control-level scan case. No conversion to a live observation."""
from lib import measured_l1, measured_security

from .contracts import require

CONTROL = 'DSCB-L1-REQ-010'
SCAN_REFS = frozenset({'source/dependency-audit.json'} |
                      {'image-' + name + '/vulnerabilities.json' for name in measured_security.SERVICES})


def _scan_inputs(assessment):
    """Use the measured contract, including its non-binary control outcomes."""
    measured = assessment['measured_assessment']
    measured_l1.validate_snapshot(measured)
    require(measured['profile'] == measured_l1.PROFILE and
            measured['repository_id'] == measured_security.REPOSITORY and
            measured['enforcement'] == assessment['enforcement'] == 'report-only',
            'Unexpected measured profile')
    require(all(assessment[k] is False for k in ('official_compliance_result', 'production_approval',
                'risk_acceptance', 'governance_acceptance', 'blocking_authorized')),
            'Authority in diagnostic input')
    control, = (r for r in measured['controls'] if r['control_id'] == CONTROL)
    assurance, = (r for r in assessment['control_assurance']['controls'] if r['control_id'] == CONTROL)
    require(control['assessment'] == assurance['assessment'], 'Inconsistent scan assessment')
    refs = control['evidence_refs']
    require(len(refs) == len(SCAN_REFS) and set(refs) == SCAN_REFS, 'Incomplete scan references')
    scan, = (r for r in assurance['evidence'] if r['evidence_type'] == 'vulnerability_scan_reports')
    require(scan['evidence_refs'] == refs and scan['content_integrity'] == 'pass',
            'Scan assurance differs from measured evidence')
    return measured, control, scan


def scan_summary(assessment):
    """Describe recorded counts without interpreting zero as closure or risk acceptance."""
    measured, control, scan = _scan_inputs(assessment)
    observations = measured['observations']
    inventory = observations['dependency_inventory']
    images = observations['vulnerability_counts']
    dependencies = inventory['vulnerability_count']
    require(inventory['execution_ok'] is True and type(dependencies) is int and dependencies >= 0
            and isinstance(images, dict) and set(images) == set(measured_security.SEVERITIES)
            and all(type(value) is int and value >= 0 for value in images.values()),
            'Incomplete scan counts')
    image_entries = sum(images.values())
    state = 'findings' if image_entries or dependencies else 'measured'
    require(control['assessment'] == state, 'Scan assessment differs from recorded counts')
    return {'assessment': state, 'run': measured['run'], 'required_scan_refs': len(SCAN_REFS),
            'image_entries': image_entries, 'dependency_entries': dependencies,
            'historical_freshness': scan['freshness']['result']}


def scan_case(assessment):
    """A comparison with zero findings must never become an actionable draft."""
    measured, control, scan = _scan_inputs(assessment)
    require(control['assessment'] == 'findings', 'No measured scan finding to prepare')
    refs = control['evidence_refs']
    freshness = scan['freshness']
    observed = measured['observations']
    return {
        'profile': 'axiom-v2.1-measured-case-draft/1', 'criterion': 'AX21-O19-C3-FULL',
        'control_id': CONTROL, 'assessment': 'findings', 'granularity': 'control',
        'repository': measured['repository_id'], 'run': measured['run'],
        'image_scan_entries_by_severity': observed['vulnerability_counts'],
        'application_dependency_entries': observed['dependency_inventory']['vulnerability_count'],
        'evidence_binding': measured['evidence_binding'],
        'evidence': {key: measured['sources'][key] for key in refs},
        'historical_freshness': {key: freshness[key] for key in
            ('result', 'evaluated_at', 'produced_at', 'maximum_age_seconds', 'policy_id', 'policy_status')},
        'current_freshness': 'not_evaluated', 'producer_provenance': 'unverified',
        'acceptance_status': 'not_evaluated', 'enforcement': 'report_only',
        'official_state': False, 'blocking_authorized': False, 'action_authorized': False,
        'risk_acceptance': False, 'closure_authorized': False,
    }
