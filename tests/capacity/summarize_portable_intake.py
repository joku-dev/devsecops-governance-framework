#!/usr/bin/env python3
"""Audit each synthetic execution against its queue, capture and durable receipt."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
from lib.consumer_intake_store import atomic_json, file_digest
from lib.portable.contracts import canonical_digest, execution_key, repository_key
from lib.portable_intake.bundle import safe_path, validate_v2
from lib.portable_intake.controller import profile_key, task_key
from lib.portable_intake.transport import native_identity


def _read(root, name):
    return json.loads(safe_path(root, name).read_bytes())


def _metadata(db, name):
    row = db.execute('SELECT value FROM meta WHERE key=?', ('portable:' + name,)).fetchone()
    return json.loads(row[0]) if row else None


def _restart(directory, db, report, total):
    phases = [_read(directory, f'worker-{i}.json') for i in (1, 2)]
    first, last = phases
    checkpoint = _metadata(db, 'benchmark_restart_receipts')
    for phase in phases:
        counts = phase['counts']
        values = [phase['phase'], phase['recovered_tasks'], phase['receipts'], *counts.values()]
        if any(type(n) is not int or n < 0 for n in values):
            raise ValueError('worker_restart_mismatch')
    if (canonical_digest(report.get('worker_phases')) != canonical_digest(phases)
            or type(checkpoint) is not int or not 0 < checkpoint < total
            or first['phase'] != 1 or last['phase'] != 2 or first['recovered_tasks'] != 0
            or last['recovered_tasks'] != 1 or first['receipts'] != checkpoint
            or first['counts'].get('working') != 1 or first['counts'].get('held') != checkpoint
            or sum(first['counts'].values()) != total
            or last['receipts'] != total or last['counts'] != {'held': total}):
        raise ValueError('worker_restart_mismatch')


def _capture(root, db, key, path, receipt, locator):
    # The producer's logical job name is not the GitHub runner's physical job ID.
    if not isinstance(path, str) or not path.startswith('raw/native/' + key + '/'):
        raise ValueError('capture_binding_mismatch')
    capture = safe_path(root, path + '/native-capture.json')
    observed = json.loads(capture.read_bytes())['observation']
    producer = receipt['producer']
    provider = producer['ci']['provider']
    if provider == 'bamboo':
        if locator['job_id'] != locator['run_id']:
            raise ValueError('native_job_identity_mismatch')
    elif observed.get('native_job_id') != locator['job_id']:
        raise ValueError('native_job_identity_mismatch')
    proof = _metadata(db, 'native_context:' + key)
    if (not proof or proof['capture_sha256'] != file_digest(capture)
            or proof['bundle_digest'] != receipt['bundle_digest']
            or proof['verifier_source_digest'] != receipt['verifier']['source_digest']
            or observed['kind'] != provider or observed['identity'] != native_identity(producer)
            or observed['bundle_digest'] != receipt['bundle_digest']
            or observed['archive_digest'] != file_digest(safe_path(root, path + '/native-artifact.zip'))):
        raise ValueError('capture_binding_mismatch')
    if canonical_digest(_read(root, path + '/receipt.json')) != canonical_digest(receipt):
        raise ValueError('receipt_binding_mismatch')


def _execution(db, root, profile, task, key, receipt_keys, verifier):
    policy, locator = profile['policy'], task['locator']
    saved = db.execute('SELECT * FROM native_tasks WHERE key=?', (key,)).fetchone()
    if saved is None or saved['state'] != 'held':
        raise ValueError('expected_synthetic_held_execution_missing')
    if (saved['profile'] != profile_key(profile)
            or canonical_digest(json.loads(saved['locator'])) != canonical_digest(locator)):
        raise ValueError('task_binding_mismatch')
    link = saved['receipt_key']
    if link in receipt_keys:
        raise ValueError('physical_execution_receipt_collision')
    receipt_keys.add(link)
    row = db.execute('SELECT digest,receipt FROM receipts WHERE key=?', (link,)).fetchone()
    if row is None:
        raise ValueError('missing_receipt')
    receipt = validate_v2('receipt', json.loads(row['receipt']))
    producer = receipt['producer']
    ci = producer['ci']
    if (link != receipt['execution_key'] or link != execution_key(producer)
            or row['digest'] != receipt['bundle_digest'] or receipt['verifier']['source_digest'] != verifier):
        raise ValueError('receipt_binding_mismatch')
    if (receipt['decision'] not in ('pass', 'fail') or receipt['decision'] != task['expected_decision']
            or receipt['execution'] != 'complete' or producer['scm'] != policy['scm']
            or receipt['repository_key'] != repository_key(policy['scm'])
            or ci['provider'] != policy['ci']['provider'] or ci['instance'] != policy['ci']['instance']
            or ci['run_id'] != locator['run_id'] or ci['attempt'] != locator['attempt']
            or receipt['collector']['kind'] != ci['provider'] or producer['synthetic'] is not True
            or receipt['candidate_eligible'] is not False or receipt['official_acceptance'] is not False
            or receipt['blocks_merge'] is not None):
        raise ValueError('execution_decision_or_identity_mismatch')
    required = ('content_digest_verified', 'subject_identity_complete', 'baseline_ref_resolved')
    if not all(receipt['checks'].get(name) is True for name in required):
        raise ValueError('actual_file_or_baseline_verification_missing')
    logical_job = (policy['transport']['logical_job_id'] if ci['provider'] == 'github-actions'
                   else 'job-' + policy['scm']['native_id'] if ci['provider'] == 'bamboo' else locator['job_id'])
    if logical_job != ci['job_id']:
        raise ValueError('native_job_identity_mismatch')
    _capture(root, db, key, saved['raw_path'], receipt, locator)
    return receipt['decision']


def audit(directory):
    directory = Path(directory).absolute()
    report = _read(directory, 'report.json')
    profiles = _read(directory, 'fixtures/profiles.json')
    tasks = _read(directory, 'fixtures/tasks.json')
    zeroes = ('real_remote_publications', 'identity_collisions', 'missing_receipts')
    if (report.get('synthetic') is not True or report.get('production_capacity_approved') is not False
            or any(type(report.get(k)) is not int or report[k] != 0 for k in zeroes)):
        raise ValueError('invalid_synthetic_scope')
    repositories = {repository_key(p['policy']['scm']) for p in profiles}
    if not profiles or len(repositories) != len(profiles):
        raise ValueError('empty_or_duplicate_repository')
    db = sqlite3.connect(safe_path(directory, 'private/queue.sqlite3').as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    try:
        db.execute('BEGIN')
        expected_keys, receipt_keys, covered = set(), set(), set()
        negative = 0
        for task in tasks:
            index = task['profile_index']
            if type(index) is not int or not 0 <= index < len(profiles):
                raise ValueError('invalid_profile_index')
            profile = profiles[index]
            key = task_key(profile['policy'], task['locator'])
            if key in expected_keys:
                raise ValueError('duplicate_expected_execution')
            expected_keys.add(key)
            covered.add(index)
            negative += _execution(db, directory/'private', profile, task, key, receipt_keys,
                                   report['verifier_source_digest']) == 'fail'
        if len(covered) != len(profiles):
            raise ValueError('incomplete_repository_coverage')
        if (type(report['execution_count']) is not int or type(report['repository_count']) is not int
                or len(tasks) != report['execution_count'] or len(profiles) != report['repository_count']):
            raise ValueError('measurement_count_mismatch')
        if (db.execute('SELECT count(*) FROM native_tasks').fetchone()[0] != len(tasks)
                or db.execute('SELECT count(*) FROM receipts').fetchone()[0] != len(tasks)):
            raise ValueError('unexpected_extra_or_missing_execution')
        if db.execute('SELECT 1 FROM portable_batches LIMIT 1').fetchone():
            raise ValueError('unexpected_publication')
        _restart(directory, db, report, len(tasks))
        report['execution_audit'] = {
            'expected_executions': len(tasks), 'matched_receipts': len(receipt_keys),
            'negative_decisions_verified': negative, 'positive_decisions_verified': len(tasks) - negative,
            'distinct_repository_keys': len(repositories),
            'identity_collisions': 0, 'missing_receipts': 0, 'real_remote_publications': 0,
        }
        return report
    finally:
        db.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measurement-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    atomic_json(args.output, audit(args.measurement_root), mode=0o644)
