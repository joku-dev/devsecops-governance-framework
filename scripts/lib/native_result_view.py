"""Bounded recorded candidate presentation, independent of today's model catalog.

Profile-v1 public JSON has a fixed serialization: compact sorted UTF-8 JSON plus
one LF. Its SHA512 commits those saved bytes. This view does not admit replay,
select latest, renew freshness, or establish complete history or producer trust.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, ValidationError
from referencing import Registry, Resource
from lib.axiom_runtime.contracts import RuntimeFault, repository_identity

ROOT = Path(__file__).resolve().parents[2]
PROFILE = 'axiom-native-result-view-v1'
RECORD_BYTES = 136 * 1024
PROJECTION_BYTES = 128 * 1024
MAX_RECORDS = 20
TOTAL_BYTES = 3 * 1024 * 1024
SCHEMAS = ('axiom-native-result-view.schema.json', 'axiom-native-report-projection.schema.json',
           'axiom-domain-report-projection.schema.json')


class NativeResultViewError(ValueError):
    """Safe presentation error; never include private instance/schema details."""
    def __init__(self, code, status=409):
        super().__init__(code)
        self.code, self.status = code, status


def fail(code, status=409):
    raise NativeResultViewError('native_result_' + code, status)


def encoded(value):
    """Bound work before serialization; JSON-compatible, finite and shallow."""
    nodes, budget = 0, 0
    def add(size):
        nonlocal budget
        budget += size
        if budget > RECORD_BYTES: fail('byte_limit', 413)
    def string_size(value):
        try: return len(value.encode('utf-8')) + 2
        except UnicodeError: fail('invalid')
    def check(item, depth=0):
        nonlocal nodes
        nodes += 1
        if depth > 32 or nodes > 50000: fail('complexity_limit', 413)
        if type(item) is dict:
            if len(item) > 50000: fail('complexity_limit', 413)
            add(2 + max(0, len(item) - 1))
            for key, child in item.items():
                if type(key) is not str: fail('invalid')
                if len(key) > RECORD_BYTES: fail('byte_limit', 413)
                add(string_size(key) + 1)
                check(child, depth + 1)
        elif type(item) is list:
            if len(item) > 50000: fail('complexity_limit', 413)
            add(2 + max(0, len(item) - 1))
            for child in item: check(child, depth + 1)
        elif type(item) is str:
            if len(item) > RECORD_BYTES: fail('byte_limit', 413)
            add(string_size(item))
        elif type(item) is float:
            if not math.isfinite(item): fail('invalid')
            add(len(repr(item)))
        elif type(item) is int:
            # Lower-bound decimal digits without allocating an enormous str.
            add(max(1, (abs(item).bit_length() - 1) * 3 // 10 + 1) + (item < 0))
        elif type(item) in (bool, type(None)): add(4 if item is not False else 5)
        else: fail('invalid')
    check(value)
    try:
        raw = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                         allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, RecursionError): fail('invalid')
    if len(raw) > RECORD_BYTES: fail('byte_limit', 413)
    return raw


def projection_bytes(value):
    """The two recorded v1 profiles require canonical JSON plus exactly one LF."""
    raw = encoded(value) + b'\n'
    if len(raw) > PROJECTION_BYTES: fail('projection_byte_limit', 413)
    return raw


def _validator():
    # Explicit offline registry: no network retrieval or current model helpers.
    try:
        schemas = [json.loads((ROOT / 'schemas' / name).read_text(encoding='utf-8')) for name in SCHEMAS]
        for schema in schemas: Draft202012Validator.check_schema(schema)
        registry = Registry().with_resources((schema['$id'], Resource.from_contents(schema)) for schema in schemas)
        return Draft202012Validator(schemas[0], registry=registry, format_checker=FormatChecker())
    except (OSError, ValueError, KeyError): fail('schema_unavailable', 503)


def _unique(rows, key):
    values = [row[key] for row in rows]
    if len(values) != len(set(values)): fail('projection_scope_invalid')


def validate(candidate):
    """Validate a DTO structurally; recorded semantics are not reevaluated."""
    encoded(candidate)
    try: _validator().validate(candidate)
    except ValidationError: fail('invalid')
    projection = candidate['recorded_projection']
    try: identity, _ = repository_identity(projection['repository'])
    except RuntimeFault: fail('repository_invalid')
    if identity != candidate['repository_id']: fail('repository_mismatch')
    if hashlib.sha512(projection_bytes(projection)).hexdigest() != candidate['projection_sha512']:
        fail('projection_digest_mismatch')
    if candidate['report_job_id'] == candidate['parent_job_id']: fail('parent_invalid')
    if projection['export_profile'] == 'ha-cpswms-l1-native-report-v1':
        for key in ('technical', 'assurance'): _unique(projection[key], 'control_id')
        technical = {row['control_id']: row['assessment'] for row in projection['technical']}
        if technical != {row['control_id']: row['assessment'] for row in projection['assurance']}:
            fail('projection_scope_invalid')
    else:
        for key, identifier in (('controls', 'control_id'), ('policies', 'id'), ('gates', 'id'), ('requirements', 'requirement_id')):
            _unique(projection[key], identifier)
        if projection['domain'] == 'devsecops':
            count = 16 if projection['source_profile'] == 'released-l1' else 46
            if len(projection['controls']) != count: fail('projection_scope_invalid')
        elif len(projection['requirements']) != (4 if projection['source_profile'] == 'released-l1' else 11):
            fail('projection_scope_invalid')


def project_candidates(records):
    """First-seen order; identical duplicates collapse, conflicts never select."""
    result, known, total = [], {}, 0
    for index, record in enumerate(records):
        if index >= MAX_RECORDS: fail('record_limit', 413)
        raw = encoded(record); total += len(raw)
        if total > TOTAL_BYTES: fail('total_byte_limit', 413)
        validate(record)
        identifier = record['report_job_id']
        if identifier in known:
            if known[identifier] != raw: fail('duplicate_conflict')
        else:
            known[identifier] = raw; result.append(record)
    return result
