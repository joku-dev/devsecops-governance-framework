"""V2.1 durable manual native intake on shared encrypted evidence/jobs.

This explicit local manual profile never enters the portable/mainline index.
Heavy source closure is outside short claim fences. Historical validation retains
recorded semantics and never runs today's assessment, model or report renderer.
"""
from contextlib import contextmanager
from copy import deepcopy
from functools import wraps
import base64
import hashlib
import importlib
import json
from pathlib import Path
import re
import time

from lib import native_manual_result as core, native_manual_domain_result as domain_core
from lib import native_manual_measured_result as measured_core
from lib import native_manual_joined_result as joined_core
from . import native_report_jobs as reports, domain_report_parents as parents
from .contracts import JobCancelled, RuntimeFault, canonical_json, digest, repository_identity

ROOT = Path(__file__).resolve().parents[3]
KIND = 'intake_native_result'
PROFILE = core.PROFILE
RECORD_PURPOSE = 'native-manual-record-v1'
ATTEMPT_PURPOSE = 'native-manual-attempt-v1'
CONFLICT_PURPOSE = 'native-manual-conflict-v1'
PUBLIC_FIELDS = frozenset(('profile', 'report_job_id'))
CURSOR_TABLE = 'native-manual-history-cursors-v1'
CURSOR_COLUMN = 'position'
MAX_SCAN = 5000
SCAN_BYTES = 16 * 1024 * 1024
CODE_FILES = ('scripts/lib/native_manual_result.py', 'scripts/lib/axiom_runtime/native_result_intake.py',
    'scripts/lib/portable_intake/candidate_index.py', 'scripts/lib/native_manual_domain_result.py',
    'scripts/lib/native_manual_measured_result.py', 'scripts/lib/native_manual_joined_result.py')
SOURCE_FILES = (*CODE_FILES, core.SCHEMA, domain_core.SCHEMA, measured_core.SCHEMA, joined_core.SCHEMA)
_LOADED = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in CODE_FILES}


def _boundary(function):
    @wraps(function)
    def checked(*args, **kwargs):
        try: return function(*args, **kwargs)
        except (RuntimeFault, JobCancelled): raise
        except (ValueError, KeyError, TypeError, AttributeError, OSError, UnicodeError, RecursionError):
            core.fail('stored_contract_invalid')
    return checked


def _check(check=None):
    if check is not None and check(): raise JobCancelled(cleanup_confirmed=True)


def _profile_core(profile):
    if type(profile) is str and profile == joined_core.PROFILE: return joined_core
    if type(profile) is str and profile == PROFILE: return core
    if type(profile) is str and profile == domain_core.PROFILE: return domain_core
    if type(profile) is str and profile == measured_core.PROFILE: return measured_core
    core.fail('request_invalid', 400)


def _request(payload, *, prepared=False):
    expected = PUBLIC_FIELDS | ({'intake_binding'} if prepared else set())
    if (type(payload) is not dict or set(payload) != expected or payload.get('profile') not in (PROFILE, domain_core.PROFILE, measured_core.PROFILE, joined_core.PROFILE)
            or type(payload.get('report_job_id')) is not str
            or not re.fullmatch('job_[a-f0-9]{32}', payload['report_job_id'])):
        core.fail('request_invalid', 400)
    selected = _profile_core(payload['profile'])
    if prepared and (type(payload['intake_binding']) is not dict or payload['intake_binding'].get('profile') != selected.PROFILE):
        core.fail('request_invalid', 400)
    return selected


def source_binding(check=None, *, profile=PROFILE):
    from .evidence_assurance import _loaded_matches_source
    bound = reports.reports.source_binding(check, profile=joined_core.EXPORT_PROFILE if profile == joined_core.PROFILE else parents.PROFILE)
    files = dict(bound['source_files'])
    for name in SOURCE_FILES:
        _check(check); path = ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()) or path.stat().st_size > 1024 * 1024:
            core.fail('source_invalid', 503)
        raw = path.read_bytes(); files[name] = hashlib.sha256(raw).hexdigest()
        if name in _LOADED:
            module = importlib.import_module(name.removeprefix('scripts/').removesuffix('.py').replace('/', '.'))
            if files[name] != _LOADED[name] or not _loaded_matches_source(module, raw):
                core.fail('helper_reload_required', 503)
    return {'source_files': files, 'source_digest': digest(files),
        'loaded_helper_digest': digest({'own': _LOADED, 'report': bound['loaded_helper_digest']})}


def _job_metadata(application, identifier, repo, kind, check=None):
    from . import recovery
    _check(check); jobs = application.jobs
    with jobs.store.transaction(write=False) as session:
        recovery.assert_anchor_closure(jobs, session)
        columns = jobs._snapshot_columns(headers_only=True) if session.dialect == 'postgresql' else (
            'id,kind,repository_id,actor,idempotency_key,request_digest,plan_digest,header,state_document,'
            'state,created_at,updated_at,attempt,error,worker_id,lease_until,claim_token,cancellation_requested')
        row = session.execute('SELECT ' + columns + ' FROM axiom_runtime_jobs j WHERE j.id=?', (identifier,)).fetchone()
        if row is None: core.fail('source_job_missing')
        jobs._validate_identity_header(row); jobs._validate_metadata_state(session, row); jobs._event_headers(session, row)
        if row['repository_id'] != repo or row['kind'] != kind or row['state'] != 'succeeded': core.fail('source_job_invalid')
        state = jobs.store.decode_document(row['state_document'], table='jobs', column='state_document', record_id=identifier)
        if state['result_digest'] is None: core.fail('source_job_invalid')
        return {'job_id': identifier, 'kind': kind, 'repository_id': repo, 'plan_digest': row['plan_digest'],
            'recorded_result_ciphertext_digest': state['result_digest']}


def _recorded_graph(application, repo, bound, check=None, budget=None):
    if type(bound) is dict and bound.get('profile') == joined_core.PROFILE:
        keys = {'profile', 'report_job_id', 'report_result_digest', 'report_payload_digest', 'parent', 'record_digest', 'semantic_digest', 'job_metadata', 'assessment_receipt'}
        if set(bound) != keys or type(bound['parent']) is not dict: joined_core.fail('graph_binding_invalid')
        expected = {bound['report_job_id']: 'prepare_proposal', bound['parent']['job_id']: bound['parent']['kind']}
        if bound['parent']['kind'] not in joined_core.PARENTS or len(bound['job_metadata']) != len(expected): joined_core.fail('graph_binding_invalid')
        for row in bound['job_metadata']:
            if expected.pop(row['job_id'], None) != row['kind'] or _job_metadata(application, row['job_id'], repo, row['kind'], check) != row: joined_core.fail('source_changed')
        reference = bound['assessment_receipt']
        receipt = application.evidence._record(repo, reference['reference']['id'])
        if budget: budget(len(canonical_json(receipt).encode()))
        if _assessment_reference(receipt) != reference or receipt['content_digest'] != bound['parent']['result_content_digest']: joined_core.fail('source_changed')
        return
    keys = {'report_job_id', 'report_result_digest', 'report_payload_digest', 'parent',
            'record_digest', 'semantic_digest', 'job_metadata'}
    if type(bound) is not dict or type(bound.get('parent')) is not dict: core.fail('graph_binding_invalid')
    measured = bound['parent'].get('kind') in measured_core.PARENTS
    if set(bound) != keys | ({'assessment_receipt'} if measured else set()): core.fail('graph_binding_invalid')
    if measured:
        expected_ids = {bound['report_job_id']: 'prepare_proposal', bound['parent']['job_id']: bound['parent']['kind']}
        if len(bound['job_metadata']) != len(expected_ids): core.fail('graph_binding_invalid')
        for value in bound['job_metadata']:
            if expected_ids.pop(value['job_id'], None) != value['kind']: core.fail('graph_binding_invalid')
            if _job_metadata(application, value['job_id'], repo, value['kind'], check) != value: core.fail('source_changed')
        # Authenticate recorded parent/job and assessment receipt commitments
        # without reopening its private assessment or upstream original bodies.
        # Intake and signed snapshot/restore perform the full physical closure.
        expected = bound['assessment_receipt']
        receipt = application.evidence._record(repo, expected['reference']['id'])
        if budget is not None: budget(len(canonical_json(receipt).encode()))
        if (_assessment_reference(receipt) != expected
                or receipt['content_digest'] != bound['parent']['assessment_content_digest']
                or _receipt_digest(receipt) != bound['parent']['assessment_receipt_digest']): core.fail('source_changed')
        _check(check)
        return
    expected_ids = {bound['report_job_id']: 'prepare_proposal', bound['parent']['job_id']: 'assess_evidence'}
    capture = bound['parent']['ci_capture']
    if capture is not None: expected_ids[capture['job_id']] = 'collect_ci'
    if len(bound['job_metadata']) != len(expected_ids): core.fail('graph_binding_invalid')
    for value in bound['job_metadata']:
        if expected_ids.pop(value['job_id'], None) != value['kind']: core.fail('graph_binding_invalid')
        if _job_metadata(application, value['job_id'], repo, value['kind'], check) != value: core.fail('source_changed')
    receipt = parents._record(application, repo, bound['parent']['input']['reference']['id'])
    if budget is not None: budget(len(canonical_json(receipt).encode()))
    if parents._projection(receipt) != bound['parent']['input']: core.fail('source_changed')
    if capture is not None:
        archive = parents._record(application, repo, capture['archive']['reference']['id'])
        if budget is not None: budget(len(canonical_json(archive).encode()))
        if parents._projection(archive) != capture['archive']: core.fail('source_changed')
    _check(check)


def _joined_graph(application, repo, identifier, *, verify_originals=False, check=None):
    report = reports._proposal(application, application.jobs.get(identifier))
    if report['repository_id'] != repo or report['payload'].get('export_profile') != joined_core.EXPORT_PROFILE: joined_core.fail('report_profile_invalid')
    if verify_originals:
        # Use the very parent compared to the verified private assessment.
        _, parent, actual = reports._validate_completed_with_parent(application, report,
            live=False, verify_originals=True, check=check)
    else:
        parent, actual = reports._parent(application, repo, report['payload']['evaluation_job_id'],
            verify_originals=False, check=check, profile=joined_core.EXPORT_PROFILE)
        reports._validate_plan(report, report['result']['native_export'])
    projections = []
    for item in report['result']['plan']['files']:
        if item['path'].endswith('/assessment.json'):
            raw = base64.b64decode(item['content_base64'], validate=True)
            if len(raw) > joined_core.CAPS['projection']: joined_core.fail('projection_limit', 413)
            value = json.loads(raw)
            if raw != (canonical_json(value) + '\n').encode(): joined_core.fail('projection_invalid')
            projections.append((value, raw))
    if len(projections) != 1: joined_core.fail('projection_invalid')
    projection, raw = projections[0]
    record = joined_core.build_record(report=report, parent=parent, parent_binding=actual, projection=projection, projection_sha512=hashlib.sha512(raw).hexdigest())
    field = 'verification' if parent['kind'] == 'verify_evidence' else 'assessment'
    receipt = application.evidence._record(repo, parent['result'][field + '_evidence_id'])
    bound = {'profile': joined_core.PROFILE, 'report_job_id': report['id'], 'report_result_digest': digest(report['result']),
        'report_payload_digest': digest(report['payload']), 'parent': deepcopy(actual), 'record_digest': digest(record),
        'semantic_digest': record['source']['semantic_digest'], 'assessment_receipt': _assessment_reference(receipt),
        'job_metadata': [_job_metadata(application, report['id'], repo, 'prepare_proposal', check), _job_metadata(application, parent['id'], repo, parent['kind'], check)]}
    return report, parent, record, bound


def _graph(application, repo, identifier, *, verify_originals=False, check=None, profile=PROFILE):
    if profile == joined_core.PROFILE:
        return _joined_graph(application, repo, identifier, verify_originals=verify_originals, check=check)
    core = _profile_core(profile)
    _check(check); report = reports._proposal(application, application.jobs.get(identifier))
    export_profile = measured_core.EXPORT_PROFILE if profile == measured_core.PROFILE else parents.PROFILE
    if report['repository_id'] != repo or report['payload'].get('export_profile') != export_profile:
        core.fail('report_profile_invalid')
    if profile == measured_core.PROFILE and verify_originals:
        manifest, parent, actual = reports._validate_completed_with_parent(application, report,
            live=False, verify_originals=True, check=check)
    else:
        parent, actual = reports._parent(application, repo, report['payload']['evaluation_job_id'],
            verify_originals=False, check=check, validate_shape=False, profile=export_profile)
    if profile == PROFILE:
        value = parent['result']['evaluation']; binding = value['binding']
        if (binding['domain'] != 'devsecops' or binding['profile'] != 'released-l1'
                or type(binding['selected_item_count']) is not int or binding['selected_item_count'] != 16
                or binding['baseline'] != core.BASELINE or binding['authority'] != 'released_snapshot'):
            core.fail('source_profile_unsupported')
    if profile != measured_core.PROFILE or not verify_originals:
        manifest = report['result'].get('native_export')
    if (type(manifest) is not dict or manifest.get('profile') != export_profile
            or manifest.get('classification') != 'derived_report'
            or manifest.get('parent') != actual or manifest.get('binding') != report['payload']['export_binding']
            or actual != report['payload']['export_binding']['parent']
            or report['payload']['parent_result_digest'] != actual['result_digest']):
        core.fail('report_binding_invalid')
    if verify_originals:
        if profile != measured_core.PROFILE:
            reports._validate_completed(application, report, live=False, verify_originals=True, check=check)
    else:
        # Only bounded public files and authenticated small job/receipt facts.
        reports._validate_plan(report, manifest)
    projection = None; raw = None
    for item in report['result']['plan']['files']:
        if item['path'].endswith('/assessment.json'):
            raw = base64.b64decode(item['content_base64'], validate=True)
            if len(raw) > 128 * 1024: core.fail('projection_limit', 413)
            projection = json.loads(raw)
    if projection is None or raw != (canonical_json(projection) + '\n').encode('utf-8'):
        core.fail('projection_invalid')
    record = core.build_record(report=report, parent=parent, parent_binding=actual,
        projection=projection, projection_sha512=hashlib.sha512(raw).hexdigest())
    bound = {'report_job_id': report['id'], 'report_result_digest': digest(report['result']),
        'report_payload_digest': digest(report['payload']), 'parent': deepcopy(actual),
        'record_digest': digest(record), 'semantic_digest': record['source']['semantic_digest'],
        'job_metadata': [_job_metadata(application, report['id'], repo, 'prepare_proposal', check),
                         _job_metadata(application, parent['id'], repo, parent['kind'], check)]}
    if profile == measured_core.PROFILE:
        receipt = application.evidence._record(repo, parent['result']['assessment_evidence_id'])
        bound['assessment_receipt'] = _assessment_reference(receipt)
    if profile != measured_core.PROFILE and actual['ci_capture'] is not None:
        bound['job_metadata'].append(_job_metadata(application, actual['ci_capture']['job_id'], repo, 'collect_ci', check))
    _check(check)
    return report, parent, record, bound


@_boundary
def prepare(application, repository_id, payload, *, actor):
    core = _request(payload); application.assert_operating_lease()
    application.jobs.repository(repository_id)
    if not callable(application.authorize): core.fail('live_authority_required', 503)
    application.authorize({'kind': KIND, 'repository_id': repository_id, 'actor': actor})
    _, _, _, graph = _graph(application, repository_id, payload['report_job_id'], profile=core.PROFILE)
    return {**deepcopy(payload), 'intake_binding': {'schema_version': 1, 'profile': core.PROFILE,
        'graph': graph, 'source': source_binding(profile=core.PROFILE)}}


def _receipt_digest(receipt):
    return digest({key: value for key, value in receipt.items() if key != 'verification'})


def _ref(receipt):
    return {'profile': 'axiom-evidence-v1', 'id': receipt['id'],
        'content_digest': deepcopy(receipt['content_digest']), 'receipt_digest': _receipt_digest(receipt)}


def _assessment_reference(receipt):
    if type(receipt.get('size_bytes')) is not int or not 0 <= receipt['size_bytes'] <= measured_core.ASSESSMENT_BYTES:
        core.fail('source_limit', 413)
    return {'reference': _ref(receipt), 'size_bytes': receipt['size_bytes']}


def _purpose(purpose, profile):
    if profile == joined_core.PROFILE:
        return {RECORD_PURPOSE:'native-manual-joined-record-v1', ATTEMPT_PURPOSE:'native-manual-joined-attempt-v1', CONFLICT_PURPOSE:'native-manual-joined-conflict-v1'}.get(purpose, purpose)
    return purpose


def _slot_id(repo, purpose, key, *, profile=PROFILE):
    purpose = _purpose(purpose, profile)
    return digest(['AXIOM-DETERMINISTIC-RECEIPT-ID-v1', purpose, repo, key])[:32]


def _metadata(classification, processing_key, phase=None, owned_core=None, *, profile=PROFILE):
    core = _profile_core(profile)
    value = {'profile': core.PROFILE, 'classification': classification, 'processing_key': processing_key}
    if phase is not None: value['phase'] = phase
    if phase == 'finished':
        if type(owned_core) is not dict: core.fail('owned_core_reference_required')
        value['owned_core'] = deepcopy(owned_core)
    elif owned_core is not None: core.fail('owned_core_reference_unexpected')
    return value


def _core_reference(reference, repo, processing, *, profile=PROFILE):
    if (type(processing) is not str or not re.fullmatch('[a-f0-9]{64}', processing)
            or type(reference) is not dict or set(reference) != {'profile', 'id', 'content_digest', 'receipt_digest'}
            or reference['profile'] != 'axiom-evidence-v1'
            or reference['id'] != _slot_id(repo, RECORD_PURPOSE, processing, profile=profile)
            or type(reference['receipt_digest']) is not str or not re.fullmatch('[a-f0-9]{128}', reference['receipt_digest'])
            or type(reference['content_digest']) is not dict or set(reference['content_digest']) != {'algorithm', 'value'}
            or reference['content_digest']['algorithm'] != 'sha512'
            or type(reference['content_digest']['value']) is not str or not re.fullmatch('[a-f0-9]{128}', reference['content_digest']['value'])):
        core.fail('owned_core_reference_invalid')
    return deepcopy(reference)


def _verify_receipt_binding(receipt, repo, purpose, key, metadata):
    purpose = _purpose(purpose, metadata['profile'])
    expected = {'version': 1, 'purpose': purpose, 'key': key, 'repository_id': repo, 'profile': _profile_core(metadata['profile']).PROFILE}
    actual = deepcopy(receipt['metadata']); reserved = actual.pop('_deterministic_receipt', None)
    if actual.get('phase') == 'finished':
        _core_reference(actual.get('owned_core'), repo, actual.get('processing_key'), profile=metadata['profile'])
    if (receipt['repository_id'] != repo or receipt['id'] != _slot_id(repo, purpose, key)
            or canonical_json(actual) != canonical_json(metadata)
            or canonical_json(reserved) != canonical_json(expected)): core.fail('receipt_binding_invalid')


def _read_slot(application, repo, reference, purpose, key, metadata, definition, check=None, budget=None):
    core = _profile_core(metadata['profile'])
    _check(check)
    receipt = application.evidence._record(repo, reference['id'])
    if budget is not None: budget(len(canonical_json(receipt).encode()))
    if type(receipt.get('size_bytes')) is not int or not 0 <= receipt['size_bytes'] <= core.CAPS[definition]:
        core.fail('receipt_limit', 413)
    _verify_receipt_binding(receipt, repo, purpose, key, metadata)
    raw, actual = application.evidence.get(repo, reference['id']); _check(check)
    if budget is not None: budget(len(raw) + len(canonical_json(actual).encode()))
    _verify_receipt_binding(actual, repo, purpose, key, metadata)
    if _ref(actual) != reference or _ref(receipt) != reference or len(raw) > core.CAPS[definition]:
        core.fail('receipt_changed')
    value = json.loads(raw)
    if raw != core.encoded(value, core.CAPS[definition]): core.fail('receipt_content_invalid')
    getattr(core, 'validate_' + definition)(value)
    return value, actual


def _claim(application, job):
    events = application.jobs.events(job['id'])
    starts = [event for event in events if event['kind'] == 'started']
    if len(starts) != job['attempt'] or not starts: core.fail('attempt_context_invalid')
    return starts[-1]['timestamp']


def _admission_token(application, repo):
    # Raw SQL aggregate is ONLY an admission-change refusal hint. It does not
    # authenticate/classify jobs. The bounded preflight below performs that.
    with application.jobs.store.transaction(write=False) as session:
        row = session.execute('SELECT COUNT(*) AS count, MAX(id) AS last_id, MAX(updated_at) AS newest '
            'FROM (SELECT id,updated_at FROM axiom_runtime_jobs WHERE repository_id=? AND kind=? AND state=? '
            'ORDER BY id LIMIT ?) AS retained_admissions', (repo, KIND, 'succeeded', MAX_SCAN + 1)).fetchone()
        if row['count'] > MAX_SCAN: core.fail('history_scan_limit', 413)
        return row['count'], row['last_id'], row['newest']


def _current_admission_job(jobs, repository_id, listing, remaining):
    """Authenticate one consumed listing row; release its anchor lock before read()."""
    from . import recovery
    jobs._validate_identity_header(listing)
    if listing['repository_id'] != repository_id or listing['kind'] != KIND or listing['state'] != 'succeeded':
        core.fail('source_job_invalid')
    with jobs.store.transaction(write=False) as session:
        recovery.assert_anchor_closure(jobs, session)
        columns = jobs._snapshot_columns() if session.dialect == 'postgresql' else 'j.*'
        length = (lambda name: 'OCTET_LENGTH(j.' + name + ')') if session.dialect == 'postgresql' else (
            lambda name: 'LENGTH(CAST(j.' + name + ' AS BLOB))')
        sizes = length('payload') + '+' + length('result')
        # Reject oversized bodies in SQL, before their ciphertext crosses the
        # driver boundary. The accepted full PG row/events/approval still share
        # one statement snapshot; a second header-only statement can only refuse.
        row = session.execute('SELECT ' + columns + ' FROM axiom_runtime_jobs j WHERE j.id=? AND '
            + sizes + '<=?', (listing['id'], remaining)).fetchone()
        if row is None:
            headers = jobs._snapshot_columns(headers_only=True) if session.dialect == 'postgresql' else (
                'id,kind,repository_id,actor,idempotency_key,request_digest,plan_digest,header,state_document,'
                'state,created_at,updated_at,attempt,error,worker_id,lease_until,claim_token,cancellation_requested')
            info = session.execute('SELECT ' + headers + ',' + length('payload') + ' AS payload_bytes,'
                + length('result') + ' AS result_bytes FROM axiom_runtime_jobs j WHERE j.id=?',
                (listing['id'],)).fetchone()
            if info is None: core.fail('source_job_missing')
            jobs._validate_identity_header(info); jobs._validate_metadata_state(session, info); jobs._event_headers(session, info)
            if info['payload_bytes'] is None or info['result_bytes'] is None: core.fail('result_binding_invalid')
            if info['payload_bytes'] + info['result_bytes'] > remaining: core.fail('history_scan_limit', 413)
            core.fail('source_changed')
        jobs._validate_identity_header(row); jobs._validate_metadata_state(session, row); jobs._event_headers(session, row)
        scope = ('id', 'repository_id', 'kind', 'state', 'created_at')
        if any(row[key] != listing[key] for key in scope): core.fail('source_changed')
        if row['payload'] is None or row['result'] is None: core.fail('result_binding_invalid')
        # Raw ciphertext bounds precede _job/_validate_header payload decryption.
        size = len(row['payload'].encode()) + len(row['result'].encode())
        if size > remaining: core.fail('history_scan_limit', 413)
        job = jobs._job(session, row)
    return job, size


def _bind_admission_entry(job, entry):
    # read() independently reloads the job; bind that result to the authenticated
    # candidate before filtering profiles, deduplicating, or advancing a cursor.
    if (canonical_json(entry['record_reference']) != canonical_json(job['result']['record'])
            or canonical_json(entry['conflict_reference']) != canonical_json(job['result']['conflict'])):
        core.fail('source_changed')


def _prior_owned(application, repo, processing, check=None):
    """Authenticate earlier ownership before a deterministic put can create.

    This is deliberately bounded O(retained metadata), outside the DB fence.
    It prevents treating a lost receipt of a sealed earlier job as a new slot.
    """
    from . import recovery
    jobs, store = application.jobs, application.jobs.store
    token = _admission_token(application, repo)
    expected_core, consumed = None, 0
    def budget(amount):
        nonlocal consumed
        consumed += amount
        if consumed > SCAN_BYTES: core.fail('history_scan_limit', 413)
    with store.transaction(write=False) as session:
        recovery.assert_anchor_closure(jobs, session)
        columns = jobs._snapshot_columns(headers_only=True) if session.dialect == 'postgresql' else (
            'id,kind,repository_id,actor,idempotency_key,request_digest,plan_digest,header,state_document,'
            'state,created_at,updated_at,attempt,error,worker_id,lease_until,claim_token,cancellation_requested')
        rows = session.execute('SELECT ' + columns + ' FROM axiom_runtime_jobs j '
            'WHERE j.repository_id=? AND j.kind=? AND j.state=? ORDER BY j.id LIMIT ?',
            (repo, KIND, 'succeeded', MAX_SCAN + 1)).fetchall()
        if len(rows) > MAX_SCAN: core.fail('history_scan_limit', 413)
    # The listing transaction must release its anchor locks before strong read().
    for row in rows:
        _check(check)
        job, size = _current_admission_job(jobs, repo, row, SCAN_BYTES - consumed)
        budget(size)
        selected = _request(job['payload'], prepared=True); selected.validate_job_result(job['result'])
        actual_key = selected.identity(repo, job['payload']['report_job_id'])['processing_key']
        if actual_key != processing: continue
        entry = read(application, job, check=check, _budget=budget)
        _bind_admission_entry(job, entry)
        reference = entry['record_reference']
        if expected_core is not None and canonical_json(expected_core) != canonical_json(reference):
            core.fail('owned_core_binding_invalid')
        expected_core = reference
    if _admission_token(application, repo) != token: core.fail('admission_changed')
    _check(check)
    return token, expected_core


def _owned_core_metadata(application, repo, processing, reference, *, profile=PROFILE):
    if reference is None: return
    receipt = application.evidence._record(repo, reference['id'])
    _verify_receipt_binding(receipt, repo, RECORD_PURPOSE, processing,
        _metadata('recorded_manual_result', processing, profile=profile))
    if _ref(receipt) != reference: core.fail('owned_core_changed')


@_boundary
def execute(application, job, cancelled):
    core = _request(job['payload'], prepared=True)
    current = application.jobs.get(job['id'])
    if (current['kind'] != KIND or current['state'] not in ('running', 'cancellation_requested')
            or any(current[k] != job[k] for k in ('id', 'repository_id', 'actor', 'payload', 'attempt'))):
        core.fail('worker_context_changed')
    authority, fence = application.authorize, getattr(cancelled, 'publication_guard', None)
    if not callable(authority) or not callable(fence): core.fail('publication_fence_required', 503)
    deadline = time.monotonic() + 90
    def check():
        application.assert_operating_lease(); _check(cancelled)
        if time.monotonic() > deadline: core.fail('deadline_exceeded', 503)
        return False
    admission = None
    processing = None
    @contextmanager
    def publish_guard():
        check(); authority(job)
        with fence():
            check(); authority(job)
            if admission is None or _admission_token(application, job['repository_id']) != admission[0]:
                core.fail('admission_changed')
            _owned_core_metadata(application, job['repository_id'], processing, admission[1], profile=core.PROFILE)
            yield
            check()
    check(); authority(job)
    binding = job['payload']['intake_binding']
    if source_binding(check, profile=core.PROFILE) != binding['source']: core.fail('binding_changed')
    _, _, incoming, graph = _graph(application, job['repository_id'], job['payload']['report_job_id'],
        verify_originals=True, check=check, profile=core.PROFILE)
    if graph != binding['graph'] or source_binding(check, profile=core.PROFILE) != binding['source']: core.fail('binding_changed')
    processing = incoming['processing_key']; claim_time = _claim(application, job)
    admission = _prior_owned(application, job['repository_id'], processing, check)
    def put(value, purpose, key, definition, *, owned_core=None):
        check()
        purpose = _purpose(purpose, core.PROFILE)
        metadata = _metadata(value['classification'], processing, value.get('phase'), owned_core, profile=core.PROFILE)
        answer = application.evidence.put_deterministic(job['repository_id'], purpose=purpose, key=key,
            content=core.encoded(value, core.CAPS[definition]), metadata=metadata,
            check=check, publish_guard=publish_guard)
        receipt = answer['receipt']
        _verify_receipt_binding(receipt, job['repository_id'], purpose, key, metadata)
        if definition != 'record' and answer['outcome'] == 'conflict': core.fail('attempt_slot_conflict')
        return answer
    started = core.build_attempt(job=job, processing_key=processing, claim_time=claim_time, phase='started')
    start = put(started, ATTEMPT_PURPOSE, core.key([job['id'], job['attempt'], 'started']), 'attempt')
    result = put(incoming, RECORD_PURPOSE, processing, 'record')
    outcome = {'created': 'recorded', 'duplicate': 'duplicate', 'conflict': 'conflict'}[result['outcome']]
    conflict_ref = None
    if outcome == 'conflict':
        existing_ref = _ref(result['existing_receipt'])
        existing, _ = _read_slot(application, job['repository_id'], existing_ref, RECORD_PURPOSE, processing,
            _metadata('recorded_manual_result', processing, profile=core.PROFILE), 'record', check)
        conflict = core.build_conflict(existing, incoming)
        conflict_key = core.key([processing, existing['source']['semantic_digest'], incoming['source']['semantic_digest']])
        captured = put(conflict, CONFLICT_PURPOSE, conflict_key, 'conflict')
        conflict_ref = _ref(captured['receipt'])
    finished = core.build_attempt(job=job, processing_key=processing, claim_time=claim_time, phase='finished', outcome=outcome)
    finish = put(finished, ATTEMPT_PURPOSE, core.key([job['id'], job['attempt'], 'finished']), 'attempt',
        owned_core=_ref(result['receipt']))
    check(); authority(job)
    # Full graph was verified before publication; final small commitments detect
    # parent or source changes during the multi-slot commit without body-in-fence.
    if _graph(application, job['repository_id'], job['payload']['report_job_id'], check=check, profile=core.PROFILE)[3] != graph:
        core.fail('binding_changed')
    if source_binding(check, profile=core.PROFILE) != binding['source']: core.fail('binding_changed')
    return core.validate_job_result({'schema_version': 1, 'profile': core.PROFILE, 'classification': 'native_manual_intake',
        'outcome': outcome, 'processing_key': processing, 'record': _ref(result['receipt']),
        'attempts': {'started': _ref(start['receipt']), 'finished': _ref(finish['receipt'])}, 'conflict': conflict_ref,
        'source': {k: incoming['source'][k] for k in ('report_job_id', 'parent_job_id', 'report_result_digest', 'parent_result_digest')},
        'incoming_semantic_digest': incoming['source']['semantic_digest'],
        'governance_acceptance': False, 'blocking_authorized': False, 'producer_authority': False, 'freshness_renewed': False})


@_boundary
def read(application, intake_job, *, verify_originals=False, check=None, _budget=None):
    core = _profile_core(PROFILE)
    job = application.jobs.get(intake_job['id'] if isinstance(intake_job, dict) else intake_job)
    if job['kind'] != KIND or job['state'] != 'succeeded': core.fail('intake_job_invalid')
    core = _request(job['payload'], prepared=True); result = core.validate_job_result(job['result'])
    graph = job['payload']['intake_binding']['graph']
    _recorded_graph(application, job['repository_id'], graph, check, _budget)
    incoming = None
    if verify_originals:
        _, _, incoming, current_graph = _graph(application, job['repository_id'], job['payload']['report_job_id'],
            verify_originals=True, check=check, profile=core.PROFILE)
        if current_graph != graph: core.fail('source_changed')
    if result['incoming_semantic_digest'] != graph['semantic_digest']: core.fail('source_changed')
    processing = core.identity(job['repository_id'], job['payload']['report_job_id'])['processing_key']
    expected_source = {'report_job_id': graph['report_job_id'], 'parent_job_id': graph['parent']['job_id'],
        'report_result_digest': graph['report_result_digest'], 'parent_result_digest': graph['parent']['result_digest']}
    if result['processing_key'] != processing or result['source'] != expected_source: core.fail('result_binding_invalid')
    record, _ = _read_slot(application, job['repository_id'], result['record'], RECORD_PURPOSE, processing,
        _metadata('recorded_manual_result', processing, profile=core.PROFILE), 'record', check, _budget)
    if record['processing_key'] != processing: core.fail('record_binding_invalid')
    claim_time = _claim(application, job)
    for phase in ('started', 'finished'):
        expected = core.build_attempt(job=job, processing_key=processing, claim_time=claim_time, phase=phase,
            outcome=result['outcome'] if phase == 'finished' else None)
        actual, _ = _read_slot(application, job['repository_id'], result['attempts'][phase], ATTEMPT_PURPOSE,
            core.key([job['id'], job['attempt'], phase]), _metadata('local_native_intake_attempt', processing, phase,
                result['record'] if phase == 'finished' else None, profile=core.PROFILE), 'attempt', check, _budget)
        if actual != expected: core.fail('attempt_binding_invalid')
    if result['outcome'] == 'conflict':
        key = core.key([processing, record['source']['semantic_digest'], result['incoming_semantic_digest']])
        actual, _ = _read_slot(application, job['repository_id'], result['conflict'], CONFLICT_PURPOSE,
            key, _metadata('manual_result_conflict', processing, profile=core.PROFILE), 'conflict', check, _budget)
        if (actual['existing_record_digest'] != digest(record) or actual['incoming_record_digest'] != graph['record_digest']
                or actual['existing_semantic_digest'] != record['source']['semantic_digest']
                or actual['incoming_semantic_digest'] != result['incoming_semantic_digest']
                or actual['processing_key'] != processing or actual['repository_id'] != job['repository_id']
                or actual['source_report_job_id'] != job['payload']['report_job_id']): core.fail('conflict_binding_invalid')
        if incoming is not None and actual != core.build_conflict(record, incoming): core.fail('conflict_binding_invalid')
    elif digest(record) != graph['record_digest'] or record['source']['semantic_digest'] != result['incoming_semantic_digest']:
        core.fail('record_binding_invalid')
    return core.project_record(record, result['record'], job['id'], conflict_ref=result['conflict'],
        **({'recorded_intake_at': claim_time} if core is joined_core else {}))


def _cursor(store, repo, value=None, *, position=None, profile=PROFILE):
    selected = _profile_core(profile)
    table = ('native-manual-joined-history-cursors-v1' if profile == joined_core.PROFILE else CURSOR_TABLE if profile == PROFILE else 'native-manual-measured-history-cursors-v1'
        if profile == measured_core.PROFILE else 'native-manual-domain-history-cursors-v1')
    if store.encrypted is not True: core.fail('encrypted_store_required', 503)
    if position is not None:
        return store.encode_document({'profile': selected.PROFILE, 'repository_id': repo, 'position': list(position)},
            table=table, column=CURSOR_COLUMN, record_id=repo)
    if value is None: return None
    if type(value) is not str or len(value.encode('utf-8')) > 4096: core.fail('cursor_invalid', 400)
    try:
        envelope = json.loads(value)
        if type(envelope) is not dict or envelope.get('encryption') != 'A256GCM': core.fail('cursor_invalid', 400)
        obj = store.decode_document(value, table=table, column=CURSOR_COLUMN, record_id=repo)
        if set(obj) != {'profile', 'repository_id', 'position'} or obj['profile'] != selected.PROFILE or obj['repository_id'] != repo:
            core.fail('cursor_invalid', 400)
        created, identifier = obj['position']
        import math
        if type(created) not in (int, float) or not math.isfinite(created) or type(identifier) is not str or not re.fullmatch('job_[a-f0-9]{32}', identifier):
            core.fail('cursor_invalid', 400)
        return created, identifier
    except (ValueError, KeyError, TypeError, RuntimeFault): core.fail('cursor_invalid', 400)


@_boundary
def history(application, repository_id, *, limit=20, cursor=None, profile=PROFILE):
    from . import recovery
    from lib.portable_intake.candidate_index import project_native_manual, project_native_manual_domain
    selected = _profile_core(profile)
    if type(limit) is not int or not 1 <= limit <= 20: core.fail('limit_invalid', 400)
    application.jobs.repository(repository_id)
    jobs, store = application.jobs, application.jobs.store
    position = _cursor(store, repository_id, cursor, profile=profile)
    entries, seen, consumed = [], set(), 0
    def budget(amount):
        nonlocal consumed
        consumed += amount
        if consumed > SCAN_BYTES: core.fail('history_scan_limit', 413)
    next_cursor = None
    # Only small owned job/record material is decoded, never private report files.
    # Existing global recovery/event costs remain; this is not O(page) history.
    with store.transaction(write=False) as session:
        recovery.assert_anchor_closure(jobs, session)
        columns = jobs._snapshot_columns(headers_only=True) if session.dialect == 'postgresql' else (
            'id,kind,repository_id,actor,idempotency_key,request_digest,plan_digest,header,state_document,'
            'state,created_at,updated_at,attempt,error,worker_id,lease_until,claim_token,cancellation_requested')
        query = 'SELECT ' + columns + ' FROM axiom_runtime_jobs j WHERE j.repository_id=? AND j.kind=? AND j.state=?'
        parameters = [repository_id, KIND, 'succeeded']
        # Reconstruct the bounded seen-reference set before the cursor too.
        # A SQL suffix alone could show an old redelivery again on a later page.
        query += ' ORDER BY j.created_at DESC,j.id DESC LIMIT ?'; parameters.append(MAX_SCAN + 1)
        headers = session.execute(query, tuple(parameters)).fetchall()
    # Never hold the listing/own-row transaction across read() and its fresh connection.
    for index, row in enumerate(headers):
        if index >= MAX_SCAN: core.fail('history_scan_limit', 413)
        job, _ = _current_admission_job(jobs, repository_id, row, SCAN_BYTES - consumed)
        budget(len(canonical_json(job['payload']).encode()) + len(canonical_json(job['result']).encode()))
        # read() reauthenticates actual source metadata but no raw/derived bodies.
        entry = read(application, job, _budget=budget)
        _bind_admission_entry(job, entry)
        budget(len(_profile_core(job['payload']['profile']).encoded(entry, _profile_core(job['payload']['profile']).CAPS['record'])))
        if job['payload']['profile'] != selected.PROFILE: continue
        if consumed > SCAN_BYTES: core.fail('history_scan_limit', 413)
        unique = (entry['record_reference']['id'], entry['conflict_reference']['id'] if entry['conflict_reference'] else None)
        if position is not None and (row['created_at'], row['id']) >= position:
            seen.add(unique)
            continue
        if unique not in seen:
            if len(entries) == limit:
                next_cursor = _cursor(store, repository_id, position=last_position, profile=profile)
                break
            if selected is joined_core:
                try: joined_core.project_history([*entries, entry], repository_id=repository_id)
                except RuntimeFault as error:
                    if error.code not in ('native_manual_joined_byte_limit','native_manual_joined_structure_limit') or not entries: raise
                    next_cursor = _cursor(store, repository_id, position=last_position, profile=profile)
                    break
            seen.add(unique); entries.append(entry)
        last_position = (row['created_at'], row['id'])
    project = (joined_core.project_history if profile == joined_core.PROFILE else project_native_manual if profile == PROFILE else measured_core.project_history
        if profile == measured_core.PROFILE else project_native_manual_domain)
    return project(entries, repository_id=repository_id, next_cursor=next_cursor)


@_boundary
def validate_snapshot(application, job, *, check=None):
    core = _profile_core(PROFILE)
    actual = application.jobs.get(job['id'])
    if actual['repository_id'] != job['repository_id'] or actual['kind'] != KIND: core.fail('intake_job_invalid')
    core = _request(actual['payload'], prepared=True)
    if actual['state'] == 'succeeded':
        # Terminal refs are mandatory; all earlier present own slots are also
        # checked below, so a later successful retry cannot hide old corruption.
        read(application, actual, verify_originals=False, check=check)
    # Validate genuine historical source closure for interrupted/failed jobs too.
    # Present attempt slots authenticate; no absent slot is invented as success.
    _, _, record, graph = _graph(application, actual['repository_id'], actual['payload']['report_job_id'], verify_originals=True, check=check, profile=core.PROFILE)
    if graph != actual['payload']['intake_binding']['graph']: core.fail('source_changed')
    from .evidence import EvidenceError
    starts = [event for event in application.jobs.events(actual['id']) if event['kind'] == 'started']
    if len(starts) != actual['attempt']: core.fail('attempt_context_invalid')
    for number, event in enumerate(starts, 1):
        started_seen = False
        for phase in ('started', 'finished'):
            key = core.key([actual['id'], number, phase]); identifier = _slot_id(actual['repository_id'], ATTEMPT_PURPOSE, key, profile=core.PROFILE)
            try: receipt = application.evidence._record(actual['repository_id'], identifier)
            except EvidenceError as error:
                if str(error) != 'evidence_not_found': raise
                continue
            owned_core = (_core_reference(receipt['metadata'].get('owned_core'), actual['repository_id'], record['processing_key'], profile=core.PROFILE)
                          if phase == 'finished' else None)
            attempt, _ = _read_slot(application, actual['repository_id'], _ref(receipt), ATTEMPT_PURPOSE, key,
                _metadata('local_native_intake_attempt', record['processing_key'], phase, owned_core, profile=core.PROFILE), 'attempt', check)
            expected_job = {**actual, 'attempt': number}
            if attempt != core.build_attempt(job=expected_job, processing_key=record['processing_key'], claim_time=event['timestamp'],
                    phase=phase, outcome=attempt['outcome']): core.fail('attempt_binding_invalid')
            if phase == 'started': started_seen = True
            elif not started_seen: core.fail('attempt_binding_invalid')
            if phase == 'finished':
                processing = record['processing_key']
                retained, _ = _read_slot(application, actual['repository_id'], owned_core, RECORD_PURPOSE,
                    processing, _metadata('recorded_manual_result', processing, profile=core.PROFILE), 'record', check)
                if attempt['outcome'] == 'conflict':
                    conflict = core.build_conflict(retained, record)
                    conflict_key = core.key([processing, retained['source']['semantic_digest'], record['source']['semantic_digest']])
                    receipt = application.evidence._record(actual['repository_id'],
                        _slot_id(actual['repository_id'], CONFLICT_PURPOSE, conflict_key, profile=core.PROFILE))
                    observed, _ = _read_slot(application, actual['repository_id'], _ref(receipt), CONFLICT_PURPOSE,
                        conflict_key, _metadata('manual_result_conflict', processing, profile=core.PROFILE), 'conflict', check)
                    if observed != conflict: core.fail('conflict_binding_invalid')
                elif retained != record: core.fail('record_binding_invalid')
    return True
