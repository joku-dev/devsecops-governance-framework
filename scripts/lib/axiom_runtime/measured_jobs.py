"""Durable receipt/parent-bound measured jobs, never caller-supplied authority."""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import io
import re

from .contracts import JobCancelled, RuntimeFault, canonical_json, digest, label, repository_identity
from .crypto import canonical_bytes
from .evidence import EvidenceError
from .originals import PROFILE as STREAM_PROFILE
from . import provider_fact_jobs

KIND = 'assess_measured'
PROFILE = 'ha-cpswms-l1-measured-v2'
LEGACY_PROFILE = 'axiom-evidence-v1'
PUBLIC_FIELDS = frozenset(('profile', 'scope', 'run_facts_job_id', 'source_job_id', 'originals'))
OPTIONAL_FIELDS = frozenset(('baseline_run_facts_job_id',))
PREPARED_FIELDS = frozenset(('input_binding', 'domain_binding'))
FACT_LIMIT = 4 * 1024**2


def _fail(code, status=409): raise RuntimeFault('measured_job_' + code, status)


def _cancel(application, cancelled):
    application.assert_operating_lease()
    if cancelled(): raise JobCancelled(cleanup_confirmed=True)


def _same(left, right): return canonical_json(left) == canonical_json(right)


def _reference(value):
    if (type(value) is not dict or set(value) != {'profile', 'id'}
            or value.get('profile') not in (LEGACY_PROFILE, STREAM_PROFILE)
            or type(value.get('id')) is not str or not re.fullmatch('[a-f0-9]{32}', value['id'])):
        _fail('reference_invalid', 400)
    return value


def _request(payload, *, prepared=False):
    if (type(payload) is not dict or not PUBLIC_FIELDS <= payload.keys()
            or set(payload) - PUBLIC_FIELDS - OPTIONAL_FIELDS - (PREPARED_FIELDS if prepared else set())
            or prepared and not PREPARED_FIELDS <= payload.keys()
            or payload.get('profile') != PROFILE or payload.get('scope') not in ('selected_measured', 'container_verified')
            or type(payload.get('originals')) is not dict):
        _fail('request_invalid', 400)
    for key in ('run_facts_job_id', 'source_job_id', 'baseline_run_facts_job_id'):
        if key in payload and (type(payload[key]) is not str or not re.fullmatch('job_[a-f0-9]{32}', payload[key])):
            _fail('parent_invalid', 400)
    for reference in payload['originals'].values(): _reference(reference)


def _parent(application, repo, job_id, kind):
    parent = application.jobs.get(job_id)
    if parent['repository_id'] != repo or parent['kind'] != kind or parent['state'] != 'succeeded':
        _fail('parent_invalid')
    return parent


def _receipt_digest(receipt):
    return digest({key: value for key, value in receipt.items() if key != 'verification'})


def _receipt(application, repo, reference):
    _reference(reference)
    try:
        if reference['profile'] == STREAM_PROFILE:
            receipt = application.originals.get_receipt(repo, reference['id'])
        else:
            _, receipt = application.evidence.get(repo, reference['id'])
        if receipt['repository_id'] != repo or receipt['id'] != reference['id']:
            _fail('reference_context_mismatch')
        return receipt
    except EvidenceError:
        _fail('reference_not_found', 404)


def _projection(receipt, reference):
    return {'reference': deepcopy(reference), 'content_digest': receipt['content_digest'],
        'sha256': receipt.get('sha256'), 'size_bytes': receipt['size_bytes'],
        'receipt_digest': _receipt_digest(receipt), 'verification': deepcopy(receipt['verification'])}


def _read_fact(application, repo, reference, cancelled):
    if reference['profile'] != STREAM_PROFILE: _fail('provider_original_profile_invalid')
    with application.originals.open_verified(repo, reference['id'], check=lambda: _cancel(application, cancelled)) as original:
        if original.size_bytes > FACT_LIMIT: _fail('provider_facts_byte_limit', 413)
        raw = original.stream.read(FACT_LIMIT + 1)
        if len(raw) > FACT_LIMIT: _fail('provider_facts_byte_limit', 413)
    from .application import strict_json
    try: value = strict_json(raw)
    except (ValueError, TypeError, UnicodeError, RecursionError): _fail('provider_json_invalid')
    if type(value) is not dict: _fail('provider_json_invalid')
    return value


def _fact_parent(application, repo, job_id, kind, cancelled, *, read):
    parent = _parent(application, repo, job_id, kind)
    provider_fact_jobs.validate_snapshot(application, parent)
    result = parent['result']; reference = _reference(result['original_reference'])
    receipt = _receipt(application, repo, reference)
    if (result.get('authority') != 'provider_observed' or result.get('governance_assessment') is not False
            or result.get('blocking_authorized') is not False): _fail('provider_authority_invalid')
    binding = {'job_id': parent['id'], 'result_digest': digest(result),
               'reference': reference, 'receipt_digest': _receipt_digest(receipt)}
    return parent, receipt, _read_fact(application, repo, reference, cancelled) if read else None, binding


def _stream_custody(application, repo, receipt, reference, role, parents):
    metadata = receipt['metadata']
    if metadata.get('origin') != 'ci_artifact_acquisition_stream': _fail('provider_member_required')
    from . import ci_original_jobs
    parent = _parent(application, repo, metadata.get('capture_job_id'), ci_original_jobs.KIND)
    if parent['id'] not in parents: ci_original_jobs.validate_snapshot(application, parent)
    result, selector = parent['result'], parent['payload']
    if (result.get('profile') != 'ci-original-archive-stream-v1' or result.get('repository_id') != repo
            or result.get('governance_assessment') is not False or result.get('blocking_authorized') is not False):
        _fail('ci_parent_invalid')
    acquisition = result['acquisition']; archive_ref = _reference(result['archive_reference'])
    matches = [row for row in result['members'] if _same(row.get('reference'), reference)]
    if len(matches) != 1: _fail('ci_member_missing_or_duplicate')
    member = matches[0]
    if (member['name'] != role.split('/', 1)[1]
            or metadata != ci_original_jobs.member_metadata(acquisition, member['name'], archive_ref)
            or any(member.get(key) != value for key, value in (
                ('content_digest', receipt['content_digest']), ('sha256', receipt['sha256']),
                ('size_bytes', receipt['size_bytes']), ('receipt_digest', _receipt_digest(receipt))))):
        _fail('ci_member_binding_mismatch')
    archive = _receipt(application, repo, archive_ref)
    if (archive['metadata'] != ci_original_jobs.archive_metadata(acquisition)
            or acquisition['origin'] != 'ci_artifact_acquisition_stream' or acquisition['capture_job_id'] != parent['id']
            or acquisition['archive_sha256'] != 'sha256:' + archive['sha256']):
        _fail('ci_archive_binding_mismatch')
    ci, artifact = acquisition['ci'], acquisition['artifact']
    if (any(ci[key] != selector[key] for key in ('run_id', 'attempt', 'revision'))
            or artifact['id'] != selector['artifact_id'] or acquisition['requested_job']['id'] != selector['job_id']
            or artifact['run_id'] != ci['run_id'] or artifact['revision'] != ci['revision']
            or artifact.get('digest') is not None and artifact['digest'] != acquisition['archive_sha256']):
        _fail('ci_parent_context_mismatch')
    parents[parent['id']] = digest(result)
    return {**deepcopy(acquisition), 'capture_result_digest': digest(result), 'archive_reference': archive_ref,
            'archive_receipt_digest': _receipt_digest(archive), 'member': member['name']}


def _role_custody(application, repo, receipt, reference, role, parents, cancelled):
    if reference['profile'] == STREAM_PROFILE:
        return _stream_custody(application, repo, receipt, reference, role, parents)
    from .evidence_assurance_jobs import _ci_acquisition
    if cancelled(): raise JobCancelled(cleanup_confirmed=True)
    raw, current = application.evidence.get(repo, reference['id'])
    if cancelled(): raise JobCancelled(cleanup_confirmed=True)
    if not _same({key: value for key, value in current.items() if key != 'verification'},
                 {key: value for key, value in receipt.items() if key != 'verification'}): _fail('legacy_receipt_changed')
    custody = _ci_acquisition(application, repo, raw, receipt, cancelled)
    if custody is None or custody['member'] != role.split('/', 1)[1]: _fail('provider_member_required')
    parents[custody['capture_job_id']] = custody['capture_result_digest']
    return custody


def require_observed_archives(application, repo, observed, acquisitions, cancelled):
    """Compare separate GitHub fact and acquisition snapshots for a fresh use.

    Receipts authenticate archive length, not the length of a selected member.
    Cache only within this decision. Never fill gaps in the provider record.
    """
    if observed.get('profile') != 'github-actions-run-facts-v1':
        return
    by_id = {}
    if type(observed.get('artifacts')) is not list:
        _fail('observed_archive_mismatch')
    for row in observed['artifacts']:
        if type(row) is not dict or 'id' not in row:
            _fail('observed_archive_mismatch')
        key = str(row['id'])
        if key in by_id:
            _fail('observed_archive_mismatch')
        by_id[key] = row
    sizes, digests = {}, {}
    for acquired in acquisitions:
        if acquired is None or acquired.get('origin') == 'scm_source_acquisition':
            continue
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
        artifact = acquired['artifact']
        key = str(artifact['id'])
        row = by_id.get(key)
        checksum = acquired['archive_sha256']
        if (row is None or row.get('name') != artifact['name']
                or row.get('expired') is not False
                or row.get('digest') is not None and row['digest'] != checksum
                or digests.setdefault(key, checksum) != checksum):
            _fail('observed_archive_mismatch')
        size = row.get('size_in_bytes')
        if size is None:
            continue
        reference = acquired.get('archive_reference')
        if reference is None:
            reference = {'profile': LEGACY_PROFILE, 'id': acquired['archive_evidence_id']}
        identity = (reference['profile'], reference['id'], acquired['archive_receipt_digest'])
        if identity not in sizes:
            archive = _receipt(application, repo, reference)
            if _receipt_digest(archive) != acquired['archive_receipt_digest']:
                _fail('observed_archive_mismatch')
            sizes[identity] = archive['size_bytes']
        if type(size) is not int or size != sizes[identity]:
            _fail('observed_archive_mismatch')


def _input(application, repo, reference, facts, cancelled):
    from .measured_assurance import OriginalInput
    @contextmanager
    def reader():
        _cancel(application, cancelled)
        if reference['profile'] == STREAM_PROFILE:
            with application.originals.open_verified(repo, reference['id'], check=lambda: _cancel(application, cancelled)) as original:
                yield original.stream
        else:
            raw, _ = application.evidence.get(repo, reference['id'])
            with io.BytesIO(raw) as stream: yield stream
    return OriginalInput(facts, open_reader=reader)


def _budget(application):
    from .measured_assurance import DEFAULT_SMALL_BUDGET
    return getattr(application, 'measured_small_byte_budget', DEFAULT_SMALL_BUDGET)


def _load(application, repo, payload, cancelled, *, read=True, verify_originals=True, fresh_parent=False):
    from .measured_assurance import SELECTED_ROLES, CONTAINER_ROLES, LARGE_ROLES
    required = CONTAINER_ROLES if payload['scope'] == 'container_verified' else SELECTED_ROLES
    if set(payload['originals']) != required: _fail('role_set_invalid', 400)
    repository = application.jobs.repository(repo)
    if repository_identity(repository)[0] != repo: _fail('repository_mismatch')
    run_parent, run_receipt, observed, run_binding = _fact_parent(application, repo, payload['run_facts_job_id'],
        provider_fact_jobs.CI_KIND, cancelled, read=read or fresh_parent)
    source_parent, source_receipt, _, source_binding = _fact_parent(application, repo, payload['source_job_id'],
        provider_fact_jobs.SCM_KIND, cancelled, read=False)
    source = source_parent['result']['source_facts']
    source_ref = payload['originals']['repository/quality/traceability.json']
    if (source_ref != source_parent['result']['original_reference'] or source.get('path') != 'quality/traceability.json'
            or source.get('repository_id') != repo): _fail('source_role_binding_invalid')
    parents = {run_parent['id']: digest(run_parent['result']), source_parent['id']: digest(source_parent['result'])}
    receipts, inputs, small_total = {}, {}, 0
    for role, reference in sorted(payload['originals'].items()):
        if read: _cancel(application, cancelled)
        elif cancelled(): raise JobCancelled(cleanup_confirmed=True)
        receipt = _receipt(application, repo, reference)
        if cancelled(): raise JobCancelled(cleanup_confirmed=True)
        if role not in LARGE_ROLES:
            small_total += receipt['size_bytes']
            if read and small_total > _budget(application): _fail('small_aggregate_budget_exceeded', 413)
        facts = _projection(receipt, reference)
        if reference['profile'] == LEGACY_PROFILE:
            if cancelled(): raise JobCancelled(cleanup_confirmed=True)
            raw, _ = application.evidence.get(repo, reference['id']); facts['sha256'] = hashlib.sha256(raw).hexdigest()
            if cancelled(): raise JobCancelled(cleanup_confirmed=True)
        if role == 'repository/quality/traceability.json':
            if _receipt_digest(receipt) != _receipt_digest(source_receipt): _fail('source_receipt_changed')
            facts['custody'] = {'origin': 'scm_source_acquisition', **source_binding, 'source_facts': deepcopy(source)}
        else:
            facts['custody'] = _role_custody(application, repo, receipt, reference, role, parents, cancelled)
        if cancelled(): raise JobCancelled(cleanup_confirmed=True)
        receipts[role] = facts
        if read: inputs[role] = _input(application, repo, reference, facts, cancelled)
    baseline = None; baseline_binding = None
    if payload.get('baseline_run_facts_job_id'):
        parent, _, baseline_facts, baseline_binding = _fact_parent(application, repo, payload['baseline_run_facts_job_id'],
            provider_fact_jobs.CI_KIND, cancelled, read=read)
        parents[parent['id']] = digest(parent['result'])
        if read: baseline = baseline_facts['run']
    stable_receipts = {role: {key: value for key, value in facts.items() if key != 'verification'} for role, facts in receipts.items()}
    stable = {'repository_id': repo, 'profile': payload['profile'], 'scope': payload['scope'],
        'parents': parents, 'run': run_binding, 'source': source_binding, 'baseline': baseline_binding, 'roles': stable_receipts}
    if not read and fresh_parent:
        require_observed_archives(application, repo, observed,
                                  (row['custody'] for row in receipts.values()), cancelled)
    if not read:
        if verify_originals:
            closure = [run_binding['reference'], source_binding['reference']]
            if baseline_binding is not None: closure.append(baseline_binding['reference'])
            closure.extend(payload['originals'].values())
            closure.extend(row['custody']['archive_reference'] for row in receipts.values()
                           if row['custody'].get('archive_reference') is not None)
            seen = set()
            for reference in closure:
                if reference['profile'] == STREAM_PROFILE and reference['id'] not in seen:
                    application.originals.verify_closure(repo, reference['id'], check=cancelled)
                    seen.add(reference['id'])
        return None, None, digest(stable)
    if (observed.get('profile') != run_parent['result'].get('observed_profile')
            or observed.get('ci') != run_parent['result'].get('ci')): _fail('run_original_mismatch')
    run, ci = observed['run'], observed['ci']
    if source.get('commit') != run['head_sha']: _fail('source_commit_mismatch')
    artifacts = observed.get('artifacts', [])
    def artifact(name):
        matches = [row for row in artifacts if row.get('name') == name and row.get('expired') is False]
        if len(matches) != 1: _fail('artifact_ambiguous')
        return deepcopy(matches[0])
    report_artifact = artifact('l1-control-coverage')
    groups = {role.split('/', 1)[0] for role in required if not role.startswith(('report/', 'repository/'))}
    group_artifacts = {group: artifact('l1-' + group) for group in groups}
    for role, facts in receipts.items():
        if role.startswith('repository/'): continue
        custody = facts['custody']; acquired_ci = custody['ci']
        if any(acquired_ci.get(key) != ci.get(key) for key in ('provider', 'instance', 'native_id', 'path', 'run_id', 'attempt', 'revision')):
            _fail('ci_role_context_mismatch')
        expected = report_artifact if role.startswith('report/') else group_artifacts[role.split('/', 1)[0]]
        if str(custody['artifact']['id']) != str(expected['id']) or custody['artifact']['name'] != expected['name']:
            _fail('ci_role_artifact_mismatch')
        if custody.get('archive_sha256'):
            expected['verified_zip_sha256'] = custody['archive_sha256'].removeprefix('sha256:')
    require_observed_archives(application, repo, observed,
                              (row['custody'] for row in receipts.values()), cancelled)
    checks = {'producer_run_resolved': {'result': 'pass', 'evidence_refs': [run_binding['reference']['id']],
        'reason': 'Actual provider run facts were independently captured and their parent/receipt closure verified.'}}
    context = {'profile': PROFILE, 'scope': payload['scope'], 'repository': repository, 'run': run,
        'report_artifact': report_artifact, 'artifacts': group_artifacts, 'roles': receipts,
        'confidence': {'run': {'receipt_ref': run_binding['reference'], 'capture_job_id': run_parent['id'],
            'capture_result_digest': digest(run_parent['result']), 'observed_facts': observed},
            'traceability': {'receipt_ref': source_ref, 'commit': source['commit'], 'git_blob_sha1': source['git_blob_sha1'],
                'content_sha512': source['content_sha512'].removeprefix('sha512:')}, 'typed': [], 'checks': checks},
        'baseline_run': baseline}
    return inputs, context, digest(stable)


def prepare(application, repository_id, payload, *, actor=None):
    _request(payload)
    if actor is None: _fail('actor_required', 403)
    label(actor, maximum=1024, code='measured_actor_invalid')
    inputs, context, binding = _load(application, repository_id, payload, lambda: False)
    from .measured_assurance import prepare_measured
    domain_binding = prepare_measured(inputs, context, small_byte_budget=_budget(application))
    return {**deepcopy(payload), 'input_binding': binding, 'domain_binding': domain_binding}


def _metadata(job):
    return {'origin': 'measured_assurance', 'assessment_job_id': job['id'], 'profile': PROFILE,
        'scope': job['payload']['scope'], 'input_binding': job['payload']['input_binding'],
        'domain_binding': job['payload']['domain_binding']}


def execute(application, job, cancelled):
    _request(job['payload'], prepared=True)
    current = application.jobs.get(job['id'])
    if (current['kind'] != KIND or current['state'] not in ('running', 'cancellation_requested')
            or any(not _same(current[key], job[key]) for key in ('id', 'kind', 'repository_id', 'actor', 'payload'))):
        _fail('worker_context_changed')
    authority, guard = getattr(application, 'authorize', None), getattr(cancelled, 'publication_guard', None)
    if not callable(authority) or not callable(guard): _fail('live_authority_or_fence_required', 503)
    _cancel(application, cancelled); authority(job)
    inputs, context, binding = _load(application, job['repository_id'], job['payload'], cancelled)
    if binding != job['payload']['input_binding']: _fail('input_changed')
    from .measured_assurance import assess_measured
    result = assess_measured(inputs, context, expected_binding=job['payload']['domain_binding'],
        verified_at=datetime.now(timezone.utc).isoformat(), small_byte_budget=_budget(application), cancelled=cancelled)
    _cancel(application, cancelled); authority(job)
    with guard():
        _cancel(application, cancelled); authority(job)
        receipt = application.evidence.put(job['repository_id'], canonical_bytes(result), _metadata(job))
    return {'assessment': result, 'assessment_evidence_id': receipt['id'], 'assessment_content_digest': receipt['content_digest'],
            'derivation_authorized': False, 'blocking_authorized': False}


def validate_snapshot(application, job, *, verify_originals=True, check=None, fresh_parent=False):
    """Historical full closure by default, without newer models/grants/time rules.

    Trusted child preparation may check authenticated metadata only. A worker
    must request the full closure and pass its raising lease/cancellation check
    into every physical original verification. No HTTP field selects this mode.
    """
    if type(verify_originals) is not bool or check is not None and not callable(check):
        _fail('closure_options_invalid', 503)
    def checkpoint():
        if check is not None and check(): raise JobCancelled(cleanup_confirmed=True)
        return False
    checkpoint()
    _request(job['payload'], prepared=True)
    _, _, binding = _load(application, job['repository_id'], job['payload'], checkpoint,
                         read=False, verify_originals=verify_originals, fresh_parent=fresh_parent)
    if binding != job['payload']['input_binding']: _fail('historical_input_binding_mismatch')
    if job['state'] == 'succeeded':
        checkpoint()
        result = job['result']; raw, receipt = application.evidence.get(job['repository_id'], result['assessment_evidence_id'])
        checkpoint()
        if (raw != canonical_bytes(result['assessment']) or receipt['metadata'] != _metadata(job)
                or receipt['content_digest'] != result['assessment_content_digest']): _fail('historical_result_binding_mismatch')
