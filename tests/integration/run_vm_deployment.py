#!/usr/bin/env python3
"""Destructive integration test ONLY on a disposable Ubuntu 24.04 host.

Uses real Ansible, Git, pip, OPA and systemd with a loopback fixture Git origin.
Never run on the Proxmox target or a workstation with an AXIOM installation.
"""
import argparse
import contextlib
import functools
import http.server
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib import vm_deployment as vm


def run(args, **kwargs):
    result=subprocess.run(args, check=False, text=True, capture_output=True, **kwargs)
    if result.returncode:
        # Only disposable synthetic fixtures reach this harness; keep failure diagnostics bounded.
        print(result.stdout[-4000:]);print(result.stderr[-4000:],file=sys.stderr)
        raise subprocess.CalledProcessError(result.returncode,args,result.stdout,result.stderr)
    return result.stdout.strip()


# Controlled failures require the intended Ansible task and recovery, not
# just a nonzero process exit. The two activation failures can surface at
# service start or at authenticated smoke depending on systemd scheduling.
REFUSALS = {
    1: ({'activate_start', 'activate_smoke'}, 'recovery_disable'),
    6: ({'activate_start', 'activate_smoke'}, 'recovery_smoke'),
    8: ({'import'}, 'recovery_smoke'),
    9: ({'backup_verify'}, 'recovery_smoke'),
    11: ({'schema_guard'}, None),
}


def check_action(number, action, code, events):
    expected = REFUSALS.get(number)
    if code != (2 if expected else 0):
        raise AssertionError(f'VM action {number}: unexpected exit {code}')
    if not events or events[-1] != ('unlock', 'ok'):
        raise AssertionError(f'VM action {number}: missing lock release')
    if action != 'import-drafts' and ('validation', 'ok') not in events:
        raise AssertionError(f'VM action {number}: candidate validation incomplete')
    failures = [(phase, status) for phase, status in events if status in ('failed', 'unreachable')]
    if not expected:
        required = ['unchanged_smoke'] if number == 3 else ['activate_smoke', 'receipt']
        if action == 'import-drafts':
            required.insert(0, 'import')
        if failures or any((phase, 'ok') not in events for phase in required):
            raise AssertionError(f'VM action {number}: missing success or unexpected task failure')
        return
    allowed, recovered = expected
    if not failures or failures[0][0] not in allowed or failures[0][1] != 'failed':
        raise AssertionError(f'VM action {number}: wrong refusal phase')
    if recovered:
        refusal = ('recovery_refusal', 'failed')
        if (failures[1:] != [refusal] or
                (recovered, 'ok') not in events[events.index(failures[0])+1:events.index(refusal)]):
            raise AssertionError(f'VM action {number}: recovery incomplete')
    elif len(failures) != 1:
        raise AssertionError(f'VM action {number}: extra failure')


def observe_action(command, environment, log, number, action, target, phases):
    """Stream only typed controller events. Ordinary Ansible output stays private."""
    if (action not in ('install', 'update', 'rollback', 'import-drafts')
            or number not in range(1, 13) or not re.fullmatch('[a-f0-9]{40}', target)):
        raise ValueError('invalid synthetic VM action identity')
    start = time.monotonic_ns()
    events = []
    active = {}
    last = start

    def emit(phase, status, now, elapsed=None, code=None):
        print('AXIOM_VM_PHASE ' + json.dumps(dict(
            number=number, action=action, expected_fixture_revision=target, phase=phase, status=status,
            offset_ns=now-start, duration_ns=elapsed, exit_code=code), separators=(',', ':')), flush=True)

    def receive(packet):
        nonlocal last
        # A separate inherited channel avoids parsing or trusting console text.
        if len(packet) > 96:
            raise ValueError('oversized VM event')
        phase, status, stamp = packet.decode('ascii').split()
        if (phase not in phases or status not in ('start', 'ok', 'failed', 'skipped', 'unreachable')
                or not re.fullmatch('[0-9]{1,20}', stamp) or len(events) >= 48):
            raise ValueError('invalid VM event')
        now = int(stamp)
        if not last <= now <= time.monotonic_ns():
            raise ValueError('invalid VM timestamp')
        last = now
        if status == 'start':
            if active or any(key == phase for key, _ in events):
                raise ValueError('overlapping or repeated VM phase')
            active[phase] = now
            emit(phase, status, now)
        else:
            if phase not in active:
                raise ValueError('unpaired VM result')
            events.append((phase, status))
            emit(phase, status, now, now-active.pop(phase))

    emit('action', 'start', start)
    reader, writer = socket.socketpair(type=socket.SOCK_DGRAM)
    with reader, writer, open(log, 'xb', opener=lambda path, flags: os.open(path, flags, 0o600)) as private:
        # Do not strand Ansible on a full channel if the controller rejects a packet.
        writer.setblocking(False)
        fd = writer.fileno()
        env = dict(environment, ANSIBLE_CALLBACK_PLUGINS=str(ROOT/'tests/integration/vm_callbacks'),
                   ANSIBLE_CALLBACKS_ENABLED='axiom_vm_phases', AXIOM_VM_PHASE_FD=str(fd))
        with subprocess.Popen(command, stdout=private, stderr=subprocess.STDOUT,
                              env=env, pass_fds=(fd,)) as child:
            reader.settimeout(0.2)
            while child.poll() is None:
                try:
                    receive(reader.recv(97))
                except socket.timeout:
                    continue
            reader.setblocking(False)
            while True:
                try:
                    receive(reader.recv(97))
                except BlockingIOError:
                    break
    end = time.monotonic_ns()
    emit('action', 'exit', end, end-start, child.returncode)
    if active:
        raise AssertionError(f'VM action {number}: incomplete phase')
    check_action(number, action, child.returncode, events)
    print(f'{number:02} {action}: expected exit {child.returncode}', flush=True)


def rebind_fixture_coverage(fixture, changed_paths, validation_python):
    """Version intentional disposable mutations; preserve original V1 anchors."""
    reference_path = fixture / 'config/axiom-v2.1-functional-inventory.reference.json'
    current_path = fixture / 'config/axiom-v2.1-functional-coverage.json'
    reference = json.loads(reference_path.read_text())
    current = json.loads(current_path.read_text())
    for name in changed_paths:
        subjects = [row for row in reference['subjects'] if row.get('original_path') == name]
        if len(subjects) != 1:
            raise AssertionError('Disposable fixture mutation requires one explicit historical subject')
        subject = subjects[0]
        mapping = next(row for row in current['mappings'] if row['subject_id'] == subject['subject_id'])
        binding = mapping['current_source_binding']
        path = fixture / name
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        mode = '100755' if path.stat().st_mode & 0o111 else '100644'
        if sha == binding['sha256'] and mode == binding['git_mode']:
            continue
        binding.update(binding_revision=binding['binding_revision'] + 1, sha256=sha, git_mode=mode,
            historical_relation='intentional_change', semantic_qualification='pending',
            change_note='Disposable activation-failure fixture only; no functional acceptance or V1 reference change.')
    current_path.write_text(json.dumps(current, ensure_ascii=False, indent=2) + '\n')
    run([str(validation_python), str(ROOT / 'scripts/generate_axiom_functional_coverage.py'),
         '--root', str(fixture)], cwd=fixture)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-disposable-host', action='store_true', required=True)
    args = parser.parse_args()
    if os.environ.get('GITHUB_ACTIONS')!='true' and not Path('/run/axiom-disposable-integration').is_file():
        raise SystemExit('Requires an explicitly marked disposable host, never the Proxmox target')
    if Path('/srv/axiom').exists() or Path('/etc/axiom').exists():
        raise SystemExit('Refusing an existing installation; use a fresh disposable host')
    if 'VERSION_ID="24.04"' not in Path('/etc/os-release').read_text():
        raise SystemExit('Requires disposable Ubuntu 24.04 with systemd')
    os.umask(0o077)
    temporary = Path(tempfile.mkdtemp(prefix='axiom-iac-integration-'))
    print('Private integration logs:', temporary, flush=True)
    fixture = temporary / 'fixture'
    run(['git', 'clone', '--no-hardlinks', str(ROOT), str(fixture)])
    # Include the current worktree changes, so this runner also works before commit.
    paths = run(['git', 'ls-files', '--cached', '--others', '--exclude-standard'], cwd=ROOT).splitlines()
    for name in paths:
        source = ROOT / name
        if source.is_file() and not source.is_symlink():
            target = fixture / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    run(['git', 'config', 'user.name', 'AXIOM disposable integration'], cwd=fixture)
    run(['git', 'config', 'user.email', 'integration@example.invalid'], cwd=fixture)
    run(['git', 'add', '-A'], cwd=fixture)
    run(['git', 'commit', '--allow-empty', '-m', 'Disposable installation fixture'], cwd=fixture)
    first = run(['git', 'rev-parse', 'HEAD'], cwd=fixture)
    style = fixture / 'scripts/workbench/style.css'
    style.write_text(style.read_text() + '\n/* Disposable update fixture. */\n')
    run(['git', 'commit', '-am', 'Disposable update fixture'], cwd=fixture)
    second = run(['git', 'rev-parse', 'HEAD'], cwd=fixture)
    server = fixture / 'scripts/serve_governance_workbench.py'
    server.write_text(server.read_text().replace('def main():\n',
        'def main():\n    if str(ROOT) == "/srv/axiom/repository":\n        raise SystemExit("Synthetic activation failure")\n', 1))
    # The failure must reach service activation, not fail candidate validation
    # merely because the fixture deliberately changed a referenced V1 helper.
    fixture_validation = temporary / 'fixture-validation'
    run([str(ROOT / 'scripts/bootstrap_validation_env.sh')], cwd=ROOT,
        env=dict(os.environ, VALIDATION_VENV=str(fixture_validation)))
    rebind_fixture_coverage(fixture, ['scripts/serve_governance_workbench.py'],
                            fixture_validation / 'bin/python')
    run(['git', 'commit', '-am', 'Disposable activation-failure fixture'], cwd=fixture)
    broken = run(['git', 'rev-parse', 'HEAD'], cwd=fixture)
    origin = temporary / 'origin.git'
    run(['git', 'clone', '--bare', str(fixture), str(origin)])
    run(['git', 'update-server-info'], cwd=origin)

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *unused):
            pass

    handler = functools.partial(QuietHandler, directory=str(temporary))
    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    inventory = temporary / 'inventory.json'
    inventory.write_text(json.dumps({'all': {'children': {'axiom': {'hosts': {'axiom_vm': {
        'ansible_connection': 'local', 'ansible_python_interpreter': '/usr/bin/python3'}}}}}}))
    backups = vm.private_directory(temporary / 'backups')
    counter = 0

    from vm_callbacks.axiom_vm_phases import PHASES

    def apply(action, revision='', **extra):
        nonlocal counter
        counter += 1
        variables = {'vm_action': action, 'vm_revision': revision,
            'vm_deployment_id': f'20261114T0000{counter:02}Z-{counter:012x}',
            'vm_repository_url': f'http://127.0.0.1:{httpd.server_port}/origin.git',
            'vm_controller_backups': str(backups),
            'vm_disposable_test_workers': True,
            'vm_controller_helper': str(ROOT/'scripts/lib/vm_deployment.py'), **extra}
        path = temporary / 'variables.json'
        path.write_text(json.dumps(variables))
        command = [str(Path(sys.executable).parent/'ansible-playbook'), '-i', str(inventory),
                   str(ROOT/'infra/ansible/site.yml'), '--extra-vars', '@'+str(path)]
        environment = dict(os.environ, ANSIBLE_CONFIG=str(ROOT/'infra/ansible/ansible.cfg'),
                           ANSIBLE_LOCAL_TEMP=str(temporary/'ansible-tmp'))
        # In this fixture each rollback targets first, as do the draft imports.
        observe_action(command, environment, temporary / f'{counter:02}-{action}.log',
                       counter, action, revision or first, frozenset(PHASES.values()))

    def receipt():
        return json.loads(run(['sudo', 'cat', '/etc/axiom/deployment.json']))

    def pid():
        return run(['systemctl', 'show', 'axiom-workbench', '-p', 'MainPID', '--value'])

    try:
        apply('install', broken)
        assert subprocess.run(['systemctl','is-active','--quiet','axiom-workbench']).returncode != 0
        enabled = subprocess.run(['systemctl','is-enabled','axiom-workbench'], capture_output=True, text=True)
        assert enabled.stdout.strip() == 'disabled'
        assert not Path('/etc/axiom/deployment.json').exists()
        apply('install', first)
        assert receipt()['current_revision'] == first
        initial_pid = pid()
        initial_backups = len(list(backups.iterdir()))
        apply('install', first)
        assert pid() == initial_pid, 'Idempotent installation restarted the service'
        assert len(list(backups.iterdir())) == initial_backups, 'Idempotent run created unnecessary backup'
        key_hash = run(['sudo', 'sha256sum', '/etc/axiom/workbench.env']).split()[0]
        # Generate a real source review using the installed Workbench and a real registered source.
        create = """import sys;sys.path.insert(0,'scripts');import serve_governance_workbench as w; a=w.Workbench(); s=a.register()['documents'][0]; print(a.source_review({'source_id':s['id']})['draft_id'])"""
        draft_id = run(['sudo', '-u', 'axiom', '/srv/axiom/venvs/'+first+'/bin/python', '-c', create], cwd='/srv/axiom/repository')
        state = Path('/srv/axiom/repository/.local/governance-workbench')
        before = run(['sudo', 'sha256sum', str(state/draft_id/'draft.json')]).split()[0]
        apply('update', second)
        assert receipt()['current_revision'] == second
        assert receipt()['previous_revision'] == first
        assert run(['sudo', 'sha256sum', str(state/draft_id/'draft.json')]).split()[0] == before
        apply('rollback')
        assert receipt()['current_revision'] == first
        apply('update', broken)
        assert receipt()['current_revision'] == first, 'Failed activation changed the accepted receipt'
        assert run(['systemctl', 'is-active', 'axiom-workbench']) == 'active'
        assert run(['sudo', 'sha256sum', str(state/draft_id/'draft.json')]).split()[0] == before
        assert run(['sudo', 'sha256sum', '/etc/axiom/workbench.env']).split()[0] == key_hash
        # Explicit import: a valid source review, unchanged original retained on the controller.
        source = vm.private_directory(temporary / 'local-drafts')
        selected = 'a'*32
        folder = vm.private_directory(source / selected)
        draft = json.loads(run(['sudo', 'cat', str(state/draft_id/'draft.json')]))
        draft['draft_id'] = selected
        (folder/'draft.json').write_text(json.dumps(draft))
        bundle = temporary/'transfer.zip'
        vm.bundle_drafts(source, [selected], bundle)
        apply('import-drafts', vm_import_bundle=str(bundle))
        assert run(['sudo', 'cat', str(state/selected/'draft.json')]) == (folder/'draft.json').read_text()
        apply('import-drafts', vm_import_bundle=str(bundle))
        assert run(['systemctl', 'is-active', 'axiom-workbench']) == 'active'
        # A failed controller-side backup verification must prevent import and
        # recover the service, even though stopping it was already necessary.
        blocked = 'b'*32
        blocked_folder = vm.private_directory(source / blocked)
        draft['draft_id'] = blocked
        (blocked_folder/'draft.json').write_text(json.dumps(draft))
        blocked_bundle = temporary/'blocked-transfer.zip'
        vm.bundle_drafts(source, [blocked], blocked_bundle)
        bad_verifier = temporary/'failed-verifier.py'
        bad_verifier.write_text('import sys,runpy\n'
            'if sys.argv[1] == "verify": raise SystemExit("Synthetic backup-verification failure")\n'
            + 'runpy.run_path('+repr(str(ROOT/'scripts/lib/vm_deployment.py'))+',run_name="__main__")\n')
        apply('import-drafts', vm_import_bundle=str(blocked_bundle),
              vm_controller_helper=str(bad_verifier))
        assert subprocess.run(['sudo','test','-e',str(state/blocked)]).returncode != 0
        assert run(['systemctl','is-active','axiom-workbench']) == 'active'
        for archive in backups.glob('*.zip'):
            vm.verify_archive(archive)
        recovery = temporary/'recovery'
        vm.restore_backup(next(backups.glob('*.zip')), recovery)
        run(['sudo', 'systemctl', 'restart', 'axiom-workbench'])
        # Main helper retries are exercised by activation; after restart wait through its retry loop.
        for attempt in range(12):
            result = subprocess.run(['sudo','/usr/bin/python3','/usr/local/lib/axiom/vm_deployment.py','smoke',
                '--port','8766','--environment','/etc/axiom/workbench.env'], capture_output=True)
            if result.returncode == 0:
                break
            time.sleep(1)
        else:
            raise AssertionError('Restart did not recover authenticated Workbench access')
        listeners = run(['ss', '-ltn'])
        assert '127.0.0.1:8766' in listeners and '0.0.0.0:8766' not in listeners
        assert run(['systemctl','is-enabled','axiom-workbench']) == 'enabled'
        # Exercise the new portable engine on a retained legacy SQLite/raw/batch fixture.
        # All producer identities and publication URLs below are explicitly synthetic.
        run(['sudo','systemctl','stop','axiom-consumer-poll.timer','axiom-consumer-work.timer',
             'axiom-consumer-poll.service','axiom-consumer-work.service'])
        python='/srv/axiom/venvs/'+first+'/bin/python'
        operations='/var/lib/axiom/consumers'
        seed="""import sys,json,pathlib;sys.path.insert(0,'scripts')
from lib.consumer_intake_store import Store,atomic_json
s=Store(sys.argv[1]);s.discover('synthetic/consumer',{'id':42,'run_attempt':1,'status':'completed'})
s.put('synthetic-watermark',{'run_id':42,'attempt':1})
s.db.execute('INSERT INTO batches(id,base,state,manifest,pr,url) VALUES (?,?,?,?,?,?)',
 ('cccccccccccccccccccccccc',sys.argv[2],'open','[]',11,'https://github.com/synthetic/governance/pull/11'));s.db.commit()
p=pathlib.Path(sys.argv[1])/'raw'/'synthetic-retained.bin';p.parent.mkdir(exist_ok=True);p.write_bytes(b'Original synthetic raw bytes')
s.close()
"""
        run(['sudo','-u','axiom-intake',python,'-c',seed,operations,first],cwd='/srv/axiom/repository')
        mapping=temporary/'legacy-mapping.json'
        mapping.write_text(json.dumps({'schema_version':2,'repositories':{'synthetic/consumer':{
            'scm':{'provider':'github','instance':'https://github.com','native_id':'42','path':'synthetic/consumer',
                   'url':'https://github.com/synthetic/consumer'},'ci_provider':'github-actions',
            'ci_instance':'https://github.com','legacy_scope':'workflow-aggregate'}}}))
        mapping_target='/var/lib/axiom/synthetic-portable-mapping.json'
        run(['sudo','install','-o','axiom-intake','-g','axiom-intake','-m','0600',str(mapping),mapping_target])
        migration_parent='/var/lib/axiom/synthetic-migrations'
        run(['sudo','install','-d','-o','axiom-intake','-g','axiom-intake','-m','0700',migration_parent])
        candidate=migration_parent+'/portable-candidate'
        intake='/srv/axiom/repository/scripts/intake_portable_evidence.py'
        run(['sudo','-u','axiom-intake',python,intake,'migrate-legacy','--root',operations,
             '--destination',candidate,'--legacy-mapping',mapping_target])
        run(['sudo','mv',operations,'/var/lib/axiom/consumers-retained-legacy-fixture'])
        run(['sudo','mv',candidate,operations])
        portable=temporary/'portable.json'
        portable.write_text(json.dumps({'schema_version':1,'mode':'paused','registry':'/srv/axiom/repository/config/portable-consumer-profiles.json',
            'credentials_directory':'systemd','request_budget':30,'node_id':'d'*32}))
        run(['sudo','install','-o','root','-g','root','-m','0600',str(portable),'/etc/axiom/portable-consumer-intake.json'])
        apply('update',first,vm_requested_consumer_engine='portable-v1')
        assert receipt()['consumer_engine']=='portable-v1'
        run(['sudo','systemctl','start','axiom-consumer-poll.service','axiom-consumer-work.service'])
        projection=json.loads(run(['sudo','cat','/var/lib/axiom/consumer-view/consumers.json']))
        assert projection['engine']=='portable-v1' and projection['mode']=='paused' and projection['legacy_reconciliation_required']
        assert run(['sudo','cat',operations+'/raw/synthetic-retained.bin'])=='Original synthetic raw bytes'
        check="""import sqlite3,sys,json;c=sqlite3.connect(sys.argv[1]);assert c.execute('PRAGMA user_version').fetchone()[0]==2
assert c.execute('SELECT count(*) FROM jobs').fetchone()[0]==1
assert tuple(c.execute('SELECT id,pr,url FROM batches').fetchone())==('cccccccccccccccccccccccc',11,'https://github.com/synthetic/governance/pull/11')
assert json.loads(c.execute("SELECT value FROM meta WHERE key='synthetic-watermark'").fetchone()[0])=={'run_id':42,'attempt':1}
c.close()
"""
        run(['sudo','-u','axiom-intake',python,'-c',check,operations+'/queue.sqlite3'])
        run(['sudo','systemctl','restart','axiom-workbench'])
        for attempt in range(12):
            result=subprocess.run(['sudo','/usr/bin/python3','/usr/local/lib/axiom/vm_deployment.py','smoke',
                '--port','8766','--environment','/etc/axiom/workbench.env'],capture_output=True)
            if result.returncode==0:break
            time.sleep(1)
        else:raise AssertionError('Portable activation did not retain authenticated Workbench operation')
        preserved_pid=pid()
        apply('rollback')  # old engine cannot open schema2, even on same code revision
        assert receipt()['consumer_engine']=='portable-v1' and pid()==preserved_pid
        assert run(['sudo','sha256sum',str(state/draft_id/'draft.json')]).split()[0]==before
        assert run(['sudo','sha256sum','/etc/axiom/workbench.env']).split()[0]==key_hash
        # Demonstrate the explicit compatible restore instead of forcing a schema downgrade.
        run(['sudo','systemctl','stop','axiom-consumer-poll.timer','axiom-consumer-work.timer',
             'axiom-consumer-poll.service','axiom-consumer-work.service'])
        portable_backup=migration_parent+'/v2-restore-backup'
        run(['sudo','-u','axiom-intake',python,intake,'backup','--root',operations,'--destination',portable_backup])
        restored=migration_parent+'/restored-legacy'
        run(['sudo','-u','axiom-intake',python,intake,'restore-legacy','--root',restored,'--destination',portable_backup])
        run(['sudo','mv',operations,'/var/lib/axiom/consumers-retained-v2-fixture'])
        run(['sudo','mv',restored,operations])
        apply('update',first,vm_requested_consumer_engine='legacy')
        assert receipt()['consumer_engine']=='legacy'
        assert run(['sudo','cat',operations+'/raw/synthetic-retained.bin'])=='Original synthetic raw bytes'
        assert run(['sudo','sha256sum',str(state/draft_id/'draft.json')]).split()[0]==before
        run(['sudo','rm','/etc/axiom/portable-consumer-intake.json'])  # synthetic fixture only, after legacy restore
        assert run(['systemctl','is-active','axiom-workbench'])=='active'
        print('PASS: install, idempotence, update, rollback, failed activation recovery, draft preservation, import/collision, blocked backup recovery, backup restore, restart and loopback boundary', flush=True)
        print('PASS: portable schema2 migration, retained legacy bytes/IDs/batches, explicit engine activation, restart, schema-aware backup, incompatible downgrade halt and compatible legacy restore',flush=True)
    finally:
        httpd.shutdown()


if __name__ == '__main__':
    main()
