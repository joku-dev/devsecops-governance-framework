#!/usr/bin/env python3
"""MC-01..07 local measurement CLI. Providers run only after an explicit `run --`."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from pathlib import Path
import sys
import uuid

from lib.axiom_measurements.core import ORIGINAL_SKILL_VALIDATION, Store, audit_references, canonical, digest, now, source_context, validate_baseline
from lib.axiom_measurements.capture import Capture, run_process

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'measurements/axiom-v2.1/baseline/AXIOM_V2_1_Messbaseline_v1_0_2026-12-12.json'


def load(path):
    return json.loads(Path(path).read_text())


def output(value, path=None):
    raw = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    if path:
        p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            if p.read_text() != raw:
                raise ValueError('output already exists with different bytes; use a new snapshot ID/path')
        else:
            with p.open('x') as f:
                f.write(raw)
            p.chmod(0o600)
    else:
        print(raw, end='')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--core', action='store_true', help='Use core baseline 1.1 and a separate ledger')
    p.add_argument('--store', type=Path, help='Explicit private store for the selected scope')
    sub = p.add_subparsers(dest='action', required=True)
    diagnostic = sub.add_parser('diagnose', help='Summarize an existing test log privately; no provider, test or ledger write')
    diagnostic.add_argument('--log', required=True, type=Path)
    diagnostic.add_argument('--phase', required=True)
    diagnostic.add_argument('--command-file', type=Path, help='Existing JSON argv array; never executed')
    diagnostic.add_argument('--include-private-excerpt', action='store_true')
    diagnostic.add_argument('--output', required=True, type=Path, help='New private JSON file outside the checkout')
    init = sub.add_parser('init'); init.add_argument('--baseline', type=Path)
    init.add_argument('--boundary', type=Path, required=True)
    audit = sub.add_parser('audit'); audit.add_argument('--baseline', type=Path); audit.add_argument('--output')
    for action in ('event', 'evidence', 'regime', 'usage', 'allocate', 'forecast', 'observe'):
        a = sub.add_parser(action); a.add_argument('file', type=Path)
    imp = sub.add_parser('import-codex'); imp.add_argument('file', type=Path); imp.add_argument('--capture-id', required=True)
    imp.add_argument('--execution-id', required=True); imp.add_argument('--outcome'); imp.add_argument('--criterion')
    imp.add_argument('--profile', choices=('local', 'full'), default='local'); imp.add_argument('--synthetic', action='store_true')
    imp.add_argument('--client-version')
    imp.add_argument('--overhead-reason', default='unallocated_import')
    snap = sub.add_parser('snapshot'); snap.add_argument('--profile', choices=('local', 'full'), required=True)
    snap.add_argument('--cutoff', required=True); snap.add_argument('--id', required=True); snap.add_argument('--output')
    snap.add_argument('--period-days', type=int, default=7)
    checkpoint = sub.add_parser('checkpoint'); checkpoint.add_argument('--id'); checkpoint.add_argument('--cutoff')
    inputs = sub.add_parser('profile-inputs'); inputs.add_argument('--output-dir', type=Path, required=True)
    comp = sub.add_parser('compare'); comp.add_argument('before', type=Path); comp.add_argument('after', type=Path)
    ci = sub.add_parser('collect-ci'); ci.add_argument('export', type=Path); ci.add_argument('--mappings', type=Path, required=True)
    sub.add_parser('usage-report'); sub.add_parser('calibration')
    run = sub.add_parser('run'); run.add_argument('--outcome', required=True); run.add_argument('--criterion')
    run.add_argument('--profile', choices=('local', 'full'), default='local'); run.add_argument('--timeout', type=float, default=3600)
    run.add_argument('--parent-execution'); run.add_argument('--regime', required=True); run.add_argument('--synthetic', action='store_true')
    run.add_argument('--client-version')
    run.add_argument('command', nargs=argparse.REMAINDER)
    a = p.parse_args(argv)
    if a.action == 'diagnose':
        from lib.axiom_measurements.diagnostics import summarize
        from lib.agent_receipts import private_destination, write_private_artifact
        target = private_destination(ROOT, a.output)
        value = summarize(a.log, a.phase, command_file=a.command_file, private_excerpt=a.include_private_excerpt)
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        write_private_artifact(target, value)
        output({'diagnostic': str(target), 'private': True, 'execution_performed': False, 'ledger_modified': False})
        return 0
    if a.action in ('init', 'audit'):
        if a.core and a.baseline:
            p.error('--core is pinned and cannot be combined with --baseline')
        if a.core:
            from lib.axiom_measurements.core_scope import core_baseline
            definition = core_baseline(ROOT)
        else:
            definition = load(a.baseline or BASELINE)
            if definition.get('baseline_version') != '1.0':
                p.error('use --core for the core scope')
        validate_baseline(definition)
    if a.action == 'audit':
        output(audit_references(ROOT, definition), a.output); return 0
    if a.action == 'compare':
        before, after = load(a.before), load(a.after)
        if before['end_point'] != after['end_point']:
            raise ValueError('local/full endpoints must not be added or compared as effort units')
        output({'end_point': after['end_point'], 'scope_changed': before['baseline_digest'] != after['baseline_digest'],
                'source_changed': before['source'] != after['source'],
                'current_verified_delta': (after['current_verified_outcomes'] - before['current_verified_outcomes']
                    if before['baseline_digest'] == after['baseline_digest'] else None),
                'change_causes': after['comparison_causes'], 'implementation_delta_inferred_from_evidence': False})
        return 0
    legacy = ROOT / '.axiom-measurements/ledger.sqlite3'
    core_path = legacy.parent / 'core-1.1/ledger.sqlite3'
    if a.store is None:
        a.store = core_path if a.core else Path(os.environ.get('AXIOM_MEASUREMENT_STORE', legacy))
    other = legacy if a.core else core_path
    if a.store.resolve() == other.resolve() or (a.store.exists() and other.exists() and a.store.samefile(other)):
        p.error('store reserved for the other measurement scope')
    store = Store(a.store)
    if a.action != 'init':
        baseline = store.baseline()
        if (baseline['baseline_version'] == '1.1') != a.core:
            p.error('measurement scope does not match store')
        if a.core:
            validate_baseline(baseline)
    if a.action == 'init':
        boundary = load(a.boundary)
        from lib.axiom_measurements.core import instant
        if boundary['window_start'] == 'at_first_initialization':
            previous = store.records('boundary')
            boundary['window_start'] = previous[0]['window_start'] if previous else now()
        instant(boundary['window_start'])
        if not boundary.get('entry_points') or not boundary.get('exclusions'):
            raise ValueError('explicit capture boundary and exclusions required')
        store.initialize(definition, boundary)
        output({'initialized': True, 'store': str(store.path), 'historical_tokens_invented': False})
    elif a.action in ('event', 'evidence', 'regime', 'usage', 'allocate', 'forecast', 'observe'):
        method = {'event': store.work, 'evidence': store.evidence, 'regime': store.regime,
                  'usage': store.usage, 'allocate':store.allocate, 'forecast': store.forecast, 'observe': store.observe_forecast}[a.action]
        output({'inserted': method(load(a.file))})
    elif a.action == 'snapshot':
        output(store.snapshot(ROOT, a.profile, a.cutoff, a.id, period_days=a.period_days), a.output)
    elif a.action == 'checkpoint':
        cutoff = a.cutoff or now(); key = a.id or datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,100}', key):
            raise ValueError('checkpoint ID must be a simple filename-safe identifier')
        paths = {}
        for profile in ('local', 'full'):
            path = store.path.parent / 'snapshots' / (key + '-' + profile + '.json')
            output(store.snapshot(ROOT, profile, cutoff, key + '-' + profile), path)
            paths[profile] = str(path)
        output({'cutoff_at':cutoff, 'snapshots':paths, 'original_skill_validation':ORIGINAL_SKILL_VALIDATION})
    elif a.action == 'profile-inputs':
        from lib.axiom_measurements.core import profile_input
        for profile in ('local','full'):
            output(profile_input(store.baseline(),profile),a.output_dir/(profile+'.json'))
        output({'profiles':['local','full'],'original_skill_validation':ORIGINAL_SKILL_VALIDATION})
    elif a.action == 'usage-report':
        output(store.usage_summary())
    elif a.action == 'calibration':
        output(store.calibration())
    elif a.action == 'collect-ci':
        output(store.collect_ci(load(a.export), load(a.mappings)))
    elif a.action == 'import-codex':
        store.criterion(a.outcome, a.criterion, a.profile) if a.outcome else None
        context = {'capture_id': a.capture_id, 'execution_id': a.execution_id, 'outcome_id': a.outcome,
                   'criterion_id': a.criterion, 'profile': a.profile, 'synthetic': a.synthetic,
                   'overhead_reason': a.overhead_reason if a.outcome is None else None,
                   'source_digest': None, 'normalization': 'axiom-codex-terminal-turn/1', 'client_version':a.client_version}
        # No raw streams are copied. Source changes are retained as separate hashes.
        from lib.axiom_measurements.usage import Normalizer
        normalizer = Normalizer(context)
        with a.file.open('rb') as f:
            for line in f:
                if len(line) > 1024 * 1024:
                    raise ValueError('oversize import line')
                row = normalizer.accept(line)
                if row:
                    store.usage(row)
        sha = hashlib.sha256(a.file.read_bytes()).hexdigest()
        store.put('capture_import', a.capture_id + '/' + sha, {'capture_id': a.capture_id, 'source_sha256': sha})
        output(store.usage_summary())
    elif a.action == 'run':
        command = a.command[1:] if a.command[:1] == ['--'] else a.command
        if not command or a.timeout <= 0 or a.timeout > 86400:
            raise ValueError('explicit command and timeout in (0,86400] required')
        store.criterion(a.outcome, a.criterion, a.profile)
        if a.regime not in {r['regime_id'] for r in store.records('regime')}:
            raise ValueError('declare the actual model/capacity regime before starting work')
        previous = [r for r in store.records('work') if r['outcome_id'] == a.outcome
                    and r.get('profile', 'local') == a.profile]
        if previous and previous[-1]['kind'] in ('technically_verified', 'invalidated', 'blocked'):
            raise ValueError('explicit reopen/unblock event required before continuing this outcome')
        execution = uuid.uuid4().hex; started = now()
        context = {'capture_id': execution, 'execution_id': execution, 'parent_execution_id': a.parent_execution,
                   'outcome_id': a.outcome, 'criterion_id': a.criterion, 'profile': a.profile,
                   'started_at': started, 'source_revision': source_context(ROOT)['revision'],
                   'baseline_digest': digest(baseline), 'synthetic': a.synthetic, 'central_store':str(store.path), 'client_version':a.client_version}
        directory = store.path.parent / 'captures' / execution; directory.mkdir(parents=True, mode=0o700)
        output(context, directory / 'capture.json')
        store.put('launch', execution, context)
        episode = previous[-1]['episode_id'] if previous else execution
        store.work({'event_id': execution + '-continued', 'outcome_id': a.outcome, 'episode_id': episode,
                    'kind': 'continued', 'occurred_at': started, 'source_ref': 'explicit-command-wrapper',
                    'execution_id': execution, 'regime_id': a.regime, 'actor_kind': 'agent',
                    'started_at': None, 'first_observed_at': started, 'profile': a.profile,
                    'synthetic': a.synthetic})
        capture, result = run_process(command, directory, context, a.timeout, passthrough=True)
        capture.finish(code=result['exit_code'], timed_out=result['timed_out'], cancelled=result['cancelled'],
                       process_started=result['process_started'], error_type=result['error_type'])
        capture.publish(a.store)
        cutoff = now()
        for profile in ('local', 'full'):
            output(store.snapshot(ROOT,profile,cutoff,execution+'-'+profile),
                   store.path.parent/'snapshots'/(execution+'-'+profile+'.json'))
        output({'execution_id': execution, 'process': result, 'usage': capture.summary()})
        return 130 if result['cancelled'] else (124 if result['timed_out'] else (result['exit_code'] or (1 if result['error_type'] else 0)))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, KeyError) as error:
        print('Measurement input refused: ' + str(error), file=sys.stderr)
        raise SystemExit(2)
