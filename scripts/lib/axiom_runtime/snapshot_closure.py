"""Explicit closure routing for versioned runtime snapshot adapters."""
from .backups import BackupError

# These kinds are checked by the streaming snapshot's existing closure walker.
BUILTIN_KINDS = frozenset(('intake_source', 'compare_sources', 'record_source_review',
    'verify_evidence', 'evaluate', 'assess_evidence', 'prepare_proposal', 'apply_proposal',
    'intake_evidence', 'collect_ci', 'inspect_ci', 'catalog_ci'))


def validate_closure(application, job):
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
