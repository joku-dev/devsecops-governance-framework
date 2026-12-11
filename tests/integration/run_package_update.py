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
import hashlib
import http.server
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


def require(value, code):
    if not value:
        raise ValueError(code)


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



# These are the identical literal public CLI reasons of actual A59 and current B.
PUBLIC_STARTUP_REASONS = frozenset((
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


def scenario(argv):
    """Unprivileged test-data child. No installer/systemd/host administration."""
    mode, installed, config_file, output = argv
    installed = Path(installed).resolve(); config_file = Path(config_file); output = Path(output)
    require(not (installed / '.git').exists(), 'installed_product_must_be_noGit')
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
    if mode == 'prepare_config':
        fixture = NativeDomainIntakeFixture(methodName='runTest'); fixture.setUp()
        try:
            selected = deepcopy(fixture.config); target = json.loads(config_file.read_text())
            selected.update(target); selected['integrations'][fixture.repo]['token_file'] = target['provider_token']
            selected.pop('provider_token'); private_json(output, selected)
        finally: fixture.doCleanups()
        origins(); return
    config = load_config(config_file)
    app = create_runtime(config)
    try:
        repo = app.jobs.repositories()[0]['id']; actor = principal_key(config['oidc']['issuer'], 'operator')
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
        jobs = app.jobs.list_jobs(repo)
        require(len(jobs) < 100, 'scenario_inventory_bound')
        history = {profile:intake.history(app,repo,profile=profile) for profile in (core.PROFILE,domain_core.PROFILE)}
        immutable = {j['id']:{k:j[k]for k in ('id','kind','repository_id','actor','payload','result','created_at','attempt')} for j in jobs}
        storage = {}
        for name in ('evidence','originals'):
            for f in (Path(config['state_root'])/name).rglob('*'):
                if f.is_file() and not f.is_symlink(): storage[f.relative_to(config['state_root']).as_posix()] = digest(f)
        private_json(output, {'immutable_jobs':immutable,'events':{j['id']:app.jobs.events(j['id'])for j in jobs},'history':history,'storage_files':storage,'job_states':{j['id']:j['state']for j in jobs}})
        origins()
    finally: app.close()


def compare_retained(before, after, *, compare_history=True):
    for identifier, value in before['immutable_jobs'].items(): require(after['immutable_jobs'].get(identifier) == value, 'old_job_immutable_fields_changed')
    for identifier, events in before['events'].items(): require(after['events'][identifier][:len(events)] == events, 'old_event_prefix_changed')
    for name, value in before['storage_files'].items(): require(after['storage_files'].get(name) == value, 'retained_storage_bytes_changed')
    if compare_history:
        for profile, page in before['history'].items(): require(after['history'][profile] == page, 'retained_history_projection_changed')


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
    record={'profile':'actual-native-two-package-update-qualification-v1','machine_id':args.disposable_machine_id,'namespace':prefix,'work_root':str(work),'test_signer_only':True,'production_release':False,'checks':{},'status':'running'}
    inputs=[args.runtime_python,args.ansible_playbook,args.opa,args.source_archive,args.target_archive,args.trust_registry]
    input_before={str(path):{'sha256':digest(path),'mode':stat.S_IMODE(path.stat().st_mode),'size':path.stat().st_size}for path in inputs}
    record['external_inputs_before']=input_before
    scenario_script=work/'native-update-scenario.py';shutil.copyfile(Path(__file__).resolve(),scenario_script);scenario_script.chmod(0o600);record['operator_scenario_helper_sha256']=digest(scenario_script)
    def save(): args.output.parent.mkdir(parents=True,exist_ok=True);private_json(args.output,record)
    def run(command,name,*,success=True,env=None):
        log=work/(name+'.log')
        with log.open('wb')as stream: result=subprocess.run(list(map(str,command)),stdout=stream,stderr=subprocess.STDOUT,timeout=1800,env=env)
        record['checks'][name]={'exit_code':result.returncode,'log':str(log),'sha256':digest(log)};save()
        if success is True: require(result.returncode==0,name+'_failed')
        if success is False: require(result.returncode!=0,name+'_unexpectedly_accepted')
        return result,log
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
    base.mkdir(mode=0o755);operator_dir=base/'operator';operator_dir.mkdir(mode=0o755)
    tools=base/'tools';tools.mkdir(mode=0o755);runtime_opa=tools/'opa';shutil.copyfile(args.opa,runtime_opa);runtime_opa.chmod(0o555)
    require(digest(runtime_opa)==digest(args.opa),'runtime_OPA_copy_changed');record['runtime_OPA']={'path':str(runtime_opa),'sha256':digest(runtime_opa)}
    env['AXIOM_RUNTIME_TEST_OPA']=str(runtime_opa)
    token=operator_dir/'provider.token';token.write_text('SYNTHETIC-CI-TOKEN');token.chmod(0o600)
    overrides=work/'config-overrides.json';private_json(overrides,{'state_root':str(state),'database':{'driver':'postgresql','dsn':f'dbname={database} user={prefix} host=/var/run/postgresql'},'opa':str(runtime_opa),'provider_token':str(token)})
    config=work/'runtime.json';childenv={**env,'PYTHONPATH':os.pathsep.join(map(str,(fixtures,work/'admitted-A/scripts',work/'admitted-A/services/control-center-api')))}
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
            print(json.dumps({'native_update_step':label,'exit_code':result.returncode,'failure_diagnostics':safe}),flush=True)
        if success is True: require(result.returncode==0,label+'_failed')
        if success is False: require(result.returncode!=0,label+'_unexpectedly_accepted')
        return result,log
    def service(action,label):return run(['systemctl',action,*units],label,env=env)
    def readonly_acl(path,directory=False):run(['setfacl','-m','u:'+prefix+(':r-x'if directory else ':r--'),path],'acl-'+uuid.uuid4().hex[:6],env=env)
    def child(mode,installed,label,*,success=True):
        out=work/(label+'.json');out.touch(mode=0o600);shutil.chown(out,user=prefix)
        f=work/('fixture-'+label);record['fixture_bindings_'+label]=public_fixture_closure(installed,f);readonly_acl(f,True)
        for path in f.iterdir():readonly_acl(path)
        ce={**env,'PYTHONPATH':os.pathsep.join(map(str,(f,installed/'scripts',installed/'services/control-center-api')))}
        command=['runuser','-u',prefix,'--','env',*[k+'='+v for k,v in ce.items()if k in ('PYTHONDONTWRITEBYTECODE','PYTHONPATH','AXIOM_RUNTIME_TEST_OPA')],base/'environments'/summaries['A' if installed.name==summaries['A']['release_id']else 'B']['release_id']/'bin/python',scenario_script,'_scenario',mode,installed,config,out]
        _,log=run(command,label,success=False if mode=='partial'else success,env=env)
        if mode=='partial':require(record['checks'][label]['exit_code']==23,'actual_partial_child_exit23_required');return None
        if success is False:return log
        return json.loads(out.read_text())
    def update(action,fields,label,success=True):
        req=work/(label+'-request.json');private_json(req,fields);readonly_acl(req)
        _,log=run(['runuser','-u',prefix,'--','env','PYTHONDONTWRITEBYTECODE=1',base/'environments'/summaries['B']['release_id']/'bin/python',base/'releases'/summaries['B']['release_id']/'scripts/axiom_runtime.py','package-update-'+action,'--config',config,'--subject','operator','--request-file',req],label,success=success,env=env)
        return json.loads(log.read_text())if success else None
    try:
        play('install-A',package='A');service('stop','stop-A-before-real-seed')
        readonly_acl(work,True);readonly_acl(config);readonly_acl(scenario_script)
        service_user=pwd.getpwnam(prefix);own_synthetic_token(token,service_user.pw_uid,service_user.pw_gid)
        record['synthetic_provider_token']={'owner_is_service':True,'mode':0o600};save()
        # A scenario only, with genuine installed A and external original A fixtures.
        seeded=child('seed',base/'releases'/summaries['A']['release_id'],'seed-A');child('partial',base/'releases'/summaries['A']['release_id'],'partial-A-crash')
        before=child('inspect',base/'releases'/summaries['A']['release_id'],'A-retained-before-update');record['seed_summary']=seeded
        play('stage-only-B',extra={'axiom_v2_stage_only':True});require((base/'current').resolve()==base/'releases'/summaries['A']['release_id'],'stage_switched_A')
        # Actual signer for the UPDATE CHECKPOINT only; A/B packages stay unchanged.
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        key=MLDSA65PrivateKey.generate();private=work/'checkpoint.private.pem';public=operator_dir/'checkpoint.public.pem'
        private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));private.chmod(0o600)
        public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo));public.chmod(0o444)
        trust=json.loads(args.trust_registry.read_text())
        for i,item in enumerate(trust['keys']):
            original=Path(item['public_key_path']);copy=operator_dir/('original-PUBLIC-'+str(i)+'.pem');copy.write_bytes(original.read_bytes());copy.chmod(0o444);require(digest(copy,'sha512')==item['public_key_sha512'],'original_PUBLIC_trust_bytes_changed');item['public_key_path']=str(copy)
        trust['keys'].append({'key_id':'update-checkpoint-TEST','public_key_path':str(public),'public_key_sha512':digest(public,'sha512'),'not_before':'2020-01-01T00:00:00Z','not_after':'2100-01-01T00:00:00Z'})
        trustfile=operator_dir/'update-public-trust.json';private_json(trustfile,trust);trustfile.chmod(0o444)
        readonly_acl(private)
        plan=update('plan',{'source_root':str(base/'releases'/summaries['A']['release_id']),'target_root':str(base/'releases'/summaries['B']['release_id']),'trust_registry':str(trustfile),'operation_key':'actual-native-two-package-update'},'plan');identifier=plan['update_id'];record['update_id']=identifier
        # Source A must genuinely refuse the new gate, never be patched to accept it.
        refusal=child('inspect',base/'releases'/summaries['A']['release_id'],'A-unknown-gate-refusal',success=False)
        require('recovery_anchor_integrity_failed'in refusal.read_text(),'wrong_A_refusal_reason')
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
        update('reprepare',{'update_id':identifier,'old_job_id':seeded['pending_native'],'idempotency_key':'fresh-B-native-replacement'},'fresh-B-native-reprepare')
        # Managed B worker must perform the newly prepared request, not old A work.
        for _ in range(90):
            current=child('inspect',base/'releases'/summaries['B']['release_id'],'B-poll-'+str(_));new=set(current['immutable_jobs'])-set(before['immutable_jobs'])
            if new and all(current['job_states'][j]=='succeeded'for j in new):break
            time.sleep(1)
        require(new and all(current['job_states'][j]=='succeeded'for j in new),'fresh_B_work_not_completed');compare_retained(before,current,compare_history=False)
        require(current['job_states'][seeded['unknown']]=='outcome_unknown','unknown_replayed_after_admit')
        # A schema match is not compatibility. A genuinely requested downgrade
        # must fail and leave B selected/state intact; it never restores history.
        play('explicit-incompatible-A-rollback-refused',package='A',extra={**selection,'axiom_v2_package_update_source_release_id':summaries['B']['release_id']},success=False)
        require((base/'current').resolve()==base/'releases'/summaries['B']['release_id'],'old_A_selected_after_incompatible_rollback')
        retained=child('inspect',base/'releases'/summaries['B']['release_id'],'B-after-rollback-refusal');compare_retained(current,retained)
        play('recover-trusted-B-after-rollback-refusal',extra=selection)
        record.update(status='passed',actual_A_and_B_signed=True,actual_update_checkpoint_and_fresh_PostgreSQL_restore=True,actual_service_activation_and_retry=True,unknown_preserved=True,new_B_jobs=sorted(new),configured_provider_publication=False,producer_provenance=False,human_acceptance=False,whole_Goal_complete=False)
    except Exception as error:
        record.update(status='failed',failure_type=type(error).__name__,failure=str(error));raise
    finally:
        # Own unique units only. Never remove state or rewind database/history.
        run(['systemctl','disable',*units],'disable-owned-test-units',success=None,env=env)
        run(['systemctl','stop',*units],'stop-owned-test-units',success=None,env=env)
        record['external_inputs_after']={str(path):{'sha256':digest(path),'mode':stat.S_IMODE(path.stat().st_mode),'size':path.stat().st_size}for path in inputs}
        require(record['external_inputs_after']==input_before,'external_qualified_inputs_changed')
        require(digest(runtime_opa)==record['runtime_OPA']['sha256'],'runtime_OPA_changed');save()
    print(json.dumps({'status':record['status'],'output':str(args.output),'work_root':str(work)}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
