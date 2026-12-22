"""Private pure replay lookup; raw history authentication remains with its caller.

This selects an ordered superset of every protected V1 replay dependency. It
neither decides eligibility nor evaluates Trust, signatures, roots or authority.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import math
import re
from types import MappingProxyType

from ..result_ledger import REPLAY_CONTEXT_FIELDS, replay_context, subject_digests
from .contracts import JobCancelled, RuntimeFault

MAX_ROWS = 100_000
MAX_BYTES = 64 * 1024 * 1024
MAX_ROW_BYTES = 256 * 1024
MAX_METADATA_BYTES = 1024
MAX_SAFE_INTEGER = (1 << 53) - 1
_HEX = re.compile(r'[0-9a-f]{64}\Z')


def _fail(code):
    raise RuntimeFault('assurance_replay_index_' + code)


def _cancel(check):
    if check is not None:
        if not callable(check):
            _fail('check_invalid')
        if check():
            raise JobCancelled(cleanup_confirmed=True)


def _text(value):
    if type(value) is not str or not value:
        _fail('text_invalid')
    try:
        return value.encode('utf-8')
    except UnicodeError:
        _fail('text_invalid')


def _positive(value):
    if type(value) is not int or not 1 <= value <= MAX_SAFE_INTEGER:
        _fail('integer_invalid')


def _pairs(pairs):
    answer = {}
    for key, value in pairs:
        if key in answer:
            _fail('duplicate_key')
        answer[key] = value
    return answer


def _finite(value, depth=0):
    # One trust row is already bounded to256KiB/depth64. External runtime
    # cancellation may do SQL IO; never invoke it once per JSON primitive.
    if depth > 64:
        _fail('depth_exceeded')
    if type(value) is dict:
        for child in value.values():
            _finite(child, depth + 1)
    elif type(value) is list:
        for child in value:
            _finite(child, depth + 1)
    elif type(value) is float and not math.isfinite(value):
        _fail('nonfinite')


def _trust(raw, check):
    _cancel(check)
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_ROW_BYTES:
        _fail('trust_size')
    def constant(_):
        _fail('nonfinite')
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs,
                           parse_constant=constant)
    except (ValueError, UnicodeError, RecursionError, OverflowError) as error:
        if isinstance(error, RuntimeFault):
            raise
        _fail('json_invalid')
    _finite(value)
    try:
        canonical = json.dumps(value, ensure_ascii=False, sort_keys=True,
                               separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (ValueError, UnicodeError, RecursionError, OverflowError):
        _fail('json_invalid')
    if raw != canonical:
        _fail('noncanonical')
    if (type(value) is not dict or set(value) != {'model_id', 'capture'}
            or value['model_id'] != 'evidence-trust-model-v1'):
        _fail('trust_shape')
    capture = value['capture']
    if type(capture) is not dict or set(capture) != {'evidence_type', 'source', 'subjects'}:
        _fail('capture_shape')
    if capture['evidence_type'] is not None:
        _text(capture['evidence_type'])
    source = capture['source']
    if type(source) is not dict or set(source) - set(REPLAY_CONTEXT_FIELDS) - {'artifact_digest'}:
        _fail('source_shape')
    for key, item in source.items():
        if item is None:
            continue
        if key == 'run_attempt':
            _positive(item)
        elif key == 'artifact_digest':
            if type(item) is not str or re.fullmatch(r'(?:sha256:)?[a-f0-9]{64}', item) is None:
                _fail('digest_invalid')
        else:
            _text(item)
    subjects = capture['subjects']
    if type(subjects) is not list:
        _fail('subjects_shape')
    ids = set()
    for subject in subjects:
        if type(subject) is not dict or set(subject) != {'id', 'algorithm', 'digest'}:
            _fail('subject_shape')
        _text(subject['id'])
        if subject['id'] in ids:
            _fail('duplicate_subject')
        ids.add(subject['id'])
        if (subject['algorithm'] != 'sha256' or type(subject['digest']) is not str
                or _HEX.fullmatch(subject['digest']) is None):
            _fail('digest_invalid')
    raw_context = replay_context(value)
    core = tuple(raw_context[key] for key in REPLAY_CONTEXT_FIELDS)
    # Absence and explicit null have the same protected raw-context semantics.
    raw_key = core + (raw_context.get('artifact_digest'),)
    parsed = raw_key, core, frozenset(subject_digests(value).values()), capture['evidence_type']
    _cancel(check)
    return parsed


@dataclass(frozen=True, slots=True)
class FrozenReplayRow:
    identity: str
    sequence: int
    recorded_at: str
    origin_reference: str
    trust_json: bytes


@dataclass(frozen=True, slots=True, init=False)
class ReplayIndex:
    _rows: tuple
    _contexts: tuple
    _types: tuple
    _raw: MappingProxyType
    _core: MappingProxyType
    _digests: MappingProxyType

    def __init__(self):
        raise TypeError('Use build_index')

    def relevant(self, candidate_trust_json: bytes, *, domain: str, check=None) -> tuple[FrozenReplayRow, ...]:
        _cancel(check)
        if type(domain) is not str or domain not in ('generic', 'container_typed'):
            _fail('domain_invalid')
        raw, core, digests, evidence_type = _trust(candidate_trust_json, check)
        positions = set(self._raw.get(raw, ()))
        positions.update(self._core.get(core, ()))
        for digest in digests:
            positions.update(self._digests.get(digest, ()))
        answer = []
        for position in sorted(positions):
            _cancel(check)
            prior_type = self._types[position]
            if domain == 'container_typed':
                include = bool(evidence_type and evidence_type == prior_type)
            else:
                include = not (evidence_type and prior_type and evidence_type != prior_type
                               and raw == self._contexts[position])
            if include:
                answer.append(self._rows[position])
        _cancel(check)
        return tuple(answer)


def build_index(rows: tuple[FrozenReplayRow, ...], *, check=None) -> ReplayIndex:
    """Validate the entire bounded corpus before creating any lookup tables.

    Aggregate bytes count raw canonical Trust plus the three UTF8 string
    metadata values and the ASCII decimal sequence, once per retained row.
    Row order is preserved even if sequence/timestamps are not sorted.
    """
    _cancel(check)
    if type(rows) is not tuple or len(rows) > MAX_ROWS:
        _fail('rows_invalid')
    total = 0
    identities = set()
    validated = []
    for row in rows:
        _cancel(check)
        if type(row) is not FrozenReplayRow:
            _fail('row_invalid')
        size = 0
        for text in (row.identity, row.recorded_at, row.origin_reference):
            raw = _text(text)
            if len(raw) > MAX_METADATA_BYTES:
                _fail('metadata_size')
            size += len(raw)
        _positive(row.sequence)
        size += len(str(row.sequence).encode('ascii'))
        try:
            parsed = datetime.fromisoformat(row.recorded_at)
            if 'T' not in row.recorded_at or parsed.tzinfo is None or parsed.utcoffset() is None:
                _fail('recorded_at_invalid')
        except (ValueError, OverflowError):
            _fail('recorded_at_invalid')
        if row.identity in identities:
            _fail('duplicate_identity')
        identities.add(row.identity)
        parsed = _trust(row.trust_json, check)
        if size + len(row.trust_json) > MAX_ROW_BYTES:
            _fail('row_size')
        total += size + len(row.trust_json)
        if total > MAX_BYTES:
            _fail('aggregate_size')
        validated.append(parsed)
    raw_lookup, core_lookup, digest_lookup = {}, {}, {}
    for position, (raw, core, digests, evidence_type) in enumerate(validated):
        _cancel(check)
        raw_lookup.setdefault(raw, []).append(position)
        core_lookup.setdefault(core, []).append(position)
        for digest in digests:
            digest_lookup.setdefault(digest, []).append(position)
    freeze = lambda values: MappingProxyType({key: tuple(value) for key, value in values.items()})
    answer = object.__new__(ReplayIndex)
    for name, value in (('_rows', rows), ('_contexts', tuple(v[0] for v in validated)),
                        ('_types', tuple(v[3] for v in validated)), ('_raw', freeze(raw_lookup)),
                        ('_core', freeze(core_lookup)), ('_digests', freeze(digest_lookup))):
        object.__setattr__(answer, name, value)
    _cancel(check)
    return answer
