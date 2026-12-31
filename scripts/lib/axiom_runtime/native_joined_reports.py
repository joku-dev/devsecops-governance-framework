"""Recorded joined-assurance report adapter with strict public/private bounds.

This never reclassifies a recorded result or re-evaluates current producer roots.
Actual private parent/receipt/SQL history closure is owned by the runtime loader.
"""
import hashlib
from copy import deepcopy
from lib import native_manual_joined_result as core
from .contracts import RuntimeFault, canonical_json, digest

PROFILE = core.EXPORT_PROFILE
DESCRIPTION = 'Recorded joined assurance candidate; recorded evidence and replay cutoff. No acceptance or authority promotion.'
PUBLIC_FILE_BYTES = 512 * 1024
PUBLIC_TOTAL_BYTES = 2 * 1024**2
PRIVATE_JSON_BYTES = 24 * 1024**2
PRIVATE_TEXT_BYTES = 32 * 1024**2


def fail(code): raise RuntimeFault('native_joined_report_' + code, 409)


def source_binding(check=None):
    from .assurance_proofs import _source_guard, _source_snapshot
    with _source_guard(): snapshot, _ = _source_snapshot(check or (lambda: False))
    files = {path: value['sha256'] for path, value in snapshot['files'].items()}
    return {'source_files': files, 'source_digest': digest(files), 'loaded_helper_digest': digest(snapshot)}


def parent(application, repository_id, identifier, *, verify_originals=False, check=None, validate_shape=True):
    if check: check()
    job = application.jobs.get(identifier)
    if (job['repository_id'] != repository_id or job['state'] != 'succeeded' or job['kind'] not in core.PARENTS): fail('parent_invalid')
    from .assurance_join_jobs import is_joined, validate_snapshot
    if not is_joined(job['kind'], job['payload']): fail('parent_profile_invalid')
    if verify_originals: validate_snapshot(application, job)
    binding, _, _ = core._parent(job, application.jobs.repository(repository_id))
    field = 'verification' if job['kind'] == 'verify_evidence' else 'assessment'
    receipt = application.evidence._record(repository_id, job['result'][field + '_evidence_id'])
    if receipt['content_digest'] != job['result'][field + '_content_digest']: fail('parent_receipt_changed')
    if verify_originals:
        raw, actual = application.evidence.get(repository_id, receipt['id'])
        if actual != receipt or raw != canonical_json(job['result'][field]).encode(): fail('parent_receipt_changed')
    if check: check()
    return job, binding


def render(parent_result, kind, repository, export_id, *, check=None, parent_job=None):
    if check: check()
    if (type(parent_job) is not dict or parent_job.get('kind') != kind or parent_job.get('result') != parent_result): fail('actual_parent_required')
    projection = core._projection(parent_job, repository, export_id)
    linked = projection['recorded_projection']['linked_assurance']
    lines = ['# Recorded joined assurance candidate', '',
        'Recorded report-only evidence. No acceptance, blocking, producer authority or freshness renewal.', '',
        'Evidence Trust: ' + linked['evidence_trust'], '',
        '| Original role | Recorded Trust |', '|---|---|']
    for role in linked['roles']:
        # Finite admitted role names contain no Markdown control/path escapes.
        lines.append('| ' + role['role'] + ' | ' + role['effective_level'] + ' |')
    lines += ['', 'The assessment JSON preserves every role check, proof diagnostic and declared replay cutoff.',
        'Input-set identity is separate from CI replay and accepted execution eligibility.', '']
    public_json = (canonical_json(projection) + '\n').encode()
    public_text = '\n'.join(lines).encode()
    full_json = canonical_json(parent_result).encode()
    private_text = b'# Private recorded joined assessment\n\n' + full_json + b'\n'
    if len(full_json) > PRIVATE_JSON_BYTES or len(private_text) > PRIVATE_TEXT_BYTES: fail('private_byte_limit')
    if max(len(public_json), len(public_text)) > PUBLIC_FILE_BYTES or len(public_json) + len(public_text) > PUBLIC_TOTAL_BYTES: fail('public_byte_limit')
    if check: check()
    return {'private': {'assessment.json': full_json, 'report.md': private_text},
            'public': {'assessment.json': public_json, 'report.md': public_text}}
