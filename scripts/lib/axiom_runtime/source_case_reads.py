"""Read one real review closure against the current trusted governance context.

This is ephemeral decision support. Source extraction is checked with today's
adapter; retained evidence, recommendations and current model facts stay distinct.
Repository ACL is established by the HTTP caller before entering this port.
"""
from __future__ import annotations

from datetime import datetime, timezone
import time

from . import source_jobs
from .contracts import RuntimeFault, digest


def _closure(application, review_job, check):
    check()
    if (type(review_job) is not dict or review_job.get('kind') != 'record_source_review'
            or review_job.get('state') != 'succeeded'):
        raise RuntimeFault('source_case_review_required', 409)
    actual = source_jobs._parent(application, review_job['repository_id'], review_job['id'], 'record_source_review')
    if actual != review_job:
        raise RuntimeFault('source_case_review_changed', 409)
    source_jobs.validate_snapshot(application, actual)
    check()
    parent, comparison, _, _ = source_jobs.comparison(application, actual['repository_id'], actual['payload']['comparison_job_id'])
    originals, sources = {}, []
    for side, field in (('before', 'old_source_job_id'), ('after', 'new_source_job_id')):
        check()
        original, version, binding = source_jobs.original(application, actual['repository_id'], parent['payload'][field])
        originals[side] = {**binding, 'content_digest': original['result']['original_content_digest']}
        parsed = version.as_dict()
        sources.append({'side': side, 'source_id': version.source.source_id,
                        'version': version.source.version, 'sha256': parsed['source_sha256']})
    graph = {'repository_id': actual['repository_id'], 'review_job_id': actual['id'],
        'review_result_digest': digest(actual['result']), 'comparison_job_id': parent['id'],
        'comparison_result_digest': digest(parent['result']),
        'comparison_digest': comparison['comparison_digest'], 'originals': originals}
    check()
    return graph, comparison, actual['result']['review'], sources


def read(application, review_job, *, context_port=None):
    """Use a server-composed context port; no request field can select its root."""
    from lib import source_case_support
    from .source_case_context import GovernanceContextPort
    deadline = time.monotonic() + 90
    def check():
        application.assert_operating_lease()
        if time.monotonic() >= deadline:
            raise RuntimeFault('source_case_deadline_exceeded', 503)
    try:
        graph, comparison, review, sources = _closure(application, review_job, check)
        context = (context_port or GovernanceContextPort()).load(sources, check=check)
        check()
        value = source_case_support.build(graph, comparison, review, context,
            generated_at=datetime.now(timezone.utc).isoformat())
        context.assert_unchanged()
        check()
        rebound = _closure(application, review_job, check)
        if rebound != (graph, comparison, review, sources):
            raise RuntimeFault('source_case_inputs_changed', 409)
        context.assert_unchanged()
        check()
        return value
    except RuntimeFault:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, OSError, UnicodeError, RecursionError) as error:
        # Only the shared service's explicit public error type may set a code.
        public_error = getattr(source_case_support, 'SourceCaseError', ())
        if public_error and isinstance(error, public_error):
            raise RuntimeFault(error.code, error.status) from None
        raise RuntimeFault('source_case_context_unavailable', 409) from None
