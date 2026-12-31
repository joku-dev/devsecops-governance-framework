"""Explicit closure routing for versioned runtime snapshot adapters."""
from .backups import BackupError

# These kinds are checked by the streaming snapshot's existing closure walker.
BUILTIN_KINDS = frozenset(('intake_source', 'compare_sources', 'record_source_review',
    'verify_evidence', 'evaluate', 'assess_evidence', 'prepare_proposal', 'apply_proposal',
    'intake_evidence', 'collect_ci', 'inspect_ci', 'catalog_ci'))


def validate_native_report(application, job, *, originals_allowed=True):
    """Mandatory historical closure for explicit native report proposals.

    Recognition includes authenticated result markers and apply parents; corrupt
    native markers must not fall through to the legacy proposal contract.
    """
    if job['kind'] not in ('prepare_proposal', 'apply_proposal'):
        return False
    from .native_report_jobs import is_native_job, validate_snapshot
    if not is_native_job(application, job):
        return False
    if not originals_allowed:
        raise BackupError('snapshot_native_report_stream_profile_required')
    validate_snapshot(application, job)
    return True


def validate_closure(application, job):
    from .assurance_join_jobs import is_joined
    if is_joined(job['kind'], job.get('payload')):
        from .assurance_join_jobs import validate_snapshot
        return validate_snapshot(application, job)
    if job['kind'] == 'capture_assurance_history':
        from .assurance_history_jobs import validate_snapshot
        return validate_snapshot(application, job)
    if job['kind'] == 'verify_assurance_proof':
        from .assurance_proofs import validate_snapshot
        return validate_snapshot(application, job)
    if job['kind'] == 'assess_evidence':
        from .source_lineage import validate_job
        return validate_job(application, job)
    if job['kind'] == 'intake_native_result':
        from .native_result_intake import validate_snapshot
        return validate_snapshot(application, job)
    if validate_native_report(application, job):
        return
    if job['kind'] == 'import_original':
        from .original_jobs import validate_snapshot
        return validate_snapshot(application, job)
    if job['kind'] in ('capture_ci_facts', 'capture_scm_source'):
        from .provider_fact_jobs import validate_snapshot
        return validate_snapshot(application, job)
    if job['kind'] == 'collect_ci_originals':
        from .ci_original_jobs import validate_snapshot
        return validate_snapshot(application, job)
    if job['kind'] == 'assess_measured':
        from .measured_jobs import validate_snapshot
        return validate_snapshot(application, job)
    if job['kind'] == 'assess_consolidated':
        from .consolidated_jobs import validate_snapshot
        return validate_snapshot(application, job)
    if job['kind'] not in BUILTIN_KINDS:
        raise BackupError('snapshot_job_closure_adapter_required')


def validate_package_update(application, *, check=lambda:None):
    """Mandatory historical update-record closure, no current-policy replay."""
    from .package_updates import validate_snapshot
    return validate_snapshot(application,check=check)
