#!/usr/bin/env python3
"""Actual two-signed-package systemd qualification, disposable GitHub Ubuntu only.

This program is destructive ONLY inside a newly allocated installation on an
explicitly marked disposable runner. It never uses SSH or a personal VM. Package
inputs are consumed, not built or relabelled. The private unprivileged scenario
child uses original public A fixture methods, installed product code and a
synthetic readonly provider wire; it is not producer or enterprise IdP evidence.
"""
from __future__ import annotations

import argparse
import ast
import base64
from copy import deepcopy
import contextlib
import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import platform
import pwd
import selectors
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
A_REVISION = '59c51c8baad0baf3416e5e0a275ee7e415970cc2'
DISPOSABLE_MARKER = Path('/run/axiom-package-update-disposable.json')
HARNESS_ASSERTION_CODES = frozenset((
    'fresh_B_work_not_completed', 'old_job_immutable_fields_changed',
    'old_event_prefix_changed', 'retained_storage_bytes_changed',
    'unknown_replayed_after_admit',
))
B_JOB_LIMIT = 8
B_JOB_KINDS = frozenset(('intake_native_result', 'prepare_proposal', 'apply_proposal',
    'assess_evidence', 'assess_measured', 'assess_consolidated'))
B_JOB_STATES = frozenset(('queued', 'awaiting_approval', 'running', 'cancellation_requested',
    'succeeded', 'failed', 'cancelled', 'outcome_unknown'))
B_EVENT_KINDS = B_JOB_STATES | frozenset(('submitted', 'started', 'approved',
    'approval_revoked', 'approval_required', 'lease_recovered', 'recovery_review_released',
    'package_update_required', 'cancel_requested'))
B_WORKER_REASONS = frozenset(('handler_failed', 'handler_unavailable', 'worker_lease_lost',
    'worker_lease_expired', 'cleanup_unconfirmed', 'native_manual_deadline_exceeded',
    'native_manual_joined_deadline_exceeded'))


def require(value, code):
    if not value:
        error = ValueError(code)
        if type(code) is str and len(code) <= 64 and code in HARNESS_ASSERTION_CODES:
            error._qualification_assertion_code = code
        raise error


def harness_assertion_code(error):
    """Only a finite mark from require; never inspect exception arguments/text."""
    code = getattr(error, '_qualification_assertion_code', None) if type(error) is ValueError else None
    return code if type(code) is str and len(code) <= 64 and code in HARNESS_ASSERTION_CODES else None


def b_work_observation(before, current, seeded):
    """Project already-loaded private inspect data; no runtime or process reads."""
    def token(value, allowed):
        return value if type(value) is str and len(value) <= 96 and value in allowed else None if value is None else 'other'
    def job_id(value):
        return type(value) is str and re.fullmatch(r'job_[a-f0-9]{32}', value) is not None
    value = {'inspection':'unavailable', 'new_job_count':None, 'new_jobs':None,
        'new_jobs_truncated':False, 'new_jobs_all_succeeded':None,
        'immutable_jobs_preserved':None, 'event_prefix_preserved':None,
        'storage_preserved':None, 'unknown_preserved':None}
    if type(before) is not dict or type(current) is not dict: return value
    old, jobs = before.get('immutable_jobs'), current.get('immutable_jobs')
    if (type(old) is not dict or type(jobs) is not dict or len(old) >= 100 or len(jobs) >= 100
            or any(not job_id(i) or type(row) is not dict for rows in (old,jobs) for i,row in rows.items())):
        return value
    new = sorted(set(jobs) - set(old))
    states, events = current.get('job_states'), current.get('events')
    states = states if type(states) is dict else {}
    events = events if type(events) is dict else {}
    projected = []
    for identifier in new[:B_JOB_LIMIT]:
        state = token(states.get(identifier), B_JOB_STATES)
        history = events.get(identifier)
        last = history[-1] if type(history) is list and history and type(history[-1]) is dict else {}
        kind = token(last.get('kind'), B_EVENT_KINDS)
        sequence = last.get('sequence')
        if type(sequence) is not int or not 1 <= sequence < 2**31: sequence = None
        data = last.get('data')
        reason = (token(data.get('error'), B_WORKER_REASONS)
            if state in ('failed','cancelled','outcome_unknown') and kind == state and type(data) is dict else None)
        projected.append({'id':identifier, 'kind':token(jobs[identifier].get('kind'), B_JOB_KINDS),
            'state':state, 'worker_reason':reason, 'last_event_kind':kind, 'last_event_sequence':sequence})
    value.update(inspection='completed', new_job_count=len(new), new_jobs=projected,
        new_jobs_truncated=len(new)>B_JOB_LIMIT,
        immutable_jobs_preserved=all(jobs.get(i)==row for i,row in old.items()))
    if type(current.get('job_states')) is dict and all(i in states for i in new):
        value['new_jobs_all_succeeded'] = bool(new) and all(states[i]=='succeeded' for i in new)
    old_events = before.get('events')
    if (type(old_events) is dict and type(current.get('events')) is dict
            and all(type(rows) is list for rows in old_events.values())):
        value['event_prefix_preserved'] = all(type(events.get(i)) is list
            and events[i][:len(rows)]==rows for i,rows in old_events.items())
    old_storage, storage = before.get('storage_files'), current.get('storage_files')
    if type(old_storage) is dict and type(storage) is dict:
        value['storage_preserved'] = all(storage.get(name)==checksum for name,checksum in old_storage.items())
    unknown = seeded.get('unknown') if type(seeded) is dict else None
    if job_id(unknown) and unknown in states:
        value['unknown_preserved'] = states[unknown]=='outcome_unknown'
    return value


def record_b_work_observation(record, before, current, seeded):
    """Observation failure must not replace the original qualification check."""
    try: record['B_work_observation'] = b_work_observation(before, current, seeded)
    except Exception: record['B_work_observation'] = {'inspection':'unavailable'}


def digest(path, algorithm='sha256'):
    h = hashlib.new(algorithm)
    with Path(path).open('rb') as source:
        while chunk := source.read(1024 * 1024): h.update(chunk)
    return h.hexdigest()


def private_json(path, value):
    path = Path(path)
    with path.open('w') as stream: json.dump(value, stream, indent=2); stream.write('\n')
    path.chmod(0o600)



# Diagnostics are public, deliberately much narrower than private process logs.
DIAGNOSTIC_LOG_BYTES = 256 * 1024
SYSTEMCTL_FIELDS = ('ActiveState', 'SubState', 'Result', 'ExecMainCode', 'ExecMainStatus', 'LoadState')
RUNTIME_FAULT_CODES = frozenset((
    'runtime_configuration_requires_private_regular_file', 'runtime_configuration_incomplete',
    'runtime_configuration_types_invalid', 'database_driver_invalid', 'database_dsn_required',
    'oidc_configuration_required', 'oidc_https_endpoint_required', 'identity_ca_unavailable',
    'runtime_configuration_or_operation_failed', 'runtime_operation_failed',
    'package_update_admission_required', 'package_update_configuration_changed',
    'package_update_source_state_changed', 'package_update_installed_target_controller_required',
    'package_update_operator_authority_required', 'package_update_restored_state_mismatch',
    'provider_credential_unavailable',
))


def role_task_names():
    """Only literal names in this exact checked-in playbook can leave its log."""
    import yaml
    raw = (ROOT / 'infra/ansible/runtime.yml').read_bytes()
    require(len(raw) <= 256 * 1024, 'role_task_name_limit')
    selected = {'Gathering Facts'}
    def walk(tasks):
        for task in tasks:
            name = task.get('name')
            if (type(name) is str and 0 < len(name) <= 256 and '{{' not in name
                    and all(32 <= ord(char) < 127 for char in name)):
                selected.add(name)
            for key in ('block', 'rescue', 'always'): walk(task.get(key, []))
    for play in yaml.safe_load(raw):
        for key in ('pre_tasks', 'tasks', 'post_tasks'): walk(play.get(key, []))
    return frozenset(selected)


def safe_ansible_failure(raw, allowed_tasks):
    """Bounded projection; never return stdout/stderr/msg, including no_log text."""
    require(type(raw) is bytes, 'diagnostic_bytes_required')
    truncated = len(raw) > DIAGNOSTIC_LOG_BYTES
    raw = raw[-DIAGNOSTIC_LOG_BYTES:]
    if truncated: raw = raw.partition(b'\n')[2]  # Do not parse a partial prefix.
    text = re.sub(r'\x1b\[[0-9;]*m', '', raw.decode('utf-8', errors='replace'))
    active = None; first = last = None
    pattern = re.compile(r'^TASK \[(?P<task>[^\r\n]*)\] \*+[ \t]*$|^(?P<failure>fatal: \[localhost\]: (?:FAILED!|UNREACHABLE!)|failed: \[localhost\](?: \(item=[^\r\n]{0,512}\))?) => ', re.MULTILINE)
    for match in pattern.finditer(text):
        if match.group('task') is not None:
            name = match.group('task'); active = name if name in allowed_tasks else None
            continue
        result = {}
        try:
            value, _ = json.JSONDecoder().raw_decode(text[match.end():].lstrip())
            if type(value) is dict: result = value
        except (ValueError, RecursionError): pass
        censored = 'censored' in result or result.get('_ansible_no_log') is True
        rc = result.get('rc')
        if type(rc) is not int or not -(2**31) <= rc < 2**31: rc = None
        codes = set()
        if not censored:
            # Accept exact typed CLI/exception lines, never arbitrary msg text.
            stderr = result.get('stderr')
            if type(stderr) is str and len(stderr) <= 16384:
                for line in stderr.splitlines():
                    code = re.fullmatch(r'(?:AXIOM package update failed\. \[reason=([a-z0-9_]+)\]|AXIOM runtime configuration or operation failed; inspect private operator configuration\. \[reason=([a-z0-9_]+)\]|(?:lib\.axiom_runtime\.contracts\.)?RuntimeFault: ([a-z0-9_]+))', line)
                    if code:
                        value = next(v for v in code.groups() if v is not None)
                        if value in RUNTIME_FAULT_CODES: codes.add(value)
        last = {'task': active, 'outcome': 'unreachable' if 'UNREACHABLE!' in match.group('failure') else 'failed',
                'rc': rc, 'censored': censored, 'runtime_fault_codes': sorted(codes)[:8]}
        if first is None: first = last
    return {'log_tail_truncated': truncated, 'log_tail_limit_bytes': DIAGNOSTIC_LOG_BYTES,
            'first_failure': first, 'last_failure': last}


def failure_from_log(path, allowed_tasks):
    with Path(path).open('rb') as stream:
        stream.seek(0, os.SEEK_END); size = stream.tell()
        stream.seek(max(0, size - DIAGNOSTIC_LOG_BYTES - 1))
        return safe_ansible_failure(stream.read(DIAGNOSTIC_LOG_BYTES + 1), allowed_tasks)


def safe_unit_status(raw):
    """Only fixed enums/integers are exported; unknown or duplicate values vanish."""
    require(type(raw) is bytes, 'diagnostic_bytes_required')
    result = {key: None for key in SYSTEMCTL_FIELDS}
    if len(raw) > 4096: return result
    values = {
        'ActiveState': {'active', 'reloading', 'inactive', 'failed', 'activating', 'deactivating', 'maintenance', 'refreshing'},
        'SubState': {'running', 'exited', 'dead', 'failed', 'auto-restart', 'start', 'start-pre', 'start-post', 'stop', 'stop-sigterm', 'stop-sigkill', 'stop-post', 'final-sigterm', 'final-sigkill'},
        'Result': {'success', 'protocol', 'timeout', 'exit-code', 'signal', 'core-dump', 'watchdog', 'start-limit-hit', 'resources', 'oom-kill', 'exec-condition'},
        'LoadState': {'loaded', 'not-found', 'error', 'masked', 'stub', 'merged'},
    }
    seen = set()
    for line in raw.decode('ascii', errors='replace').splitlines():
        key, sep, value = line.partition('=')
        if not sep or key not in result: continue
        if key in seen: result[key] = None; continue
        seen.add(key)
        if key in ('ExecMainCode', 'ExecMainStatus'):
            if re.fullmatch(r'[0-9]{1,3}', value) and int(value) <= 255: result[key] = int(value)
        elif value in values[key]: result[key] = value
    return result


def own_unit_status(prefix, *, env=None):
    """Read only two own unit properties, before any finally-stop; no journal."""
    require(re.fullmatch(r'axiom-v21-update-[a-f0-9]{8}', prefix) is not None, 'own_unit_namespace_required')
    result = {}
    for kind in ('api', 'worker'):
        command = ['/usr/bin/systemctl', 'show', prefix + '-' + kind + '.service', '--no-pager',
                   *('--property=' + field for field in SYSTEMCTL_FIELDS)]
        value = {'inspection': 'unavailable', 'properties': safe_unit_status(b'')}
        process = None
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
            raw = bytearray(); deadline = time.monotonic() + 5
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while selector.get_map():
                    require(time.monotonic() < deadline, 'unit_inspection_timeout')
                    for key, _ in selector.select(min(0.1, max(0, deadline - time.monotonic()))):
                        chunk = os.read(key.fd, 4097 - len(raw))
                        if not chunk: selector.unregister(key.fileobj)
                        else:
                            raw.extend(chunk); require(len(raw) <= 4096, 'unit_inspection_output_limit')
                rc = process.wait(timeout=max(0.01, deadline - time.monotonic()))
            value = {'inspection': 'completed', 'exit_code': rc, 'properties': safe_unit_status(bytes(raw))}
        except (OSError, ValueError, subprocess.TimeoutExpired): pass
        finally:
            if process is not None:
                try:
                    if process.poll() is None:
                        try: process.kill()
                        except ProcessLookupError: pass
                    process.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired): value['inspection'] = 'cleanup_pending'
                finally: process.stdout.close()
        result[kind] = value
    return result



# Current B's literal public CLI reasons, including the retained A59 subset.
PUBLIC_STARTUP_REASONS = frozenset((
    'assurance_proof_migration_target_controller_mismatch',
    'assurance_proof_history_migration_source_version',
    'assurance_proof_migration_successor_required',
    'assurance_proof_migration_operator_required',
    'native_tls_absolute_files_required', 'native_tls_material_invalid', 'native_tls13_unavailable',
    'runtime_configuration_requires_private_regular_file', 'runtime_configuration_incomplete',
    'runtime_configuration_types_invalid', 'repositories_list_required', 'duplicate_repository',
    'absolute_state_root_required', 'aes256_key_required', 'database_driver_invalid',
    'database_dsn_required', 'oidc_configuration_required', 'oidc_https_endpoint_required',
    'oidc_grants_invalid', 'oidc_browser_invalid', 'oidc_browser_incomplete',
    'session_aes256_key_required', 'shared_identity_callback_migration_required',
    'package_web_root_escapes_release', 'built_control_center_required',
    'identity_ca_absolute_path_required', 'identity_ca_unavailable',
))
STARTUP_REASON_PREFIX = 'AXIOM runtime configuration or operation failed; inspect private operator configuration. [reason='
JOURNAL_BYTES, JOURNAL_LINES, JOURNAL_LINE_BYTES = 65536, 64, 8192


def _own_service_unit(unit):
    return type(unit) is str and re.fullmatch(r'axiom-v21-update-[a-f0-9]{8}-(?:api|worker)\.service', unit) is not None


def _public_startup_reason(message):
    if type(message) is not str or not message.startswith(STARTUP_REASON_PREFIX) or not message.endswith(']'):
        return None
    code = message[len(STARTUP_REASON_PREFIX):-1]
    if code in PUBLIC_STARTUP_REASONS or code == 'runtime_configuration_or_operation_failed': return code
    match = re.fullmatch(r'runtime_os_error_(0|[1-9][0-9]{0,3})', code)
    if match and int(match.group(1)) <= 4095: return code
    return None


def safe_journal_reasons(raw, unit):
    """Private memory in, public codes out; raw journal values never leave here."""
    require(type(raw) is bytes and _own_service_unit(unit), 'owned_journal_input_required')
    result = {'reason_codes': [], 'matched_messages': 0, 'truncated': False}
    if len(raw) > JOURNAL_BYTES:
        result['truncated'] = True; return result
    lines = raw.splitlines()
    if len(lines) > JOURNAL_LINES:
        result['truncated'] = True; return result
    def unique(pairs):
        value = {}
        for key, child in pairs:
            if key in value: raise ValueError('duplicate_journal_key')
            value[key] = child
        return value
    codes = set()
    for line in lines:
        if len(line) > JOURNAL_LINE_BYTES:
            result['truncated'] = True; continue
        try: row = json.loads(line.decode('utf-8'), object_pairs_hook=unique)
        except (ValueError, RecursionError): continue
        if type(row) is not dict or row.get('_SYSTEMD_UNIT') != unit: continue
        code = _public_startup_reason(row.get('MESSAGE'))
        if code is not None:
            codes.add(code); result['matched_messages'] += 1
    result['reason_codes'] = sorted(codes)
    return result


def own_unit_public_reasons(prefix, *, since_usec, env=None):
    """Read exact own-unit startup codes, never a raw journal file or console."""
    require(type(prefix) is str and re.fullmatch(r'axiom-v21-update-[a-f0-9]{8}', prefix) is not None, 'own_unit_namespace_required')
    require(type(since_usec) is int and 0 <= since_usec < 2**63, 'own_journal_start_required')
    seconds, micros = divmod(since_usec, 1000000)
    since = '--since=@' + str(seconds) + '.' + str(micros).zfill(6)
    result = {}
    for kind in ('api', 'worker'):
        unit = prefix + '-' + kind + '.service'
        command = ['/usr/bin/journalctl', '--boot=0', '--unit=' + unit, since,
                   '--output=json', '--output-fields=_SYSTEMD_UNIT,MESSAGE', '--lines=64', '--no-pager', '--quiet']
        value = {'inspection': 'unavailable', 'exit_code': None, 'inspection_child_reaped': False,
                 **safe_journal_reasons(b'', unit)}
        process = None; reaped = False
        # Reserve one of the five seconds for killing/reaping this inspector.
        deadline = time.monotonic() + 5; capture_deadline = deadline - 1
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
            raw = bytearray()
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while selector.get_map():
                    remaining = capture_deadline - time.monotonic()
                    require(remaining > 0, 'journal_inspection_timeout')
                    for key, _ in selector.select(min(0.1, remaining)):
                        chunk = os.read(key.fd, min(8192, JOURNAL_BYTES + 1 - len(raw)))
                        if not chunk: selector.unregister(key.fileobj)
                        else:
                            raw.extend(chunk)
                            if len(raw) > JOURNAL_BYTES:
                                value['truncated'] = True
                                raise ValueError('journal_inspection_output_limit')
                rc = process.wait(timeout=max(0.01, capture_deadline - time.monotonic())); reaped = True
            value['exit_code'] = rc
            if rc == 0:
                value.update(inspection='completed', **safe_journal_reasons(bytes(raw), unit))
        except (OSError, ValueError, subprocess.TimeoutExpired): pass
        finally:
            if process is not None:
                try:
                    if not reaped:
                        if process.poll() is None:
                            try: process.kill()
                            except ProcessLookupError: pass
                        process.wait(timeout=max(0.01, deadline - time.monotonic())); reaped = True
                except (OSError, subprocess.TimeoutExpired): value['inspection'] = 'cleanup_pending'
                finally: process.stdout.close()
            value['inspection_child_reaped'] = reaped
        result[kind] = value
    return result


def capture_cli_failure_codes(path):
    """Only existing finite public CLI reasons; raw log bytes stay in private memory."""
    value = {'inspection': 'unavailable', 'reason_codes': [], 'matched_messages': 0, 'truncated': False}
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(descriptor, 'rb') as stream:
            info = os.fstat(stream.fileno())
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, 'private_cli_log_required')
            start = max(0, info.st_size - 65536); stream.seek(start); raw = stream.read(65536)
        if start: raw = raw.partition(b'\n')[2]
        lines = raw.splitlines(); truncated = bool(start or len(lines) > 64)
        reasons = set(); matched = 0
        for line in lines[-64:]:
            if len(line) > 1024: continue
            try: text = line.decode('utf-8')
            except UnicodeError: continue
            prefix = 'AXIOM package update failed. [reason='
            if text.startswith(prefix): text = STARTUP_REASON_PREFIX + text[len(prefix):]
            code = _public_startup_reason(text)
            if code is not None:
                matched += 1
                if len(reasons) < 8: reasons.add(code)
        return {'inspection': 'completed', 'reason_codes': sorted(reasons), 'matched_messages': matched, 'truncated': truncated}
    except (OSError,ValueError): return value


INSPECT_PHASE_PREFIX = 'AXIOM-NATIVE-UPDATE-INSPECT '
INSPECT_DIAGNOSTIC_LOCK = threading.Lock()
INSPECT_PHASES = frozenset((
    'imports_begin', 'imports_complete', 'load_config_begin', 'load_config_complete',
    'create_runtime_begin', 'create_runtime_complete', 'repositories_begin', 'repositories_complete',
    'jobs_begin', 'jobs_complete', 'history_begin', 'history_complete', 'storage_begin',
    'storage_complete', 'output_written', 'close_begin', 'close_complete',
    'history_legacy_begin','history_legacy_complete','history_domain_begin','history_domain_complete',
    'events_begin','events_complete',
))


def inspect_phase_marker(mode, phase):
    """Fixed diagnostic observations only; no input/body/authority is emitted."""
    if mode == 'inspect':
        require(type(phase) is str and phase in INSPECT_PHASES, 'invalid_inspect_phase_marker')
        try:
            with INSPECT_DIAGNOSTIC_LOCK:
                print(INSPECT_PHASE_PREFIX + phase + ' ' + str(time.monotonic_ns()), flush=True)
                if stat.S_ISREG(os.fstat(sys.stdout.fileno()).st_mode): os.fsync(sys.stdout.fileno())
        except (OSError, ValueError, io.UnsupportedOperation):
            pass  # Diagnostic I/O never prevents close() or replaces an error.


INSPECT_PG_PREFIX = 'AXIOM-NATIVE-UPDATE-PG '


def _safe_pg_observation(value):
    fields = {'server_version','python_version','driver_version','settings_probe','backends'}
    require(type(value) is dict and set(value) == fields, 'invalid_pg_observation')
    require(type(value['server_version']) is int and value['server_version'] > 0, 'invalid_pg_observation')
    for key in ('python_version','driver_version'):
        require(type(value[key]) is str and re.fullmatch(r'[0-9.]{1,24}',value[key]), 'invalid_pg_observation')
    require(type(value['settings_probe']) is dict and set(value['settings_probe']) == {'lock_timeout','statement_timeout'}, 'invalid_pg_observation')
    for v in value['settings_probe'].values():
        require(type(v) is str and re.fullmatch(r'[0-9]+(?:ms|s|min|h|d)?',v), 'invalid_pg_observation')
    require(type(value['backends']) is list and len(value['backends']) <= 16, 'invalid_pg_observation')
    for row in value['backends']:
        require(type(row) is dict and set(row) == {'pid','state','wait_event_type','wait_event','blockers','transaction_age_ms','query_class'}, 'invalid_pg_observation')
        require(type(row['pid']) is int and 0 < row['pid'] < 2**31, 'invalid_pg_observation')
        require(row['state'] in ('active','idle','idle in transaction','idle in transaction (aborted)','other'), 'invalid_pg_observation')
        require(row['wait_event_type'] in (None,'Lock','LWLock','Client','IO','IPC','Timeout','Activity','other'), 'invalid_pg_observation')
        require(row['wait_event'] in (None,'transactionid','tuple','relation','ClientRead','ClientWrite','other'), 'invalid_pg_observation')
        require(row['query_class'] in ('repository_anchor_lock','other'), 'invalid_pg_observation')
        require(type(row['transaction_age_ms']) is int and 0 <= row['transaction_age_ms'] < 10**12, 'invalid_pg_observation')
        require(type(row['blockers']) is list and len(row['blockers']) <= 16 and all(type(pid) is int and 0 < pid < 2**31 for pid in row['blockers']), 'invalid_pg_observation')
    return value


def start_inspect_database_observer(mode, config):
    """Bounded read-only observer of this inspect's backends in its own test DB.

    Settings are measured by an identical-DSN probe before its observer timeout
    is set. No product function, DSN, admission or timeout is modified.
    """
    if mode != 'inspect' or config.get('database',{}).get('driver') != 'postgresql': return None
    stop = threading.Event()
    name = 'axiom-pr450-inspect-' + uuid.uuid4().hex[:12]
    os.environ['PGAPPNAME'] = name  # Only this disposable scenario child.
    def observe():
        try:
            import psycopg
            with psycopg.connect(config['database']['dsn'],autocommit=True,connect_timeout=2,
                                 application_name=name+'-observer') as db:
                settings = db.execute("SELECT current_setting('lock_timeout'),current_setting('statement_timeout')").fetchone()
                db.execute('SET statement_timeout=1000')  # Observer only.
                for _ in range(16):
                    if stop.wait(1): break
                    rows = db.execute("SELECT pid,state,wait_event_type,wait_event,pg_blocking_pids(pid),"
                        "GREATEST(0,COALESCE(EXTRACT(EPOCH FROM clock_timestamp()-xact_start)*1000,0))::bigint,"
                        "CASE WHEN query='SELECT id,document FROM axiom_runtime_repositories ORDER BY id FOR UPDATE' "
                        "THEN 'repository_anchor_lock' ELSE 'other' END FROM pg_stat_activity "
                        "WHERE datname=current_database() AND application_name=%s ORDER BY pid LIMIT 16",(name,)).fetchall()
                    backends = []
                    for pid,state,wait_type,wait,blockers,age,query in rows:
                        backends.append({'pid':pid,'state':state if state in ('active','idle','idle in transaction','idle in transaction (aborted)') else 'other',
                            'wait_event_type':wait_type if wait_type in (None,'Lock','LWLock','Client','IO','IPC','Timeout','Activity') else 'other',
                            'wait_event':wait if wait in (None,'transactionid','tuple','relation','ClientRead','ClientWrite') else 'other',
                            'blockers':blockers[:16],'transaction_age_ms':age,'query_class':query})
                    value = _safe_pg_observation({'server_version':db.info.server_version,'python_version':platform.python_version(),
                        'driver_version':psycopg.__version__,'settings_probe':dict(zip(('lock_timeout','statement_timeout'),settings)),
                        'backends':backends})
                    try:
                        with INSPECT_DIAGNOSTIC_LOCK:
                            print(INSPECT_PG_PREFIX+json.dumps(value,separators=(',',':')),flush=True)
                            if stat.S_ISREG(os.fstat(sys.stdout.fileno()).st_mode): os.fsync(sys.stdout.fileno())
                    except (OSError,ValueError): break
        except Exception:
            # No exception, query text, DSN or credential crosses this boundary.
            pass
    thread = threading.Thread(target=observe,name='axiom-inspect-pg-observer',daemon=True)
    thread.start()
    return stop,thread


def inspect_phase_from_log(path):
    """Bounded private log observation; a marker is not a trusted completion proof."""
    unavailable = {'inspection': 'unavailable', 'last_phase': None, 'truncated': False,
                   'log_sha256': None, 'tail_sha256': None, 'pg_observation':None, 'stack_functions':[], 'phase_observations':[], 'unfinished_phases':[]}
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(descriptor, 'rb') as stream:
            info = os.fstat(stream.fileno())
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, 'private_inspect_log_required')
            identity = lambda value: (value.st_dev,value.st_ino,value.st_size,value.st_mtime_ns,value.st_ctime_ns)
            start = max(0, info.st_size - 65536); stream.seek(start); raw = stream.read(65536)
            require(len(raw) == info.st_size-start and identity(info) == identity(os.fstat(stream.fileno()))
                    == identity(Path(path).lstat()), 'private_inspect_log_changed')
        log_sha256 = hashlib.sha256(raw).hexdigest() if start == 0 else None
        tail_sha256 = hashlib.sha256(raw).hexdigest()
        if start: raw = raw.partition(b'\n')[2]
        lines = raw.split(b'\n'); last = None; pg = None; stack = set(); phases = []; opened = {}
        for line in lines[-64:]:
            if len(line) > 8192: continue
            try: text = line.decode('utf-8')
            except UnicodeError: continue
            if text.startswith(INSPECT_PG_PREFIX):
                try: pg = _safe_pg_observation(json.loads(text[len(INSPECT_PG_PREFIX):]))
                except (ValueError,TypeError,RecursionError): pass
            frame = re.fullmatch(r'  File "[^"]{1,1024}", line [0-9]{1,9} in ([a-z_]{1,64})',text)
            if frame and frame[1] in {'history','read','_job_metadata','_claim','get','events','transaction','assert_anchor_closure','job_recovery','_connect','_prior_owned','_current_admission_job'}: stack.add(frame[1])
            match = re.fullmatch(re.escape(INSPECT_PHASE_PREFIX) + r'([a-z_]+) ([0-9]{1,24})', text)
            if match and match[1] in INSPECT_PHASES:
                last = match[1]; at = int(match[2])
                event = {'phase':last,'monotonic_ns':at,'duration_seconds':None}
                if last.endswith('_begin'): opened[last[:-6]] = at
                elif last.endswith('_complete'):
                    began = opened.pop(last[:-9],None)
                    if began is not None and began <= at: event['duration_seconds'] = (at-began)/1e9
                phases.append(event)
        return {'inspection': 'completed', 'last_phase': last,
                'truncated': bool(start or len(lines) > 64), 'log_sha256': log_sha256, 'tail_sha256': tail_sha256,
                'pg_observation':pg, 'stack_functions':sorted(stack), 'phase_observations':phases, 'unfinished_phases':list(opened)}
    except (OSError,ValueError): return unavailable


def close_inspect_runtime(app, mode, observer):
    """Close actual resources even when diagnostic output or prior work failed."""
    primary_error = sys.exc_info()[1]
    try:
        inspect_phase_marker(mode,'close_begin')
        app.close()
        inspect_phase_marker(mode,'close_complete')
    except BaseException:
        if primary_error is None: raise
    finally:
        if mode == 'inspect':
            import faulthandler
            faulthandler.cancel_dump_traceback_later()
        if observer is not None:
            observer[0].set(); observer[1].join(timeout=3)


def run_qualification_command(command, name, *, work, record, save, env=None, success=True, timeout=1800):
    """Persist launch/terminal facts and reap only this command's process group."""
    import signal
    log = Path(work) / (name + '.log')
    started = time.monotonic_ns()
    record['checks'][name] = {'status':'started', 'started_monotonic_ns':started,
        'exit_code':None, 'timed_out':False, 'process_started':False}
    save()  # No process starts if its launch record cannot be persisted.
    process = None
    try:
        with log.open('xb') as stream:
            os.fchmod(stream.fileno(), 0o600)
            process = subprocess.Popen(list(map(str, command)), stdout=stream, stderr=subprocess.STDOUT,
                env=env, start_new_session=True)
            record['checks'][name]['process_started'] = True
            code = process.wait(timeout=timeout)
        result = subprocess.CompletedProcess(command, code)
    except BaseException as original:
        cleanup = {'direct_child_waited':process is None, 'group_termination_requested':False}
        if process is not None:
            cleanup['group_termination_requested'] = True
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            except OSError:
                cleanup['signal_error'] = True
            try:
                process.wait(timeout=5)
            except (OSError,subprocess.TimeoutExpired):
                pass
            # A descendant can outlive a TERM-exited group leader.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except OSError:
                cleanup['signal_error'] = True
            try:
                process.wait(timeout=5); cleanup['direct_child_waited'] = True
            except (OSError, subprocess.TimeoutExpired):
                cleanup['direct_child_waited'] = False
            cleanup['group_absent_observed'] = False
            for _ in range(16):
                try: os.killpg(process.pid,0)
                except ProcessLookupError:
                    cleanup['group_absent_observed'] = True; break
                except OSError: break
                time.sleep(.02)
        record['status'] = 'failed'
        current = record['checks'][name]
        current.update(status='timed_out' if isinstance(original, subprocess.TimeoutExpired) else 'aborted',
            timed_out=isinstance(original, subprocess.TimeoutExpired), exit_code=None,
            duration_seconds=(time.monotonic_ns()-started)/1e9, process_cleanup=cleanup)
        # Preserve the original exception privately, including its arguments;
        # the CLI boundary below must never echo those into public CI output.
        try:
            import traceback
            private_failure = Path(work) / (name + '.exception.private.log')
            with private_failure.open('x') as stream:
                os.fchmod(stream.fileno(),0o600)
                traceback.print_exception(type(original),original,original.__traceback__,file=stream)
            current['private_exception_sha256'] = digest(private_failure)
        except Exception:
            current['private_exception_unavailable'] = True
        try:
            if log.exists():
                detail = inspect_phase_from_log(log)
                current['safe_inspect_observation'] = detail
                current['sha256'] = detail['log_sha256']
        except Exception:
            current['diagnostic_unavailable'] = True
        try: save()
        except Exception: pass  # Preserve the actual process/abort exception.
        raise
    current = record['checks'][name]
    current.update(status='completed', exit_code=result.returncode, timed_out=False,
        duration_seconds=(time.monotonic_ns()-started)/1e9, log=str(log), sha256=digest(log),
        process_cleanup={'direct_child_waited':True,'group_termination_requested':False})
    if name in ('A-retained-before-update','B-retained-before-admit','B-after-rollback-refusal') or re.fullmatch(r'B-poll-[0-9]{1,2}',name):
        try: current['safe_inspect_observation'] = inspect_phase_from_log(log)
        except Exception: current['diagnostic_unavailable'] = True
    save()
    if (success is True and result.returncode != 0) or (success is False and result.returncode == 0):
        record['status'] = 'failed'; save()
    if success is True: require(result.returncode == 0, name + '_failed')
    if success is False: require(result.returncode != 0, name + '_unexpectedly_accepted')
    return result, log


def own_synthetic_token(path, uid, gid):
    """The synthetic disk token uses normal private ownership, not service ACLs."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(descriptor)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size == len(b'SYNTHETIC-CI-TOKEN'), 'synthetic_token_required')
        require(os.read(descriptor, 32) == b'SYNTHETIC-CI-TOKEN', 'synthetic_token_required')
        os.fchown(descriptor, uid, gid); os.fchmod(descriptor, 0o600)
        after = os.fstat(descriptor)
        require(after.st_uid == uid and after.st_gid == gid and stat.S_IMODE(after.st_mode) == 0o600, 'private_service_token_required')
    finally: os.close(descriptor)


def private_service_configuration_copy(source, destination, uid, gid):
    """Keep the Root controller input private; a separate exact-byte service file has no ACL."""
    source, destination = Path(source), Path(destination)
    require(source.is_absolute() and destination.is_absolute() and source != destination
            and type(uid) is int and uid >= 0 and type(gid) is int and gid >= 0, 'private_service_configuration_required')
    created = None; completed = False
    try:
        descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(descriptor, 'rb') as stream:
            initial = os.fstat(stream.fileno())
            identity = lambda value: (value.st_dev,value.st_ino,value.st_size,value.st_mode,value.st_uid,value.st_gid,value.st_mtime_ns,value.st_ctime_ns)
            require(stat.S_ISREG(initial.st_mode) and initial.st_nlink == 1 and initial.st_uid == os.geteuid()
                    and stat.S_IMODE(initial.st_mode) == 0o600 and initial.st_size <= 1024**2, 'private_controller_configuration_required')
            raw = stream.read(1024**2+1)
            require(len(raw) == initial.st_size and identity(initial) == identity(os.fstat(stream.fileno())) == identity(source.lstat()), 'controller_configuration_changed')
            parent = destination.parent.lstat()
            require(stat.S_ISDIR(parent.st_mode) and not destination.parent.is_symlink() and parent.st_uid == os.geteuid()
                    and not stat.S_IMODE(parent.st_mode) & 0o022, 'private_service_configuration_parent_required')
            target = os.open(destination, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            with os.fdopen(target, 'w+b') as output:
                info = os.fstat(output.fileno()); created = (info.st_dev,info.st_ino)
                output.write(raw); output.flush(); os.fsync(output.fileno())
                os.fchown(output.fileno(), uid, gid); os.fchmod(output.fileno(), 0o600)
                output.seek(0); require(output.read(1024**2+1) == raw, 'private_service_configuration_copy_changed')
                final = os.fstat(output.fileno())
                require(stat.S_ISREG(final.st_mode) and final.st_nlink == 1 and final.st_uid == uid and final.st_gid == gid
                        and stat.S_IMODE(final.st_mode) == 0o600 and identity(final) == identity(destination.lstat()), 'private_service_configuration_copy_changed')
            stream.seek(0)
            require(stream.read(1024**2+1) == raw and identity(initial) == identity(os.fstat(stream.fileno())) == identity(source.lstat()), 'controller_configuration_changed')
            completed = True
            return {'controller_private_unchanged': True, 'service_copy_exact_bytes': True, 'service_copy_private': True, 'owner_is_service': True}
    except (OSError,ValueError):
        raise ValueError('private_service_configuration_copy_failed') from None
    finally:
        if created is not None and not completed:
            try:
                info = destination.lstat()
                if stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and (info.st_dev,info.st_ino) == created: destination.unlink()
            except OSError: pass


def validate_disposable_facts(facts):
    """Pure preflight decision; only collect_disposable_facts supplies real facts."""
    require(facts['system'] == 'Linux' and facts['euid'] == 0, 'disposable_root_linux_required')
    require(facts['github_actions'] == 'true' and facts['repository'] == 'joku-dev/devsecops-governance-framework', 'disposable_github_runner_required')
    require(facts['pid1'] == 'systemd' and facts['ubuntu'], 'disposable_ubuntu_systemd_required')
    require(facts['machine_id'] and facts['machine_id'] == facts['requested_machine_id'], 'explicit_machine_identity_required')
    require(facts['marker_regular'] and facts['marker_uid'] == 0 and facts['marker_mode'] == 0o600 and facts['marker_nlink'] == 1, 'private_disposable_marker_required')
    require(facts['marker'] == {'purpose': 'axiom-package-update-disposable-v1', 'machine_id': facts['machine_id'], 'run_id': facts['run_id'], 'repository': facts['repository']}, 'disposable_marker_binding_required')
    require(re.fullmatch(r'[0-9]+', facts['run_id'] or '') is not None, 'github_run_identity_required')
    require(not facts['existing_installations'], 'existing_axiom_installation_refused')


def collect_disposable_facts(machine_id):
    # No subprocess or host mutation is reached before this explicit boundary.
    info = DISPOSABLE_MARKER.lstat()
    require(stat.S_ISREG(info.st_mode) and not DISPOSABLE_MARKER.is_symlink() and info.st_size <= 4096, 'private_disposable_marker_required')
    marker = json.loads(DISPOSABLE_MARKER.read_text())
    return {'system': platform.system(), 'euid': os.geteuid(), 'github_actions': os.environ.get('GITHUB_ACTIONS'),
        'repository': os.environ.get('GITHUB_REPOSITORY'), 'run_id': os.environ.get('GITHUB_RUN_ID'),
        'pid1': Path('/proc/1/exe').resolve().name, 'ubuntu': 'ID=ubuntu' in Path('/etc/os-release').read_text().splitlines(),
        'machine_id': Path('/etc/machine-id').read_text().strip(), 'requested_machine_id': machine_id,
        'marker_regular': stat.S_ISREG(info.st_mode), 'marker_uid': info.st_uid, 'marker_mode': stat.S_IMODE(info.st_mode),
        'marker_nlink': info.st_nlink, 'marker': marker,
        'existing_installations': sorted(str(p) for folder in ('/opt', '/etc', '/var/lib', '/etc/systemd/system') for p in Path(folder).glob('axiom*'))}


def public_fixture_closure(installed, destination):
    """A Git objects provide TEST fixtures only, never product imports/ROOTs."""
    def git(*args):
        return subprocess.check_output(['git', '-c', 'safe.directory=' + str(ROOT), '-C', str(ROOT), *args], timeout=30)
    require(git('rev-parse', A_REVISION).decode().strip() == A_REVISION, 'original_A_source_objects_required')
    paths = git('ls-tree', '-r', '--name-only', A_REVISION).decode().splitlines()
    modules = {}
    for path in paths:
        if path.startswith(('tests/', 'services/control-center-api/tests/')) and path.endswith('.py'):
            modules.setdefault(Path(path).stem, []).append(path)
    pending = ['tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py']; selected = {}; facts = []
    while pending:
        name = pending.pop()
        if name in selected: continue
        raw = git('show', A_REVISION + ':' + name); tree = ast.parse(raw)
        selected[name] = (raw, tree)
        for node in ast.walk(tree):
            imports = [node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 else [v.name for v in node.names] if isinstance(node, ast.Import) else []
            for module in imports:
                if module and module.startswith('test_'):
                    require(len(modules.get(module, [])) == 1, 'ambiguous_A_fixture_import')
                    pending.extend(modules[module])
    destination.mkdir(mode=0o700)
    def methods(tree):
        return {(cls.name, fn.name): ast.dump(fn, include_attributes=False) for cls in tree.body if isinstance(cls, ast.ClassDef) for fn in cls.body if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for name, (raw, tree) in sorted(selected.items()):
        text = raw.decode(); lines = text.splitlines(keepends=True); changes = []
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(v, ast.Name) and v.id == 'ROOT' for v in node.targets):
                changes.append((node.lineno - 1, node.end_lineno, 'ROOT = Path(' + repr(str(installed)) + ')\n'))
            if name == 'tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py' and isinstance(node, ast.ImportFrom) and node.module in ('scripts.lib.axiom_runtime.crypto', 'scripts.lib.axiom_runtime.evidence'):
                require(node.level == 0 and all(v.asname is None for v in node.names), 'unexpected_A_receipt_import')
                changes.append((node.lineno - 1, node.end_lineno, 'from ' + node.module.removeprefix('scripts.') + ' import ' + ', '.join(v.name for v in node.names) + '\n'))
        for start, end, replacement in reversed(changes): lines[start:end] = [replacement]
        rebound = ''.join(lines); require(methods(tree) == methods(ast.parse(rebound)), 'A_fixture_method_rewrite_refused')
        target = destination / Path(name).name; require(not target.exists(), 'A_fixture_stem_collision'); target.write_text(rebound); target.chmod(0o600)
        facts.append({'source_commit': A_REVISION, 'source': name, 'sha256': hashlib.sha256(raw).hexdigest(), 'rebound_sha256': digest(target), 'method_AST_unchanged': True, 'edits': len(changes)})
    return facts



# Fixed after-failure probe, not an installer or a caller-selected command port.
CONSTRUCTOR_PROFILE = 'axiom-failed-A-constructor-diagnostic-v1'
CONSTRUCTOR_STAGES = frozenset(('context', 'context_credential_directory', 'context_identity', 'context_config_environment',
    'context_cgroup', 'context_public_manifest', 'entrypoint_read', 'product_import', 'load_config', 'create_runtime', 'create_api', 'close'))
CONSTRUCTOR_TYPES = frozenset(('ValueError', 'OSError', 'PermissionError', 'FileNotFoundError',
    'NotADirectoryError', 'IsADirectoryError', 'ImportError', 'ModuleNotFoundError', 'RuntimeError',
    'RuntimeFault', 'TypeError', 'KeyError', 'AttributeError', 'AssertionError', 'SystemExit',
    'OperationalError', 'IntegrityError', 'ProgrammingError', 'OtherException'))


def _constructor_manifest(raw, release):
    require(type(raw) is bytes and len(raw) <= 2 * 1024**2 and re.fullmatch('[a-f0-9]{128}', release or '')
            and hashlib.sha512(raw).hexdigest() == release, 'diagnostic_manifest_invalid')
    value = json.loads(raw); rows = value['files']; require(type(rows) is list and len(rows) <= 12000, 'diagnostic_manifest_invalid')
    files = {}
    for row in rows:
        name = row['path']; path = Path(name)
        require(type(name) is str and not path.is_absolute() and '..' not in path.parts and str(path) == name
                and name not in files and type(row['size']) is int and 0 <= row['size'] <= 32*1024**2
                and row['mode'] in (0o644, 0o755) and re.fullmatch('[a-f0-9]{128}', row['sha512']), 'diagnostic_manifest_invalid')
        files[name] = row
    return files



def _read_constructor_manifest(path, release):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as stream:
        info=os.fstat(stream.fileno());require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and info.st_size<=2*1024**2,'diagnostic_manifest_invalid')
        raw=stream.read(2*1024**2+1)
    return raw, _constructor_manifest(raw, release)

def _constructor_frames(error, root, files):
    """Never format a traceback, exception, source line, argument or local."""
    frames = []; omitted = False; truncated = False; budget = 0; cache = {}; visited = 0
    node = error.__traceback__
    while node is not None:
        visited += 1
        if visited > 64: truncated = True; break
        frame, number = node.tb_frame, node.tb_lineno; node = node.tb_next
        try:
            path = Path(frame.f_code.co_filename)
            if not path.is_absolute(): omitted = True; continue
            relative = path.relative_to(root).as_posix(); row = files.get(relative)
            if (row is None or not relative.endswith('.py') or '..' in Path(relative).parts
                    or frame.f_globals.get('__file__') != str(path)):
                omitted = True; continue
            if relative not in cache:
                require(row['size'] <= 1024**2 and budget + row['size'] <= 4*1024**2, 'diagnostic_frame_budget')
                require(not any((root / Path(*Path(relative).parts[:i])).is_symlink()
                        for i in range(1, len(Path(relative).parts)+1)), 'diagnostic_frame_symlink')
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, 'rb') as stream:
                    before = os.fstat(stream.fileno()); raw = stream.read(1024**2+1); after = os.fstat(stream.fileno())
                fields = lambda value: (value.st_dev, value.st_ino, value.st_size, value.st_mode, value.st_mtime_ns, value.st_ctime_ns)
                require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and len(raw) == row['size']
                        and stat.S_IMODE(before.st_mode) == row['mode'] and hashlib.sha512(raw).hexdigest() == row['sha512']
                        and fields(before) == fields(after) == fields(path.lstat()), 'diagnostic_frame_changed')
                budget += len(raw); cache[relative] = raw.count(b'\n') + 1
            require(type(number) is int and 0 < number <= cache[relative], 'diagnostic_frame_line')
            if len(frames) == 8: truncated = True; break
            frames.append({'file': relative, 'line': number})
        except (OSError, ValueError, TypeError): omitted = True
    return {'frames': frames, 'frames_truncated': truncated, 'frames_omitted': omitted}


def _constructor_failure(error, stage, root, files, public_reason=None):
    code = 'runtime_configuration_or_operation_failed'
    early_errno = getattr(error,'errno',None) if isinstance(error,OSError) else None
    if public_reason is None and type(early_errno) is int and 0 <= early_errno <= 4095:
        code = 'runtime_os_error_' + str(early_errno)
    if public_reason is not None:
        try:
            proposed = public_reason(error)
            if _public_startup_reason(STARTUP_REASON_PREFIX + proposed + ']') is not None: code = proposed
        except Exception: pass
    errno = getattr(error, 'errno', None) if isinstance(error, OSError) else None
    if type(errno) is not int or not 0 <= errno <= 4095 or code != 'runtime_os_error_' + str(errno): errno = None
    name = type(error).__name__
    return {'stage': stage, 'exception_type': name if name in CONSTRUCTOR_TYPES else 'OtherException',
            'public_code': code, 'errno': errno, **_constructor_frames(error, root, files)}


def _validate_constructor_result(value, release, files):
    require(type(value) is dict and set(value) == {'profile', 'release_id', 'outcome', 'failure',
        'close_failure', 'origins_verified', 'state_may_have_changed'} and value['profile'] == CONSTRUCTOR_PROFILE
        and value['release_id'] == release and value['outcome'] in ('constructors_passed', 'constructor_failed', 'diagnostic_unavailable')
        and type(value['origins_verified']) is bool and type(value['state_may_have_changed']) is bool, 'diagnostic_output_invalid')
    for failure in (value['failure'], value['close_failure']):
        if failure is None: continue
        require(type(failure) is dict and set(failure) == {'stage','exception_type','public_code','errno','frames','frames_truncated','frames_omitted'}
            and failure['stage'] in CONSTRUCTOR_STAGES and failure['exception_type'] in CONSTRUCTOR_TYPES
            and _public_startup_reason(STARTUP_REASON_PREFIX + failure['public_code'] + ']') is not None
            and type(failure['frames_truncated']) is bool and type(failure['frames_omitted']) is bool
            and type(failure['frames']) is list and len(failure['frames']) <= 8, 'diagnostic_output_invalid')
        errno = failure['errno']
        require(errno is None or (type(errno) is int and 0 <= errno <= 4095 and failure['public_code'] == 'runtime_os_error_' + str(errno)), 'diagnostic_output_invalid')
        for frame in failure['frames']:
            require(type(frame) is dict and set(frame) == {'file','line'} and frame['file'] in files
                    and frame['file'].endswith('.py') and type(frame['line']) is int and 0 < frame['line'] <= 1000000, 'diagnostic_output_invalid')
    require(value['outcome'] != 'constructors_passed' or (value['failure'] is None and value['close_failure'] is None and value['origins_verified']), 'diagnostic_output_invalid')
    return value


def constructor_diagnostic(installed, release):
    """Actual A constructors in a genuine own-unit credential context; no fixtures."""
    result = {'profile': CONSTRUCTOR_PROFILE, 'release_id': release, 'outcome': 'diagnostic_unavailable',
              'failure': None, 'close_failure': None, 'origins_verified': False, 'state_may_have_changed': False}
    app = None; files = {}; public_reason = None; stage = 'context'; root = Path(installed)
    def origins():
        require('lib.axiom_runtime.bootstrap' in sys.modules,'diagnostic_origin_unavailable')
        for name, module in tuple(sys.modules.items()):
            if name == 'lib' or name.startswith(('lib.','axiom_control_center.')):
                path = getattr(module,'__file__',None)
                require(type(path) is str and Path(path).resolve().is_relative_to(root),'diagnostic_origin_invalid')
    with open(os.devnull, 'w') as silent, contextlib.redirect_stdout(silent), contextlib.redirect_stderr(silent):
        try:
            stage = 'context_credential_directory'
            credential_dir = os.environ.get('CREDENTIALS_DIRECTORY', '')
            match = re.fullmatch(r'/run/credentials/(axiom-v21-update-[a-f0-9]{8})-diag\.service', credential_dir)
            require(match is not None, 'diagnostic_context_invalid'); prefix = match.group(1)
            stage = 'context_identity'; user = pwd.getpwnam(prefix)
            require(os.geteuid() == user.pw_uid and os.getegid() == user.pw_gid and root == Path('/opt')/prefix/'releases'/release, 'diagnostic_context_invalid')
            stage = 'context_config_environment'; config_path = credential_dir + '/runtime.json'
            require(os.environ.get('AXIOM_RUNTIME_CONFIG') == config_path, 'diagnostic_context_invalid')
            stage = 'context_cgroup'
            with Path('/proc/self/cgroup').open('rb') as stream: cgroup = stream.read(4097)
            require(len(cgroup) <= 4096 and any(line.rsplit(b':',1)[-1].endswith(('/'+prefix+'-diag.service').encode()) for line in cgroup.splitlines()), 'diagnostic_context_invalid')
            # Public manifest COPY authenticates frames even if the A manifest itself is unreadable to the service UID.
            stage = 'context_public_manifest'
            manifest = Path(__file__).with_name('constructor-A-manifest.json')
            _, files = _read_constructor_manifest(manifest, release)
            stage = 'entrypoint_read'
            entry = root/'scripts/axiom_runtime.py'; row = files['scripts/axiom_runtime.py']
            with entry.open('rb') as stream: body = stream.read(1024**2+1)
            require(len(body) == row['size'] and hashlib.sha512(body).hexdigest() == row['sha512'], 'diagnostic_entrypoint_invalid')
            stage = 'product_import'
            import importlib.util
            spec = importlib.util.spec_from_file_location('actual_A_diagnostic_cli', entry)
            cli = importlib.util.module_from_spec(spec); spec.loader.exec_module(cli); public_reason = cli.public_failure_reason
            from lib.axiom_runtime.bootstrap import load_config, create_runtime, create_api
            origins(); result['origins_verified'] = True
            stage = 'load_config'; config = load_config(config_path)
            require(config['state_root'] == '/var/lib/'+prefix, 'diagnostic_context_invalid')
            stage = 'create_runtime'; result['state_may_have_changed'] = True; app = create_runtime(config)
            stage = 'create_api'; create_api(config, app)
            origins(); result['outcome'] = 'constructors_passed'
        except (Exception, SystemExit) as error:
            result['failure'] = _constructor_failure(error, stage, root, files, public_reason)
            result['outcome'] = 'constructor_failed' if result['origins_verified'] else 'diagnostic_unavailable'
        finally:
            if app is not None:
                try: app.close()
                except Exception as error:
                    result['close_failure'] = _constructor_failure(error, 'close', root, files, public_reason)
                    if result['outcome'] == 'constructors_passed': result['outcome'] = 'constructor_failed'
            try: origins(); result['origins_verified'] = True
            except Exception:
                result['origins_verified'] = False; result['outcome'] = 'diagnostic_unavailable'
    safe = _validate_constructor_result(result, release, files)
    raw = json.dumps(safe, sort_keys=True); require(len(raw.encode()) <= 16384, 'diagnostic_output_limit')
    print(raw, flush=True); return 0


def _constructor_command(action, prefix, release):
    require(type(prefix) is str and re.fullmatch(r'axiom-v21-update-[a-f0-9]{8}', prefix) is not None
            and re.fullmatch('[a-f0-9]{128}', release or '') is not None, 'diagnostic_namespace_invalid')
    unit = prefix+'-diag.service'; base = '/opt/'+prefix
    if action == 'observe': return ['/usr/bin/systemctl','show',unit,'--property=ActiveState','--property=LoadState','--no-pager']
    require(action == 'probe', 'diagnostic_action_invalid')
    properties = {'User':prefix,'Group':prefix,'WorkingDirectory':base+'/current',
        'LoadCredential':'runtime.json:/etc/'+prefix+'/runtime.json',
        'Environment':'AXIOM_RUNTIME_CONFIG=/run/credentials/'+unit+'/runtime.json PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH='+base+'/current/scripts:'+base+'/current/services/control-center-api',
        'NoNewPrivileges':'true','PrivateTmp':'true','ProtectSystem':'strict','ProtectHome':'true',
        'ReadWritePaths':'/var/lib/'+prefix,'UMask':'0077','Restart':'no','RuntimeMaxSec':'30','TimeoutStopSec':'5','KillMode':'control-group'}
    return ['/usr/bin/systemd-run','--quiet','--wait','--pipe','--collect','--unit='+unit,
        *('--property='+key+'='+value for key,value in properties.items()), base+'/current-env/bin/python',
        base+'/operator/constructor-diagnostic.py','_scenario','diagnostic',base+'/releases/'+release,release,'@safe-json']


def _capture_constructor_unit(action, prefix, release, *, env, deadline):
    """Two fixed commands only; raw bytes never leave the after-failure wrapper."""
    command = _constructor_command(action, prefix, release); limit = 32768 if action == 'probe' else 512
    process = None; completed = False
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=env, start_new_session=True)
        raw = bytearray()
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout,selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline-time.monotonic(); require(remaining > 0, 'diagnostic_timeout')
                for key,_ in selector.select(min(.1,remaining)):
                    chunk = os.read(key.fd,min(8192,limit+1-len(raw)))
                    if not chunk: selector.unregister(key.fileobj)
                    else: raw.extend(chunk); require(len(raw) <= limit, 'diagnostic_output_limit')
            code = process.wait(timeout=max(.01,deadline-time.monotonic())); completed = True
        return code, bytes(raw)
    finally:
        if process is not None:
            try:
                if not completed:
                    try: os.killpg(process.pid,9)
                    except ProcessLookupError: pass
                    process.wait(timeout=2)
            finally: process.stdout.close()



def _record_failed_A_diagnostic(check, diagnostic):
    require(type(check.get('exit_code')) is int and check['exit_code'] != 0, 'genuine_failed_play_required')
    require(type(diagnostic) is dict and diagnostic.get('qualification_remains_failed') is True, 'failed_qualification_must_remain_failed')
    # Only add a separate action; never rewrite the genuine return code/log/hash.
    check['constructor_diagnostic'] = diagnostic


def failed_A_constructor_diagnostic(prefix, release, *, env, expected_helper_sha256):
    """Only called by main after genuine install-A failure in its admitted disposable namespace."""
    require(os.geteuid() == 0, 'diagnostic_root_controller_required')
    unit = prefix+'-diag.service'; _constructor_command('probe',prefix,release)
    base = Path('/opt')/prefix; root = base/'releases'/release
    require((base/'current').resolve(strict=True) == root and (base/'current-env').resolve(strict=True) == base/'environments'/release, 'diagnostic_selected_A_required')
    require(not (Path('/run/systemd/transient')/unit).exists(), 'diagnostic_fresh_unit_required')
    raw, files = _read_constructor_manifest(root/'.axiom-package-manifest.json',release)
    def package_facts():
        current,_=_read_constructor_manifest(root/'.axiom-package-manifest.json',release)
        actual=set()
        for path in root.rglob('*'):
            require(not path.is_symlink(),'diagnostic_package_changed')
            if path.is_file(): actual.add(path.relative_to(root).as_posix())
            require(len(actual)<=12002,'diagnostic_package_changed')
        require(actual==set(files)|{'.axiom-package-manifest.json','.axiom-package-signature.json'},'diagnostic_package_changed')
        value = {'manifest':hashlib.sha512(current).hexdigest(),'signature':digest(root/'.axiom-package-signature.json','sha512')};total=0
        for name,row in files.items():
            total+=row['size'];require(total<=256*1024**2,'diagnostic_package_changed')
            path=root/name; require(not any((root/Path(*Path(name).parts[:i])).is_symlink() for i in range(1,len(Path(name).parts)+1)), 'diagnostic_package_changed')
            info=path.lstat(); require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and info.st_size==row['size'] and stat.S_IMODE(info.st_mode)==row['mode'], 'diagnostic_package_changed')
            value[name]=digest(path,'sha512'); require(value[name]==row['sha512'], 'diagnostic_package_changed')
        return value
    before=package_facts(); created=[]; deadline=time.monotonic()+45
    with Path(__file__).open('rb') as stream: helper_body=stream.read(1024**2+1)
    require(len(helper_body)<=1024**2 and hashlib.sha256(helper_body).hexdigest()==expected_helper_sha256,'diagnostic_helper_changed')
    result={'inspection':'unavailable','qualification_remains_failed':True,'separate_after_failure_action':True,
        'state_may_have_changed':True,'unit_inactive_confirmed':False,'public_operator_files_removed':False}
    try:
        for path,body in ((base/'operator/constructor-diagnostic.py',helper_body),
                          (base/'operator/constructor-A-manifest.json',raw)):
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644)
            with os.fdopen(fd,'wb') as stream: stream.write(body);os.fchmod(stream.fileno(),0o644)
            info=path.lstat(); created.append((path,info.st_dev,info.st_ino,hashlib.sha256(body).hexdigest()))
        code,output=_capture_constructor_unit('probe',prefix,release,env=env,deadline=min(deadline-8,time.monotonic()+35))
        require(code==0 and len(output)<=16384, 'diagnostic_process_failed')
        def unique(pairs):
            value={}
            for key,child in pairs:
                require(key not in value,'diagnostic_output_invalid');value[key]=child
            return value
        result['constructor']=_validate_constructor_result(json.loads(output.decode('utf-8'),object_pairs_hook=unique),release,files)
        result['inspection']='completed'
    except (Exception, SystemExit): pass  # No exception args/text/raw output in the public record.
    finally:
        try:
            subprocess.run(['/usr/bin/systemctl','stop',unit],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,env=env,timeout=max(.01,min(5,deadline-time.monotonic())))
            _,state=_capture_constructor_unit('observe',prefix,release,env=env,deadline=min(deadline,time.monotonic()+3))
            observed=safe_unit_status(state)
            result['unit_inactive_confirmed']=observed['ActiveState'] in ('inactive','failed') or observed['LoadState']=='not-found'
        except Exception: pass
        removed=True
        for path,device,inode,expected in created:
            try:
                info=path.lstat();require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and info.st_uid==0
                    and (info.st_dev,info.st_ino)==(device,inode) and digest(path)==expected,'diagnostic_operator_file_changed');path.unlink()
            except Exception: removed=False
        result['public_operator_files_removed']=removed
        try: result['A_package_unchanged']=package_facts()==before
        except Exception: result['A_package_unchanged']=False
        if not (result['unit_inactive_confirmed'] and removed and result['A_package_unchanged']): result['inspection']='cleanup_pending'
    return result


def replacement_id(link, update_id, old_job_id):
    identifier = link.get('new_job_id')
    require(link.get('update_id') == update_id and link.get('old_job_id') == old_job_id
            and type(identifier) is str and re.fullmatch(r'job_[a-f0-9]{32}', identifier)
            and identifier != old_job_id, 'invalid_B_replacement_link')
    return identifier


def wait_for_replacement(jobs, repo, identifier):
    """Only observe the linked job. The full inspection below decides acceptance."""
    for attempt in range(90):
        job = jobs.get(identifier)
        require(job['id'] == identifier and job['repository_id'] == repo
                and job['kind'] == 'intake_native_result' and job['state'] in B_JOB_STATES,
                'invalid_B_replacement_job')
        if job['state'] in ('succeeded', 'failed', 'cancelled', 'outcome_unknown'):
            break
        if attempt < 89:
            time.sleep(2)


def require_replacement(before, current, identifier):
    new = set(current['immutable_jobs']) - set(before['immutable_jobs'])
    require(new == {identifier} and current['immutable_jobs'][identifier]['kind'] == 'intake_native_result'
            and current['job_states'][identifier] == 'succeeded', 'fresh_B_work_not_completed')
    return new


def scenario(argv):
    """Unprivileged test-data child. No installer/systemd/host administration."""
    mode, installed, config_file, output, *wait = argv
    if wait:
        require(mode == 'inspect' and len(wait) == 1 and type(wait[0]) is str
                and re.fullmatch(r'job_[a-f0-9]{32}', wait[0]), 'invalid_inspect_wait_target')
    if mode == 'diagnostic':
        require(all(type(value) is str for value in (installed, config_file, output)), 'fixed_diagnostic_strings_required')
        require(output == '@safe-json', 'fixed_diagnostic_output_required')
        installed = Path(installed).resolve()
        require(not (installed / '.git').exists(), 'installed_product_must_be_noGit')
        return constructor_diagnostic(installed, config_file)
    installed = Path(installed).resolve(); config_file = Path(config_file); output = Path(output)
    require(not (installed / '.git').exists(), 'installed_product_must_be_noGit')
    inspect_phase_marker(mode, 'imports_begin')
    from test_axiom_runtime_native_domain_intake import NativeDomainIntakeFixture
    from lib.axiom_runtime.bootstrap import load_config, create_runtime
    from lib.axiom_runtime.contracts import canonical_json, principal_key
    from lib.axiom_runtime import native_result_intake as intake
    from lib import native_manual_domain_result as domain_core, native_manual_result as core
    def origins():
        for name, module in list(sys.modules.items()):
            if name == 'lib' or name.startswith(('lib.', 'axiom_control_center.')):
                file = getattr(module, '__file__', None)
                if file: require(Path(file).resolve().is_relative_to(installed), 'product_source_fallback_refused')
    origins()
    inspect_phase_marker(mode, 'imports_complete')
    if mode == 'prepare_config':
        fixture = NativeDomainIntakeFixture(methodName='runTest'); fixture.setUp()
        try:
            selected = deepcopy(fixture.config); target = json.loads(config_file.read_text())
            selected.update(target); selected['integrations'][fixture.repo]['token_file'] = target['provider_token']
            selected.pop('provider_token'); private_json(output, selected)
        finally: fixture.doCleanups()
        origins(); return
    inspect_phase_marker(mode, 'load_config_begin')
    if mode == 'inspect':
        import faulthandler
        faulthandler.dump_traceback_later(30, file=sys.stderr, repeat=False)
    config = load_config(config_file)
    inspect_phase_marker(mode, 'load_config_complete')
    inspect_phase_marker(mode, 'create_runtime_begin')
    observer = start_inspect_database_observer(mode,config)
    try:
        app = create_runtime(config)
    except BaseException:
        if mode == 'inspect': faulthandler.cancel_dump_traceback_later()
        if observer is not None:
            observer[0].set(); observer[1].join(timeout=3)
        raise
    inspect_phase_marker(mode, 'create_runtime_complete')
    try:
        inspect_phase_marker(mode, 'repositories_begin')
        repo = app.jobs.repositories()[0]['id']; actor = principal_key(config['oidc']['issuer'], 'operator')
        inspect_phase_marker(mode, 'repositories_complete')
        if mode == 'partial':
            upload = app.originals.begin(repo, maximum_bytes=4096, attempt_id='native-update-partial', actor=actor, idempotency_key='native-update-partial', check=app.assert_operating_lease)
            upload.write(b'tagless-own-test-partial'); upload.stream.flush(); os.fsync(upload.stream.fileno()); os._exit(23)
        if mode == 'seed':
            fixture = NativeDomainIntakeFixture(methodName='runTest'); fixture.setUp()
            try:
                fixture.app.close(); fixture.use_application(app)
                fixture.config = config; fixture.manual.config = config; fixture.general.config = config
                from lib.axiom_runtime.providers import ProviderRegistry
                app.providers = ProviderRegistry(config['integrations'], fixture.wire)
                reports = []; records = []
                for domain, profile in [('devsecops','released-l1'),('devsecops','repository-model'),('architecture','released-l1'),('architecture','repository-model')]:
                    report = fixture.create_report(findings=True, domain=domain, profile=profile); reports.append(report)
                    selected = core.PROFILE if (domain, profile) == ('devsecops','released-l1') else domain_core.PROFILE
                    records.append(fixture.run_intake(report, profile=selected)['id'])
                upload = app.originals.begin(repo, maximum_bytes=4096, attempt_id='native-update-ready', actor=actor, idempotency_key='native-update-ready', check=app.assert_operating_lease)
                with upload: upload.write(b'authenticated retained update stage'); ready = upload.finish()
                unknown = fixture.general.enqueue('apply_proposal', {'proposal_job_id': reports[0]['id']})
                app.jobs.approve(unknown['id'], actor=fixture.reviewer, plan_digest=unknown['plan_digest'])
                claimed, _ = app.jobs._claim('explicit-test-crash-before-handler', 0.05)
                require(claimed['id'] == unknown['id'], 'unexpected_claim_in_seed'); time.sleep(0.1); app.jobs.recover()
                require(app.jobs.get(unknown['id'])['state'] == 'outcome_unknown', 'genuine_unknown_transition_required')
                approved = fixture.general.enqueue('apply_proposal', {'proposal_job_id': reports[1]['id']})
                app.jobs.approve(approved['id'], actor=fixture.reviewer, plan_digest=approved['plan_digest'])
                pending = fixture.enqueue_intake(reports[-1], idempotency_key='old-prepared-native')
                require(not fixture.wire.writes, 'source_provider_write_refused')
                private_json(output, {'reports':[v['id']for v in reports], 'records':records, 'unknown':unknown['id'], 'approved':approved['id'], 'pending_native':pending['id'], 'ready_stage':ready, 'provider_wire':'synthetic-readonly-test-transport', 'provider_writes':0})
            finally: fixture.doCleanups()
            # fixture cleanup may close the shared app; no further calls here.
            origins(); return
        if wait:
            wait_for_replacement(app.jobs, repo, wait[0])
        inspect_phase_marker(mode, 'jobs_begin')
        jobs = app.jobs.list_jobs(repo)
        inspect_phase_marker(mode, 'jobs_complete')
        require(len(jobs) < 100, 'scenario_inventory_bound')
        inspect_phase_marker(mode, 'history_begin')
        history = {}
        for profile, phase in ((core.PROFILE,'legacy'),(domain_core.PROFILE,'domain')):
            inspect_phase_marker(mode,'history_'+phase+'_begin')
            history[profile] = intake.history(app,repo,profile=profile)
            inspect_phase_marker(mode,'history_'+phase+'_complete')
        inspect_phase_marker(mode, 'history_complete')
        immutable = {j['id']:{k:j[k]for k in ('id','kind','repository_id','actor','payload','result','created_at','attempt')} for j in jobs}
        inspect_phase_marker(mode, 'storage_begin')
        storage = {}
        for name in ('evidence','originals'):
            for f in (Path(config['state_root'])/name).rglob('*'):
                if f.is_file() and not f.is_symlink(): storage[f.relative_to(config['state_root']).as_posix()] = digest(f)
        inspect_phase_marker(mode, 'storage_complete')
        inspect_phase_marker(mode,'events_begin')
        events = {j['id']:app.jobs.events(j['id']) for j in jobs}
        inspect_phase_marker(mode,'events_complete')
        private_json(output, {'immutable_jobs':immutable,'events':events,'history':history,'storage_files':storage,'job_states':{j['id']:j['state']for j in jobs}})
        inspect_phase_marker(mode, 'output_written')
        origins()
    finally: close_inspect_runtime(app,mode,observer)


def compare_retained(before, after, *, compare_history=True):
    for identifier, value in before['immutable_jobs'].items(): require(after['immutable_jobs'].get(identifier) == value, 'old_job_immutable_fields_changed')
    for identifier, events in before['events'].items(): require(after['events'][identifier][:len(events)] == events, 'old_event_prefix_changed')
    for name, value in before['storage_files'].items(): require(after['storage_files'].get(name) == value, 'retained_storage_bytes_changed')
    if compare_history:
        for profile, page in before['history'].items(): require(after['history'][profile] == page, 'retained_history_projection_changed')


def prepare_controlled_update(update, fields, *, state_schema_transition='ordinary', expected_pair=None):
    """Explicit versioned controller choice, never infer or auto-upgrade state.

    The historical2→3 contract remains bound to an actual schema3 target.
    A schema4 target requires its explicit4 request and controller bindings.
    """
    if state_schema_transition=='ordinary': return update('plan',fields,'plan'),None
    transitions={'2-to-3':(2,3),'2-to-4':(2,4),'3-to-4':(3,4)}
    require(state_schema_transition in transitions,'state_schema_transition_invalid')
    source,target=transitions[state_schema_transition]
    selected={**fields,'target_schema':4} if target==4 else fields
    profile='axiom-native-history-schema-transition-v1' if target==4 else 'axiom-native-state-schema-transition-v1'
    preview=update('schema-preview',selected,'schema-preview')
    require(type(preview) is dict and preview.get('profile')==profile
        and type(preview.get('from_schema')) is int and preview['from_schema']==source
        and type(preview.get('to_schema')) is int and preview['to_schema']==target
        and preview.get('state_mutated') is False and preview.get('work_admitted') is False
        and type(preview.get('preview_digest')) is str and re.fullmatch('[a-f0-9]{128}',preview['preview_digest']),
        'schema_preview_not_bound')
    if target==4:
        require(type(preview.get('source_controller_schema')) is int and preview['source_controller_schema']==source
            and type(preview.get('target_controller_schema')) is int and preview['target_controller_schema']==target,
            'schema_preview_controller_mismatch')
    require(type(expected_pair) is dict and preview.get('pair')==expected_pair
        and all(type(preview.get(key)) is str and re.fullmatch('[a-f0-9]{128}',preview[key]) for key in ('old_rows_digest','old_state_digest')),
        'schema_preview_package_or_state_mismatch')
    migrated=update('migrate-schema',{**selected,'preview_digest':preview['preview_digest']},'schema-migration')
    require(type(migrated) is dict and migrated.get('profile')=='axiom-runtime-package-update-v1'
        and type(migrated.get('schema_version')) is int and migrated['schema_version']==target
        and migrated.get('phase')=='blocked' and migrated.get('admitted') is False
        and migrated.get('work_admitted') is False and migrated.get('pair')==preview.get('pair'),
        'schema_successor_not_gated')
    return migrated,{'requested':state_schema_transition,'preview_digest':preview['preview_digest'],
        'from_schema':source,'to_schema':target,'old_rows_digest':preview['old_rows_digest'],
        'old_state_digest':preview['old_state_digest'],'work_admitted':False}


def expected_old_reader_refusal(raw, *, state_schema_transition='ordinary'):
    require(type(raw) is str,'old_reader_refusal_required')
    reason='snapshot_database_layout_mismatch' if state_schema_transition in ('2-to-3','2-to-4','3-to-4') else 'recovery_anchor_integrity_failed'
    expected='AXIOM native qualification failed. [reason='+reason+']'
    return expected in raw.splitlines()


def main(argv=None):
    if argv is None: argv = sys.argv[1:]
    if argv and argv[0] == '_scenario': return scenario(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-machine-id', required=True)
    parser.add_argument('--ansible-playbook', required=True, type=Path)
    parser.add_argument('--runtime-python', required=True, type=Path)
    parser.add_argument('--source-archive', required=True, type=Path)
    parser.add_argument('--source-archive-sha512', required=True)
    parser.add_argument('--target-archive', required=True, type=Path)
    parser.add_argument('--target-archive-sha512', required=True)
    parser.add_argument('--target-revision', required=True)
    parser.add_argument('--trust-registry', required=True, type=Path)
    parser.add_argument('--opa', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--state-schema-transition', choices=('ordinary','2-to-3','2-to-4','3-to-4'), default='ordinary')
    args = parser.parse_args(argv); validate_disposable_facts(collect_disposable_facts(args.disposable_machine_id))
    require(re.fullmatch('[a-f0-9]{40}',args.target_revision) and args.target_revision != A_REVISION, 'genuine_distinct_B_revision_required')
    for path in (args.ansible_playbook,args.runtime_python,args.source_archive,args.target_archive,args.trust_registry,args.opa): require(path.is_absolute() and path.is_file(), 'explicit_regular_absolute_input_required')
    for path in (args.source_archive,args.target_archive,args.trust_registry): require(not path.is_symlink(), 'linked_artifact_or_trust_refused')
    # Venv interpreters can be symlinks: pin the actual executable, do not fake
    # an unsigned alternate Python or rewrite a target subprocess argument.
    # Preserve the selected venv entrypoint; resolving its symlink for execution
    # would silently discard the venv. Hash/stat follow it only as metadata.
    require(subprocess.check_output(['git','-c','safe.directory='+str(ROOT),'-C',str(ROOT),'rev-parse','HEAD'],timeout=30).decode().strip()==args.target_revision,'controller_must_match_exact_B_revision')
    require(not subprocess.check_output(['git','-c','safe.directory='+str(ROOT),'-C',str(ROOT),'status','--porcelain','--untracked-files=no'],timeout=30),'controller_tracked_source_must_be_clean')
    require(not args.output.exists(), 'fresh_output_required'); os.umask(0o077)
    prefix='axiom-v21-update-'+uuid.uuid4().hex[:8]; work=Path(tempfile.mkdtemp(prefix=prefix+'-',dir='/var/tmp'));work.chmod(0o700)
    base,state,cfgdir=Path('/opt')/prefix,Path('/var/lib')/prefix,Path('/etc')/prefix; database=prefix.replace('-','_');units=[prefix+'-'+v+'.service'for v in ('api','worker')]
    require(all(not p.exists()for p in (base,state,cfgdir)), 'fresh_installation_namespace_required')
    with socket.socket() as test: test.bind(('127.0.0.1',18769))
    record={'profile':'actual-native-two-package-update-qualification-v1','machine_id':args.disposable_machine_id,'namespace':prefix,'work_root':str(work),'test_signer_only':True,'production_release':False,'checks':{},'status':'running','requested_state_schema_transition':args.state_schema_transition}
    inputs=[args.runtime_python,args.ansible_playbook,args.opa,args.source_archive,args.target_archive,args.trust_registry]
    input_before={str(path):{'sha256':digest(path),'mode':stat.S_IMODE(path.stat().st_mode),'size':path.stat().st_size}for path in inputs}
    record['external_inputs_before']=input_before
    scenario_script=work/'native-update-scenario.py';shutil.copyfile(Path(__file__).resolve(),scenario_script);scenario_script.chmod(0o600);record['operator_scenario_helper_sha256']=digest(scenario_script)
    def save(): args.output.parent.mkdir(parents=True,exist_ok=True);private_json(args.output,record)
    def run(command,name,*,success=True,env=None):
        return run_qualification_command(command,name,work=work,record=record,save=save,env=env,success=success)
    verifier=ROOT/'scripts/package_axiom_runtime.py';env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','ANSIBLE_NOCOLOR':'1','AXIOM_RUNTIME_TEST_OPA':str(args.opa)}
    summaries={}
    for name,archive,expected,revision in [('A',args.source_archive,args.source_archive_sha512,A_REVISION),('B',args.target_archive,args.target_archive_sha512,args.target_revision)]:
        require(digest(archive,'sha512')==expected,'explicit_archive_digest_mismatch')
        _,log=run([args.runtime_python,verifier,'verify','--archive',archive,'--trust-registry',args.trust_registry],'verify-'+name,env=env);summaries[name]=json.loads(log.read_text());require(summaries[name]['source']['revision']==revision,'package_revision_mismatch')
        run([args.runtime_python,verifier,'extract','--archive',archive,'--trust-registry',args.trust_registry,'--destination',work/('admitted-'+name)],'extract-'+name,env=env)
        # A revision label is never accepted as content proof. Join every
        # non-web asset to the actual Git blob/mode of the named exact commit.
        files={}
        for row in subprocess.check_output(['git','-c','safe.directory='+str(ROOT),'-C',str(ROOT),'ls-tree','-rz','--full-tree',revision],timeout=30).split(b'\0'):
            if row:
                meta,path=row.split(b'\t');mode,kind,oid=meta.decode().split();files[path.decode()]=(int(mode,8),kind,oid)
        manifest=json.loads((work/('admitted-'+name)/'.axiom-package-manifest.json').read_text());count=0
        for item in manifest['files']:
            if item['path'].startswith('web/'):continue
            data=(work/('admitted-'+name)/item['path']).read_bytes();mode,kind,oid=files[item['path']]
            require(kind=='blob'and(mode&0o777)==item['mode']and hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==oid,'package_exact_Git_content_mismatch');count+=1
        record['checks']['exact-Git-'+name]={'files':count,'revision':revision,'passed':True}
    require(summaries['A']['release_id']!=summaries['B']['release_id'],'distinct_package_content_required');record['packages']=summaries;save()
    fixtures=work/'fixture-sources-A';record['fixture_bindings']=public_fixture_closure(work/'admitted-A',fixtures)
    # Keep runtime-visible operator inputs outside ProtectHome/PrivateTmp.
    base.mkdir(mode=0o755);base.chmod(0o755)
    operator_dir=base/'operator';operator_dir.mkdir(mode=0o755);operator_dir.chmod(0o755)
    tools=base/'tools';tools.mkdir(mode=0o755);tools.chmod(0o755)
    runtime_opa=tools/'opa';shutil.copyfile(args.opa,runtime_opa);runtime_opa.chmod(0o555)
    require(digest(runtime_opa)==digest(args.opa),'runtime_OPA_copy_changed');record['runtime_OPA']={'path':str(runtime_opa),'sha256':digest(runtime_opa)}
    env['AXIOM_RUNTIME_TEST_OPA']=str(runtime_opa)
    token=operator_dir/'provider.token';token.write_text('SYNTHETIC-CI-TOKEN');token.chmod(0o600)
    overrides=work/'config-overrides.json';private_json(overrides,{'state_root':str(state),'database':{'driver':'postgresql','dsn':f'dbname={database} user={prefix} host=/var/run/postgresql'},'opa':str(runtime_opa),'provider_token':str(token)})
    config=work/'runtime.json';service_config=work/'runtime.service.json';childenv={**env,'PYTHONPATH':os.pathsep.join(map(str,(fixtures,work/'admitted-A/scripts',work/'admitted-A/services/control-center-api')))}
    run([args.runtime_python,scenario_script,'_scenario','prepare_config',work/'admitted-A',overrides,config],'prepare-real-A-config',env=childenv)
    inventory=work/'inventory.ini';inventory.write_text('[axiom]\nlocalhost ansible_connection=local ansible_python_interpreter=/usr/bin/python3\n')
    variables={'axiom_v2_trust_registry':str(args.trust_registry),'axiom_v2_controller_python':str(args.runtime_python),'axiom_v2_runtime_config':str(config),'axiom_v2_base':str(base),'axiom_v2_state':str(state),'axiom_v2_user':prefix,'axiom_v2_unit_prefix':prefix,'axiom_v2_config_dir':str(cfgdir),'axiom_v2_database_name':database,'axiom_v2_port':18769}
    def play(label,package='B',extra=None,success=True):
        a=args.source_archive if package=='A'else args.target_archive;h=args.source_archive_sha512 if package=='A'else args.target_archive_sha512
        varfile=work/(label+'.json');private_json(varfile,{**variables,'axiom_v2_archive':str(a),'axiom_v2_archive_sha512':h,**(extra or {})})
        play_started_usec=time.time_ns()//1000
        result,log=run([args.ansible_playbook,'-i',inventory,ROOT/'infra/ansible/runtime.yml','-e','@'+str(varfile)],label,success=None,env=env)
        if result.returncode != 0:
            safe={'ansible':failure_from_log(log,role_task_names()),'own_units_before_cleanup':own_unit_status(prefix,env=env),'own_service_public_reasons_before_cleanup':own_unit_public_reasons(prefix,since_usec=play_started_usec,env=env)}
            record['checks'][label]['failure_diagnostics']=safe;save()
            if label == 'install-A' and package == 'A' and not any(value['reason_codes'] for value in safe['own_service_public_reasons_before_cleanup'].values()):
                _record_failed_A_diagnostic(record['checks'][label],{'inspection':'started','qualification_remains_failed':True,'separate_after_failure_action':True});save()
                try: diagnostic=failed_A_constructor_diagnostic(prefix,summaries['A']['release_id'],env=env,expected_helper_sha256=record['operator_scenario_helper_sha256'])
                except Exception: diagnostic={'inspection':'unavailable','qualification_remains_failed':True,'separate_after_failure_action':True}
                _record_failed_A_diagnostic(record['checks'][label],diagnostic);save()
            print(json.dumps({'native_update_step':label,'exit_code':result.returncode,'failure_diagnostics':safe}),flush=True)
        if success is True: require(result.returncode==0,label+'_failed')
        if success is False: require(result.returncode!=0,label+'_unexpectedly_accepted')
        return result,log
    def service(action,label):return run(['systemctl',action,*units],label,env=env)
    def readonly_acl(path,directory=False):run(['setfacl','-m','u:'+prefix+(':r-x'if directory else ':r--'),path],'acl-'+uuid.uuid4().hex[:6],env=env)
    def child(mode,installed,label,*,success=True,wait_for=None):
        out=work/(label+'.json');out.touch(mode=0o600);shutil.chown(out,user=prefix)
        f=work/('fixture-'+label);record['fixture_bindings_'+label]=public_fixture_closure(installed,f);readonly_acl(f,True)
        for path in f.iterdir():readonly_acl(path)
        ce={**env,'PYTHONPATH':os.pathsep.join(map(str,(f,installed/'scripts',installed/'services/control-center-api')))}
        command=['runuser','-u',prefix,'--','env',*[k+'='+v for k,v in ce.items()if k in ('PYTHONDONTWRITEBYTECODE','PYTHONPATH','AXIOM_RUNTIME_TEST_OPA')],base/'environments'/summaries['A' if installed.name==summaries['A']['release_id']else 'B']['release_id']/'bin/python',scenario_script,'_scenario',mode,installed,service_config,out]
        if wait_for is not None:
            command.append(wait_for)
        _,log=run(command,label,success=False if mode=='partial'else success,env=env)
        if mode=='partial':require(record['checks'][label]['exit_code']==23,'actual_partial_child_exit23_required');return None
        if success is False:return log
        return json.loads(out.read_text())
    def update(action,fields,label,success=True):
        req=work/(label+'-request.json');private_json(req,fields);readonly_acl(req)
        result,log=run(['runuser','-u',prefix,'--','env','PYTHONDONTWRITEBYTECODE=1',base/'environments'/summaries['B']['release_id']/'bin/python',base/'releases'/summaries['B']['release_id']/'scripts/axiom_runtime.py','package-update-'+action,'--config',service_config,'--subject','operator','--request-file',req],label,success=None if label=='capture' else success,env=env)
        if label=='capture':
            if result.returncode != 0:
                record['checks'][label]['public_cli_failure']=capture_cli_failure_codes(log);save()
            if success is True:require(result.returncode==0,label+'_failed')
            if success is False:require(result.returncode!=0,label+'_unexpectedly_accepted')
        return json.loads(log.read_text())if success else None
    try:
        play('install-A',package='A');service('stop','stop-A-before-real-seed')
        readonly_acl(work,True);readonly_acl(scenario_script)
        service_user=pwd.getpwnam(prefix)
        record['service_configuration']=private_service_configuration_copy(config,service_config,service_user.pw_uid,service_user.pw_gid);save()
        own_synthetic_token(token,service_user.pw_uid,service_user.pw_gid)
        record['synthetic_provider_token']={'owner_is_service':True,'mode':0o600};save()
        # A scenario only, with genuine installed A and external original A fixtures.
        seeded=child('seed',base/'releases'/summaries['A']['release_id'],'seed-A');child('partial',base/'releases'/summaries['A']['release_id'],'partial-A-crash')
        before=child('inspect',base/'releases'/summaries['A']['release_id'],'A-retained-before-update');record['seed_summary']=seeded
        play('stage-only-B',extra={'axiom_v2_stage_only':True});require((base/'current').resolve()==base/'releases'/summaries['A']['release_id'],'stage_switched_A')
        # Actual signer for the UPDATE CHECKPOINT only; A/B packages stay unchanged.
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        key=MLDSA65PrivateKey.generate();controller_private=work/'checkpoint.controller.private.pem';private=work/'checkpoint.private.pem';public=operator_dir/'checkpoint.public.pem'
        controller_private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));controller_private.chmod(0o600)
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo));public.chmod(0o444)
        trust=json.loads(args.trust_registry.read_text())
        for i,item in enumerate(trust['keys']):
            original=Path(item['public_key_path']);copy=operator_dir/('original-PUBLIC-'+str(i)+'.pem');copy.write_bytes(original.read_bytes());copy.chmod(0o444);require(digest(copy,'sha512')==item['public_key_sha512'],'original_PUBLIC_trust_bytes_changed');item['public_key_path']=str(copy)
        trust['keys'].append({'key_id':'update-checkpoint-TEST','public_key_path':str(public),'public_key_sha512':digest(public,'sha512'),'not_before':'2020-01-01T00:00:00Z','not_after':'2100-01-01T00:00:00Z'})
        trustfile=operator_dir/'update-public-trust.json';private_json(trustfile,trust);trustfile.chmod(0o444)
        record['checkpoint_key_custody']=private_service_configuration_copy(controller_private,private,service_user.pw_uid,service_user.pw_gid);save()
        plan,schema_transition=prepare_controlled_update(update,{'source_root':str(base/'releases'/summaries['A']['release_id']),'target_root':str(base/'releases'/summaries['B']['release_id']),'trust_registry':str(trustfile),'operation_key':'actual-native-two-package-update'},state_schema_transition=args.state_schema_transition,expected_pair={'source':{'release_id':summaries['A']['release_id']},'target':{'release_id':summaries['B']['release_id']}})
        identifier=plan['update_id'];record['update_id']=identifier
        if schema_transition is not None:record['state_schema_transition']=schema_transition
        save()
        # Source A must genuinely refuse the new gate, never be patched to accept it.
        refusal=child('inspect',base/'releases'/summaries['A']['release_id'],'A-unknown-gate-refusal',success=False)
        require(expected_old_reader_refusal(refusal.read_text(),state_schema_transition=args.state_schema_transition),'wrong_A_refusal_reason')
        backup=work/'update-checkpoint.axs';backup.touch(mode=0o600);backup.unlink();readonly_acl(work,True)
        # The runtime user needs a fresh writable PRIVATE backup output directory.
        outputs=work/'runtime-outputs';outputs.mkdir(mode=0o700);shutil.chown(outputs,user=prefix);backup=outputs/'checkpoint.axs'
        encryption=base64.b64encode(os.urandom(32)).decode();captured=update('capture',{'update_id':identifier,'destination':str(backup),'encryption_key_base64':encryption,'key_id':'update-checkpoint-TEST','private_key_path':str(private),'trust_registry':str(trustfile)},'capture')
        restore_state=outputs/'restored-state';restored_db=database+'_restore';run(['runuser','-u','postgres','--','createdb','--owner',prefix,restored_db],'fresh-restore-database',env=env)
        restored=json.loads(config.read_text());restored['state_root']=str(restore_state);restored['database']['dsn']=f'dbname={restored_db} user={prefix} host=/var/run/postgresql'
        restored_config=work/'restore-verification.json';private_json(restored_config,restored);readonly_acl(restored_config)
        proof=update('verify-restore',{'update_id':identifier,'bundle_path':str(backup),'verification_config':str(restored_config),'encryption_key_base64':encryption,'trust_registry':str(trustfile)},'actual-fresh-PG-restore');require(proof['phase']=='restore_verified','fresh_restore_not_verified')
        selection={'axiom_v2_package_update_id':identifier,'axiom_v2_package_update_source_release_id':summaries['A']['release_id'],'axiom_v2_package_update_subject':'operator'}
        # Force actual candidate liveness failure after genuine activation marker.
        class Unready(http.server.BaseHTTPRequestHandler):
            def do_GET(self):self.send_response(503);self.end_headers();self.wfile.write(b'not the candidate API')
            def log_message(self,*_):pass
        with http.server.ThreadingHTTPServer(('127.0.0.1',18769),Unready)as occupied:
            thread=threading.Thread(target=occupied.serve_forever,daemon=True);thread.start()
            try:play('switch-health-failure-preserves-B-gate',extra=selection,success=False)
            finally:occupied.shutdown();thread.join(timeout=5)
        require((base/'current').resolve()==base/'releases'/summaries['B']['release_id'],'unsupported_A_rollback_occurred')
        for unit in units:
            state_value=subprocess.check_output(['systemctl','show',unit,'-p','ActiveState','--value'],text=True).strip();require(state_value in ('inactive','failed'),'failed_candidate_still_active')
        play('retry-actual-B-activation',extra=selection)
        after=child('inspect',base/'releases'/summaries['B']['release_id'],'B-retained-before-admit');compare_retained(before,after)
        require(after['job_states'][seeded['unknown']]=='outcome_unknown','unknown_replayed')
        admitted=update('admit',{'update_id':identifier},'explicit-current-B-admit');require(admitted['phase']=='admitted','B_not_admitted')
        link = update('reprepare', {'update_id':identifier, 'old_job_id':seeded['pending_native'],
            'idempotency_key':'fresh-B-native-replacement'}, 'fresh-B-native-reprepare')
        replacement = replacement_id(link, identifier, seeded['pending_native'])
        # One installed child waits for B, then takes the complete retained snapshot.
        current = child('inspect', base/'releases'/summaries['B']['release_id'], 'B-poll-0', wait_for=replacement)
        record_b_work_observation(record, before, current, seeded)
        new = require_replacement(before, current, replacement)
        compare_retained(before, current, compare_history=False)
        require(current['job_states'][seeded['unknown']]=='outcome_unknown','unknown_replayed_after_admit')
        # A schema match is not compatibility. A genuinely requested downgrade
        # must fail and leave B selected/state intact; it never restores history.
        play('explicit-incompatible-A-rollback-refused',package='A',extra={**selection,'axiom_v2_package_update_source_release_id':summaries['B']['release_id']},success=False)
        require((base/'current').resolve()==base/'releases'/summaries['B']['release_id'],'old_A_selected_after_incompatible_rollback')
        retained=child('inspect',base/'releases'/summaries['B']['release_id'],'B-after-rollback-refusal');compare_retained(current,retained)
        play('recover-trusted-B-after-rollback-refusal',extra=selection)
        record.update(status='passed',actual_A_and_B_signed=True,actual_update_checkpoint_and_fresh_PostgreSQL_restore=True,actual_service_activation_and_retry=True,unknown_preserved=True,new_B_jobs=sorted(new),configured_provider_publication=False,producer_provenance=False,human_acceptance=False,whole_Goal_complete=False)
    except BaseException as error:
        record.update(status='failed',failure_type=type(error).__name__,failure='native_qualification_failed',
            failure_assertion_code=harness_assertion_code(error));raise
    finally:
        # Own unique units only. Never remove state or rewind database/history.
        primary_error = sys.exc_info()[1]; cleanup_errors = []
        for action,label in (('disable','disable-owned-test-units'),('stop','stop-owned-test-units')):
            try: run(['systemctl',action,*units],label,success=None,env=env)
            except BaseException as cleanup_error: cleanup_errors.append(cleanup_error)
        try:
            record['external_inputs_after']={str(path):{'sha256':digest(path),'mode':stat.S_IMODE(path.stat().st_mode),'size':path.stat().st_size}for path in inputs}
            require(record['external_inputs_after']==input_before,'external_qualified_inputs_changed')
            require(digest(runtime_opa)==record['runtime_OPA']['sha256'],'runtime_OPA_changed')
        except BaseException as cleanup_error: cleanup_errors.append(cleanup_error)
        if cleanup_errors:
            record['cleanup_failed'] = True
            record['status'] = 'failed'
        try: save()
        except BaseException as cleanup_error: cleanup_errors.append(cleanup_error)
        if primary_error is None and cleanup_errors: raise cleanup_errors[0]
    print(json.dumps({'status':record['status'],'output':str(args.output),'work_root':str(work)}))
    return 0


def entrypoint(argv=None):
    try:
        return main(argv)
    except KeyboardInterrupt:
        print('AXIOM native qualification failed. [reason=cancelled]',file=sys.stderr)
        return 130
    except Exception as error:
        # A's genuine unknown-anchor refusal is an existing public contract.
        # Use the already imported installed class; never import fallback source
        # or render arbitrary exception arguments into the public CI stream.
        contracts = sys.modules.get('lib.axiom_runtime.contracts')
        fault_type = getattr(contracts, 'RuntimeFault', None)
        code = getattr(error, 'code', None)
        reason = ('recovery_anchor_integrity_failed'
                  if fault_type is not None and type(error) is fault_type
                  and type(code) is str and code == 'recovery_anchor_integrity_failed'
                  else 'qualification_failed')
        backups = sys.modules.get('lib.axiom_runtime.backups')
        backup_type = getattr(backups,'BackupError',None)
        if backup_type is not None and type(error) is backup_type and error.args == ('snapshot_database_layout_mismatch',):
            reason = 'snapshot_database_layout_mismatch'
        print('AXIOM native qualification failed. [reason=' + reason + ']',file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(entrypoint())
