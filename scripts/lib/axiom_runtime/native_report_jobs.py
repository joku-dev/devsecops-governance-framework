"""Native report proposal adapter with private derived artifacts and exact bytes.

No caller selects paths, Trust, a publication target, report text or budgets.
Export preserves recorded assessment semantics. Historical snapshot closure stays
physical and full; HTTP preparation only authenticates metadata and small results.
"""
from __future__ import annotations

import base64
from copy import deepcopy
import io
from functools import wraps
import re

from . import native_reports as reports
from .contracts import JobCancelled, RuntimeFault, canonical_json, digest, repository_identity
from .originals import PROFILE as ORIGINAL_PROFILE

PROFILE = 'ha-cpswms-l1-native-report-v1'
PUBLIC_FIELDS = frozenset(('evaluation_job_id', 'export_profile'))
PREPARED_FIELDS = frozenset(('parent_result_digest', 'export_binding'))
RESULT_FIELDS = frozenset(('evaluation_job_id', 'description', 'action', 'plan',
    'automatic_execution_supported', 'parent_result_digest', 'native_export'))
MANIFEST_FIELDS = frozenset(('schema_version', 'profile', 'classification', 'export_id', 'parent', 'binding',
    'artifacts', 'public_manifest', 'descriptor', 'governance_acceptance', 'blocking_authorized',
    'official_compliance_result', 'production_approval', 'risk_acceptance'))
ARTIFACT_FIELDS = frozenset(('reference', 'content_digest', 'sha256', 'size_bytes', 'receipt_digest'))


def _boundary(function):
    @wraps(function)
    def checked(*args, **kwargs):
        try: return function(*args, **kwargs)
        except (RuntimeFault, JobCancelled): raise
        except (ValueError, KeyError, TypeError, AttributeError, OSError, UnicodeError, RecursionError):
            reports.fail('stored_contract_invalid')
    return checked


def _same(left, right): return canonical_json(left) == canonical_json(right)


def _checkpoint(application, cancelled):
    application.assert_operating_lease()
    reports.checkpoint(cancelled)


def _request(payload, *, prepared=False):
    if (type(payload) is not dict or set(payload) != PUBLIC_FIELDS | (PREPARED_FIELDS if prepared else frozenset())
            or payload.get('export_profile') not in reports.REPORT_PROFILES or type(payload.get('evaluation_job_id')) is not str
            or not re.fullmatch('job_[a-f0-9]{32}', payload['evaluation_job_id'])):
        reports.fail('request_invalid', 400)


def _receipt_digest(receipt):
    return digest({key: value for key, value in receipt.items() if key != 'verification'})


def _parent(application, repo, identifier, *, verify_originals=False, check=None, validate_shape=True, profile=PROFILE):
    if profile == reports.JOINED_PROFILE:
        from .native_joined_reports import parent as load
        return load(application, repo, identifier, verify_originals=verify_originals, check=check, validate_shape=validate_shape)
    if profile == reports.DOMAIN_PROFILE:
        from .domain_report_parents import load
        return load(application, repo, identifier, verify_originals=verify_originals, check=check, validate_shape=validate_shape)
    reports.checkpoint(check)
    parent = application.jobs.get(identifier)
    if parent['repository_id'] != repo or parent['kind'] not in reports.PARENT_PROFILES or parent['state'] != 'succeeded':
        reports.fail('parent_invalid')
    if parent['kind'] == 'assess_measured':
        from .measured_jobs import validate_snapshot
    else:
        from .consolidated_jobs import validate_snapshot
    validate_snapshot(application, parent, verify_originals=verify_originals, check=check)
    result = parent['result']
    reports.checkpoint(check)
    raw, receipt = application.evidence.get(repo, result['assessment_evidence_id'])
    reports.checkpoint(check)
    if (raw != canonical_json(result['assessment']).encode('utf-8')
            or receipt['content_digest'] != result['assessment_content_digest']
            or receipt['repository_id'] != repo): reports.fail('parent_receipt_changed')
    if validate_shape: reports.native(result, parent['kind'], application.jobs.repository(repo))
    bound = {**reports.parent_commitments(parent), 'assessment_receipt_digest': _receipt_digest(receipt)}
    return parent, bound


def _renderer(profile):
    if profile == reports.JOINED_PROFILE:
        from . import native_joined_reports
        return native_joined_reports
    if profile == reports.DOMAIN_PROFILE:
        from . import domain_reports
        return domain_reports
    if profile != PROFILE: reports.fail('profile_unsupported', 400)
    return reports


def _policy(application, repo, *, profile=PROFILE):
    repository = application.jobs.repository(repo)
    registry = application.provider_registry()
    identifier, identity, config, target, prefix, prefixes = registry._selection(repository)
    if identifier != repo: reports.fail('publication_repository_mismatch')
    originals = getattr(application, 'originals', None)
    if originals is None: reports.fail('original_store_required', 503)
    bounds = _renderer(profile) if profile == reports.JOINED_PROFILE else reports
    return {'repository_id': repo, 'repository': identity, 'target_branch': target,
        'candidate_prefix': prefix, 'allowed_prefixes': list(prefixes), 'api_base': config.get('api_base'),
        'original_max_bytes': originals.max_original_bytes, 'original_quota_bytes': originals.quota_bytes,
        'public_file_bytes': bounds.PUBLIC_FILE_BYTES, 'public_total_bytes': bounds.PUBLIC_TOTAL_BYTES,
        'private_json_bytes': bounds.PRIVATE_JSON_BYTES, 'private_text_bytes': bounds.PRIVATE_TEXT_BYTES,
        'description': _renderer(profile).DESCRIPTION}


@_boundary
def prepare(application, repository_id, payload):
    _request(payload)
    application.assert_operating_lease()
    profile = payload['export_profile']
    _, parent = _parent(application, repository_id, payload['evaluation_job_id'], profile=profile)
    binding = {'schema_version': 1, 'profile': profile, 'parent': parent,
        'source': reports.source_binding(profile=profile), 'publication': _policy(application, repository_id, profile=profile)}
    return {**deepcopy(payload), 'parent_result_digest': parent['result_digest'], 'export_binding': binding}


@_boundary
def is_native_job(application, job):
    """Detect all native signals; damaged markers cannot fall back to legacy."""
    if job.get('kind') == 'apply_proposal':
        parent = application.jobs.get(job['payload']['proposal_job_id'])
        if parent['repository_id'] != job['repository_id'] or parent['kind'] != 'prepare_proposal':
            reports.fail('proposal_parent_invalid')
        detected = is_native_job(application, parent)
        if type(job.get('result')) is dict and 'native_export' in job['result'] and not detected:
            reports.fail('native_marker_invalid')
        return detected
    if job.get('kind') != 'prepare_proposal': return False
    payload, result = job['payload'], job.get('result')
    signal = ('export_profile' in payload or 'export_binding' in payload
              or type(result) is dict and 'native_export' in result)
    parent = application.jobs.get(payload['evaluation_job_id'])
    if parent['repository_id'] != job['repository_id']: reports.fail('proposal_parent_invalid')
    signal = signal or parent['kind'] in reports.PARENT_PROFILES
    if not signal and parent['kind'] == 'assess_evidence':
        # An actually retained derived report is an independent server signal;
        # damaged request/result markers must not reopen the legacy fallback.
        originals = getattr(application, 'originals', None)
        if originals is not None:
            for index, identifier in enumerate(originals.receipt_ids(job['repository_id'])):
                if index >= 12000: reports.fail('recognition_budget', 413)
                receipt = originals.get_receipt(job['repository_id'], identifier)
                metadata = receipt['metadata']
                if (metadata.get('origin') == 'native_assessment_export_artifact'
                        and metadata.get('export_job_id') == job['id']):
                    signal = True; break
    if not signal: return False
    _request(payload, prepared=True)
    expected = ('verify_evidence', 'assess_measured', 'assess_consolidated') if payload['export_profile'] == reports.JOINED_PROFILE else ('assess_evidence',) if payload['export_profile'] == reports.DOMAIN_PROFILE else reports.PARENT_PROFILES
    if parent['kind'] not in expected: reports.fail('parent_invalid')
    return True


def _metadata(job, export_id, name, binding):
    return {'origin': 'native_assessment_export_artifact', 'artifact_kind': 'derived_report',
        'export_job_id': job['id'], 'export_profile': binding['profile'], 'export_id': export_id, 'artifact_name': name,
        'source_job_id': binding['parent']['job_id'], 'source_result_digest': binding['parent']['result_digest'],
        'binding_digest': digest(binding), 'producer_authority': False, 'trust_promotion': False,
        'governance_acceptance': False, 'blocking_authorized': False}


def _recorded_policy(binding):
    """Recorded defaults remain historical; these profile-v1 ceilings are fixed.

    Changing current formatter/defaults is a live-binding change, not permission
    to reinterpret saved reports. Raising these protocol ceilings requires a new
    profile, not a caller field or an enlarged recorded binding.
    """
    policy = binding['publication']
    ceilings = {'public_file_bytes': 128 * 1024, 'public_total_bytes': 128 * 1024,
                'private_json_bytes': 17 * 1024 * 1024, 'private_text_bytes': 32 * 1024 * 1024}
    if binding.get('profile') == reports.JOINED_PROFILE:
        from . import native_joined_reports as joined
        ceilings = {key: getattr(joined, key.upper()) for key in ceilings}
    for key, maximum in ceilings.items():
        if type(policy.get(key)) is not int or not 1 <= policy[key] <= maximum:
            reports.fail('recorded_policy_invalid')
    description = policy.get('description')
    if (type(description) is not str or not 0 < len(description) <= 512
            or any(ord(char) < 32 or ord(char) > 126 for char in description)):
        reports.fail('recorded_policy_invalid')
    return policy


def _artifact_projection(receipt):
    return {'reference': {'profile': ORIGINAL_PROFILE, 'id': receipt['id']},
        **{key: deepcopy(receipt[key]) for key in ('content_digest', 'sha256', 'size_bytes')},
        'receipt_digest': _receipt_digest(receipt)}


def _descriptor(export_id, binding, public):
    if binding['profile'] == reports.DOMAIN_PROFILE:
        return _renderer(binding['profile']).descriptor(export_id, binding, public)
    if binding['profile'] == reports.JOINED_PROFILE:
        return {'schema_version':1,'kind':'axiom-native-joined-report-candidate-descriptor','profile':reports.JOINED_PROFILE,
            'export_id':export_id,'parent_result_digest':binding['parent']['result_digest'],
            'result_content_digest':binding['parent']['result_content_digest'],'native_result_digest':binding['parent']['native_result_digest'],
            'public_manifest_digest':digest(public),'official_acceptance':False,'blocking_authorized':False,'producer_authority':False}
    return {'schema_version': 1, 'kind': 'axiom-native-report-candidate-descriptor', 'profile': PROFILE,
        'export_id': export_id, 'parent_result_digest': binding['parent']['result_digest'],
        'assessment_content_digest': binding['parent']['assessment_content_digest'],
        'native_result_digest': binding['parent']['native_result_digest'], 'public_manifest_digest': digest(public),
        'official_acceptance': False, 'blocking_authorized': False, 'producer_authority': False}


@_boundary
def execute(application, job, cancelled):
    from .original_custody import retain_stream
    _request(job['payload'], prepared=True)
    current = application.jobs.get(job['id'])
    if (current['kind'] != 'prepare_proposal' or current['state'] not in ('running', 'cancellation_requested')
            or any(not _same(current[key], job[key]) for key in ('id', 'kind', 'repository_id', 'actor', 'payload'))):
        reports.fail('worker_context_changed')
    authority, guard = getattr(application, 'authorize', None), getattr(cancelled, 'publication_guard', None)
    if not callable(authority) or not callable(guard): reports.fail('live_authority_or_fence_required', 503)
    def check():
        _checkpoint(application, cancelled)
        return False
    check(); authority(job)
    repository = application.jobs.repository(job['repository_id']); payload = job['payload']; binding = payload['export_binding']
    profile = payload['export_profile']
    parent, actual_parent = _parent(application, job['repository_id'], payload['evaluation_job_id'], check=check,
        profile=profile, verify_originals=profile in (reports.DOMAIN_PROFILE, reports.JOINED_PROFILE))
    if (not _same(actual_parent, binding['parent']) or payload['parent_result_digest'] != actual_parent['result_digest']
            or not _same(reports.source_binding(check, profile=profile), binding['source'])
            or not _same(_policy(application, job['repository_id'], profile=profile), binding['publication'])):
        reports.fail('binding_changed')
    export_id = digest(binding)
    rendered = _renderer(profile).render(parent['result'], parent['kind'], repository, export_id, check=check,
        **({'parent_job': parent} if profile == reports.JOINED_PROFILE else {}))
    prefix = binding['publication']['candidate_prefix'] + profile + '/' + export_id + '/'
    public = [{'name': name, 'path': prefix + name, **reports.bytes_facts(rendered['public'][name])}
              for name in reports.ARTIFACT_NAMES]
    descriptor = _descriptor(export_id, binding, public); artifacts = {}
    for name in reports.ARTIFACT_NAMES:
        check(); authority(job); raw = rendered['private'][name]
        with io.BytesIO(raw) as reader:
            receipt = retain_stream(application, job, reader, **reports.bytes_facts(raw),
                metadata=_metadata(job, export_id, name, binding), slot=('native-report-v1/' if profile == PROFILE else 'domain-report-v1/') + name, cancelled=cancelled)
        artifacts[name] = _artifact_projection(receipt)
    check(); authority(job)
    changes = {prefix + name: raw for name, raw in rendered['public'].items()}
    if profile == reports.JOINED_PROFILE:
        plan = application.provider_registry().prepare_joined_report(application, job, descriptor, changes, cancelled=check)
    else:
        plan = application.provider_registry().prepare(repository, descriptor, binding['publication']['description'], changes=changes)
    check(); authority(job)
    if not _same(reports.source_binding(check, profile=profile), binding['source']): reports.fail('binding_changed')
    manifest = {'schema_version': 1, 'profile': profile, 'classification': 'derived_report', 'export_id': export_id,
        'parent': deepcopy(actual_parent), 'binding': deepcopy(binding), 'artifacts': artifacts,
        'public_manifest': public, 'descriptor': descriptor, **{key: False for key in reports.AUTHORITY_FLAGS}}
    result = {'evaluation_job_id': parent['id'], 'description': binding['publication']['description'], 'action': 'create_candidate_change',
        'plan': plan, 'automatic_execution_supported': True, 'parent_result_digest': payload['parent_result_digest'],
        'native_export': manifest}
    # This read-only provider plan causes no remote mutation. The queue's normal
    # finish fence publishes the immutable result after the final live checks.
    _validate_completed(application, {**job, 'state': 'succeeded', 'result': result}, check=check, live=True)
    with guard():
        check(); authority(job)
    return result


def _proposal(application, proposal):
    actual = application.jobs.get(proposal['id'])
    if (actual['kind'] != 'prepare_proposal' or actual['state'] != 'succeeded'
            or any(not _same(actual[key], proposal[key]) for key in ('id', 'kind', 'repository_id', 'payload', 'result'))):
        reports.fail('proposal_context_changed')
    return actual


def _read_artifact(application, job, name, manifest, check=None):
    if name not in reports.ARTIFACT_NAMES: reports.fail('artifact_not_found', 404)
    value = manifest['artifacts'][name]
    if (type(value) is not dict or set(value) != ARTIFACT_FIELDS or type(value['reference']) is not dict
            or set(value['reference']) != {'profile', 'id'} or value['reference']['profile'] != ORIGINAL_PROFILE
            or type(value['reference']['id']) is not str or not re.fullmatch('[a-f0-9]{32}', value['reference']['id'])):
        reports.fail('artifact_reference_invalid')
    policy = _recorded_policy(manifest['binding'])
    limit = policy['private_json_bytes' if name == 'assessment.json' else 'private_text_bytes']
    if type(value['size_bytes']) is not int or not 0 <= value['size_bytes'] <= limit: reports.fail('artifact_byte_limit', 413)
    receipt = application.originals.get_receipt(job['repository_id'], value['reference']['id'])
    if (_artifact_projection(receipt) != value
            or receipt['metadata'] != _metadata(job, manifest['export_id'], name, manifest['binding'])):
        reports.fail('artifact_receipt_changed')
    reports.checkpoint(check)
    # Read-only snapshot composition cannot reserve writable plaintext scratch.
    # The bounded store port authenticates the complete object before returning
    # any bytes; bind its actually verified receipt again to close the metadata
    # lookup/read race, rather than trusting the earlier get_receipt projection.
    raw, verified = application.originals.read_verified(job['repository_id'], value['reference']['id'],
        maximum_bytes=limit, check=check or (lambda: None))
    if (type(raw) is not bytes or len(raw) > limit or _artifact_projection(verified) != value
            or verified['metadata'] != _metadata(job, manifest['export_id'], name, manifest['binding'])):
        reports.fail('artifact_receipt_changed')
    if reports.bytes_facts(raw) != {key: value[key] for key in ('content_digest', 'sha256', 'size_bytes')}:
        reports.fail('artifact_bytes_changed')
    reports.checkpoint(check)
    return raw


def _joined_plan_origin(application, job, descriptor, changes, *, stored=False, check=None):
    """Mandatory actual source/parent/renderer origin; never a JSON authority flag."""
    from .providers import joined_origin_document
    if application is None or application.jobs is None: reports.fail('joined_origin_required')
    current = application.jobs.get(job['id'])
    if (current['kind'] != 'prepare_proposal' or current['repository_id'] != job['repository_id']
            or any(current[k] != job[k] for k in ('id', 'actor', 'payload'))
            or current['payload'].get('export_profile') != reports.JOINED_PROFILE): reports.fail('joined_origin_required')
    binding = current['payload']['export_binding']
    if stored:
        current = _proposal(application, current)
        manifest = _validate_completed(application, current, check=check, live=True, verify_originals=True)
        if descriptor != manifest['descriptor']: reports.fail('descriptor_changed')
        expected = {item['path']: base64.b64decode(item['content_base64'], validate=True) for item in current['result']['plan']['files']}
    else:
        _request(current['payload'], prepared=True)
        if current['state'] not in ('running', 'cancellation_requested'): reports.fail('worker_context_changed')
        parent, actual = _parent(application, current['repository_id'], current['payload']['evaluation_job_id'],
            verify_originals=True, check=check, profile=reports.JOINED_PROFILE)
        if (binding['parent'] != actual or current['payload']['parent_result_digest'] != actual['result_digest']
                or reports.source_binding(check, profile=reports.JOINED_PROFILE) != binding['source']
                or _policy(application, current['repository_id'], profile=reports.JOINED_PROFILE) != binding['publication']): reports.fail('binding_changed')
        identifier = digest(binding)
        rendered = _renderer(reports.JOINED_PROFILE).render(parent['result'], parent['kind'], application.jobs.repository(current['repository_id']),
            identifier, check=check, parent_job=parent)
        prefix = binding['publication']['candidate_prefix'] + reports.JOINED_PROFILE + '/' + identifier + '/'
        expected = {prefix + name: raw for name, raw in rendered['public'].items()}
        public = [{'name': name, 'path': prefix + name, **reports.bytes_facts(rendered['public'][name])} for name in reports.ARTIFACT_NAMES]
        if descriptor != _descriptor(identifier, binding, public): reports.fail('descriptor_changed')
    if changes != expected: reports.fail('joined_origin_files_changed')
    reports.checkpoint(check)
    return joined_origin_document(current, binding, descriptor, changes)


def recorded_joined_plan(application, proposal):
    """Current-reader route for authenticated recorded origin; no provider IO.

    This is metadata/read validation, not the live application capability. Apply
    separately validates the complete physical graph and current source/policy.
    """
    proposal = _proposal(application, proposal)
    _request(proposal['payload'], prepared=True)
    if proposal['payload']['export_profile'] != reports.JOINED_PROFILE: reports.fail('joined_origin_required')
    result = proposal['result']; manifest = result['native_export']; binding = proposal['payload']['export_binding']
    if (type(result) is not dict or set(result) != RESULT_FIELDS or type(manifest) is not dict or set(manifest) != MANIFEST_FIELDS
            or manifest['profile'] != reports.JOINED_PROFILE or manifest['binding'] != binding
            or manifest['export_id'] != digest(binding) or manifest['parent'] != binding['parent']
            or result['parent_result_digest'] != proposal['payload']['parent_result_digest']
            or result['parent_result_digest'] != binding['parent']['result_digest']
            or any(manifest[k] is not False for k in reports.AUTHORITY_FLAGS)):
        reports.fail('manifest_invalid')
    parent, actual = _parent(application, proposal['repository_id'], proposal['payload']['evaluation_job_id'], profile=reports.JOINED_PROFILE)
    if actual != binding['parent']: reports.fail('parent_changed')
    from lib import native_manual_joined_result as core
    core._export_binding(binding, actual, application.jobs.repository(proposal['repository_id']))
    if manifest['descriptor'] != _descriptor(manifest['export_id'], binding, manifest['public_manifest']): reports.fail('descriptor_changed')
    _validate_plan(proposal, manifest)
    return manifest


def _validate_plan(job, manifest):
    from .providers import PLAN_FIELDS, JOINED_PLAN_FIELDS, JOINED_PLAN_PROFILE, joined_origin_document, _derived, _safe_path
    result, binding = job['result'], manifest['binding']; policy = _recorded_policy(binding); plan = result['plan']
    joined = binding['profile'] == reports.JOINED_PROFILE
    fields = JOINED_PLAN_FIELDS if joined else PLAN_FIELDS
    if (type(plan) is not dict or set(plan) != fields | {'plan_digest', 'source_branch', 'body'}
            or plan != _derived({key: plan[key] for key in fields})
            or type(plan['version']) is not int or plan['version'] != (2 if joined else 1)
            or joined and plan['profile'] != JOINED_PLAN_PROFILE
            or plan['repository_id'] != job['repository_id'] or plan['repository'] != policy['repository']
            or plan['target_branch'] != policy['target_branch'] or plan['description'] != policy['description']
            or plan['evaluation_digest'] != digest(manifest['descriptor'])): reports.fail('plan_binding_invalid')
    if len(plan['files']) != 2 or len(manifest['public_manifest']) != 2: reports.fail('plan_files_invalid')
    prefix = policy['candidate_prefix'] + binding['profile'] + '/' + manifest['export_id'] + '/'
    expected = {item['path']: item for item in manifest['public_manifest']}
    if set(expected) != {prefix + name for name in reports.ARTIFACT_NAMES}: reports.fail('plan_files_invalid')
    found = set(); total = 0
    for item in plan['files']:
        if (type(item) is not dict or set(item) != {'path', 'content_base64', 'sha512', 'size'}
                or item['path'] in found or item['path'] not in expected): reports.fail('plan_files_invalid')
        try: raw = base64.b64decode(item['content_base64'], validate=True)
        except (ValueError, TypeError): reports.fail('plan_files_invalid')
        _safe_path(item['path'], policy['allowed_prefixes'])
        facts = reports.bytes_facts(raw); expected_item = expected[item['path']]
        if (expected_item != {'name': item['path'].rsplit('/', 1)[1], 'path': item['path'], **facts}
                or item['size'] != len(raw) or item['sha512'] != facts['content_digest']['value']
                or len(raw) > policy['public_file_bytes']): reports.fail('plan_bytes_changed')
        total += len(raw); found.add(item['path'])
    if total > policy['public_total_bytes']: reports.fail('public_byte_limit', 413)
    if joined:
        changes = {item['path']: base64.b64decode(item['content_base64'], validate=True) for item in plan['files']}
        if plan['native_origin'] != joined_origin_document(job, binding, manifest['descriptor'], changes): reports.fail('joined_origin_changed')



def _validate_completed_with_parent(application, job, *, check=None, live=False, verify_originals=False):
    """Own the current parent load and the complete retained-report validation.

    The returned parent is the one compared with verified assessment.json bytes
    in this invocation. No caller-supplied parent or earlier validation is used.
    """
    _request(job['payload'], prepared=True); reports.checkpoint(check)
    result = job['result']; profile = job['payload']['export_profile']
    if type(result) is not dict or set(result) != RESULT_FIELDS: reports.fail('result_invalid')
    manifest = result['native_export']; binding = job['payload']['export_binding']
    if (type(manifest) is not dict or set(manifest) != MANIFEST_FIELDS or manifest['schema_version'] != 1
            or manifest['profile'] != profile or manifest['classification'] != 'derived_report'
            or any(manifest[key] is not False for key in reports.AUTHORITY_FLAGS)
            or binding['profile'] != profile or not _same(manifest['binding'], binding) or manifest['export_id'] != digest(binding)
            or not _same(manifest['parent'], binding['parent'])
            or set(manifest['artifacts']) != set(reports.ARTIFACT_NAMES)
            or result['evaluation_job_id'] != job['payload']['evaluation_job_id']
            or result['description'] != _recorded_policy(binding)['description'] or result['action'] != 'create_candidate_change'
            or result['automatic_execution_supported'] is not True
            or result['parent_result_digest'] != binding['parent']['result_digest']
            or result['parent_result_digest'] != job['payload']['parent_result_digest']): reports.fail('manifest_invalid')
    parent, actual = _parent(application, job['repository_id'], job['payload']['evaluation_job_id'],
        verify_originals=verify_originals or (live and profile in (reports.DOMAIN_PROFILE, reports.JOINED_PROFILE)),
        check=check, validate_shape=False, profile=profile)
    if not _same(actual, binding['parent']): reports.fail('parent_changed')
    if manifest['descriptor'] != _descriptor(manifest['export_id'], binding, manifest['public_manifest']):
        reports.fail('descriptor_changed')
    _validate_plan(job, manifest)
    # Reopen verifies every derived artifact before use. Preserve recorded bytes;
    # historical closure deliberately never invokes the current renderer/schema.
    json_raw = _read_artifact(application, job, 'assessment.json', manifest, check)
    if json_raw != canonical_json(parent['result']).encode('utf-8'): reports.fail('private_parent_bytes_changed')
    _read_artifact(application, job, 'report.md', manifest, check)
    if live and (not _same(reports.source_binding(check, profile=profile), binding['source'])
            or not _same(_policy(application, job['repository_id'], profile=profile), binding['publication'])):
        reports.fail('binding_changed')
    reports.checkpoint(check)
    return manifest, parent, actual


def _validate_completed(application, job, *, check=None, live=False, verify_originals=False):
    manifest, _, _ = _validate_completed_with_parent(application, job, check=check,
        live=live, verify_originals=verify_originals)
    return manifest


@_boundary
def validate_apply(application, proposal, check=None):
    proposal = _proposal(application, proposal)
    _validate_completed(application, proposal, check=check, live=True)


@_boundary
def artifact(application, proposal, name):
    if name not in reports.ARTIFACT_NAMES: reports.fail('artifact_not_found', 404)
    application.assert_operating_lease(); proposal = _proposal(application, proposal)
    # Reader authorization is the API's responsibility; no mutating grant or new
    # provider configuration is required to retrieve a historical private report.
    manifest = _validate_completed(application, proposal)
    raw = _read_artifact(application, proposal, name, manifest)
    return raw, 'application/json' if name == 'assessment.json' else 'text/plain; charset=utf-8'


@_boundary
def validate_snapshot(application, job):
    if not is_native_job(application, job): return False
    if job['kind'] == 'apply_proposal':
        parent = application.jobs.get(job['payload']['proposal_job_id'])
        if (parent['state'] != 'succeeded' or parent['kind'] != 'prepare_proposal'
                or parent['repository_id'] != job['repository_id']
                or job['payload']['parent_result_digest'] != digest(parent['result'])):
            reports.fail('proposal_parent_changed')
        validate_snapshot(application, parent)
        if job['state'] == 'succeeded':
            value, plan = job['result'], parent['result']['plan']
            fields = {'provider', 'repository_id', 'plan_digest', 'base_revision', 'commit_sha', 'source_branch',
                'target_branch', 'change_id', 'url', 'state', 'draft', 'verified', 'reconciled',
                'merged', 'blocking_authorized', 'baseline_activated'}
            if (type(value) is not dict or set(value) != fields
                    or value['provider'] != plan['repository']['provider']
                    or any(value[key] != plan[key] for key in ('repository_id', 'plan_digest', 'base_revision',
                                                            'source_branch', 'target_branch'))
                    or value['verified'] is not True or value['draft'] is not True or value['state'] != 'open'
                    or any(value[key] is not False for key in ('merged', 'blocking_authorized', 'baseline_activated'))
                    or type(value['reconciled']) is not bool or type(value['commit_sha']) is not str
                    or not re.fullmatch('[a-f0-9]{40}', value['commit_sha'])
                    or type(value['change_id']) is not str or not re.fullmatch('[1-9][0-9]*', value['change_id'])
                    or type(value['url']) is not str or not value['url']): reports.fail('apply_result_binding_invalid')
        return True
    _request(job['payload'], prepared=True)
    parent, actual = _parent(application, job['repository_id'], job['payload']['evaluation_job_id'],
        verify_originals=job['state'] != 'succeeded', validate_shape=False, profile=job['payload']['export_profile'])
    if (actual != job['payload']['export_binding']['parent']
            or actual['result_digest'] != job['payload']['parent_result_digest']): reports.fail('parent_changed')
    if job['state'] == 'succeeded': _validate_completed(application, job, verify_originals=True)
    return True
