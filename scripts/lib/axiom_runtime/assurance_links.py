"""Finite joined-assurance service ports and private reference admission.

Every public projection is scoped to the currently authorized repository. A
reference is navigation metadata, never a proof of policy eligibility itself.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
import re

from .contracts import RuntimeFault, canonical_json, digest

# Source-only roles never enter the service image subject set.
AUDIT_MEMBERS = {'dependency_audit_report': 'dependency-audit.json',
                 'dependency_audit_execution': 'dependency-audit.execution.json'}
AUDIT_ROLES = tuple('source/' + member for member in AUDIT_MEMBERS.values())

STANDALONE = 'native-typed-assurance-joined-v2'
MEASURED = 'ha-cpswms-l1-measured-joined-v3'
CONSOLIDATED = 'ha-cpswms-l1-staging-consolidated-joined-v2'
REPORT = 'axiom-native-joined-assurance-report-v1'
MANUAL = 'native-manual-joined-assurance-intake-v1'
LINKED = 'axiom-native-linked-assurance-v1'
REFERENCE_KINDS = frozenset(('capture_ci_facts', 'capture_scm_source', 'collect_ci', 'collect_ci_originals',
    'verify_assurance_proof', 'capture_assurance_history', 'assess_measured', 'prepare_proposal'))
CURSOR_TABLE = 'assurance-reference-cursors-v1'
MAX_PAGE = 128 * 1024
MAX_REFERENCE = 32 * 1024
MAX_CIPHER = 64 * 1024**2
MAX_JOBS = 10000


def _fail(code, status=400):
    raise RuntimeFault('assurance_link_' + code, status)


def _bounded(value, maximum=MAX_PAGE):
    if len(canonical_json(value).encode()) > maximum: _fail('response_byte_limit', 413)
    return value


def role_semantics(role, *, audit=True):
    """The producer's finite role cannot be inferred from arbitrary suffixes."""
    for kind, member in AUDIT_MEMBERS.items():
        if audit and role == 'source/' + member:
            return (kind, kind, None)
    if role == 'scan': return ('vulnerability_scan_report', 'vulnerability_scan_report', None)
    if role == 'subject': return ('evaluated_artifact', 'evaluated_artifact', None)
    if role in ('source/dependency-sbom-application.cyclonedx.json', 'source/dependency-sbom-ci.cyclonedx.json'):
        return ('sbom_document', 'sbom_document', None)
    from .assurance_proofs import SERVICES
    for service in SERVICES:
        members = {'vulnerabilities.json': 'vulnerability_scan_report', 'sbom.cyclonedx.json': 'sbom_document', 'image.tar': 'evaluated_artifact'}
        for member, kind in members.items():
            if role == 'image-' + service + '/' + member:
                return (kind, service.replace('-', '_') + '_' + member.replace('.', '_'), service)
    return ('document_only', 'evaluated_artifact', None)


def contracts(application, repository_id):
    application.assert_operating_lease(); application.jobs.repository(repository_id)
    from . import measured_assurance as measured, consolidated_assurance as consolidated
    from .assurance_history_jobs import validate_configuration
    from .assurance_proofs import LEGACY, CONTAINER, PRODUCER, KINDS, SERVICES
    config = application.operator_configuration(); validate_configuration(config)
    families = []
    for kind, profile, scope, roles in (
            ('verify_evidence', STANDALONE, None, {'scan', 'subject'}),
            ('assess_measured', MEASURED, 'selected_measured', measured.SELECTED_ROLES),
            ('assess_measured', MEASURED, 'container_verified', measured.CONTAINER_ROLES),
            ('assess_consolidated', CONSOLIDATED, None, consolidated.ORIGINAL_ROLES)):
        roles = sorted(roles)
        families.append({'kind': kind, 'profile': profile, 'scope': scope, 'original_roles': roles,
            'proof_roles': roles, 'producer_context_roles': [r for r in roles if role_semantics(r)[0] != 'document_only'],
            'staging_roles': sorted(consolidated.STAGING_ROLES) if kind == 'assess_consolidated' else [],
            'compose_role': 'compose' if kind == 'assess_consolidated' else None,
            'report_export_profile': REPORT, 'manual_intake_profile': MANUAL})
    sources = [{'source_id': row['source_id'], 'revision': row['revision'],
        'source_profile': 'pinned-git-tree-v1' if row['kind'] == 'git' else 'admitted-package-manifest-v1'}
        for row in config.get('assurance_history', {}).get('sources', [])]
    return _bounded({'profile': 'axiom-native-assurance-contracts-v1', 'repository_id': repository_id,
        'history_sources': sources, 'families': families, 'proof_profiles': [LEGACY, CONTAINER, PRODUCER],
        'subject_kinds': list(KINDS), 'services': list(SERVICES),
        'limits': {'role_selectors': 128, 'selector_bytes': 32768, 'reference_page': 20}})


def _position(application, repository_id, purpose, cursor):
    if cursor is None: return None
    if type(cursor) is not str or not 1 <= len(cursor.encode()) <= 8192: _fail('cursor_invalid')
    store = application.jobs.store
    try: value = store.decode_document(cursor, table=CURSOR_TABLE, column='position', record_id=repository_id)
    except (ValueError, TypeError, RuntimeFault): _fail('cursor_invalid')
    if (type(value) is not dict or set(value) != {'profile', 'repository_id', 'purpose', 'position'}
            or value['profile'] != 'axiom-assurance-reference-cursor-v1'
            or value['repository_id'] != repository_id or value['purpose'] != purpose): _fail('cursor_invalid')
    return value['position']


def _cursor(application, repository_id, purpose, position):
    return application.jobs.store.encode_document({'profile': 'axiom-assurance-reference-cursor-v1',
        'repository_id': repository_id, 'purpose': purpose, 'position': position},
        table=CURSOR_TABLE, column='position', record_id=repository_id)


def _limit(limit):
    if type(limit) is not int or not 1 <= limit <= 20: _fail('limit_invalid')


def _project(job):
    kind, result, payload = job['kind'], job['result'], job['payload']
    if job['state'] != 'succeeded' or kind not in REFERENCE_KINDS: _fail('reference_not_eligible', 409)
    if type(result) is not dict: _fail('stored_result_invalid', 503)
    profile = result.get('profile')
    if kind == 'capture_ci_facts':
        if profile != 'ci-provider-facts-capture-v1': _fail('stored_profile_invalid', 503)
        selector = {**{k: payload[k] for k in ('run_id', 'attempt', 'revision')}, 'original_reference': result['original_reference']}
    elif kind == 'capture_scm_source':
        if profile != 'scm-source-capture-v1': _fail('stored_profile_invalid', 503)
        selector = {**{k: payload[k] for k in ('commit', 'path')}, 'original_reference': result['original_reference']}
    elif kind in ('collect_ci', 'collect_ci_originals'):
        if profile != (None if kind == 'collect_ci' else 'ci-original-archive-stream-v1'): _fail('stored_profile_invalid', 503)
        reference = ({'profile': 'axiom-evidence-v1', 'id': result['archive_evidence_id']} if kind == 'collect_ci' else result['archive_reference'])
        selector = {**{k: payload[k] for k in ('run_id', 'attempt', 'revision', 'job_id', 'artifact_id')},
            'archive_reference': reference, 'member_count': len(result['members'])}
    elif kind == 'verify_assurance_proof':
        from .assurance_proofs import LEGACY, CONTAINER, PRODUCER
        profile = payload['profile']
        if profile not in (LEGACY, CONTAINER, PRODUCER): _fail('stored_profile_invalid', 503)
        selector = {**{k: payload[k] for k in ('profile', 'subject_kind', 'subject', 'attestation', 'run_facts_job_id', 'source_job_id')},
            'service': payload.get('service'), 'proof_id': result['proof_id']}
    elif kind == 'capture_assurance_history':
        if profile != 'axiom-native-history-capture-v1': _fail('stored_profile_invalid', 503)
        selector = {k: result[k] for k in ('profile', 'source_id', 'revision', 'frontier_digest', 'inventory_complete', 'replay_context_complete')}
    elif kind == 'assess_measured':
        profile = payload['profile']
        if profile not in ('ha-cpswms-l1-measured-v2', MEASURED): _fail('stored_profile_invalid', 503)
        selector = {'profile': profile, 'scope': payload['scope'],
            'assessment_reference': {'profile': 'axiom-evidence-v1', 'id': result['assessment_evidence_id']},
            'linked_assurance_available': profile == MEASURED}
    else:
        if payload.get('export_profile') != REPORT: _fail('reference_not_eligible', 409)
        profile = REPORT
        selector = {'export_profile': REPORT, 'evaluation_job_id': payload['evaluation_job_id'], 'artifact_count': len(result['native_export']['artifacts'])}
    return _bounded({'job_id': job['id'], 'repository_id': job['repository_id'], 'kind': kind,
        'state': 'succeeded', 'created_at': job['created_at'], 'profile': profile, 'selector': selector}, MAX_REFERENCE)


def _job(application, session, repository_id, job_id, kind):
    # Authenticate identity before distinguishing foreign/missing records.
    jobs = application.jobs
    try: row = jobs._row(session, job_id)
    except RuntimeFault as exc:
        if exc.status == 404: _fail('reference_not_found', 404)
        raise
    if row['repository_id'] != repository_id: _fail('reference_not_found', 404)
    if row['kind'] != kind or row['state'] != 'succeeded': _fail('reference_not_eligible', 409)
    return jobs._job(session, row)


def reference(application, repository_id, job_id, *, kind):
    if kind not in REFERENCE_KINDS: _fail('kind_invalid')
    if type(job_id) is not str or not re.fullmatch('job_[a-f0-9]{32}', job_id): _fail('reference_not_found', 404)
    application.assert_operating_lease(); application.jobs.repository(repository_id)
    with application.jobs.store.transaction(write=False) as session:
        return _project(_job(application, session, repository_id, job_id, kind))


def references(application, repository_id, *, kind, limit=20, cursor=None):
    _limit(limit)
    if kind not in REFERENCE_KINDS: _fail('kind_invalid')
    application.assert_operating_lease(); application.jobs.repository(repository_id)
    position = _position(application, repository_id, 'jobs:' + kind, cursor)
    if position is not None and (type(position) is not list or len(position) != 2 or type(position[0]) not in (int, float)
            or not math.isfinite(position[0]) or type(position[1]) is not str or not re.fullmatch('job_[a-f0-9]{32}', position[1])): _fail('cursor_invalid')
    results = []; scanned = 0; next_cursor = None
    with application.jobs.store.transaction(write=False) as session:
        # One statement supplies complete PG row/event/approval views. The
        # filter only selects candidates; each header/state is authenticated.
        cols = application.jobs._snapshot_columns() if session.dialect == 'postgresql' else 'j.*'
        query = 'SELECT ' + cols + ' FROM axiom_runtime_jobs j WHERE j.repository_id=? AND j.kind=? AND j.state=?'
        args = [repository_id, kind, 'succeeded']
        if position is not None:
            query += ' AND (j.created_at,j.id)<(?,?)'; args.extend(position)
        query += ' ORDER BY j.created_at DESC,j.id DESC LIMIT ?'; args.append(MAX_JOBS + 1)
        reader = session.execute(query, tuple(args))
        while row := reader.fetchone():
            scanned += 1
            if scanned > MAX_JOBS: _fail('reference_inventory_limit', 413)
            if any(row[key] is not None and len(row[key].encode()) > MAX_CIPHER for key in ('payload', 'result')): _fail('stored_result_byte_limit', 413)
            job = application.jobs._job(session, row)
            if job['repository_id'] != repository_id or job['kind'] != kind or job['state'] != 'succeeded': _fail('stored_identity_invalid', 503)
            try: projected = _project(job)
            except RuntimeFault as error:
                if kind == 'prepare_proposal' and error.code == 'assurance_link_reference_not_eligible': continue
                raise
            if len(results) == limit:
                next_cursor = _cursor(application, repository_id, 'jobs:' + kind, last_position); break
            results.append(projected); last_position = [row['created_at'], row['id']]
    return _bounded({'profile': 'axiom-native-assurance-reference-page-v1', 'repository_id': repository_id,
        'entries': results, 'next_cursor': next_cursor})


def members(application, repository_id, job_id, *, limit=20, cursor=None):
    _limit(limit); application.assert_operating_lease(); application.jobs.repository(repository_id)
    position = _position(application, repository_id, 'members:' + job_id, cursor)
    if position is not None and (type(position) is not int or not 0 <= position <= 10000): _fail('cursor_invalid')
    with application.jobs.store.transaction(write=False) as session:
        row = application.jobs._row(session, job_id)
        if row['repository_id'] != repository_id: _fail('reference_not_found', 404)
        if row['kind'] not in ('collect_ci', 'collect_ci_originals') or row['state'] != 'succeeded': _fail('reference_not_eligible', 409)
        job = application.jobs._job(session, row)
    rows = job['result']['members']
    if type(rows) is not list or len(rows) > 10000: _fail('member_inventory_limit', 413)
    seen = set(); projected = []
    for value in rows:
        name = value['name']
        from .evidence_assurance import _safe_member
        if not _safe_member(name) or name in seen: _fail('member_inventory_invalid', 503)
        seen.add(name)
        projected.append({'member': name, 'reference': value['reference'] if job['kind'] == 'collect_ci_originals' else
            {'profile': 'axiom-evidence-v1', 'id': value['evidence_id']}, 'content_digest': value['content_digest'],
            'sha256': value.get('sha256'), 'size_bytes': value.get('size_bytes')})
    projected.sort(key=lambda r: r['member']); offset = position or 0
    if offset > len(projected): _fail('cursor_invalid')
    end = offset + limit
    next_cursor = _cursor(application, repository_id, 'members:' + job_id, end) if end < len(projected) else None
    return _bounded({'profile': 'axiom-native-original-member-page-v1', 'repository_id': repository_id,
        'capture_job_id': job_id, 'entries': projected[offset:end], 'next_cursor': next_cursor})
