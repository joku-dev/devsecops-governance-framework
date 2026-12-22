"""Version-bound source comparison and review recommendations, never adoption.

Original bytes remain immutable and are returned separately for encrypted
EvidenceStore custody. This service reads no request-provided source paths,
registers no source and changes no normative model. Authentication/separation of
human reviewers belongs to the calling runtime's current server-side policy.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import hashlib
import json
import re

from generate_source_document_requirement_delta import (
    clean_markdown, compare_requirements, normalize_statement, potential_impacts,
    requirement_strength, review_priority, stable_id,
)
from generate_source_document_intake_review_briefs import decision_options, required_inputs
from .contracts import JobCancelled
from .crypto import canonical_bytes, hash_bytes
from .sources import (DocumentSourceAdapter, SourceAdapter, SourceError,
    SourceReference, document_source_adapter, import_source)

MAX_REVIEW_REQUIREMENTS = 5000
MAX_FUZZY_COMPARISONS = 100000
MAX_MATCHING_TEXT_WORK = 100000000
REVIEW_DECISIONS = frozenset(('recommend_approval', 'request_changes', 'reject_candidate'))


def _canonical(value):
    try:
        return canonical_bytes(value)
    except (ValueError, TypeError, RecursionError):
        raise SourceError('source_lifecycle_payload_invalid') from None


def _digest(value):
    return hashlib.sha512(_canonical(value)).hexdigest()


def _label(value, maximum=8192):
    return (type(value) is str and 0 < len(value) <= maximum
            and not any(ord(char) < 32 or ord(char) == 127 for char in value))


def _strict_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise SourceError('source_lifecycle_duplicate_key')
            result[key] = value
        return result
    def invalid(_):
        raise SourceError('source_lifecycle_nonfinite_json')
    try:
        return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    except SourceError:
        raise
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise SourceError('source_lifecycle_json_invalid') from None


@dataclass(frozen=True)
class SourceVersion:
    """Immutable admitted bytes plus canonical parsed result; no raw bytes in JSON."""
    original_bytes: bytes = field(repr=False)
    import_json: str
    _adapter: SourceAdapter | None = field(default=None, repr=False, compare=False)

    def as_dict(self):
        return _strict_json(self.import_json)

    @property
    def source(self):
        return SourceReference(**self.as_dict()['source'])

    @property
    def source_digest(self):
        return self.as_dict()['source_digest']


def import_version(source: SourceReference, payload: bytes, adapter: SourceAdapter | None = None,
                   *, source_metadata: dict | None = None) -> SourceVersion:
    selected = DocumentSourceAdapter() if adapter is None else adapter
    imported = import_source(source, payload, selected, source_metadata=source_metadata)
    return SourceVersion(payload, _canonical(imported.as_dict()).decode('utf-8'), selected)


def validate_version(version):
    if type(version) is not SourceVersion or type(version.original_bytes) is not bytes:
        raise SourceError('source_version_required')
    record = version.as_dict()
    if (type(record) is not dict or set(record) != {'source', 'source_digest', 'adapter_id',
            'parsed', 'source_sha256', 'derivation_authorized', 'source_metadata_json'}
            or _canonical(record).decode('utf-8') != version.import_json
            or record['source_digest'] != hash_bytes(version.original_bytes).as_dict()
            or record['source_sha256'] != hashlib.sha256(version.original_bytes).hexdigest()
            or record['derivation_authorized'] is not False):
        raise SourceError('source_version_binding_invalid')
    try:
        reference = SourceReference(**record['source'])
    except (TypeError, KeyError):
        raise SourceError('source_version_binding_invalid') from None
    if (not _label(reference.source_id) or not _label(reference.source_path)
            or type(record['parsed']) is not dict or type(record['parsed'].get('requirements')) is not list
            or type(record['parsed'].get('warnings')) is not list):
        raise SourceError('source_version_binding_invalid')
    selected = version._adapter
    if selected is None:
        selected = document_source_adapter(record['adapter_id'])
    if getattr(selected, 'adapter_id', None) != record['adapter_id']:
        raise SourceError('source_version_binding_invalid')
    metadata = _strict_json(record['source_metadata_json'])
    reparsed = import_source(reference, version.original_bytes, selected, source_metadata=metadata)
    if _canonical(reparsed.as_dict()).decode('utf-8') != version.import_json:
        raise SourceError('source_version_projection_mismatch')
    return record


# Kept for the coordinator's in-flight integration; public callers use validate_version.
_record = validate_version


def _binding(record):
    return {'source': record['source'], 'source_digest': record['source_digest'],
            'source_sha256': record['source_sha256'], 'adapter_id': record['adapter_id'],
            'format': record['parsed']['format'], 'import_digest': _digest(record),
            'source_metadata_digest': _digest(_strict_json(record['source_metadata_json'])),
            'extraction_warnings': record['parsed']['warnings'],
            'identifier_provenance': 'declared_unverified', 'derivation_authorized': False}


def _requirements(record):
    declarations = record['parsed']['requirements']
    if len(declarations) > MAX_REVIEW_REQUIREMENTS:
        raise SourceError('source_comparison_requirement_limit')
    rows = []
    identifiers = set()
    for item in declarations:
        identifier = item['identifier']
        if identifier in identifiers:
            # Never silently collapse two declarations into a dictionary entry.
            raise SourceError('source_duplicate_requirement_identifier')
        identifiers.add(identifier)
        statement = item['statement']
        heading = item['context'] or ' > '.join(item['hierarchy']) or '<document>'
        strength = requirement_strength(statement)
        if strength == 'review':
            strength = {'MUST': 'mandatory', 'SHALL': 'mandatory', 'SHOULD': 'recommended'}.get(item['declared_strength'], 'review')
        rows.append({'id': stable_id(record['source']['source_id'], item['position'], identifier + normalize_statement(statement)),
            'source_id': record['source']['source_id'], 'source_path': record['source']['source_path'],
            'source_version': record['source']['version'], 'source_digest': record['source_digest'],
            'line': item['position'], 'source_locator': item['locator'], 'heading': heading,
            'hierarchy': item['hierarchy'], 'context': item['context'],
            'statement': statement, 'normalized': normalize_statement(statement),
            'recognized_requirement_ids': [identifier], 'source_requirement_id': identifier,
            'strength': strength, 'declared_strength': item['declared_strength'],
            'potential_impacts': potential_impacts(heading, statement),
            'identification_class': 'explicit_identifier', 'intake_priority': 'unassigned',
            'extraction_row_id': item['extraction_row_id'],
            'extraction_warnings': record['parsed']['warnings']})
    return rows


def _same_statement(candidate, target):
    # The retained V1 similarity score is review guidance, not proof that e.g.
    # changing retention from30 to90days preserves the requirement's meaning.
    normalized = lambda text: ' '.join(text.split())
    return (candidate['source_requirement_id'] == target['source_requirement_id']
            and normalized(candidate['statement']) == normalized(target['statement'])
            and candidate['strength'] == target['strength']
            and candidate['declared_strength'] == target['declared_strength']
            and candidate['context'] == target['context']
            and candidate['hierarchy'] == target['hierarchy'])


def compare_sources(before: SourceVersion, after: SourceVersion, *, cancelled=lambda: False) -> dict:
    def checkpoint():
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
    checkpoint()
    previous = validate_version(before)
    checkpoint()
    candidate = validate_version(after)
    checkpoint()
    old_rows, new_rows = _requirements(previous), _requirements(candidate)
    checkpoint()
    old_by_id = {row['source_requirement_id']: row for row in old_rows}
    new_by_id = {row['source_requirement_id']: row for row in new_rows}
    shared = set(old_by_id) & set(new_by_id)
    old_unmatched = [row for row in old_rows if row['source_requirement_id'] not in shared]
    new_unmatched = [row for row in new_rows if row['source_requirement_id'] not in shared]
    text_work = sum(len(old_by_id[key]['normalized']) * len(new_by_id[key]['normalized']) for key in shared)
    text_work += sum(len(row['normalized']) for row in old_unmatched) * sum(len(row['normalized']) for row in new_unmatched)
    if (len(old_unmatched) * len(new_unmatched) > MAX_FUZZY_COMPARISONS
            or text_work > MAX_MATCHING_TEXT_WORK):
        raise SourceError('source_comparison_matching_budget')
    # Reserve all stable explicit IDs first. A newly numbered but similar row
    # must not steal an old row needed for a later exact-ID correspondence.
    deltas = compare_requirements([row for row in new_rows if row['source_requirement_id'] in shared],
                                 [row for row in old_rows if row['source_requirement_id'] in shared])
    checkpoint()
    deltas += compare_requirements(new_unmatched, old_unmatched)
    checkpoint()
    for row in deltas:
        row['v1_suggested_status'] = row['status']
        left, right = row['candidate_requirement'], row['target_requirement']
        if row['status'] == 'equivalent' and (not _same_statement(left, right)
                or (previous['parsed']['warnings'] or candidate['parsed']['warnings'])
                   and previous['source_digest'] != candidate['source_digest']):
            row['status'] = 'changed'
            row['review_priority'] = review_priority('changed', left, right)
        row['equivalence_basis'] = 'same_explicit_id_statement_strength_context' if row['status'] == 'equivalent' else None
        row['identifier_changed'] = bool(left and right and left['source_requirement_id'] != right['source_requirement_id'])
    counts = Counter(row['status'] for row in deltas)
    old_source, new_source = previous['source'], candidate['source']
    version_collision = (old_source['source_id'] == new_source['source_id']
                         and old_source['version'] == new_source['version']
                         and previous['source_digest'] != candidate['source_digest'])
    document = {'id': new_source['source_id'], 'status': 'candidate',
                'review_state': 'candidate_replacement_review_required',
                'candidate_replacement_for': [old_source['source_id']]}
    options = decision_options(document)
    for option in options:
        # Preserve upstream decision vocabulary/options, without importing their
        # projected future derivation effect as current runtime authority.
        option['projected_derivation_after_separate_owner_decision'] = option.pop('derived_artifacts_allowed_after_decision', False)
        option['derivation_authorized'] = False
    warnings = set(previous['parsed']['warnings'] + candidate['parsed']['warnings'])
    if not deltas and previous['source_sha256'] != candidate['source_sha256']:
        warnings.add('changed_originals_without_explicit_declarations')
    warnings = sorted(warnings)
    result = {'schema_version': 1, 'profile': 'axiom-source-comparison-v1',
        'before': _binding(previous), 'after': _binding(candidate), 'deltas': deltas,
        'summary': {status: counts[status] for status in ('added','changed','removed','equivalent')},
        'version_label_reused_with_different_bytes': version_collision,
        'review_brief': {'review_required': True, 'reviewer_authentication': 'calling_runtime_required',
            'source_owner_decision_required': True, 'governance_change_request_required': True,
            'required_inputs': required_inputs(document), 'decision_options': options,
            'extraction_warnings': warnings, 'complete_extraction': not warnings,
            'author_identifier_provenance': 'not_verified', 'intake_priority': 'unassigned',
            'source_register_updated': False, 'derivation_authorized': False},
        'governance_source_decision_verified': False, 'derivation_authorized': False,
        'blocking_authorized': False}
    result['comparison_digest'] = _digest(result)
    return result


def record_source_review(comparison, *, comparison_digest, decision, rationale,
                         reviewer_actor, decision_ref=None):
    if (type(comparison) is not dict or type(comparison_digest) is not str
            or not re.fullmatch('[a-f0-9]{128}', comparison_digest)
            or comparison.get('profile') != 'axiom-source-comparison-v1'):
        raise SourceError('source_comparison_invalid')
    snapshot = _strict_json(_canonical(comparison))
    expected = snapshot.pop('comparison_digest', None)
    if expected != comparison_digest or _digest(snapshot) != comparison_digest:
        raise SourceError('source_review_binding_mismatch')
    if (type(decision) is not str or decision not in REVIEW_DECISIONS
            or type(rationale) is not str or not rationale.strip() or len(rationale) > 16384
            or any(ord(char) < 32 and char not in '\n\r\t' or ord(char) == 127 for char in rationale)
            or not _label(reviewer_actor, 1024)):
        raise SourceError('source_review_invalid')
    if decision_ref is not None and not _label(decision_ref, 2048):
        raise SourceError('source_review_reference_invalid')
    # Older saved comparisons can report a clean parse with zero declarations.
    # Preserve the signed record and recheck its originals for new advice.
    if decision == 'recommend_approval' and (
            not snapshot['review_brief']['complete_extraction']
            or (not snapshot['deltas'] and snapshot['before']['source_sha256'] != snapshot['after']['source_sha256'])):
        raise SourceError('source_incomplete_extraction_review_required')
    result = {'schema_version': 1, 'profile': 'axiom-source-review-recommendation-v1',
        'comparison_digest': comparison_digest, 'before': snapshot['before'], 'after': snapshot['after'],
        'decision': decision, 'rationale': rationale, 'reviewer_actor': reviewer_actor,
        'decision_ref': decision_ref, 'review_semantics': 'recommendation_only',
        'reviewer_authentication': 'calling_runtime_required',
        'source_owner_decision_required': True, 'governance_change_request_required': True,
        'governance_source_decision_verified': False, 'source_register_updated': False,
        'derivation_authorized': False, 'blocking_authorized': False}
    result['review_digest'] = _digest(result)
    return result
