"""Actual general-assessment job/input custody; never a fictional output receipt.

Metadata preparation reads authenticated small records only. Physical historical
closure uses retained input/capture bytes, not current OPA/models/authority.
"""
from copy import deepcopy
import re

from .contracts import RuntimeFault, canonical_json, digest, repository_identity
from . import native_reports as common

MAX_INPUT_BYTES = 16 * 1024 * 1024
# Immutable protocol ceiling, not today's formatter default.
PRIVATE_JSON_PROTOCOL_BYTES = 17 * 1024 * 1024
BASELINES = {
    'devsecops': ('l1-baseline-v1.1.3', '8af833f2786e176544e2e73ed7dcb594d2af7c988a56208fb0fef986b9486b7d'),
    'architecture': ('architecture-baseline-l1-v0.1.0', '55070535fd3a7f82b693d423b660dbe42351ac71736a97419b6a7536a55464df'),
}
PROFILE = 'governance-domain-native-report-v1'
RESULT_FIELDS = frozenset(('evaluation', 'provenance', 'evidence_trust', 'blocking_authorized', 'governance_acceptance'))



def validate_binding(binding):
    from .source_lineage import validate_binding_shape
    validate_binding_shape(binding)
    domain, profile = binding['domain'], binding['profile']
    if domain not in BASELINES or profile not in ('released-l1', 'repository-model'):
        common.fail('domain_parent_binding_invalid')
    if (type(binding['version']) is not int or binding['version'] not in (1, 2)
            or type(binding['selected_item_count']) is not int):
        common.fail('domain_parent_binding_invalid')
    if profile == 'released-l1':
        identifier, manifest = BASELINES[domain]
        expected = {'id': identifier, 'manifest_sha256': manifest,
                    'authority': 'integrity_bound_release_snapshot_not_runtime_approval'}
        if binding['baseline'] != expected or binding['authority'] != 'released_snapshot':
            common.fail('domain_baseline_invalid')
    elif binding['baseline'] is not None or binding['authority'] != 'repository_source_snapshot_not_released_baseline':
        common.fail('domain_baseline_invalid')



class _RecordedRepositoryJobs:
    """Historical path view only; immutable jobs still come from the real store."""
    def __init__(self, jobs, repository_id, recorded):
        self.jobs, self.repository_id, self.recorded = jobs, repository_id, deepcopy(recorded)

    def get(self, identifier):
        return self.jobs.get(identifier)

    def repository(self, identifier):
        if identifier != self.repository_id: common.fail('domain_input_repository_mismatch')
        return deepcopy(self.recorded)


def _receipt(receipt):
    return digest({key: value for key, value in receipt.items() if key != 'verification'})


def _record(application, repo, identifier):
    from .evidence import EvidenceError
    try:
        value = application.evidence._record(repo, identifier)
    except (EvidenceError, ValueError, OSError):
        common.fail('domain_input_receipt_invalid')
    if (value['repository_id'] != repo or value['id'] != identifier
            or type(value['size_bytes']) is not int or not 0 <= value['size_bytes'] <= MAX_INPUT_BYTES
            or type(value['content_digest']) is not dict or set(value['content_digest']) != {'algorithm', 'value'}
            or value['content_digest']['algorithm'] != 'sha512'
            or not re.fullmatch('[a-f0-9]{128}', value['content_digest']['value'])):
        common.fail('domain_input_receipt_invalid')
    return value


def _projection(receipt):
    return {'reference': {'profile': 'axiom-evidence-v1', 'id': receipt['id']},
        'content_digest': deepcopy(receipt['content_digest']), 'size_bytes': receipt['size_bytes'],
        'receipt_digest': _receipt(receipt)}


def _capture(application, repo, receipt, check):
    metadata = receipt['metadata']
    if metadata.get('origin') != 'ci_artifact_acquisition': return None
    common.checkpoint(check)
    parent = application.jobs.get(metadata['capture_job_id'])
    if parent['kind'] != 'collect_ci' or parent['state'] != 'succeeded' or parent['repository_id'] != repo:
        common.fail('domain_ci_parent_invalid')
    result = parent['result']; acquisition = result['acquisition']
    members = [row for row in result['members'] if row['evidence_id'] == receipt['id']]
    if (len(members) != 1 or members[0]['content_digest'] != receipt['content_digest']
            or result['repository_id'] != repo or acquisition['capture_job_id'] != parent['id']
            or metadata != {**acquisition, 'role': 'archive_member', 'member': members[0]['name'],
                            'archive_evidence_id': result['archive_evidence_id']}):
        common.fail('domain_ci_member_invalid')
    archive = _record(application, repo, result['archive_evidence_id'])
    if archive['metadata'] != {**acquisition, 'role': 'original_archive'}:
        common.fail('domain_ci_archive_invalid')
    common.checkpoint(check)
    return {'job_id': parent['id'], 'result_digest': digest(result),
        'archive': _projection(archive), 'member': members[0]['name']}


def load(application, repo, identifier, *, verify_originals=False, check=None, validate_shape=True):
    common.checkpoint(check)
    parent = application.jobs.get(identifier)
    if parent['repository_id'] != repo or parent['kind'] != 'assess_evidence' or parent['state'] != 'succeeded':
        common.fail('parent_invalid')
    payload, result = parent['payload'], parent['result']
    if (set(payload) != {'evidence_id', 'binding'} or type(result) is not dict or set(result) != RESULT_FIELDS
            or result['provenance'] != 'declared_input' or result['evidence_trust'] != 'unverified'
            or result['blocking_authorized'] is not False or result['governance_acceptance'] is not False):
        common.fail('domain_parent_invalid')
    evaluation, binding = result['evaluation'], payload['binding']
    validate_binding(binding)
    if verify_originals:
        from .source_lineage import validate_binding_retained
        validate_binding_retained(application.evidence, repo, binding, check=check)
    else:
        from .source_lineage import validate_binding_metadata
        validate_binding_metadata(application.evidence, repo, binding, check=check)
    if (type(evaluation) is not dict or evaluation.get('binding') != binding
            or binding['repository_id'] != repo or binding['domain'] not in ('devsecops', 'architecture')
            or binding['profile'] not in ('released-l1', 'repository-model')
            or evaluation.get('domain') != binding['domain'] or evaluation.get('profile') != binding['profile']
            or evaluation.get('opa') != binding['opa'] or evaluation.get('execution') != 'complete'
            or evaluation.get('requested_enforcement') != 'report-only'
            or evaluation.get('full_baseline_assessment') is not False or evaluation.get('governance_acceptance') is not False):
        common.fail('domain_parent_binding_invalid')
    if len(canonical_json(result).encode('utf-8')) > PRIVATE_JSON_PROTOCOL_BYTES:
        common.fail('private_byte_limit', 413)
    receipt = _record(application, repo, payload['evidence_id'])
    capture = _capture(application, repo, receipt, check)
    bound = {'job_id': parent['id'], 'kind': parent['kind'], 'result_digest': digest(result),
        'result_content_digest': {'algorithm': 'sha512', 'value': digest(result)},
        'evaluation_digest': digest(evaluation), 'assessment_binding_digest': digest(binding),
        'domain': binding['domain'], 'assessment_profile': binding['profile'],
        'input': _projection(receipt), 'ci_capture': capture}
    if validate_shape:
        from .domain_reports import native
        native(result, parent['kind'], application.jobs.repository(repo))
    if verify_originals:
        common.checkpoint(check)
        raw, actual = application.evidence.get(repo, receipt['id'])
        common.checkpoint(check)
        if len(raw) > MAX_INPUT_BYTES or _projection(actual) != bound['input']:
            common.fail('domain_input_changed')
        from .application import strict_json
        from .assessments import _admit
        from .evidence_context import verify_acquired_context
        bundle = strict_json(raw)
        recorded = bundle['repository']
        current = application.jobs.repository(repo)
        if repository_identity(recorded)[0] != repo or repository_identity(current)[0] != repo:
            common.fail('domain_input_repository_mismatch')
        # Identity survives a registered path rename. Inner/outer historical
        # claims still agree with the exact authenticated input, while current
        # publication policy is rechecked separately by the shared live path.
        _admit(bundle, recorded)
        if (digest(bundle) != binding['input_digest'] or bundle['domain'] != binding['domain']
                or bundle['profile'] != binding['profile'] or bundle['revision'] != binding['revision']):
            common.fail('domain_input_binding_changed')
        verify_acquired_context(bundle, actual, _RecordedRepositoryJobs(application.jobs, repo, recorded))
        if capture is not None:
            from .evidence_assurance_jobs import _ci_acquisition
            observed = _ci_acquisition(application, repo, raw, actual, lambda: (common.checkpoint(check), False)[1])
            if (observed['capture_job_id'] != capture['job_id']
                    or observed['capture_result_digest'] != capture['result_digest']
                    or observed['archive_receipt_digest'] != capture['archive']['receipt_digest']
                    or observed['member'] != capture['member']):
                common.fail('domain_ci_capture_changed')
        # Rebind metadata after all physical reads; no receipt/parent swap is
        # accepted between metadata admission and physical historical closure.
        if (_projection(_record(application, repo, receipt['id'])) != bound['input']
                or _capture(application, repo, receipt, check) != capture):
            common.fail('domain_input_changed')
    common.checkpoint(check)
    return parent, bound
