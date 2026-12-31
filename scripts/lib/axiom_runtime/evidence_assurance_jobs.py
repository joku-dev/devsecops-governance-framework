"""Receipt-bound typed scan verification jobs; no official-result promotion.

Only actual EvidenceStore reads and completed collection records establish input
custody. Current signature verification is a separate dimension; identical bytes
in another receipt do not import provider acquisition or producer authority.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import PurePosixPath
import re

from .ci_artifacts import verified_members
from .contracts import JobCancelled, RuntimeFault, digest, repository_identity
from .crypto import CryptoError, canonical_bytes
from .evidence import EvidenceError

PROFILE = 'vulnerability-scan-v1'
PUBLIC_FIELDS = frozenset(('profile', 'scan_evidence_id', 'subject_evidence_id', 'revision'))
PREPARED_FIELDS = PUBLIC_FIELDS | {'input_binding', 'domain_binding'}


def _cancel(cancelled):
    if cancelled():
        raise JobCancelled(cleanup_confirmed=True)


def _receipt_digest(receipt):
    # get() recomputes current verification. Preserve historical immutable
    # receipt identity separately from that current, potentially revoked status.
    return digest({key: value for key, value in receipt.items() if key != 'verification'})



def _get_evidence(application, repository_id, evidence_id):
    """Keep absent and foreign receipts indistinguishable; never expose storage paths."""
    try:
        return application.evidence.get(repository_id, evidence_id)
    except EvidenceError as error:
        if str(error) == 'evidence_not_found':
            raise RuntimeFault('assurance_evidence_not_found', 404) from None
        raise RuntimeFault('assurance_evidence_integrity_invalid', 409) from None
    except (CryptoError, FileNotFoundError, KeyError, TypeError, ValueError):
        # A missing blob after a receipt was found is broken stored closure.
        raise RuntimeFault('assurance_evidence_integrity_invalid', 409) from None
    except OSError:
        raise RuntimeFault('assurance_evidence_storage_unavailable', 503) from None


def _request(payload, *, prepared=False):
    if (type(payload) is not dict or set(payload) != (PREPARED_FIELDS if prepared else PUBLIC_FIELDS)
            or payload.get('profile') != PROFILE
            or type(payload.get('revision')) is not str
            or not re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', payload['revision'])):
        raise RuntimeFault('assurance_request_invalid')
    for key in ('scan_evidence_id', 'subject_evidence_id'):
        if type(payload[key]) is not str or not re.fullmatch('[a-f0-9]{32}', payload[key]):
            raise RuntimeFault('assurance_evidence_id_invalid')


def _ci_acquisition(application, repository_id, raw, receipt, cancelled):
    metadata = receipt['metadata']
    if metadata.get('origin') != 'ci_artifact_acquisition':
        return None
    try:
        _cancel(cancelled)
        parent = application.jobs.get(metadata['capture_job_id'])
        if (parent['kind'] != 'collect_ci' or parent['state'] != 'succeeded'
                or parent['repository_id'] != repository_id):
            raise RuntimeFault('assurance_ci_capture_incomplete', 409)
        result, selector = parent['result'], parent['payload']
        acquisition = result['acquisition']
        if (result['repository_id'] != repository_id or acquisition['capture_job_id'] != parent['id']
                or acquisition['origin'] != 'ci_artifact_acquisition'):
            raise RuntimeFault('assurance_ci_custody_mismatch', 409)
        members = [member for member in result['members'] if member['evidence_id'] == receipt['id']]
        if len(members) != 1 or members[0]['content_digest'] != receipt['content_digest']:
            raise RuntimeFault('assurance_ci_custody_mismatch', 409)
        member = members[0]
        expected = {**acquisition, 'role': 'archive_member', 'member': member['name'],
                    'archive_evidence_id': result['archive_evidence_id']}
        if metadata != expected:
            raise RuntimeFault('assurance_ci_custody_mismatch', 409)
        ci, artifact, binding = acquisition['ci'], acquisition['artifact'], acquisition['binding']
        if (ci['state'] != 'completed' or any(ci[key] != selector[key] for key in ('run_id', 'attempt', 'revision'))
                or artifact['id'] != selector['artifact_id'] or artifact['run_id'] != ci['run_id']
                or artifact['revision'] != ci['revision'] or acquisition['requested_job']['id'] != selector['job_id']
                or binding['run_revision'] != 'provider_observed'
                or binding['artifact_job'] not in ('provider_observed', 'unavailable')):
            raise RuntimeFault('assurance_ci_parent_context_mismatch', 409)
        if binding['artifact_job'] == 'provider_observed' and artifact['job_id'] != selector['job_id']:
            raise RuntimeFault('assurance_ci_parent_context_mismatch', 409)
        _cancel(cancelled)
        archive_raw, archive = _get_evidence(application, repository_id, result['archive_evidence_id'])
        if (archive['metadata'] != {**acquisition, 'role': 'original_archive'}
                or acquisition['archive_sha256'] != 'sha256:' + hashlib.sha256(archive_raw).hexdigest()
                or artifact.get('digest') is not None and artifact['digest'] != acquisition['archive_sha256']):
            raise RuntimeFault('assurance_ci_archive_mismatch', 409)
        rows = [content for name, content in verified_members(archive_raw, cancelled=cancelled) if name == member['name']]
        if len(rows) != 1 or rows[0] != raw:
            raise RuntimeFault('assurance_ci_member_content_mismatch', 409)
        return {'capture_job_id': parent['id'], 'capture_result_digest': digest(result),
            'archive_evidence_id': archive['id'], 'archive_receipt_digest': _receipt_digest(archive),
            'member': member['name'], 'ci': ci, 'artifact': artifact,
            'requested_job': acquisition['requested_job'], 'binding': binding,
            'archive_sha256': acquisition['archive_sha256']}
    except (RuntimeFault, JobCancelled):
        raise
    except (KeyError, TypeError, AttributeError, IndexError):
        raise RuntimeFault('assurance_ci_custody_invalid', 409) from None


def _known_claims(raw, acquisition, repository, tested_revision):
    if acquisition is None:
        return
    from .application import strict_json
    try:
        value = strict_json(raw)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise RuntimeFault('assurance_scan_json_invalid') from None
    if type(value) is not dict:
        return  # The domain parser rejects unsupported raw scan structures.
    ci, binding = acquisition['ci'], acquisition['binding']
    def mismatch():
        raise RuntimeFault('assurance_ci_claim_mismatch', 409)
    def mapping(container, key):
        if key not in container:
            return {}
        item = container[key]
        if type(item) is not dict:
            mismatch()
        return item
    def compare_claims(claims):
        for field in ('provider', 'instance', 'run_id', 'native_id', 'path'):
            if field in claims and claims[field] != ci[field]:
                mismatch()
        if binding['artifact_job'] == 'provider_observed':
            for field in ('job_id',):
                if field in claims and claims[field] != acquisition['artifact']['job_id']:
                    mismatch()
        if binding['artifact_attempt'] != 'unavailable' and 'attempt' in claims:
            if type(claims['attempt']) is not int or claims['attempt'] != ci['attempt']:
                mismatch()
    def revisions(claims):
        if 'tested' in claims and claims['tested'] != tested_revision:
            mismatch()
        role = ci.get('revision_role', 'unknown')
        if role in ('source', 'tested') and role in claims and claims[role] != ci['revision']:
            mismatch()
    context = mapping(value, 'context')
    if context:
        compare_claims(mapping(context, 'ci'))
        revisions(mapping(context, 'revision'))
        scm = mapping(context, 'scm')
        for field in ('provider', 'instance', 'native_id', 'path'):
            if field in scm and scm[field] != repository[field]:
                mismatch()
    for container in (value, mapping(value, 'payload')):
        pipeline = mapping(container, 'pipeline')
        if 'pipeline_run_id' in pipeline and pipeline['pipeline_run_id'] != ci['run_id']:
            mismatch()
        if 'commit_id' in pipeline and pipeline['commit_id'] != tested_revision:
            mismatch()
        if 'run_attempt' in pipeline:
            compare_claims({'attempt': pipeline['run_attempt']})
        if 'job_id' in pipeline:
            compare_claims({'job_id': pipeline['job_id']})
        claimed_repository = mapping(container, 'repository')
        if 'repository_id' in claimed_repository and claimed_repository['repository_id'] != repository['path']:
            mismatch()
    # Source/tested labels are distinct. An unlabelled source.commit_sha is not
    # silently interpreted as a tested checkout or as provider evidence.
    source = value.get('source')
    if type(source) is dict:
        if 'repository_id' in source and source['repository_id'] != repository['path']:
            mismatch()
        aliases = {'run_id': 'run_id', 'pipeline_run_id': 'run_id', 'workflow_run_id': 'run_id',
                   'job_id': 'job_id', 'run_attempt': 'attempt', 'attempt': 'attempt',
                   'ci_provider': 'provider', 'ci_instance': 'instance'}
        for key, target in aliases.items():
            if key in source:
                compare_claims({target: source[key]})
        revisions({role: source[role + '_revision'] for role in ('source', 'tested') if role + '_revision' in source})
        if source.get('revision_role') in ('source', 'tested') and 'commit_sha' in source:
            revisions({source['revision_role']: source['commit_sha']})


def _pair(acquisitions, tested_revision):
    present = [value for value in acquisitions.values() if value is not None]
    for value in present:
        ci = value['ci']
        if ci.get('revision_role') == 'tested' and ci['revision'] != tested_revision:
            raise RuntimeFault('assurance_ci_tested_revision_mismatch', 409)
    if len(present) != 2:
        return
    left, right = present
    for field in ('provider', 'instance', 'native_id', 'path', 'run_id'):
        if left['ci'][field] != right['ci'][field]:
            raise RuntimeFault('assurance_ci_pair_context_mismatch', 409)
    if (left['binding']['artifact_job'] == right['binding']['artifact_job'] == 'provider_observed'
            and left['artifact']['job_id'] != right['artifact']['job_id']):
        raise RuntimeFault('assurance_ci_pair_job_mismatch', 409)
    if (left['binding']['artifact_attempt'] != 'unavailable' and right['binding']['artifact_attempt'] != 'unavailable'
            and (left['ci']['attempt'] != right['ci']['attempt']
                 or left['binding']['artifact_attempt'] != right['binding']['artifact_attempt'])):
        raise RuntimeFault('assurance_ci_pair_attempt_mismatch', 409)
    left_role, right_role = left['ci'].get('revision_role', 'unknown'), right['ci'].get('revision_role', 'unknown')
    if left_role == right_role and left_role in ('source', 'tested') and left['ci']['revision'] != right['ci']['revision']:
        raise RuntimeFault('assurance_ci_pair_revision_mismatch', 409)


def _name(acquisition, role):
    fallback = 'vulnerability-scan.json' if role == 'scan' else 'evaluated-subject.bin'
    if acquisition is None:
        return fallback
    name = PurePosixPath(acquisition['member']).name
    return name if re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,254}', name) and name not in ('.', '..') else fallback


def _load(application, repository_id, payload, cancelled):
    _cancel(cancelled)
    repository = application.jobs.repository(repository_id)
    identity, normalized = repository_identity(repository)
    if identity != repository_id:
        raise RuntimeFault('assurance_repository_mismatch', 409)
    repository = {**normalized, 'path': repository['path']}
    inputs, receipts, acquisitions = {}, {}, {}
    for role in ('scan', 'subject'):
        _cancel(cancelled)
        raw, receipt = _get_evidence(application, repository_id, payload[role + '_evidence_id'])
        if receipt['repository_id'] != repository_id:
            raise RuntimeFault('assurance_repository_mismatch', 409)
        acquisition = _ci_acquisition(application, repository_id, raw, receipt, cancelled)
        receipts[role] = {'evidence_id': receipt['id'], 'content_digest': receipt['content_digest'],
            'receipt_digest': _receipt_digest(receipt), 'verification': receipt['verification']}
        acquisitions[role] = acquisition
        inputs[role] = {'content': raw, 'name': _name(acquisition, role)}
    _pair(acquisitions, payload['revision'])
    _known_claims(inputs['scan']['content'], acquisitions['scan'], repository, payload['revision'])
    _cancel(cancelled)
    context = {'repository': repository, 'revision': payload['revision'], 'receipts': receipts,
               'acquisitions': acquisitions}
    # Display-path changes and current revocation status do not rewrite historic
    # receipt closure. The domain binding separately pins their execution state.
    stable_receipts = {role: {key: value for key, value in receipt.items() if key != 'verification'}
                       for role, receipt in receipts.items()}
    input_binding = digest({'repository_id': repository_id, 'profile': PROFILE, 'revision': payload['revision'],
        'receipts': stable_receipts, 'acquisitions': acquisitions})
    return inputs, context, input_binding


def prepare(application, repository_id, payload, *, cancelled=lambda: False):
    _request(payload)
    inputs, context, binding = _load(application, repository_id, payload, cancelled)
    from .evidence_assurance import prepare_verification
    domain_binding = prepare_verification(inputs, context, cancelled=cancelled)
    return {**payload, 'input_binding': binding, 'domain_binding': domain_binding}


def _metadata(job):
    return {'origin': 'evidence_assurance', 'verification_job_id': job['id'], 'profile': PROFILE,
            'input_binding': job['payload']['input_binding'], 'domain_binding': job['payload']['domain_binding']}


def execute(application, job, cancelled):
    payload, repository_id = job['payload'], job['repository_id']
    _request(payload, prepared=True)
    application.assert_operating_lease()
    inputs, context, binding = _load(application, repository_id, payload, cancelled)
    if binding != payload['input_binding']:
        raise RuntimeFault('assurance_input_changed', 409)
    from .evidence_assurance import verify
    result = verify(inputs, context, expected_binding=payload['domain_binding'],
        verified_at=datetime.now(timezone.utc).isoformat(), cancelled=cancelled)
    _cancel(cancelled)
    application.assert_operating_lease()
    receipt = application.evidence.put(repository_id, canonical_bytes(result), _metadata(job))
    return {'verification': result, 'verification_evidence_id': receipt['id'],
            'verification_content_digest': receipt['content_digest'],
            'derivation_authorized': False, 'blocking_authorized': False}


def validate_snapshot(application, job):
    """Validate historical input/output closure without re-running newer policy."""
    payload, repository_id = job['payload'], job['repository_id']
    _request(payload, prepared=True)
    _, _, binding = _load(application, repository_id, payload, lambda: False)
    if binding != payload['input_binding']:
        raise RuntimeFault('assurance_input_changed', 409)
    if job['state'] == 'succeeded':
        result = job['result']
        raw, receipt = _get_evidence(application, repository_id, result['verification_evidence_id'])
        if (raw != canonical_bytes(result['verification']) or receipt['metadata'] != _metadata(job)
                or receipt['content_digest'] != result['verification_content_digest']):
            raise RuntimeFault('assurance_result_binding_mismatch', 409)
