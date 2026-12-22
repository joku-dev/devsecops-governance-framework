"""Authenticated-route reader for one actual recorded native report.

ACL belongs to the caller. This port checks the retained parent/report graph and
saved derived bytes, without current renderer/model/provider or upstream image IO.
"""
from __future__ import annotations

import base64
import hashlib
import json

from lib import native_result_view as view
from . import native_report_jobs as reports
from .contracts import RuntimeFault, canonical_json, digest


def _fail(code, status=409):
    raise RuntimeFault('native_result_' + code, status)


def _object(pairs):
    value = {}
    for key, item in pairs:
        if key in value: _fail('projection_invalid')
        value[key] = item
    return value


def read(application, report_job):
    """Return the bounded saved candidate, never a new governance assessment."""
    try:
        return _read(application, report_job)
    except view.NativeResultViewError as error:
        raise RuntimeFault(error.code, error.status) from None
    except RuntimeFault: raise
    except (ValueError, KeyError, TypeError, AttributeError, OSError, UnicodeError, RecursionError):
        _fail('stored_contract_invalid')


def _read(application, report_job):
    def check():
        application.assert_operating_lease()
        return False
    check()
    if type(report_job) is not dict or report_job.get('kind') != 'prepare_proposal' or report_job.get('state') != 'succeeded':
        _fail('report_required')
    actual = reports._proposal(application, report_job)
    if not reports.is_native_job(application, actual): _fail('report_required')
    manifest = reports._validate_completed(application, actual, check=check, live=False, verify_originals=False)
    public = next(row for row in manifest['public_manifest'] if row['name'] == 'assessment.json')
    entry = next(row for row in actual['result']['plan']['files'] if row['path'] == public['path'])
    raw = base64.b64decode(entry['content_base64'], validate=True)
    if len(raw) > view.PROJECTION_BYTES: _fail('projection_byte_limit', 413)
    projection = json.loads(raw.decode('utf-8'), object_pairs_hook=_object,
                            parse_constant=lambda value: _fail('projection_invalid'))
    if raw != view.projection_bytes(projection): _fail('projection_serialization_invalid')
    parent = manifest['parent']
    if (projection['source_kind'] != parent['kind'] or projection['export_profile'] != manifest['profile'] or projection['export_id'] != manifest['export_id']
            or projection['parent_result_digest'] != parent['result_digest']): _fail('projection_binding_invalid')
    if manifest['profile'] == 'governance-domain-native-report-v1':
        if (projection['result_content_digest'] != parent['result_content_digest']
                or projection['evaluation_digest'] != parent['evaluation_digest']
                or projection['domain'] != parent['domain'] or projection['source_profile'] != parent['assessment_profile']):
            _fail('projection_binding_invalid')
        saved = application.jobs.get(parent['job_id'])['result']['evaluation']['binding']
        if projection['input_binding_digest'] != saved['input_digest']: _fail('projection_binding_invalid')
    else:
        if (projection['assessment_content_digest'] != parent['assessment_content_digest']
                or projection['native_result_digest'] != parent['native_result_digest']): _fail('projection_binding_invalid')
    candidate = {'schema_version': 1, 'profile': view.PROFILE, 'classification': 'recorded_native_candidate',
        'repository_id': actual['repository_id'], 'report_job_id': actual['id'],
        'parent_job_id': actual['payload']['evaluation_job_id'], 'report_recorded_at': actual['updated_at'],
        'report_result_digest': digest(actual['result']), 'projection_sha512': hashlib.sha512(raw).hexdigest(),
        'recorded_projection': projection, 'verification_scope': 'retained_parent_and_report_bytes',
        'replay_admission': 'not_performed', 'history_completeness': 'not_established',
        **{key: False for key in ('official_latest', 'governance_acceptance', 'blocking_authorized', 'freshness_renewed')}}
    view.validate(candidate); check()
    return candidate
