"""Durable candidate source custody, comparison and separated review jobs.

Paths are declared metadata, never filesystem inputs. Historical intake jobs
without original receipts require reimport; they are never silently upgraded.
"""
from __future__ import annotations

import base64
from pathlib import PurePosixPath

from ..source_document_text import PdfParserUnavailable, SourceDocumentExtractionError
from .contracts import JobCancelled, RuntimeFault, digest, label
from .crypto import canonical_bytes
from .source_lifecycle import SourceVersion, compare_sources, import_version, record_source_review
from .sources import DocumentSourceAdapter, DocumentSourceAdapterV2, SourceReference, document_source_adapter

SOURCE_KINDS = frozenset(('intake_source', 'compare_sources', 'record_source_review'))
SUFFIXES = {'text': ('.txt',), 'markdown': ('.md', '.markdown'), 'docx': ('.docx',), 'pdf': ('.pdf',)}


def _recorded_adapter(payload):
    # Missing means an already prepared historical v1 job. Never recompute its
    # parser from today's default, including during signed snapshot replay.
    adapter_id = payload.get('source_adapter_id', DocumentSourceAdapter.adapter_id)
    selected = document_source_adapter(adapter_id)
    if selected.adapter_id == DocumentSourceAdapterV2.adapter_id and payload.get('format') == 'pdf':
        raise RuntimeFault('source_parser_profile_format_invalid', 409)
    return selected


def source_reference(payload):
    format = payload.get('format')
    if type(format) is not str or format not in SUFFIXES:
        raise RuntimeFault('source_format_unsupported')
    source_id = label(payload['source_id'], maximum=1024, code='source_identity_invalid')
    path = payload.get('source_path', 'source' + SUFFIXES[format][0])
    path = label(path, maximum=8192, code='source_path_invalid')
    if PurePosixPath(path).suffix.lower() not in SUFFIXES[format]:
        raise RuntimeFault('source_format_path_mismatch')
    version = payload.get('version')
    if version is not None:
        version = label(version, maximum=1024, code='source_version_invalid')
    return SourceReference(source_id, path, version=version, status='candidate', identifier_origin='unverified')


def _parent(application, repository_id, job_id, kind):
    parent = application.jobs.get(job_id)
    if (parent['repository_id'] != repository_id or parent['kind'] != kind
            or parent['state'] != 'succeeded'):
        raise RuntimeFault('source_parent_invalid', 409)
    return parent


def original(application, repository_id, job_id):
    parent = _parent(application, repository_id, job_id, 'intake_source')
    result = parent['result']
    if not result.get('original_evidence_id'):
        raise RuntimeFault('source_original_reimport_required', 409)
    raw, receipt = application.evidence.get(repository_id, result['original_evidence_id'])
    reference = source_reference(parent['payload'])
    expected_metadata = {'origin': 'source_intake', 'import_job_id': job_id,
        'source_id': reference.source_id, 'source_path': reference.source_path,
        'source_version': reference.version, 'format': parent['payload']['format'],
        'authority': 'candidate', 'identifier_provenance': 'declared_unverified'}
    if (receipt['metadata'] != expected_metadata
            or receipt['content_digest'] != result['original_content_digest']
            or result['source']['source'] != reference.__dict__
            or raw != base64.b64decode(parent['payload']['content_base64'], validate=True)):
        raise RuntimeFault('source_original_binding_mismatch', 409)
    if result['source']['adapter_id'] != _recorded_adapter(parent['payload']).adapter_id:
        raise RuntimeFault('source_parser_profile_binding_mismatch', 409)
    version = SourceVersion(raw, canonical_bytes(result['source']).decode('utf-8'))
    # The lifecycle validates the original SHA and canonical extraction contract.
    from .source_lifecycle import validate_version
    validate_version(version)
    binding = {'job_id': job_id, 'result_digest': digest(result),
        'original_evidence_id': receipt['id'], 'receipt_digest': digest(receipt)}
    return parent, version, binding


def comparison(application, repository_id, job_id):
    parent = _parent(application, repository_id, job_id, 'compare_sources')
    result = parent['result']
    before, _, left = original(application, repository_id, parent['payload']['old_source_job_id'])
    after, _, right = original(application, repository_id, parent['payload']['new_source_job_id'])
    if parent['payload']['source_bindings'] != [left, right]:
        raise RuntimeFault('source_parent_changed', 409)
    raw, receipt = application.evidence.get(repository_id, result['comparison_evidence_id'])
    value = result['comparison']
    if (raw != canonical_bytes(value) or receipt['content_digest'] != result['comparison_content_digest']
            or receipt['metadata'] != {'origin': 'source_comparison', 'comparison_job_id': job_id,
                'source_bindings': [left, right], 'comparison_digest': value['comparison_digest']}):
        raise RuntimeFault('source_comparison_binding_mismatch', 409)
    return parent, value, {'job_id': job_id, 'result_digest': digest(result),
        'receipt_digest': digest(receipt)}, {before['actor'], after['actor'], parent['actor']}


def prepare(application, kind, repository_id, payload, *, actor=None):
    prepared = dict(payload)
    if kind == 'intake_source':
        source_reference(payload)
        if 'source_adapter_id' in payload:
            raise RuntimeFault('source_parser_profile_caller_forbidden')
        prepared['source_adapter_id'] = (DocumentSourceAdapter.adapter_id if payload['format'] == 'pdf'
                                         else DocumentSourceAdapterV2.adapter_id)
    elif kind == 'compare_sources':
        if payload['old_source_job_id'] == payload['new_source_job_id']:
            raise RuntimeFault('source_distinct_versions_required')
        _, _, before = original(application, repository_id, payload['old_source_job_id'])
        _, _, after = original(application, repository_id, payload['new_source_job_id'])
        prepared['source_bindings'] = [before, after]
    else:
        _, value, binding, authors = comparison(application, repository_id, payload['comparison_job_id'])
        if actor is None or actor in authors:
            raise RuntimeFault('source_independent_reviewer_required', 403)
        record_source_review(value, comparison_digest=payload['comparison_digest'],
            decision=payload['decision'], rationale=payload['rationale'], reviewer_actor=actor,
            decision_ref=payload.get('decision_ref'))
        prepared['comparison_binding'] = binding
    return prepared


def execute(application, job, cancelled):
    payload, repository_id, kind = job['payload'], job['repository_id'], job['kind']
    def checkpoint():
        application.assert_operating_lease()
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
    checkpoint()
    if kind == 'intake_source':
        source = source_reference(payload)
        try:
            version = import_version(source, base64.b64decode(payload['content_base64'], validate=True),
                                     adapter=_recorded_adapter(payload))
        except PdfParserUnavailable:
            raise RuntimeFault('source_pdf_parser_unavailable', 503) from None
        except SourceDocumentExtractionError:
            raise RuntimeFault('source_extraction_failed', 400) from None
        checkpoint()
        receipt = application.evidence.put(repository_id, version.original_bytes,
            {'origin': 'source_intake', 'import_job_id': job['id'], 'source_id': source.source_id,
             'source_path': source.source_path, 'source_version': source.version, 'format': payload['format'],
             'authority': 'candidate', 'identifier_provenance': 'declared_unverified'})
        return {'source': version.as_dict(), 'original_evidence_id': receipt['id'],
            'original_content_digest': receipt['content_digest'], 'authority': 'candidate',
            'derivation_authorized': False}
    if kind == 'compare_sources':
        _, before, left = original(application, repository_id, payload['old_source_job_id'])
        _, after, right = original(application, repository_id, payload['new_source_job_id'])
        if payload['source_bindings'] != [left, right]:
            raise RuntimeFault('source_parent_changed', 409)
        value = compare_sources(before, after, cancelled=cancelled)
        checkpoint()
        receipt = application.evidence.put(repository_id, canonical_bytes(value),
            {'origin': 'source_comparison', 'comparison_job_id': job['id'],
             'source_bindings': [left, right], 'comparison_digest': value['comparison_digest']})
        return {'comparison': value, 'comparison_evidence_id': receipt['id'],
            'comparison_content_digest': receipt['content_digest'], 'derivation_authorized': False}
    _, value, binding, authors = comparison(application, repository_id, payload['comparison_job_id'])
    if binding != payload['comparison_binding']:
        raise RuntimeFault('source_comparison_changed', 409)
    if job['actor'] in authors:
        raise RuntimeFault('source_independent_reviewer_required', 403)
    review = record_source_review(value, comparison_digest=payload['comparison_digest'],
        decision=payload['decision'], rationale=payload['rationale'], reviewer_actor=job['actor'],
        decision_ref=payload.get('decision_ref'))
    # Actor is established by the authenticated submission and rechecked against
    # current deployment grants by RuntimeApplication.authorize at execution.
    review['reviewer_authentication'] = 'runtime_grant_rechecked'
    review.pop('review_digest')
    from .source_lifecycle import _digest
    review['review_digest'] = _digest(review)
    checkpoint()
    receipt = application.evidence.put(repository_id, canonical_bytes(review),
        {'origin': 'source_review', 'review_job_id': job['id'], 'comparison_binding': binding})
    return {'review': review, 'review_evidence_id': receipt['id'],
        'review_content_digest': receipt['content_digest'], 'derivation_authorized': False}


def validate_snapshot(application, job):
    """Follow persisted source references, including failed attempts' parents."""
    kind, payload, repo = job['kind'], job['payload'], job['repository_id']
    if kind == 'intake_source':
        _recorded_adapter(payload)
        if job['state'] == 'succeeded' and job['result'].get('original_evidence_id'):
            original(application, repo, job['id'])
    elif kind == 'compare_sources':
        for field in ('old_source_job_id', 'new_source_job_id'):
            original(application, repo, payload[field])
        if job['state'] == 'succeeded':
            comparison(application, repo, job['id'])
    elif kind == 'record_source_review':
        _, _, binding, authors = comparison(application, repo, payload['comparison_job_id'])
        if binding != payload['comparison_binding'] or job['actor'] in authors:
            raise RuntimeFault('source_review_binding_mismatch', 409)
        if job['state'] == 'succeeded':
            result = job['result']
            raw, receipt = application.evidence.get(repo, result['review_evidence_id'])
            if (raw != canonical_bytes(result['review']) or receipt['content_digest'] != result['review_content_digest']
                    or receipt['metadata'] != {'origin': 'source_review', 'review_job_id': job['id'], 'comparison_binding': binding}):
                raise RuntimeFault('source_review_binding_mismatch', 409)
