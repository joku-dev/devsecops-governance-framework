"""Versioned logical accepted-history frontier on the genuine job SQL fence.

The immutable legacy cutoff and this runtime's serialized head are explicit.
They are not global Git consensus or an independently anchored rollback clock.
Raw recorded Trust and the protected V1 replay implementation stay unchanged.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
import re

from lib.result_ledger import (REPLAY_CONTEXT_FIELDS, apply_replay_assessment,
                               replay_context, replay_key, subject_digests)
from .contracts import JobCancelled, RuntimeFault, canonical_json, digest

PROFILE = 'axiom-native-assurance-history-v1'
SCOPE = 'native-trust-v1'
EVENT = 'assurance_history_published'
HEAD_TABLE = 'axiom_runtime_assurance_history_heads'
ENTRY_TABLE = 'axiom_runtime_assurance_history_entries'
MAX_ENTRIES = 10000
MAX_CLAIMS = 256
MAX_ENTRY = 256 * 1024
MAX_VIEW = 64 * 1024**2
MAX_HEAD = 64 * 1024
MAX_WITNESS_EVENTS = 512
MAX_WITNESS_BYTES = 1024**2
GENESIS = digest({'profile': PROFILE, 'scope_id': SCOPE, 'genesis': True})
ENTRY_FIELDS = frozenset(('version', 'profile', 'id', 'scope_id', 'sequence', 'previous_digest',
    'entry_kind', 'repository_id', 'recorded_at', 'publication', 'job_plan_digest', 'payload'))
HEAD_FIELDS = frozenset(('version', 'profile', 'scope_id', 'sequence', 'head_digest', 'head_entry_id', 'legacy_sources'))
KINDS = frozenset(('capture', 'assessment'))


def fail(code, status=409):
    raise RuntimeFault('assurance_history_' + code, status)


def checkpoint(check):
    if check is not None and check(): raise JobCancelled(cleanup_confirmed=True)


def _encoded(value, maximum):
    raw = canonical_json(value).encode('utf-8')
    if len(raw) > maximum: fail('byte_limit', 413)
    return raw


def _hex(value, size=128):
    return type(value) is str and re.fullmatch('[a-f0-9]{' + str(size) + '}', value) is not None


def _job_id(value):
    return type(value) is str and re.fullmatch('job_[a-f0-9]{32}', value) is not None


def _time(value):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None: raise ValueError()
        return parsed
    except (AttributeError, TypeError, ValueError): fail('time_invalid')


@dataclass(frozen=True)
class CaptureClosure:
    entry_id: str
    descriptor: bytes
    native_claims: tuple[bytes, ...]
    native_gaps: tuple[bytes, ...]
    child_references: tuple[str, ...] = ()


@dataclass(frozen=True)
class HistoryView:
    """Immutable bytes from one authenticated SQL snapshot, not HTTP input."""
    head: bytes | None
    entries: tuple[bytes, ...]
    capture_closures: tuple[CaptureClosure, ...] = ()

    @property
    def token(self):
        return GENESIS if self.head is None else digest(_decode_json(self.head))

    @property
    def sequence(self):
        return 0 if self.head is None else _decode_json(self.head)['sequence']

    def documents(self):
        return tuple(_decode_json(raw) for raw in self.entries)


def _decode_json(raw):
    from .application import strict_json
    value = strict_json(raw)
    # canonical_json also refuses overflow-to-infinity and excessive depth.
    _encoded(value, MAX_ENTRY)
    return value


def _head(store, row):
    value = store.decode_document(row['document'], table='assurance_history_heads', column='document', record_id=row['scope_id'])
    if (type(value) is not dict or set(value) != HEAD_FIELDS or value['version'] != 1
            or value['profile'] != PROFILE or value['scope_id'] != SCOPE or row['scope_id'] != SCOPE
            or type(value['sequence']) is not int or value['sequence'] < 0
            or value['sequence'] != row['sequence'] or value['head_digest'] != row['head_digest']
            or not _hex(value['head_digest']) or type(value['legacy_sources']) is not list):
        fail('head_integrity', 503)
    _encoded(value, MAX_HEAD)
    seen = set()
    for source in value['legacy_sources']:
        if (type(source) is not dict or set(source) != {'source_id', 'revision', 'frontier_digest', 'capture_job_id'}
                or type(source['source_id']) is not str or not source['source_id'] or source['source_id'] in seen
                or type(source['revision']) is not str or not source['revision']
                or not _hex(source['frontier_digest']) or not _job_id(source['capture_job_id'])):
            fail('head_integrity', 503)
        seen.add(source['source_id'])
    return value


def _claim(value):
    required = {'domain', 'trust', 'origin_reference', 'context_status', 'reserve_eligible', 'gaps'}
    grouped = type(value) is dict and 'replay_protocol' in value
    if grouped:
        required |= {'profile', 'category', 'replay_protocol', 'group_reference'}
    if (type(value) is not dict or set(value) != required
            or value['domain'] not in (('generic', 'container_typed', 'native_composite_inputs') if grouped else ('generic', 'container_typed'))
            or type(value['origin_reference']) is not str or not value['origin_reference']
            or value['context_status'] not in ('verified', 'recorded', 'incomplete', 'invalid')
            or type(value['reserve_eligible']) is not bool or type(value['gaps']) is not list
            or any(type(gap) is not str or not gap for gap in value['gaps'])):
        fail('claim_invalid', 503)
    trust = value['trust']
    if type(trust) is not dict or trust.get('model_id') != 'evidence-trust-model-v1': fail('claim_invalid', 503)
    capture = trust.get('capture')
    if type(capture) is not dict or type(capture.get('source')) is not dict or type(capture.get('subjects')) is not list:
        fail('claim_invalid', 503)
    source = capture['source']
    if set(source) - set(REPLAY_CONTEXT_FIELDS) - {'artifact_digest'}: fail('claim_invalid', 503)
    for name in REPLAY_CONTEXT_FIELDS:
        item = source.get(name)
        if name == 'run_attempt':
            if item is not None and (type(item) is not int or item < 1): fail('claim_invalid', 503)
        elif item is not None and (type(item) is not str or not item): fail('claim_invalid', 503)
    artifact_digest = source.get('artifact_digest')
    if artifact_digest is not None and (type(artifact_digest) is not str or re.fullmatch(r'(?:sha256:)?[a-f0-9]{64}', artifact_digest) is None): fail('claim_invalid', 503)
    ids = set()
    for subject in capture['subjects']:
        if (type(subject) is not dict or set(subject) != {'id', 'algorithm', 'digest'}
                or type(subject['id']) is not str or not subject['id'] or subject['id'] in ids
                or subject['algorithm'] != 'sha256' or not _hex(subject['digest'], 64)):
            fail('claim_invalid', 503)
        ids.add(subject['id'])
    if grouped:
        from . import assurance_replay_groups as groups
        profile = groups.CI_PROFILE if value['category'] == 'ci_v1_aggregate' else groups.INPUT_PROFILE
        if (value['replay_protocol'] != groups.PROTOCOL or value['profile'] != profile
                or value['group_reference'] != groups.reference(value['category'], value['domain'], trust)
                or value['category'] == 'native_composite_inputs' and value['reserve_eligible']): fail('group_claim_invalid', 503)
    if value['reserve_eligible'] and (value['context_status'] != 'verified' or value['gaps'] or replay_key(trust) is None):
        fail('ineligible_claim', 503)
    _encoded(value, MAX_ENTRY)
    return value


def _payload(value, kind):
    fields = ({'source_id', 'revision', 'frontier_digest', 'descriptor_reference', 'originals',
               'claims', 'gaps', 'inventory_complete', 'replay_context_complete', 'native_inventory', 'component_frontier',
               'implementation', 'domain_binding'} if kind == 'capture' else
              {'history_capture_job_id', 'legacy_frontier', 'semantic_result_digest', 'result_reference',
               'decision_id', 'claims', 'decisions', 'accepted_claim', 'gaps', 'proof_bindings', 'context_reference', 'replay_protocol'})
    if type(value) is not dict or set(value) != fields: fail('payload_invalid', 503)
    if type(value['claims']) is not list or len(value['claims']) > MAX_CLAIMS or type(value['gaps']) is not list:
        fail('payload_invalid', 503)
    for claim in value['claims']: _claim(claim)
    if kind == 'capture':
        if (type(value['source_id']) is not str or not value['source_id'] or type(value['revision']) is not str
                or not value['revision'] or not _hex(value['frontier_digest']) or type(value['inventory_complete']) is not bool
                or type(value['replay_context_complete']) is not bool or type(value['originals']) is not list
                or type(value['native_inventory']) is not dict): fail('payload_invalid', 503)
    else:
        if (not _job_id(value['history_capture_job_id']) or not _hex(value['semantic_result_digest'])
                or not _hex(value['decision_id']) or type(value['accepted_claim']) is not bool
                or type(value['decisions']) is not list or len(value['decisions']) != len(value['claims'])
                or type(value['proof_bindings']) is not list or value['replay_protocol'] not in ('axiom-native-joined-replay-v1', 'axiom-native-joined-replay-groups-v3')):
            fail('payload_invalid', 503)
        accepted = bool(value['claims']) and all(c['reserve_eligible'] and d['check']['result'] == 'pass'
                     for c, d in zip(value['claims'], value['decisions'])) and not value['gaps']
        if value['replay_protocol'] == 'axiom-native-joined-replay-groups-v3':
            from .assurance_replay_groups import gap_applies
            ci = [(c, d) for c, d in zip(value['claims'], value['decisions']) if c.get('category') == 'ci_v1_aggregate']
            if any(c.get('replay_protocol') != value['replay_protocol'] for c in value['claims']): fail('group_protocol_invalid', 503)
            accepted = bool(ci) and all(c['reserve_eligible'] and d['check']['result'] == 'pass'
                and not any(gap_applies(g, c) for g in value['gaps']) for c, d in ci)
        if value['accepted_claim'] != accepted: fail('admission_invalid', 503)
    _encoded(value, MAX_ENTRY)
    return value


def _entry(store, row):
    value = store.decode_document(row['document'], table='assurance_history_entries', column='document', record_id=row['id'])
    if (type(value) is not dict or set(value) != ENTRY_FIELDS or value['version'] != 1 or value['profile'] != PROFILE
            or type(value['id']) is not str or not re.fullmatch('hist_[a-f0-9]{64}', value['id'])
            or value['id'] != row['id'] or value['scope_id'] != SCOPE or row['scope_id'] != SCOPE
            or type(value['sequence']) is not int or value['sequence'] < 1 or value['sequence'] != row['sequence']
            or value['repository_id'] != row['repository_id'] or not _hex(value['previous_digest'])
            or value['entry_kind'] not in KINDS or not _hex(value['job_plan_digest'])):
        fail('entry_integrity', 503)
    _time(value['recorded_at']); _payload(value['payload'], value['entry_kind'])
    witness = value['publication']
    if (type(witness) is not dict or set(witness) != {'job_id', 'actor', 'event_sequence'}
            or not _job_id(witness['job_id']) or type(witness['actor']) is not str or not witness['actor']
            or type(witness['event_sequence']) is not int or witness['event_sequence'] < 1): fail('witness_invalid', 503)
    return value


def _witness(jobs, session, entry, cache):
    identifier = entry['publication']['job_id']
    if identifier not in cache:
        length = 'OCTET_LENGTH(data)' if session.dialect == 'postgresql' else 'LENGTH(CAST(data AS BLOB))'
        size = session.execute('SELECT COUNT(*) AS count,COALESCE(SUM(' + length + '),0) AS bytes FROM axiom_runtime_events WHERE job_id=?', (identifier,)).fetchone()
        if size['count'] > MAX_WITNESS_EVENTS or size['bytes'] > MAX_WITNESS_BYTES: fail('witness_limit', 413)
        cache['_total_bytes'] = cache.get('_total_bytes', 0) + size['bytes']
        if cache['_total_bytes'] > MAX_VIEW: fail('witness_limit', 413)
        columns = jobs._snapshot_columns(headers_only=True) if session.dialect == 'postgresql' else (
            'j.id,j.kind,j.repository_id,j.actor,j.idempotency_key,j.request_digest,j.plan_digest,j.header,j.state_document,'
            'j.state,j.created_at,j.updated_at,j.attempt,j.error,j.worker_id,j.lease_until,j.claim_token,j.cancellation_requested')
        row = session.execute('SELECT ' + columns + ' FROM axiom_runtime_jobs j WHERE j.id=?', (identifier,)).fetchone()
        if row is None: fail('witness_missing', 503)
        jobs._validate_identity_header(row); jobs._validate_metadata_state(session, row)
        cache[identifier] = (row, jobs._event_headers(session, row))
    row, events = cache[identifier]
    position = entry['publication']['event_sequence']
    expected_kind = 'capture_assurance_history' if entry['entry_kind'] == 'capture' else ('verify_evidence', 'assess_measured', 'assess_consolidated')
    if (row['kind'] not in ((expected_kind,) if type(expected_kind) is str else expected_kind)
            or row['repository_id'] != entry['repository_id'] or row['actor'] != entry['publication']['actor']
            or row['plan_digest'] != entry['job_plan_digest'] or position > len(events)):
        fail('witness_invalid', 503)
    expected = {'entry_id': entry['id'], 'entry_digest': digest(entry), 'entry_kind': entry['entry_kind']}
    event = events[position - 1]
    if event['kind'] != EVENT or event['actor'] != entry['publication']['actor'] or event['data'] != expected:
        fail('witness_invalid', 503)


def read_view(application, *, check=None, validate_children=None, closure_memo=None):
    """One statement head+entries; complete bounded authentication outside fence."""
    store = application.jobs.store
    if not store.encrypted or store.schema_version != 4: fail('schema4_required', 503)
    length = 'OCTET_LENGTH(document)' if store.dialect == 'postgresql' else 'LENGTH(CAST(document AS BLOB))'
    # No indexed scope/kind filter may hide substituted rows. Every current row
    # is either authenticated or an explicit limit/integrity refusal.
    query = ("SELECT 'head' AS entity,scope_id AS id,scope_id,sequence,NULL AS repository_id,head_digest,"
             'CASE WHEN ' + length + '<=? THEN document ELSE NULL END AS document,' + length + ' AS bytes FROM ' + HEAD_TABLE
             + " UNION ALL SELECT 'entry' AS entity,id,scope_id,sequence,repository_id,NULL AS head_digest,"
             'CASE WHEN ' + length + '<=? THEN document ELSE NULL END AS document,' + length + ' AS bytes FROM ' + ENTRY_TABLE
             + ' ORDER BY entity,sequence,id LIMIT ?')
    entries, heads, consumed, cache = [], [], 0, {}
    with store.transaction(write=False) as session:
        cursor = session.execute(query, (MAX_HEAD * 2, MAX_ENTRY * 2, MAX_ENTRIES + 2))
        rows = []
        while True:
            batch = cursor.fetchmany(32)
            if not batch: break
            for row in batch:
                checkpoint(check); consumed += row['bytes']
                if row['document'] is None or consumed > MAX_VIEW: fail('inventory_limit', 413)
                rows.append(row)
                if len(rows) > MAX_ENTRIES + 1: fail('inventory_limit', 413)
        for row in rows:
            checkpoint(check)
            if row['entity'] == 'head': heads.append(_head(store, row))
            else:
                value = _entry(store, row); _witness(application.jobs, session, value, cache); entries.append(value)
    if len(heads) > 1 or not heads and entries: fail('head_integrity', 503)
    entries.sort(key=lambda e: e['sequence']); previous = GENESIS
    for sequence, value in enumerate(entries, 1):
        if value['sequence'] != sequence or value['previous_digest'] != previous: fail('chain_integrity', 503)
        previous = digest(value)
    if heads:
        head = heads[0]
        if (not entries or head['sequence'] != len(entries) or head['head_digest'] != previous
                or head['head_entry_id'] != entries[-1]['id']): fail('head_integrity', 503)
        captures = {}
        for entry in entries:
            if entry['entry_kind'] == 'capture':
                value = entry['payload']; captures[value['source_id']] = {'source_id': value['source_id'], 'revision': value['revision'],
                    'frontier_digest': value['frontier_digest'], 'capture_job_id': entry['publication']['job_id']}
        if head['legacy_sources'] != [captures[k] for k in sorted(captures)]: fail('frontier_integrity', 503)
    closures = []
    if validate_children is not None:
        memo = {} if closure_memo is None else closure_memo
        for entry in entries:
            memo[('authenticated_history_view', id(application.jobs.store))] = HistoryView(
                None if not heads else _encoded(heads[0], MAX_HEAD), tuple(_encoded(e, MAX_ENTRY) for e in entries), tuple(closures))
            checkpoint(check); answer = validate_children(entry, memo, check)
            if entry['entry_kind'] == 'capture':
                if type(answer) is not CaptureClosure or answer.entry_id != entry['id']: fail('capture_child_closure_required', 503)
                consumed += len(answer.descriptor) + sum(map(len, answer.native_claims)) + sum(map(len, answer.native_gaps))
                if consumed > MAX_VIEW: fail('inventory_limit', 413)
                for raw in answer.native_claims: _claim(_decode_json(raw))
                closures.append(answer)
    return HistoryView(None if not heads else _encoded(heads[0], MAX_HEAD), tuple(_encoded(e, MAX_ENTRY) for e in entries), tuple(closures))


def selected_capture(view, job_id):
    if not _job_id(job_id): fail('capture_selector_invalid', 400)
    matches = [e for e in view.documents() if e['entry_kind'] == 'capture' and e['publication']['job_id'] == job_id]
    if len(matches) != 1: fail('capture_missing')
    value = matches[0]['payload']
    if view.head is None: fail('capture_missing')
    current = next((s for s in _decode_json(view.head)['legacy_sources'] if s['source_id'] == value['source_id']), None)
    expected = {'source_id': value['source_id'], 'revision': value['revision'], 'frontier_digest': value['frontier_digest']}
    if current is None or any(current.get(key) != item for key, item in expected.items()): fail('legacy_frontier_changed')
    return matches[0]


def prefix_view(view, end_sequence):
    """The authenticated recorded frontier, independent of today's roots/time."""
    if type(end_sequence) is not int or not 0 <= end_sequence <= view.sequence: fail('prefix_invalid', 503)
    documents = [entry for entry in view.documents() if entry['sequence'] <= end_sequence]
    if not documents: return HistoryView(None, ())
    sources = {}
    for entry in documents:
        if entry['entry_kind'] == 'capture':
            payload = entry['payload']; sources[payload['source_id']] = {'source_id': payload['source_id'],
                'revision': payload['revision'], 'frontier_digest': payload['frontier_digest'], 'capture_job_id': entry['publication']['job_id']}
    last = documents[-1]
    head = {'version': 1, 'profile': PROFILE, 'scope_id': SCOPE, 'sequence': end_sequence,
        'head_digest': digest(last), 'head_entry_id': last['id'], 'legacy_sources': [sources[key] for key in sorted(sources)]}
    kept = {entry['id'] for entry in documents}
    return HistoryView(_encoded(head, MAX_HEAD), tuple(_encoded(entry, MAX_ENTRY) for entry in documents),
        tuple(closure for closure in view.capture_closures if closure.entry_id in kept))


def _typed_prior(current, prior, domain):
    left = current['capture'].get('evidence_type'); right = prior['capture'].get('evidence_type')
    if domain == 'container_typed': return bool(left and left == right)
    return not (left and right and left != right and replay_context(current) == replay_context(prior))


def _core_context(trust):
    value = deepcopy(trust); value['capture']['source'].pop('artifact_digest', None)
    return value


@dataclass(frozen=True)
class ReplayCorpus:
    view_token: str
    index: object
    claims: object
    gaps: tuple[bytes, ...]


def replay_corpus(view, *, check=None):
    """Authenticate/retain all gaps first, then build one pure view index."""
    from .assurance_replay_index import FrozenReplayRow, build_index
    from types import MappingProxyType
    rows, gaps = [], []
    identities = set()
    active = {row['capture_job_id'] for row in _decode_json(view.head)['legacy_sources']}
    closures = {row.entry_id: row for row in view.capture_closures}
    for entry in view.documents():
        checkpoint(check)
        payload = entry['payload']
        # Source refreshes preserve the first occurrence of unchanged entries.
        # All captured native repositories participate in the private domain.
        claims = list(payload['claims'])
        if entry['entry_kind'] == 'assessment': gaps.extend(payload['gaps'])
        if entry['entry_kind'] == 'capture':
            if entry['publication']['job_id'] in active:
                gaps.extend(payload['gaps'])
                if not payload['inventory_complete'] or not payload['replay_context_complete'] and (not payload['gaps'] or any(type(g) is not dict or g.get('profile') != 'axiom-native-replay-gap-scope-v1' for g in payload['gaps'])):
                    gaps.append('declared_frontier_incomplete')
            extra = closures.get(entry['id'])
            if payload['native_inventory'].get('profile') == 'axiom-native-history-inventory-v1' and extra is None:
                fail('capture_child_closure_required', 503)
            if extra is not None:
                claims.extend(_decode_json(raw) for raw in extra.native_claims)
                if entry['publication']['job_id'] in active: gaps.extend(_decode_json(raw) for raw in extra.native_gaps)
        for claim in claims:
            checkpoint(check); _claim(claim)
            identity = (claim['origin_reference'], digest(claim))
            if identity in identities: continue
            identities.add(identity)
            if claim['context_status'] in ('incomplete', 'invalid'):
                gaps.extend(claim['gaps'] or ['historical_context_incomplete'])
            if claim['context_status'] in ('verified', 'recorded'):
                rows.append((entry, claim))
    frozen, by_identity = [], {}
    for entry, claim in rows:
        trust = claim['trust']; capture = trust['capture']
        normalized = {'model_id': trust['model_id'], 'capture': {'evidence_type': capture.get('evidence_type'),
            'source': capture['source'], 'subjects': capture['subjects']}}
        identity = digest({'entry_id': entry['id'], 'origin': claim['origin_reference'], 'claim': digest(claim)})
        frozen.append(FrozenReplayRow(identity, entry['sequence'], entry['recorded_at'], claim['origin_reference'],
            canonical_json(normalized).encode()))
        by_identity[identity] = (MappingProxyType({'id': entry['id'], 'recorded_at': entry['recorded_at']}), canonical_json(claim).encode())
    return ReplayCorpus(view.token, build_index(tuple(frozen), check=check), MappingProxyType(by_identity),
        tuple(canonical_json(gap).encode() for gap in gaps))


def assess_replay(candidate, view, history_capture_job_id, *, corpus=None, check=None):
    """Exact raw V1 and eligible-first decisions over one authenticated index."""
    _claim(candidate); capture = selected_capture(view, history_capture_job_id)
    if corpus is None: corpus = replay_corpus(view, check=check)
    if type(corpus) is not ReplayCorpus or corpus.view_token != view.token: fail('replay_corpus_invalid', 503)
    trust = candidate['trust']; normalized = {'model_id': trust['model_id'], 'capture': {
        'evidence_type': trust['capture'].get('evidence_type'), 'source': trust['capture']['source'],
        'subjects': trust['capture']['subjects']}}
    selected = corpus.index.relevant(canonical_json(normalized).encode(),
        domain='generic' if candidate['domain'] == 'native_composite_inputs' else candidate['domain'], check=check)
    # Index identities are opaque private keys; owning entry metadata are
    # retained separately rather than inferred from a selected trust payload.
    rows = [(corpus.claims[row.identity][0], _decode_json(corpus.claims[row.identity][1])) for row in selected]
    from .assurance_replay_groups import gap_applies
    gaps = [_decode_json(raw) for raw in corpus.gaps if gap_applies(_decode_json(raw), candidate)]
    trust = candidate['trust']; priors = [(e, c) for e, c in rows
        if (c['domain'] == 'native_composite_inputs') == (candidate['domain'] == 'native_composite_inputs')
        and _typed_prior(trust, c['trust'], candidate['domain'])]
    raw = apply_replay_assessment(trust, [c['trust'] for _, c in priors])
    check = next(c for c in raw['checks'] if c['id'] == 'replay_key_unique')
    core = _core_context(trust)
    same_execution = [(e, c) for e, c in priors if replay_context(_core_context(c['trust'])) == replay_context(core)]
    logical = apply_replay_assessment(core, [_core_context(c['trust']) for _, c in same_execution])
    logical_check = next(c for c in logical['checks'] if c['id'] == 'replay_key_unique')
    final = deepcopy(check)
    if logical_check['result'] == 'fail':
        final.update(result='fail', reason='Same logical execution has different subjects, independently of archive repackaging.')
    elif final['result'] != 'fail' and (candidate['context_status'] not in ('verified', 'recorded') or candidate['gaps'] or gaps or not capture['payload']['inventory_complete']):
        final.update(result='not_evaluated', reason='The declared decision frontier or independently resolved candidate context is incomplete.')
    key = replay_key(core)
    repeats = [(e, c) for e, c in same_execution if replay_key(_core_context(c['trust'])) == key and key is not None]
    eligible_repeats = [(entry, claim) for entry, claim in repeats if claim['reserve_eligible']]
    first = eligible_repeats[0] if eligible_repeats else None
    unique_gaps = {canonical_json(value): deepcopy(value) for value in [*gaps, *candidate['gaps']]}
    return {'check': final, 'v1_check': check, 'logical_execution_check': logical_check,
        'history_frontier': {'sequence': view.sequence, 'head_token': view.token, 'legacy_capture_job_id': history_capture_job_id,
                            'legacy_frontier_digest': capture['payload']['frontier_digest']},
        'logical_key': key, 'outcome': 'conflict' if final['result'] == 'fail' else 'not_evaluated' if final['result'] != 'pass' else 'duplicate' if first else 'new',
        'first_reference': None if first is None else {'entry_id': first[0]['id'], 'origin_reference': first[1]['origin_reference']},
        'first_recorded_at': None if first is None else first[0]['recorded_at'],
        'coverage_gaps': [unique_gaps[key] for key in sorted(unique_gaps)],
        'reservation_policy': 'axiom-native-eligible-group-first-v3' if 'replay_protocol' in candidate else 'axiom-native-eligible-first-v1',
        'reservation_eligible': candidate['reserve_eligible'] and final['result'] == 'pass'}


def decision_id(job, view):
    return digest({'profile': PROFILE, 'job_id': job['id'], 'payload': job['payload'], 'frontier': view.token})


def _plan_digest(job):
    return digest({'kind': job['kind'], 'repository_id': job['repository_id'], 'payload': job['payload']})


def publish(application, job, cancelled, view, *, entry_kind, payload, compare_proofs=None):
    """Only small prepared metadata enters this one live fenced transaction."""
    if entry_kind not in KINDS: fail('entry_kind_invalid', 400)
    _payload(payload, entry_kind)
    if entry_kind == 'assessment': selected_capture(view, payload['history_capture_job_id'])
    if not callable(getattr(cancelled, 'publication_session', None)): fail('fenced_session_required', 503)
    checkpoint(cancelled); application.assert_operating_lease()
    if application.authorize is not None: application.authorize(job)
    identifier = 'hist_' + decision_id(job, view)[:64]
    with cancelled.publication_session() as session:
        if getattr(session, 'publication_job_id', None) != job['id'] or getattr(session, 'publication_actor', None) != job['actor']:
            fail('fenced_session_invalid', 503)
        if session.dialect == 'postgresql':
            session.execute("SET LOCAL lock_timeout='5s'")
            session.execute('SELECT pg_advisory_xact_lock(19800817,6)')
        row = session.execute('SELECT * FROM ' + HEAD_TABLE + ' WHERE scope_id=?' + session.lock_row, (SCOPE,)).fetchone()
        current = None if row is None else _head(application.jobs.store, row)
        token = GENESIS if current is None else digest(current)
        if token != view.token: fail('frontier_changed')
        count = session.execute('SELECT COUNT(*) AS count FROM ' + ENTRY_TABLE).fetchone()['count']
        if count != len(view.entries): fail('frontier_changed')
        if count >= MAX_ENTRIES: fail('inventory_limit', 413)
        if compare_proofs is not None: compare_proofs(session)
        sequence = count + 1
        events = application.jobs._events(session, application.jobs._row(session, job['id']))
        recorded = datetime.fromtimestamp(application.jobs.clock(), timezone.utc).isoformat()
        entry = {'version': 1, 'profile': PROFILE, 'id': identifier, 'scope_id': SCOPE, 'sequence': sequence,
            'previous_digest': GENESIS if current is None else current['head_digest'], 'entry_kind': entry_kind,
            'repository_id': job['repository_id'], 'recorded_at': recorded,
            'publication': {'job_id': job['id'], 'actor': job['actor'], 'event_sequence': len(events) + 1},
            'job_plan_digest': _plan_digest(job), 'payload': deepcopy(payload)}
        _encoded(entry, MAX_ENTRY)
        sources = {} if current is None else {s['source_id']: s for s in current['legacy_sources']}
        if entry_kind == 'capture':
            sources[payload['source_id']] = {'source_id': payload['source_id'], 'revision': payload['revision'],
                'frontier_digest': payload['frontier_digest'], 'capture_job_id': job['id']}
        head = {'version': 1, 'profile': PROFILE, 'scope_id': SCOPE, 'sequence': sequence,
                'head_digest': digest(entry), 'head_entry_id': identifier, 'legacy_sources': [sources[k] for k in sorted(sources)]}
        _encoded(head, MAX_HEAD)
        store = application.jobs.store
        raw_head = store.encode_document(head, table='assurance_history_heads', column='document', record_id=SCOPE)
        if current is None:
            session.execute('INSERT INTO ' + HEAD_TABLE + '(scope_id,sequence,head_digest,document) VALUES (?,?,?,?)',
                            (SCOPE, sequence, head['head_digest'], raw_head))
        raw = store.encode_document(entry, table='assurance_history_entries', column='document', record_id=identifier)
        session.execute('INSERT INTO ' + ENTRY_TABLE + '(id,scope_id,sequence,repository_id,document) VALUES (?,?,?,?,?)',
                        (identifier, SCOPE, sequence, job['repository_id'], raw))
        if current is not None:
            changed = session.execute('UPDATE ' + HEAD_TABLE + ' SET sequence=?,head_digest=?,document=? WHERE scope_id=? AND sequence=? AND head_digest=?',
                (sequence, head['head_digest'], raw_head, SCOPE, current['sequence'], current['head_digest']))
            if changed.rowcount != 1: fail('frontier_changed')
        event = application.jobs._event(session, job['id'], EVENT, job['actor'],
            {'entry_id': identifier, 'entry_digest': digest(entry), 'entry_kind': entry_kind})
        if event != entry['publication']['event_sequence']: fail('witness_invalid', 503)
        checkpoint(cancelled)
    return entry


def find_publication(view, job_id):
    matches = [entry for entry in view.documents() if entry['publication']['job_id'] == job_id]
    if len(matches) > 1: fail('job_publication_conflict', 503)
    return matches[0] if matches else None


def public_reference(entry):
    return {'profile': PROFILE, 'id': entry['id'], 'digest': digest(entry), 'sequence': entry['sequence'],
            'recorded_at': entry['recorded_at'], 'whole_database_rollback_protected': False}


V1_REPLAY_REASONS = frozenset((
    'Replay identity is incomplete and cannot be evaluated.',
    'The same run context was previously recorded with different subject digests.',
    'A subject digest was reused across an incompatible repository, commit, or artifact context.',
    'An identical replay key already exists; intake is idempotent.',
    'Digest reuse is confined to the same repository, commit, and artifact context.',
    'No prior replay key or incompatible digest reuse was found.',
))


def public_decision(decision):
    """Never project private kernel keys, foreign originals or first actors.

    Cross-repository comparison is internal service work. The current reader
    gets its own assessment outcome and an opaque recorded-history relation.
    """
    result = decision['check']['result']
    if result not in ('pass', 'fail', 'not_evaluated'): fail('decision_invalid', 503)
    first = decision.get('first_reference')
    def raw_projection(name):
        row = decision[name]
        if (row.get('id') != 'replay_key_unique' or row.get('result') not in ('pass', 'fail', 'not_evaluated')
                or row.get('reason') not in V1_REPLAY_REASONS): fail('decision_invalid', 503)
        return {key: row[key] for key in ('id', 'result', 'reason')}
    if (decision.get('reservation_policy') not in ('axiom-native-eligible-first-v1', 'axiom-native-eligible-group-first-v3')
            or type(decision.get('reservation_eligible')) is not bool): fail('decision_invalid', 503)
    return {'check': {'id': 'replay_key_unique', 'result': result,
        'reason_code': {'pass': 'declared_frontier_no_conflict', 'fail': 'declared_frontier_conflict',
                        'not_evaluated': 'declared_frontier_incomplete'}[result]},
        'outcome': decision['outcome'],
        'raw_v1_check': raw_projection('v1_check'),
        'logical_execution_check': raw_projection('logical_execution_check'),
        'reservation_policy': decision['reservation_policy'],
        'reservation_eligible': decision['reservation_eligible'],
        'related_history': None if first is None else first['entry_id'],
        'coverage_gap_count': len(decision['coverage_gaps']),
        'whole_database_rollback_protected': False}


def validate_store_snapshot(application, *, check=None, validate_children=None, closure_memo=None):
    """Complete reverse event→entry sweep, including interrupted publications.

    A SQL kind/state predicate cannot hide a retained authentic witness. The
    bounded full job inventory is authenticated before events are classified.
    """
    view = read_view(application, check=check, validate_children=validate_children, closure_memo=closure_memo)
    entries = {entry['id']: entry for entry in view.documents()}
    witnessed = set()
    jobs = application.jobs
    with jobs.store.transaction(write=False) as session:
        columns = ('id,kind,repository_id,actor,idempotency_key,request_digest,plan_digest,header,state_document,'
                   'state,created_at,updated_at,attempt,error,worker_id,lease_until,claim_token,cancellation_requested')
        cursor = session.execute('SELECT ' + columns + ' FROM axiom_runtime_jobs ORDER BY id LIMIT ?', (MAX_ENTRIES + 1,))
        rows = cursor.fetchall()
        if len(rows) > MAX_ENTRIES: fail('job_inventory_limit', 413)
        consumed = 0
        for row in rows:
            checkpoint(check); jobs._validate_identity_header(row)
            length = 'OCTET_LENGTH(data)' if session.dialect == 'postgresql' else 'LENGTH(CAST(data AS BLOB))'
            size = session.execute('SELECT COUNT(*) AS count,COALESCE(SUM(' + length + '),0) AS bytes FROM axiom_runtime_events WHERE job_id=?', (row['id'],)).fetchone()
            consumed += size['bytes']
            if size['count'] > MAX_WITNESS_EVENTS or size['bytes'] > MAX_WITNESS_BYTES or consumed > MAX_VIEW:
                fail('witness_limit', 413)
            jobs._validate_metadata_state(session, row)
            for event in jobs._event_headers(session, row):
                if event['kind'] != EVENT: continue
                data = event['data']; identifier = data.get('entry_id') if type(data) is dict else None
                entry = entries.get(identifier)
                if (entry is None or identifier in witnessed or entry['publication']['job_id'] != row['id']
                        or entry['publication']['event_sequence'] != event['sequence']
                        or data != {'entry_id': identifier, 'entry_digest': digest(entry), 'entry_kind': entry['entry_kind']}):
                    fail('publication_inventory_invalid', 503)
                witnessed.add(identifier)
    if witnessed != set(entries): fail('publication_inventory_invalid', 503)
    return view
