#!/usr/bin/env python3
"""Run the AXIOM V2.1 development runtime natively on macOS and Linux."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import sys
import threading

# Installed releases are immutable and may be verified after starting the CLI.
sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/control-center-api'))


# Stable operator diagnostics; arbitrary exception text may contain secrets.
PUBLIC_FAILURE_REASONS = frozenset((
    'runtime_configuration_requires_private_regular_file', 'runtime_configuration_incomplete',
    'runtime_configuration_types_invalid', 'repositories_list_required', 'duplicate_repository',
    'absolute_state_root_required', 'aes256_key_required', 'database_driver_invalid',
    'database_dsn_required', 'oidc_configuration_required', 'oidc_https_endpoint_required',
    'oidc_grants_invalid', 'oidc_browser_invalid', 'oidc_browser_incomplete',
    'session_aes256_key_required', 'shared_identity_callback_migration_required',
    'package_web_root_escapes_release', 'built_control_center_required',
    'identity_ca_absolute_path_required', 'identity_ca_unavailable',
))


def public_failure_reason(error):
    if isinstance(error, ValueError) and str(error) in PUBLIC_FAILURE_REASONS:
        return str(error)
    if isinstance(error, OSError) and type(error.errno) is int and 0 <= error.errno <= 4095:
        return 'runtime_os_error_' + str(error.errno)
    return 'runtime_configuration_or_operation_failed'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('check-config', 'serve', 'worker', 'inspect-ci', 'catalog-ci', 'collect-ci'))
    parser.add_argument('--config', default=os.environ.get('AXIOM_RUNTIME_CONFIG'))
    parser.add_argument('--host', default='127.0.0.1', choices=('127.0.0.1', '::1'))
    parser.add_argument('--port', type=int, default=8768)
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--repository-id')
    parser.add_argument('--run-id')
    parser.add_argument('--attempt', type=int)
    parser.add_argument('--revision')
    parser.add_argument('--job-id')
    parser.add_argument('--artifact-id')
    parser.add_argument('--subject', help='Operator subject in the trusted local OIDC grant configuration')
    parser.add_argument('--idempotency-key')
    args = parser.parse_args(argv)
    if not args.config:
        parser.error('--config or AXIOM_RUNTIME_CONFIG is required')
    if not 1024 <= args.port <= 65535:
        parser.error('port must be between 1024 and 65535')
    from lib.axiom_runtime.bootstrap import load_config, create_runtime, create_api
    config = load_config(args.config)
    if args.action == 'check-config':
        print('AXIOM runtime configuration valid; database and service health not tested.')
        return 0
    if args.action in ('inspect-ci', 'catalog-ci', 'collect-ci'):
        if not all((args.repository_id, args.run_id, args.attempt, args.revision, args.subject, args.idempotency_key)):
            parser.error('CI actions require repository-id, run-id, attempt, revision, subject and idempotency-key')
        from lib.axiom_runtime.bootstrap import configured_policy
        from lib.axiom_runtime.contracts import RuntimeFault
        principal = configured_policy(config).principal({'sub': args.subject}, config['oidc']['issuer'])
        if not principal.permits(args.repository_id, 'operator'):
            raise RuntimeFault('operator_authority_required', 403)
    application = create_runtime(config)
    if args.action in ('inspect-ci', 'catalog-ci', 'collect-ci'):
        kind = args.action.replace('-', '_')
        selected = {'run_id': args.run_id, 'attempt': args.attempt, 'revision': args.revision}
        if kind == 'collect_ci':
            if not args.job_id or not args.artifact_id:
                parser.error('collect-ci requires job-id and artifact-id from catalog-ci')
            selected.update({'job_id': args.job_id, 'artifact_id': args.artifact_id})
        payload = application.prepare_submission(kind, args.repository_id, selected)
        job = application.jobs.submit(kind, args.repository_id, payload,
            idempotency_key=args.idempotency_key, actor=principal.actor)
        print(json.dumps({'job_id': job['id'], 'state': job['state']}))
    elif args.action == 'serve':
        import uvicorn
        uvicorn.run(create_api(config, application), host=args.host, port=args.port,
                    access_log=False, proxy_headers=False)
    else:
        stopped = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stopped.set())
        while not stopped.is_set():
            application.jobs.run_one(application.handlers, worker_id='worker-' + str(os.getpid()), stop_event=stopped)
            if args.once:
                break
            stopped.wait(1)
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as error:
        print('AXIOM runtime configuration or operation failed; inspect private operator configuration. '
              '[reason=' + public_failure_reason(error) + ']', file=sys.stderr)
        raise SystemExit(2)
