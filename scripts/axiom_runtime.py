#!/usr/bin/env python3
"""Run the AXIOM V2.1 development runtime natively on macOS and Linux."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import sqlite3
import sys
import threading

# Installed releases are immutable and may be verified after starting the CLI.
sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/control-center-api'))


# Stable operator diagnostics; arbitrary exception text may contain secrets.
PUBLIC_FAILURE_REASONS = frozenset((
    'assurance_proof_migration_target_controller_mismatch',
    'assurance_proof_history_migration_source_version',
    'assurance_proof_migration_successor_required',
    'assurance_proof_migration_operator_required',
    'runtime_configuration_requires_private_regular_file', 'runtime_configuration_incomplete',
    'runtime_configuration_types_invalid', 'repositories_list_required', 'duplicate_repository',
    'absolute_state_root_required', 'aes256_key_required', 'database_driver_invalid',
    'database_dsn_required', 'oidc_configuration_required', 'oidc_https_endpoint_required',
    'oidc_grants_invalid', 'oidc_browser_invalid', 'oidc_browser_incomplete',
    'session_aes256_key_required', 'shared_identity_callback_migration_required',
    'package_web_root_escapes_release', 'built_control_center_required',
    'identity_ca_absolute_path_required', 'identity_ca_unavailable',
    'native_tls_absolute_files_required', 'native_tls_material_invalid', 'native_tls13_unavailable',
))


def public_failure_reason(error):
    if isinstance(error, ValueError) and str(error) in PUBLIC_FAILURE_REASONS:
        return str(error)
    if isinstance(error, OSError) and type(error.errno) is int and 0 <= error.errno <= 4095:
        return 'runtime_os_error_' + str(error.errno)
    return 'runtime_configuration_or_operation_failed'


def operating_error_types():
    # Driver errors can arise after the lease connection succeeds, including
    # statements and cleanup. Use only the already loaded optional driver so a
    # SQLite operation never imports PostgreSQL dependencies to format a failure.
    errors = (ValueError, OSError, sqlite3.Error)
    driver_error = getattr(sys.modules.get('psycopg'), 'Error', None)
    if isinstance(driver_error, type) and issubclass(driver_error, Exception):
        errors += (driver_error,)
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    submissions = ('capture-assurance-history', 'verify-assurance-proof', 'intake-native-result', 'inspect-ci', 'catalog-ci', 'collect-ci', 'assess-evidence', 'compare-sources', 'record-source-review', 'verify-evidence', 'import-original', 'recover-original', 'capture-ci-facts', 'capture-scm-source', 'collect-ci-originals', 'assess-measured', 'assess-consolidated')
    snapshots = ('backup-runtime', 'restore-runtime')
    recoveries = ('recovery-inventory', 'recovery-resume', 'recovery-discard-attempt')
    update_actions = ('package-update-schema-preview', 'package-update-migrate-schema', 'package-update-plan', 'package-update-capture', 'package-update-verify-restore',
                      'package-update-activate', 'package-update-admit', 'package-update-status',
                      'package-update-reprepare', 'package-update-abort')
    parser.add_argument('action', choices=('check-config', 'observe-scm-reviews', 'refresh-github-reviews', 'serve', 'worker', 'prepare-measured-case', 'compare-measured-scans', 'prepare-measured-action', 'migrate-assurance-state', 'migrate-assurance-history-state', *submissions, *snapshots, *recoveries, *update_actions, 'discard-original-stage', 'recover-original-attempts', 'discard-original-attempt'))
    parser.add_argument('--config', default=os.environ.get('AXIOM_RUNTIME_CONFIG'))
    parser.add_argument('--host', default='127.0.0.1', choices=('127.0.0.1', '::1'))
    parser.add_argument('--port', type=int, default=8768)
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--watch-reviews', action='store_true',
                        help='Repeat refresh-github-reviews every ten minutes until stopped')
    parser.add_argument('--tls-cert-file', type=Path)
    parser.add_argument('--tls-key-file', type=Path)
    for flag in ('repository-id', 'run-id', 'revision', 'job-id', 'artifact-id', 'evidence-id',
                 'snapshot-context-file', 'snapshot-file', 'backup-key-file', 'backup-trust-registry', 'backup-signing-key',
                 'backup-signing-key-id', 'deployment-id', 'snapshot-id', 'runtime-revision', 'idempotency-key', 'old-source-job-id', 'new-source-job-id',
                 'comparison-job-id', 'comparison-digest', 'decision', 'rationale', 'decision-ref',
                 'scan-evidence-id', 'subject-evidence-id', 'original-file', 'staged-id', 'source-path', 'request-file', 'attempt-id', 'source-config', 'checkpoint-id', 'inventory-digest', 'input-actor'):
        parser.add_argument('--' + flag)
    parser.add_argument('--snapshot-profile', choices=('legacy-v2', 'stream-v1', 'queue-v1'), default='legacy-v2')
    parser.add_argument('--reconcile-unknown-job-id', action='append', default=[])
    parser.add_argument('--attempt', type=int)
    parser.add_argument('--report-job-id')
    parser.add_argument('--intake-profile', choices=('native-manual-devsecops-l1-intake-v1',
        'native-manual-domain-intake-v1','native-manual-joined-assurance-intake-v1'), default='native-manual-devsecops-l1-intake-v1')
    parser.add_argument('--profile', choices=('vulnerability-scan-v1',), default='vulnerability-scan-v1')
    parser.add_argument('--subject', help='Operator subject in the trusted local OIDC grant configuration')
    parser.add_argument('--expected-request-digest')
    parser.add_argument('--compare-measured-job-id', help='Compare a separate retained scan assessment')
    args = parser.parse_args(argv)
    if args.compare_measured_job_id is not None and args.action not in ('prepare-measured-action', 'compare-measured-scans'):
        parser.error('--compare-measured-job-id requires prepare-measured-action or compare-measured-scans')
    if args.action == 'compare-measured-scans' and not args.compare_measured_job_id:
        parser.error('compare-measured-scans requires --compare-measured-job-id')
    if args.expected_request_digest is not None and args.action != 'prepare-measured-action':
        parser.error('--expected-request-digest requires prepare-measured-action')
    if args.watch_reviews and (args.action != 'refresh-github-reviews' or args.once):
        parser.error('--watch-reviews requires refresh-github-reviews without --once')
    if not args.config:
        parser.error('--config or AXIOM_RUNTIME_CONFIG is required')
    if not 1024 <= args.port <= 65535:
        parser.error('port must be between1024 and65535')
    from lib.axiom_runtime.bootstrap import load_config, create_runtime, create_api
    config = load_config(args.config)
    native_tls = None
    if args.tls_cert_file is not None or args.tls_key_file is not None:
        if args.action not in ('serve', 'check-config'):
            parser.error('server TLS options require serve or check-config')
        if args.tls_cert_file is None or args.tls_key_file is None:
            parser.error('server TLS requires both tls-cert-file and tls-key-file')
        from lib.axiom_runtime.native_tls import load_server_tls
        native_tls = load_server_tls(args.tls_cert_file, args.tls_key_file)
    if args.action == 'refresh-github-reviews':
        if not (args.subject and args.repository_id):
            parser.error('refresh-github-reviews requires subject and repository-id')
        from lib.axiom_runtime.review_snapshots import REFRESH_SECONDS, refresh
        stopped = threading.Event()
        if args.watch_reviews:
            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, lambda *_: stopped.set())
        while not stopped.is_set():
            try:
                if config is None:
                    config = load_config(args.config)
                result = refresh(config, args.repository_id, args.subject)
                print(json.dumps(result), flush=True)
            except (OSError, ValueError):
                if not args.watch_reviews:
                    raise
                print('GitHub review refresh unavailable.', file=sys.stderr, flush=True)
            if not args.watch_reviews or stopped.wait(REFRESH_SECONDS):
                break
            # Never reuse a previous grant when a configuration reload fails.
            config = None
        return 0
    if args.action == 'observe-scm-reviews':
        if not (args.subject and args.repository_id and args.request_file and Path(args.request_file).is_absolute()):
            parser.error('observe-scm-reviews requires subject, repository-id and an absolute request-file')
        from lib.axiom_runtime.application import strict_json
        from lib.axiom_runtime.permissions import read_private_configuration
        from lib.axiom_runtime.scm_reviews import operator_observation
        selector = strict_json(read_private_configuration(Path(args.request_file), maximum_bytes=4096))
        print(json.dumps(operator_observation(config, args.repository_id, args.subject, selector)))
        return 0
    if args.action == 'check-config':
        print('AXIOM runtime configuration valid; database and service health not tested.')
        return 0
    if args.action in ('migrate-assurance-state', 'migrate-assurance-history-state'):
        if not args.subject:
            parser.error('explicit state migration requires configured operator subject')
        from lib.axiom_runtime.assurance_proofs import migrate_state, migrate_history_state
        selected = migrate_state if args.action == 'migrate-assurance-state' else migrate_history_state
        print(json.dumps(selected(config, subject=args.subject))); return 0
    if args.snapshot_context_file and (args.action != 'restore-runtime'):
        parser.error('snapshot-context-file is only admitted for explicit historical restore')
    if args.action in update_actions:
        if not args.subject or not args.request_file:
            parser.error('package-update actions require subject and an absolute bounded private JSON request-file')
        from lib.axiom_runtime.bootstrap import configured_policy
        from lib.axiom_runtime.application import strict_json
        from lib.axiom_runtime.permissions import read_private_configuration
        from lib.axiom_runtime.package_updates import operate as update_operation
        request_path = Path(args.request_file)
        if not request_path.is_absolute():
            parser.error('package-update request-file must be absolute')
        from lib.axiom_runtime.contracts import RuntimeFault
        try:
            fields = strict_json(read_private_configuration(request_path, maximum_bytes=1024**2))
            if type(fields) is not dict:
                parser.error('package-update request must be a JSON object')
            if set(fields) & {'actor', 'config', 'action'}:
                parser.error('package-update request may not supply actor, config or action')
            user = configured_policy(config).principal({'sub': args.subject}, config['oidc']['issuer'])
            result = update_operation(config, args.action.removeprefix('package-update-').replace('-', '_'),
                                      actor=user.actor, **fields)
        except RuntimeFault as error:
            # Update faults contain stable public codes; never print native
            # exception text, request JSON or private operator paths.
            import re
            code = error.code if re.fullmatch(r'[a-z][a-z0-9_]{0,127}', error.code) else 'runtime_operation_failed'
            print('AXIOM package update failed. [reason=' + code + ']', file=sys.stderr)
            return 2
        print(json.dumps(result)); return 0
    if args.action in recoveries:
        if not args.subject:
            parser.error('recovery actions require subject from the trusted local grant configuration')
        from lib.axiom_runtime import recovery
        if args.action == 'recovery-inventory':
            result = recovery.inventory(config, subject=args.subject)
        else:
            if not all((args.checkpoint_id, args.inventory_digest)):
                parser.error('recovery decision requires checkpoint-id and inventory-digest from the current authenticated inventory')
            if args.action == 'recovery-resume':
                if not args.source_config:
                    parser.error('recovery-resume requires source-config for the exclusively fenced source')
                result = recovery.resume(config, source_config=load_config(args.source_config),
                    subject=args.subject, checkpoint_id=args.checkpoint_id,
                    inventory_digest=args.inventory_digest,
                    reconcile_unknown_job_ids=args.reconcile_unknown_job_id)
            else:
                if not all((args.repository_id, args.input_actor, args.idempotency_key, args.attempt_id)):
                    parser.error('recovery-discard-attempt requires repository-id, input-actor, idempotency-key and attempt-id from the exact inventory')
                result = recovery.discard_attempt(config, subject=args.subject,
                    checkpoint_id=args.checkpoint_id, inventory_digest=args.inventory_digest,
                    repository_id=args.repository_id, actor=args.input_actor,
                    idempotency_key=args.idempotency_key, attempt_id=args.attempt_id)
        print(json.dumps(result)); return 0
    if args.action in ('recover-original-attempts', 'discard-original-attempt'):
        if not all((args.repository_id, args.subject, args.idempotency_key)):
            parser.error('original attempt reconciliation requires repository-id, subject and idempotency-key')
        from lib.axiom_runtime.original_operator import recover_attempts, discard_incomplete_attempt
        if args.action == 'recover-original-attempts':
            result = recover_attempts(config, args.repository_id, subject=args.subject,
                                      idempotency_key=args.idempotency_key)
        else:
            if not args.attempt_id:
                parser.error('discard-original-attempt requires attempt-id from authenticated recovery')
            result = discard_incomplete_attempt(config, args.repository_id, subject=args.subject,
                idempotency_key=args.idempotency_key, attempt_id=args.attempt_id)
        print(json.dumps(result)); return 0
    if args.action == 'discard-original-stage':
        if not all((args.repository_id, args.subject, args.idempotency_key, args.staged_id)):
            parser.error('discard-original-stage requires repository-id, subject, idempotency-key and staged-id')
        from lib.axiom_runtime.original_operator import discard_stage
        print(json.dumps(discard_stage(config, args.repository_id, subject=args.subject,
            idempotency_key=args.idempotency_key, staged_id=args.staged_id)))
        return 0
    if args.action in snapshots:
        if args.action == 'restore-runtime' and args.snapshot_profile == 'queue-v1' and not args.source_config and not args.snapshot_context_file:
            parser.error('restore-runtime with queue-v1 requires private source-config or explicit historical context')
        required = ('snapshot_file', 'backup_key_file', 'backup_trust_registry', 'backup_signing_key_id',
                    'deployment_id', 'snapshot_id', 'runtime_revision')
        if not all(getattr(args, field) for field in required) or args.action == 'backup-runtime' and not args.backup_signing_key:
            parser.error('snapshot actions require snapshot-file, backup-key-file, backup-trust-registry, backup-signing-key-id, deployment-id, snapshot-id and runtime-revision; backup also needs backup-signing-key')
        from lib.axiom_runtime.operator_backups import operate
        print(json.dumps(operate(config, args)))
        return 0
    if args.action in ('prepare-measured-case', 'compare-measured-scans', 'prepare-measured-action'):
        if not all((args.repository_id, args.job_id, args.subject)):
            parser.error(args.action + ' requires repository-id, job-id and subject')
        from lib.axiom_runtime.measured_case import prepare_case, require_operator
        require_operator(config, args.repository_id, args.subject)
        with create_runtime(config) as application:
            if args.action == 'prepare-measured-action':
                from lib.axiom_runtime.measured_action import prepare_action
                draft = prepare_action(application, args.repository_id, args.job_id, subject=args.subject,
                                       expected_digest=args.expected_request_digest,
                                       compare_job_id=args.compare_measured_job_id)
            elif args.action == 'compare-measured-scans':
                from lib.axiom_runtime.measured_case import compare_scans
                draft = compare_scans(application, args.repository_id, args.job_id, subject=args.subject,
                                      previous_job_id=args.compare_measured_job_id)
            else:
                draft = prepare_case(application, args.repository_id, args.job_id, subject=args.subject)
        print(json.dumps(draft, sort_keys=True))
        return 0
    if args.action in submissions:
        if not all((args.repository_id, args.subject, args.idempotency_key)):
            parser.error('submission requires repository-id, subject and idempotency-key')
        if args.action == 'import-original':
            if bool(args.original_file) == bool(args.staged_id):
                parser.error('import-original requires exactly one of original-file or staged-id')
        elif args.action == 'recover-original':
            pass
        elif args.action == 'capture-scm-source':
            if not all((args.revision, args.source_path)):
                parser.error('capture-scm-source requires revision and source-path')
        elif args.action == 'intake-native-result':
            if not args.report_job_id:
                parser.error('intake-native-result requires report-job-id')
        elif args.action in ('capture-assurance-history', 'verify-assurance-proof', 'assess-measured', 'assess-consolidated'):
            if not args.request_file:
                parser.error(args.action + ' requires request-file with the public original-reference request')
        elif args.action == 'assess-evidence':
            if not args.evidence_id:
                parser.error('assess-evidence requires evidence-id')
        elif args.action == 'verify-evidence':
            if not all((args.scan_evidence_id, args.subject_evidence_id, args.revision)):
                parser.error('verify-evidence requires scan-evidence-id, subject-evidence-id and revision')
        elif args.action == 'compare-sources':
            if not all((args.old_source_job_id, args.new_source_job_id)):
                parser.error('compare-sources requires old-source-job-id and new-source-job-id')
        elif args.action == 'record-source-review':
            if not all((args.comparison_job_id, args.comparison_digest, args.decision, args.rationale)):
                parser.error('record-source-review requires comparison-job-id, comparison-digest, decision and rationale')
        elif not all((args.run_id, args.attempt, args.revision)):
            parser.error('CI actions require run-id, attempt and revision')
        if args.action in ('collect-ci', 'collect-ci-originals') and not all((args.job_id, args.artifact_id)):
            parser.error('collect-ci requires job-id and artifact-id from catalog-ci')
        from lib.axiom_runtime.bootstrap import configured_policy
        from lib.axiom_runtime.contracts import RuntimeFault
        principal = configured_policy(config).principal({'sub': args.subject}, config['oidc']['issuer'])
        role = 'reviewer' if args.action == 'record-source-review' else 'operator'
        if not principal.permits(args.repository_id, role):
            raise RuntimeFault(role + '_authority_required', 403)
    application = create_runtime(config)
    try:
        if args.action in submissions:
            if args.action == 'recover-original':
                from lib.axiom_runtime.original_intake import recover_inputs
                print(json.dumps({'staged_inputs': recover_inputs(application, args.repository_id,
                    actor=principal.actor, idempotency_key=args.idempotency_key), 'authority': 'unpublished_input'}))
                return 0
            kind = args.action.replace('-', '_')
            payload = ({'evidence_id': args.evidence_id} if kind == 'assess_evidence'
                       else {'run_id': args.run_id, 'attempt': args.attempt, 'revision': args.revision})
            if kind == 'intake_native_result':
                payload = {'profile': args.intake_profile, 'report_job_id': args.report_job_id}
            if kind == 'import_original':
                if args.staged_id:
                    from lib.axiom_runtime.original_intake import recover_inputs
                    found = [facts for facts in recover_inputs(application, args.repository_id,
                        actor=principal.actor, idempotency_key=args.idempotency_key)
                        if facts['staged_id'] == args.staged_id]
                    if len(found) != 1:
                        raise RuntimeFault('original_stage_not_found', 404)
                    payload = {'staged_facts': found[0]}
                else:
                    from lib.axiom_runtime.original_operator import stage_file
                    payload = {'staged_facts': stage_file(application, args.repository_id, args.original_file,
                        actor=principal.actor, idempotency_key=args.idempotency_key)}
            if kind == 'capture_scm_source':
                payload = {'commit': args.revision, 'path': args.source_path}
            elif kind in ('capture_assurance_history', 'verify_assurance_proof', 'assess_measured', 'assess_consolidated'):
                from lib.axiom_runtime.original_operator import read_request_file
                payload = read_request_file(args.request_file)
            if kind == 'verify_evidence':
                payload = {'profile': args.profile, 'scan_evidence_id': args.scan_evidence_id,
                           'subject_evidence_id': args.subject_evidence_id, 'revision': args.revision}
            elif kind == 'compare_sources':
                payload = {'old_source_job_id': args.old_source_job_id, 'new_source_job_id': args.new_source_job_id}
            elif kind == 'record_source_review':
                payload = {'comparison_job_id': args.comparison_job_id, 'comparison_digest': args.comparison_digest,
                           'decision': args.decision, 'rationale': args.rationale}
                if args.decision_ref:
                    payload['decision_ref'] = args.decision_ref
            if kind in ('collect_ci', 'collect_ci_originals'):
                payload.update(job_id=args.job_id, artifact_id=args.artifact_id)
            prepared = application.prepare_submission(kind, args.repository_id, payload, actor=principal.actor, idempotency_key=args.idempotency_key)
            job = application.jobs.submit(kind, args.repository_id, prepared,
                idempotency_key=args.idempotency_key, actor=principal.actor)
            print(json.dumps({'job_id': job['id'], 'state': job['state']}))
        elif args.action == 'serve':
            import uvicorn
            transport = ({'ssl_context_factory': lambda *_: native_tls.context} if native_tls else {})
            uvicorn.run(create_api(config, application), host=args.host, port=args.port,
                        access_log=False, proxy_headers=False, workers=1,
                        timeout_graceful_shutdown=20, **transport)
        else:
            from lib.axiom_runtime.contracts import RuntimeFault
            stopped = threading.Event()
            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, lambda *_: stopped.set())
            while not stopped.is_set():
                application.assert_operating_lease()
                try:
                    application.jobs.run_one(application.handlers, worker_id='worker-' + str(os.getpid()), stop_event=stopped)
                except RuntimeFault as error:
                    # A verified update gate keeps the managed worker alive and
                    # idle. Every other lease, integrity or runtime fault escapes.
                    if error.code != 'package_update_admission_required':
                        raise
                if args.once:
                    break
                stopped.wait(1)
    finally:
        application.close()
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except operating_error_types() as error:
        print('AXIOM runtime configuration or operation failed; inspect private operator configuration. '
              '[reason=' + public_failure_reason(error) + ']', file=sys.stderr)
        raise SystemExit(2)
