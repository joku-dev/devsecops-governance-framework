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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('check-config', 'serve', 'worker', 'inspect-ci'))
    parser.add_argument('--config', default=os.environ.get('AXIOM_RUNTIME_CONFIG'))
    parser.add_argument('--host', default='127.0.0.1', choices=('127.0.0.1', '::1'))
    parser.add_argument('--port', type=int, default=8768)
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--repository-id')
    parser.add_argument('--run-id')
    parser.add_argument('--attempt', type=int)
    parser.add_argument('--revision')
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
    if args.action == 'inspect-ci':
        if not all((args.repository_id, args.run_id, args.attempt, args.revision, args.subject, args.idempotency_key)):
            parser.error('inspect-ci requires repository-id, run-id, attempt, revision, subject and idempotency-key')
        from lib.axiom_runtime.bootstrap import configured_policy
        from lib.axiom_runtime.contracts import RuntimeFault
        principal = configured_policy(config).principal({'sub': args.subject}, config['oidc']['issuer'])
        if not principal.permits(args.repository_id, 'operator'):
            raise RuntimeFault('operator_authority_required', 403)
    application = create_runtime(config)
    if args.action == 'inspect-ci':
        payload = application.prepare_submission('inspect_ci', args.repository_id,
            {'run_id': args.run_id, 'attempt': args.attempt, 'revision': args.revision})
        job = application.jobs.submit('inspect_ci', args.repository_id, payload,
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
    except (ValueError, OSError):
        print('AXIOM runtime configuration or operation failed; inspect private operator configuration.', file=sys.stderr)
        raise SystemExit(2)
