"""Destructive native installer qualification: explicit disposable Linux guest only.

Run with the pinned runtime interpreter, and pass the separate pinned Ansible
executable. Never use on a workstation or an existing AXIOM target. Test keys
remain in a private work directory; they are not publisher/production keys.
An explicitly supplied candidate is independently verified and installed as-is;
its archive and trust inputs are never rebuilt, resigned or changed.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import ssl
import stat
import struct
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'services/control-center-api'),
                str(ROOT/'services/control-center-api/tests')]


def checked_job(response, expected_status):
    """Report only the status or envelope failure, never a response body or bearer."""
    if response.status_code != expected_status:
        raise AssertionError(f'native_job_expected_{expected_status}_got_{response.status_code}')
    try:
        body = response.json()
    except ValueError:
        raise AssertionError('native_job_invalid_json') from None
    job = body.get('job') if isinstance(body, dict) else None
    if not isinstance(job, dict) or not isinstance(job.get('id'), str) or not job['id']:
        raise AssertionError('native_job_invalid_response')
    return job


def wait_for_restart(client, path, transport_error):
    for _ in range(60):
        try:
            if client.get(path+'/health').status_code == 200:
                return
        except transport_error:
            pass
        time.sleep(1)
    raise AssertionError('native_restart_health_timeout')


def check_restarted_job(client, signing, origin, path, identifier, idempotency_key,
                        payload, evidence_path, expected_evidence):
    # Reapplying and staging the package can outlast the first access token.
    # Preserve the principal and operation identity across the service restart.
    headers = {'Authorization': 'Bearer '+signing.token(issuer=origin)}
    job = checked_job(client.get(path+'/jobs/'+identifier, headers=headers), 200)
    assert job['id'] == identifier and job.get('state') == 'succeeded', 'native_job_not_restored'
    repeated = client.post(path+'/jobs', headers={**headers, 'Idempotency-Key': idempotency_key}, json=payload)
    assert checked_job(repeated, 202)['id'] == identifier, 'native_job_identity_changed'
    evidence = client.get(evidence_path, headers=headers)
    assert evidence.status_code == 200, f'native_evidence_status_{evidence.status_code}'
    assert evidence.json() == expected_evidence, 'native_evidence_changed'


def credential_acls(uid, gid):
    """Linux POSIX ACL xattr v2. Each case has identical 0440 mode bits."""
    undefined = 0xffffffff
    def acl(*, extra_user=0, owning_group=0, named_group=False):
        entries = [(1, 4, undefined), (2, 4, uid)]
        if extra_user:
            entries.append((2, extra_user, uid + 1))
        entries.append((4, owning_group, undefined))
        if named_group:
            entries.append((8, 4, gid + 1))
        entries.extend([(16, 4, undefined), (32, 0, undefined)])
        return struct.pack('<I', 2) + b''.join(struct.pack('<HHI', *entry) for entry in entries)
    return {'reader': acl(), 'masked-user': acl(extra_user=2), 'extra-user': acl(extra_user=4),
            'owning-group': acl(owning_group=4), 'named-group': acl(named_group=True)}


def require_installed_acl(installed, account):
    import pwd
    user = pwd.getpwnam(account)
    if user.pw_uid <= 0 or user.pw_gid <= 0:
        raise ValueError('unprivileged_acl_reader_required')
    digest = hashlib.sha256((ROOT/'scripts/lib/axiom_runtime/permissions.py').read_bytes()).hexdigest()
    fixtures = credential_acls(user.pw_uid, user.pw_gid)
    with tempfile.TemporaryDirectory(prefix='axiom-synthetic-acl-', dir='/var/tmp') as temporary:
        directory = Path(temporary)
        os.chown(directory, 0, user.pw_gid)
        directory.chmod(0o710)
        for name, acl in fixtures.items():
            path = directory/name
            path.write_bytes(b'SYNTHETIC private configuration')
            os.setxattr(path, 'system.posix_acl_access', acl)
            info = path.stat()
            if (info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o440
                    or os.getxattr(path, 'system.posix_acl_access') != acl):
                raise ValueError('kernel_acl_fixture_mismatch')
        # Send only the probe on stdin. The runner checkout can be private.
        result = subprocess.run(['runuser', '-u', account, '--', '/usr/bin/python3', '-I', '-B', '-S',
                                 '-', str(installed), temporary, str(user.pw_uid), digest],
                                input=Path(__file__).with_name('installed_acl.py').read_bytes(),
                                cwd='/', capture_output=True, timeout=30, check=True)
        expected = {'reader_sha256': digest, 'cases': list(fixtures), 'passed': True}
        if result.stdout != (json.dumps(expected) + '\n').encode():
            raise ValueError('installed_acl_proof_incomplete')
        return expected


def require_security_probe_refusal(log: Path, reason: str) -> None:
    """Require the real probe's diagnostic, not matching assertion source text."""
    import re
    task = None
    for line in log.read_text(errors='replace').splitlines():
        match = re.match(r'TASK \[([^]]+)\]', line)
        if match:
            task = match[1]
        if 'FAILED!' not in line or task != 'Execute required security controls in a real transient service':
            continue
        details = json.loads(line.split('=>', 1)[1])
        if (type(details.get('rc')) is int and details['rc'] != 0
                and 'AssertionError: '+reason in str(details.get('stderr', ''))):
            return
    raise AssertionError('expected_systemd_security_probe_refusal_missing')


def require_task_refusal(log: Path, expected: str) -> None:
    """Secret TLS diagnostics stay private; require the exact failing boundary."""
    import re
    task = None
    lines = log.read_text(errors='replace').splitlines()
    for index, line in enumerate(lines):
        match = re.match(r'TASK \[([^]]+)\]', line)
        if match:
            task = match[1]
        failed = re.match(r'^(?:fatal: \[[^\]\r\n]+\]: FAILED!|failed: \[[^\]\r\n]+\] \(item=[^\r\n]*\)) =>\s*(.*)$', line)
        if failed and task == expected:
            # The pinned Ansible callback emits assertion objects across lines.
            # Decode one complete object, without accepting source text, later
            # task output or malformed data as proof of the required refusal.
            following = []
            for continuation in lines[index+1:]:
                if re.match(r'TASK \[', continuation):
                    break
                following.append(continuation)
            raw = (failed[1]+'\n'+'\n'.join(following)).lstrip()
            try:
                details, _ = json.JSONDecoder().raw_decode(raw)
            except json.JSONDecodeError:
                continue
            if line.startswith('failed:') and (type(details) is not dict
                    or details.get('ansible_loop_var') != 'item' or 'item' not in details):
                continue
            if (type(details) is dict and (details.get('censored') or details.get('evaluated_to') is False
                    or (type(details.get('rc')) is int and details['rc'] != 0))):
                return
    raise AssertionError('expected_tls_boundary_refusal_missing')


def require_loaded_credentials(unit: str, expected: dict[str, str]) -> list[str]:
    """Check effective manager bindings, never systemctl's unprintable text.

    Query only this unit's credential properties. SetCredential values may be
    secret: raw D-Bus responses and subprocess errors must never be projected.
    Delivery/readability and actual TLS remain separate runtime checks below.
    """
    import xml.etree.ElementTree as ET
    reason = 'systemd_credential_bindings_invalid'

    def query(*args):
        try:
            raw = subprocess.check_output(['busctl', '--system', '--json=short', *args],
                stderr=subprocess.DEVNULL, timeout=10)
            if len(raw) > 2 * 1024 * 1024:
                raise ValueError()
            value = json.loads(raw)
            if type(value) is not dict or set(value) != {'type', 'data'} or type(value['data']) is not list:
                raise ValueError()
            return value
        except (OSError, ValueError, subprocess.SubprocessError):
            raise AssertionError(reason) from None

    if (type(unit) is not str or not unit.endswith('.service') or unit.startswith('-')
            or type(expected) is not dict or any(type(k) is not str or not k or type(v) is not str
                or not v.startswith('/') or '\0' in k+v for k, v in expected.items())):
        raise AssertionError(reason)
    address = query('call', 'org.freedesktop.systemd1', '/org/freedesktop/systemd1',
        'org.freedesktop.systemd1.Manager', 'GetUnit', 's', unit)
    if (address['type'] != 'o' or len(address['data']) != 1 or type(address['data'][0]) is not str
            or not address['data'][0].startswith('/org/freedesktop/systemd1/unit/')):
        raise AssertionError(reason)
    path = address['data'][0]
    schema = query('call', 'org.freedesktop.systemd1', path,
        'org.freedesktop.DBus.Introspectable', 'Introspect')
    if schema['type'] != 's' or len(schema['data']) != 1 or type(schema['data'][0]) is not str:
        raise AssertionError(reason)
    try:
        interfaces = [node for node in ET.fromstring(schema['data'][0]).findall('interface')
            if node.get('name') == 'org.freedesktop.systemd1.Service']
        if len(interfaces) != 1:
            raise ValueError()
        properties = {}
        for node in interfaces[0].findall('property'):
            name = node.get('name')
            if name in properties:
                raise ValueError()
            properties[name] = node.get('type')
    except (ET.ParseError, ValueError):
        raise AssertionError(reason) from None
    required = {'LoadCredential': 'a(ss)', 'LoadCredentialEncrypted': 'a(ss)',
        'SetCredential': 'a(say)', 'SetCredentialEncrypted': 'a(say)', 'ImportCredential': 'as'}
    # ImportCredentialEx is absent in systemd 255, present in 259. Absence is
    # established by introspection; a failed property query is never ignored.
    if 'ImportCredentialEx' in properties:
        required['ImportCredentialEx'] = 'a(ss)'
    loaded = None
    for name, signature in required.items():
        if properties.get(name) != signature:
            raise AssertionError(reason)
        value = query('get-property', 'org.freedesktop.systemd1', path,
            'org.freedesktop.systemd1.Service', name)
        if value['type'] != signature:
            raise AssertionError(reason)
        if name != 'LoadCredential':
            if value['data']:
                raise AssertionError(reason)
            continue
        loaded = {}
        for row in value['data']:
            if (type(row) is not list or len(row) != 2 or any(type(v) is not str for v in row)
                    or not row[0] or not row[1].startswith('/') or '\0' in row[0]+row[1]
                    or row[0] in loaded):
                raise AssertionError(reason)
            loaded[row[0]] = row[1]
    if loaded != expected:
        raise AssertionError(reason)
    return sorted(loaded)


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disposable-machine-id', required=True)
    parser.add_argument('--expected-ubuntu-version', required=True, choices=('24.04', '26.04'))
    parser.add_argument('--expected-architecture', required=True, choices=('x86_64', 'aarch64'))
    parser.add_argument('--ansible-playbook', required=True, type=Path)
    parser.add_argument('--web-dist', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--candidate-archive', type=Path)
    parser.add_argument('--candidate-archive-sha512')
    parser.add_argument('--candidate-trust-registry', type=Path)
    args = parser.parse_args(argv)
    supplied = (args.candidate_archive, args.candidate_archive_sha512, args.candidate_trust_registry)
    if any(value is not None for value in supplied):
        if not all(value is not None for value in supplied):
            parser.error('candidate archive, SHA512 and independent trust registry are required together')
        if not re.fullmatch('[a-f0-9]{128}', args.candidate_archive_sha512):
            parser.error('candidate archive SHA512 must be 128 lowercase hexadecimal characters')
    return args


def input_fingerprint(path: Path) -> dict:
    """Observe an unchanged regular input without following a final link or FIFO."""
    from lib.axiom_runtime.packaging import MAX_TOTAL_BYTES
    if not path.is_absolute():
        raise ValueError('native_candidate_absolute_input_required')
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, 'rb') as stream:
            before = os.fstat(stream.fileno())
            if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                    or before.st_size > MAX_TOTAL_BYTES):
                raise ValueError('native_candidate_regular_bounded_input_required')
            digest = hashlib.sha512()
            size = 0
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > MAX_TOTAL_BYTES:
                    raise ValueError('native_candidate_regular_bounded_input_required')
                digest.update(block)
            after = os.fstat(stream.fileno())
        identity = lambda info: (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
                                info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        if identity(before) != identity(after) or identity(after) != identity(path.lstat()):
            raise ValueError('native_candidate_input_changed')
        return {'sha512': digest.hexdigest(), 'identity': identity(after)}
    except OSError:
        raise ValueError('native_candidate_regular_input_required') from None


def require_inputs_unchanged(inputs: dict) -> None:
    for path, before in inputs.items():
        if input_fingerprint(Path(path)) != before:
            raise ValueError('native_candidate_input_changed')


def source_git(root: Path, *args) -> bytes:
    return subprocess.check_output(['git', '-c', 'safe.directory='+str(root), '-C', str(root), *args],
                                   timeout=30, env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0'})


def clean_source(root: Path) -> tuple[str, str]:
    if source_git(root, 'status', '--porcelain', '--untracked-files=no'):
        raise ValueError('native_candidate_clean_tracked_source_required')
    return (source_git(root, 'rev-parse', 'HEAD').decode().strip(),
            source_git(root, 'rev-parse', 'HEAD^{tree}').decode().strip())


def admit_native_archive(source: Path, archive: Path, expected_sha512: str,
                         registry_path: Path, web_dist: Path):
    """Join verified package bytes to exact clean Git source and independent web build."""
    from lib.axiom_runtime import packaging
    if not re.fullmatch('[a-f0-9]{128}', expected_sha512):
        raise ValueError('native_candidate_sha512_required')
    identity = clean_source(source)
    inputs = {str(path): input_fingerprint(path) for path in (archive, registry_path)}
    if inputs[str(archive)]['sha512'] != expected_sha512:
        raise ValueError('native_candidate_archive_digest_mismatch')
    registry = packaging.load_trust_registry(registry_path)
    # Include independently configured public anchors in the preservation receipt.
    for key in json.loads(registry_path.read_text())['keys']:
        path = Path(key['public_key_path'])
        inputs[str(path)] = input_fingerprint(path)
    opened, manifest, _, package = packaging._verified_archive(archive, registry)
    try:
        if package['archive_sha512'] != expected_sha512 or package['source']['revision'] != identity[0]:
            raise ValueError('native_candidate_exact_revision_required')
        files = {}
        for row in source_git(source, 'ls-tree', '-rz', '--full-tree', identity[0]).split(b'\0'):
            if row:
                meta, name = row.split(b'\t', 1)
                mode, kind, oid = meta.decode().split()
                files[name.decode()] = (int(mode, 8), kind, oid)
        compatibility = source / packaging.COMPATIBILITY_REGISTRY
        admitted = packaging._release_policy(compatibility.read_bytes() if compatibility.exists() else None)
        selected = {name for name in files if packaging._default_selected(name)
                    and (not name.startswith('releases/') or packaging._release_root(name, admitted))}
        # Derive required review fixtures from commands in Git, independently
        # of the signed manifest. Unrelated fixtures remain outside the package.
        for command, fixtures in packaging.DOCUMENT_REVIEW_INPUTS.items():
            if command in selected:
                for name in fixtures:
                    if name not in files or files[name][:2] != (0o100644, 'blob'):
                        raise ValueError('native_candidate_document_review_input_invalid')
                    selected.add(name)
        actual = {item['path']: item for item in manifest['files']}
        if {name for name in actual if not name.startswith('web/')} != selected:
            raise ValueError('native_candidate_complete_source_set_required')
        for name in selected:
            item = actual[name]
            raw = opened.extractfile('payload/'+name).read()
            mode, kind, oid = files[name]
            algorithm = 'sha1' if len(oid) == 40 else 'sha256'
            blob = hashlib.new(algorithm, b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
            current, _ = packaging._read_source(source, name, tracked_mode=mode & 0o777)
            if kind != 'blob' or mode & 0o777 != item['mode'] or blob != oid or current != raw:
                raise ValueError('native_candidate_exact_git_content_required')
        if not web_dist.is_absolute() or web_dist.is_symlink() or not (web_dist/'index.html').is_file():
            raise ValueError('native_candidate_independent_web_build_required')
        web = {}
        for path in web_dist.rglob('*'):
            if path.is_symlink():
                raise ValueError('native_candidate_web_link_refused')
            if path.is_file():
                name = path.relative_to(web_dist).as_posix()
                raw, mode = packaging._read_source(web_dist, name)
                web['web/'+name] = (raw, mode)
        if package['web_root'] != 'web' or {name for name in actual if name.startswith('web/')} != set(web):
            raise ValueError('native_candidate_exact_web_set_required')
        for name, (raw, mode) in web.items():
            if (actual[name]['sha512'] != hashlib.sha512(raw).hexdigest()
                    or actual[name]['mode'] != mode):
                raise ValueError('native_candidate_exact_web_content_required')
        if clean_source(source) != identity:
            raise ValueError('native_candidate_source_changed')
        require_inputs_unchanged(inputs)
        package['qualified_source_tree'] = identity[1]
        return package, registry, inputs
    finally:
        opened.close()


def select_native_archive(args, work: Path, source: Path):
    from lib.axiom_runtime.crypto import CryptographySigner
    from lib.axiom_runtime.packaging import build_package, load_trust_registry
    if args.candidate_archive is not None:
        archive, registry_path = args.candidate_archive, args.candidate_trust_registry
        digest = args.candidate_archive_sha512
    else:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey
        material = MLDSA65PrivateKey.generate()
        private, public = work/'publisher-TEST.private.pem', work/'publisher-TEST.public.pem'
        private.write_bytes(material.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                  serialization.NoEncryption())); private.chmod(0o600)
        public.write_bytes(material.public_key().public_bytes(serialization.Encoding.PEM,
                                                             serialization.PublicFormat.SubjectPublicKeyInfo))
        registry_path = work/'trust.json'
        registry_path.write_text(json.dumps({'schema_version': 1, 'keys': [{'key_id': 'native-TEST-only',
            'public_key_path': str(public), 'public_key_sha512': hashlib.sha512(public.read_bytes()).hexdigest(),
            'not_before': '2020-01-01T00:00:00Z', 'not_after': '2100-01-01T00:00:00Z', 'revoked': False}]}))
        registry = load_trust_registry(registry_path)
        archive = work/'candidate.tar.gz'
        built = build_package(source, archive, signer=CryptographySigner(registry),
            key_id='native-TEST-only', private_key_path=private, web_dist=args.web_dist)
        digest = built['archive_sha512']
    package, registry, inputs = admit_native_archive(source, archive, digest, registry_path, args.web_dist)
    return archive, registry_path, registry, package, inputs


def main():
    args = arguments()
    assert platform.system() == 'Linux' and os.geteuid() == 0, 'disposable_root_linux_required'
    assert Path('/proc/1/exe').resolve().name == 'systemd', 'real_systemd_required'
    machine_id = Path('/etc/machine-id').read_text().strip()
    assert machine_id and args.disposable_machine_id == machine_id, 'explicit_machine_identity_required'
    os_release = platform.freedesktop_os_release()
    assert os_release.get('ID') == 'ubuntu', 'ubuntu_guest_required'
    assert os_release.get('VERSION_ID') == args.expected_ubuntu_version, 'expected_ubuntu_version_required'
    assert platform.machine() == args.expected_architecture, 'expected_architecture_required'
    assert args.ansible_playbook.is_absolute() and args.ansible_playbook.is_file()
    assert args.web_dist.is_absolute() and (args.web_dist/'index.html').is_file()
    assert not args.output.exists(), 'new_evidence_output_required'
    for parent in (Path('/opt'), Path('/etc'), Path('/var/lib'), Path('/etc/systemd/system')):
        assert all(p.name.startswith('axiom-v21-test-') for p in parent.glob('axiom*')), 'existing_axiom_target_refused'

    # A unique test namespace never reuses or stops existing service units.
    prefix = 'axiom-v21-test-' + uuid.uuid4().hex[:8]
    work = Path(tempfile.mkdtemp(prefix=prefix+'-', dir='/var/tmp'))
    work.chmod(0o700)
    base, state, config_dir = Path('/opt')/prefix, Path('/var/lib')/prefix, Path('/etc')/prefix
    db_name = prefix.replace('-', '_')
    for path in (base, state, config_dir):
        assert not path.exists() and not path.is_symlink(), 'fresh_namespace_required'
    assert not list(Path('/etc/systemd/system').glob(prefix+'*'))
    import socket
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 18768))
    # Root on a hosted VM reads the runner-owned checkout through one explicit
    # per-test Git trust entry; never change global host settings or use '*'.
    git_config = work/'gitconfig'
    git_config.write_text('[safe]\n\tdirectory = '+str(ROOT)+'\n')
    os.environ['GIT_CONFIG_GLOBAL'] = str(git_config)
    record = {'machine_id': machine_id, 'platform': platform.platform(), 'architecture': platform.machine(),
              'ubuntu_version': os_release['VERSION_ID'], 'controller_python': platform.python_version(),
              'expected_profile': {'ubuntu_version': args.expected_ubuntu_version,
                                   'architecture': args.expected_architecture},
              'namespace': prefix, 'work_root': str(work),
              'test_only_signer': True if args.candidate_archive is None else None,
              'package_mode': 'synthetic_build' if args.candidate_archive is None else 'supplied_candidate',
              'source_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'source_delta': subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True),
              'source_bindings': {name: hashlib.sha512((ROOT/name).read_bytes()).hexdigest() for name in (
                  'infra/ansible/runtime.yml', 'infra/ansible/templates/runtime.service.j2',
                  'scripts/lib/axiom_runtime/bootstrap.py',
                  'scripts/lib/axiom_runtime/native_tls.py', 'scripts/axiom_runtime.py',
                  'services/control-center-api/axiom_control_center/runtime_auth.py',
                  'services/control-center-api/tests/test_runtime_jwks_tls.py', 'tests/native_linux/qualify.py')},
              'checks': {}, 'initial_failed_units': subprocess.getoutput('systemctl --failed --no-legend --plain')}
    args.output.parent.mkdir(parents=True, exist_ok=True)

    def save():
        args.output.write_text(json.dumps(record, indent=2)+'\n')
        args.output.chmod(0o600)

    def run(argv, name, *, success=True, **kwargs):
        with (work/(name+'.log')).open('wb') as log:
            result = subprocess.run([str(x) for x in argv], cwd=ROOT, stdout=log,
                                    stderr=subprocess.STDOUT, timeout=1200, **kwargs)
        record['checks'][name] = {'exit_code': result.returncode, 'log': str(work/(name+'.log'))}
        save()
        if success and result.returncode:
            # Emit fixed-field diagnostics, never raw Ansible output/configuration.
            # Task names must be literal names from this checked-in playbook.
            import re
            source=(ROOT/'infra/ansible/runtime.yml').read_text()
            known={line.split('name: ',1)[1].strip() for line in source.splitlines() if 'name: ' in line and '{{' not in line}
            task=None
            failures=[]
            for line in (work/(name+'.log')).read_text(errors='replace').splitlines():
                match=re.match(r'TASK \[([^]]+)\]',line)
                if match:
                    task=match[1] if match[1] in known else None
                if 'FAILED!' in line and task:
                    try:
                        details=json.loads(line.split('=>',1)[1])
                    except (ValueError,IndexError):
                        details={}
                    rc=details.get('rc')
                    hidden=bool(details.get('_ansible_no_log') or details.get('censored'))
                    # The command may contain every assertion's source text;
                    # classify only actual diagnostics, never the command itself.
                    diagnostic='' if hidden else str(details.get('stderr',''))+'\n'+str(details.get('msg',''))
                    codes=[code for code in ('systemd_credentials_unavailable','no_new_privileges_not_enforced',
                        'private_tmp_not_enforced','protect_system_not_enforced','insufficient_capacity',
                        'PermissionError','ModuleNotFoundError','AssertionError') if code in diagnostic]
                    http_status=details.get('status')
                    if hidden or type(http_status) is not int or http_status not in {-1,*range(100,600)}:
                        http_status=None
                    health_json_ok=(not hidden and type(details.get('json')) is dict and
                                    details['json'].get('status')=='ok')
                    failures.append({'task':task,'rc':rc if type(rc) is int else None,
                                     'private_details':hidden,'known_codes':codes,
                                     'http_status':http_status,'health_json_ok':health_json_ok})
            print(json.dumps({'check':name,'exit_code':result.returncode,'failed_tasks':failures}),flush=True)
        if success:
            assert result.returncode == 0, f'{name}_failed: {work/(name+".log")}'
        elif success is False:
            assert result.returncode != 0, f'{name}_unexpectedly_accepted'
        return result

    from lib.axiom_runtime.contracts import repository_identity
    from lib.axiom_runtime.packaging import verify_installed
    from test_runtime_api import SigningFixture, AUDIENCE
    from test_runtime_jwks_tls import jwks_server, make_tls
    import httpx

    archive, registry_path, registry, package, package_inputs = select_native_archive(args, work, ROOT)
    record.update(release_id=package['release_id'], archive_sha512=package['archive_sha512'],
                  qualified_source_tree=package['qualified_source_tree'], signature_verified=True,
                  package_inputs_before=package_inputs)
    inventory = work/'inventory.ini'
    inventory.write_text('[axiom]\nlocalhost ansible_connection=local ansible_python_interpreter=/usr/bin/python3\n')
    variables = {'axiom_v2_archive': str(archive), 'axiom_v2_archive_sha512': package['archive_sha512'],
        'axiom_v2_trust_registry': str(registry_path), 'axiom_v2_controller_python': sys.executable,
        'axiom_v2_runtime_config': str(work/'runtime.json'), 'axiom_v2_base': str(base),
        'axiom_v2_state': str(state), 'axiom_v2_user': prefix, 'axiom_v2_unit_prefix': prefix,
        'axiom_v2_config_dir': str(config_dir), 'axiom_v2_database_name': db_name, 'axiom_v2_port': 18768}
    vars_path = work/'deployment.json'

    def play(name, extra=None, *, success=True, check=False, omit_tls=False):
        require_inputs_unchanged(package_inputs)
        selected = {**variables, **(extra or {})}
        if omit_tls:
            for key in ('axiom_v2_tls_certificate', 'axiom_v2_tls_private_key', 'axiom_v2_tls_ca_certificate'):
                selected.pop(key, None)
        vars_path.write_text(json.dumps(selected)); vars_path.chmod(0o600)
        argv = [args.ansible_playbook, '-i', inventory, ROOT/'infra/ansible/runtime.yml', '-e', '@'+str(vars_path)]
        if check:
            argv.append('--check')
        return run(argv, name, success=success, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1',
            'ANSIBLE_NOCOLOR': '1', 'ANSIBLE_LOCAL_TEMP': str(work/'ansible-local')})

    units = [prefix+'-'+kind+'.service' for kind in ('api', 'worker')]
    signing = SigningFixture()
    save()
    try:
        with jwks_server(work, signing) as (origin, ca, visits):
            variables.update(axiom_v2_tls_certificate=str(work/'server.pem'),
                             axiom_v2_tls_private_key=str(work/'server-key.pem'),
                             axiom_v2_tls_ca_certificate=str(ca))
            trust_dir = Path('/etc')/(prefix+'-trust')
            trust_dir.mkdir(mode=0o755)
            selected_ca = trust_dir/'ca.pem'
            shutil.copyfile(ca, selected_ca); selected_ca.chmod(0o644)
            repo = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '42', 'path': 'test/project'}
            repo_id = repository_identity(repo)[0]
            config = {'state_root': str(state), 'database': {'driver': 'postgresql',
                'dsn': f'postgresql:///{db_name}?host=/var/run/postgresql'},
                'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(), 'repositories': [repo],
                'web_root': 'web', 'oidc': {'issuer': origin, 'audience': AUDIENCE, 'jwks_url': origin+'/jwks',
                    'ca_file': str(selected_ca), 'grants': {'alice': {repo_id: ['operator']},
                                                          'reader': {repo_id: ['viewer']}}}}
            private_config = work/'runtime.json'
            private_config.write_text(json.dumps(config)); private_config.chmod(0o600)
            play('signed-preflight', check=True)
            assert not base.exists() and not state.exists() and not config_dir.exists()
            # A different selected archive digest must be rejected before apt or activation.
            play('wrong-archive-digest', {'axiom_v2_archive_sha512': '0'*128}, success=False)
            assert not base.exists()
            alternative = work/'SYNTHETIC-rotation'
            alternative.mkdir(mode=0o700)
            rotated_ca, rotated_cert, rotated_key = make_tls(alternative)
            play('mismatched-tls-key', {'axiom_v2_tls_private_key': str(rotated_key)}, success=False, check=True)
            require_task_refusal(work/'mismatched-tls-key.log', 'Validate operator TLS material with the trusted controller')
            key_path = work/'server-key.pem'
            key_path.chmod(0o644)
            try:
                play('public-tls-key', success=False, check=True)
                require_task_refusal(work/'public-tls-key.log', 'Validate operator TLS material with the trusted controller')
            finally:
                key_path.chmod(0o600)
            os.chown(key_path,65534,65534)
            try:
                play('foreign-owned-tls-key',success=False,check=True)
                require_task_refusal(work/'foreign-owned-tls-key.log','Validate operator TLS material with the trusted controller')
            finally:
                os.chown(key_path,0,0)
            assert not any(path.exists() for path in (base, state, config_dir))
            # Weaken only this fresh transient probe, never host-wide defaults or
            # another installation. Require each actual assertion to refuse before
            # package publication, account/database creation or API activation.
            drop_dir = Path('/run/systemd/system')/(prefix+'-preflight.service.d')
            assert not drop_dir.exists() and not drop_dir.is_symlink()
            drop_dir.mkdir(mode=0o755)
            drop_file = drop_dir/'99-axiom-TEST-only.conf'
            try:
                for setting, reason in (
                    ('LoadCredential=', 'systemd_credentials_unavailable'),
                    ('NoNewPrivileges=false', 'no_new_privileges_not_enforced'),
                    ('PrivateTmp=false', 'private_tmp_not_enforced'),
                    ('ProtectSystem=false', 'protect_system_not_enforced'),
                ):
                    drop_file.write_text('[Service]\n'+setting+'\n')
                    name = 'refuse-drop-in-'+setting.split('=', 1)[0].lower()
                    run(['systemctl', 'daemon-reload'], name+'-reload')
                    play(name, success=False)
                    require_security_probe_refusal(work/(name+'.log'), reason)
                    assert not any(path.exists() for path in (base, state, config_dir))
                    assert not any((Path('/etc/systemd/system')/unit).exists() for unit in units)
                    record['checks'][name]['expected_reason'] = reason
                    record['checks'][name]['refused_before_installation'] = True
                    save()
            finally:
                drop_file.unlink(missing_ok=True)
                drop_dir.rmdir()
                run(['systemctl', 'daemon-reload'], 'remove-test-drop-in')
            assert not drop_dir.exists()
            # An owned fixture symlink must refuse before any installation writes,
            # without chmod/copy through the link into its preserved target.
            sentinel_dir=work/'SYNTHETIC-transport-sentinel';sentinel_dir.mkdir(mode=0o755);sentinel_dir.chmod(0o755)
            sentinel=sentinel_dir/'preserved';sentinel.write_bytes(b'SYNTHETIC preserved transport target')
            config_dir.mkdir(mode=0o700)
            linked=config_dir/'transport';linked.symlink_to(sentinel_dir,target_is_directory=True)
            try:
                play('unsafe-tls-parent',success=False)
                require_task_refusal(work/'unsafe-tls-parent.log','Require a private root-owned TLS credential parent')
                assert sentinel.read_bytes()==b'SYNTHETIC preserved transport target'
                assert sentinel_dir.stat().st_mode & 0o777==0o755
                assert not base.exists() and not state.exists()
            finally:
                linked.unlink();config_dir.rmdir()
            play('install')
            installed = base/'releases'/package['release_id']
            verify_installed(installed, registry, expected_release_id=package['release_id'])
            assert (base/'current').resolve() == installed
            assert (base/'current-env').resolve() == base/'environments'/package['release_id']
            assert (config_dir/'runtime.json').stat().st_mode & 0o777 == 0o600
            assert (config_dir/'runtime.json').stat().st_uid == 0
            run(['runuser', '-u', prefix, '--', 'test', '!', '-r', config_dir/'runtime.json'], 'private-config-boundary')
            record['checks']['installed-private-configuration-acl'] = require_installed_acl(installed, prefix)
            save()
            run(['systemctl', 'is-active', *units], 'services-active')
            properties = subprocess.check_output(['systemctl', 'show', units[0], '-p', 'User', '-p', 'ProtectSystem',
                '-p', 'ProtectHome', '-p', 'PrivateTmp', '-p', 'NoNewPrivileges'], text=True)
            assert 'User='+prefix in properties and 'ProtectSystem=strict' in properties
            assert 'ProtectHome=yes' in properties and 'PrivateTmp=yes' in properties and 'NoNewPrivileges=yes' in properties
            record['service_properties'] = properties
            transport = config_dir/'transport'
            bundles = list(transport.iterdir())
            assert len(bundles) == 1 and bundles[0].is_dir()
            active_bundle = bundles[0]
            record['credential_ids'] = {
                'api': require_loaded_credentials(units[0], {'runtime.json': str(config_dir/'runtime.json'),
                    'server-private-key.pem': str(active_bundle/'server-private-key.pem'),
                    'server-certificate.pem': str(active_bundle/'server-certificate.pem')}),
                'worker': require_loaded_credentials(units[1], {'runtime.json': str(config_dir/'runtime.json')})}
            run(['runuser', '-u', prefix, '--', 'test', '!', '-r', active_bundle/'server-private-key.pem'],
                'private-tls-key-boundary')
            context = ssl.create_default_context(cafile=ca)
            context.minimum_version = ssl.TLSVersion.TLSv1_3
            with socket.create_connection(('127.0.0.1',18768), timeout=5) as raw:
                with context.wrap_socket(raw, server_hostname='localhost') as secured:
                    assert secured.version() == 'TLSv1.3'
            for url in ('http://127.0.0.1:18768', 'https://localhost:18768'):
                try:
                    httpx.get(url+'/api/runtime/v1/health', trust_env=False, timeout=5)
                except httpx.HTTPError:
                    pass
                else:
                    raise AssertionError('plaintext_or_untrusted_tls_accepted')
            old = ssl.create_default_context(cafile=ca)
            old.minimum_version = ssl.TLSVersion.TLSv1_2
            old.maximum_version = ssl.TLSVersion.TLSv1_2
            with socket.create_connection(('127.0.0.1',18768), timeout=5) as raw:
                try:
                    old.wrap_socket(raw, server_hostname='localhost')
                except ssl.SSLError:
                    pass
                else:
                    raise AssertionError('tls12_accepted')
            record['checks']['native-https-tls13-and-refusals'] = {'passed': True, 'synthetic_ca': True}
            client = httpx.Client(base_url='https://localhost:18768', verify=context, trust_env=False, timeout=15)
            token = signing.token(issuer=origin)
            headers = {'Authorization': 'Bearer '+token}
            path = '/api/runtime/v1'
            assert client.get('/').status_code == 200
            assert client.get(path+'/repositories').status_code == 401
            assert client.get(path+'/repositories', headers=headers).status_code == 200
            payload = {'kind': 'intake_evidence', 'repository_id': repo_id, 'payload': {
                'content_base64': base64.b64encode(b'native systemd authenticated evidence').decode(),
                'metadata': {'revision': record['source_revision'], 'run_id': 'native-test'}}}
            reader = {'Authorization': 'Bearer '+signing.token(subject='reader', issuer=origin), 'Idempotency-Key': 'reader'}
            assert client.post(path+'/jobs', headers=reader, json=payload).status_code == 403
            submit_headers = {**headers, 'Idempotency-Key': 'native-systemd-roundtrip'}
            response = client.post(path+'/jobs', headers=submit_headers, json=payload)
            identifier = checked_job(response, 202)['id']
            for _ in range(90):
                job = checked_job(client.get(path+'/jobs/'+identifier, headers=headers), 200)
                assert job['id'] == identifier, 'native_job_identity_changed'
                if job['state'] in ('succeeded', 'failed', 'cancelled'):
                    break
                time.sleep(1)
            assert job['state'] == 'succeeded', job
            assert job['result']['verification']['provenance'] == 'unverified'
            record['authenticated_job'] = job
            result_id = job['result']['id']
            evidence_path = path+'/repositories/'+repo_id+'/evidence/'+result_id
            evidence = client.get(evidence_path, headers=headers)
            assert evidence.status_code == 200, f'native_evidence_status_{evidence.status_code}'
            record['evidence'] = evidence.json()
            assert visits, 'real_https_jwks_not_loaded'
            record['checks']['authenticated-worker-evidence'] = {'passed': True}
            # Reapply identical package; existing immutable bytes and job identity survive.
            before_pid = subprocess.check_output(['systemctl', 'show', units[0], '-p', 'MainPID', '--value'], text=True)
            play('idempotent-reapply')
            after_pid = subprocess.check_output(['systemctl', 'show', units[0], '-p', 'MainPID', '--value'], text=True)
            assert before_pid == after_pid, 'unchanged_install_restarted_service'
            unit_before = (Path('/etc/systemd/system')/units[0]).read_bytes()
            play('implicit-tls-disable', omit_tls=True, success=False)
            require_task_refusal(work/'implicit-tls-disable.log', 'Preserve an existing TLS endpoint unless explicitly disabled')
            assert (Path('/etc/systemd/system')/units[0]).read_bytes() == unit_before
            assert subprocess.check_output(['systemctl','show',units[0],'-p','MainPID','--value'],text=True) == before_pid
            play('stage-rotated-tls-without-switch', {'axiom_v2_stage_only': True,
                'axiom_v2_tls_certificate': str(rotated_cert), 'axiom_v2_tls_private_key': str(rotated_key),
                'axiom_v2_tls_ca_certificate': str(rotated_ca)})
            assert (Path('/etc/systemd/system')/units[0]).read_bytes() == unit_before
            assert subprocess.check_output(['systemctl','show',units[0],'-p','MainPID','--value'],text=True) == before_pid
            assert len(list(transport.iterdir())) == 2
            with httpx.Client(base_url='https://localhost:18768', verify=context, trust_env=False, timeout=5) as fresh:
                assert fresh.get(path+'/health').status_code == 200
            record['checks']['staged-tls-keeps-active-material'] = {'passed': True}
            run(['systemctl', 'restart', *units], 'restart')
            wait_for_restart(client, path, httpx.TransportError)
            check_restarted_job(client, signing, origin, path, identifier, submit_headers['Idempotency-Key'],
                                payload, evidence_path, record['evidence'])
            verify_installed(installed, registry, expected_release_id=package['release_id'])
            record['checks']['restart-durable-state-and-idempotency'] = {'passed': True}
            # A second base must never hijack this namespace's existing units.
            unit_hashes = {u: hashlib.sha512((Path('/etc/systemd/system')/u).read_bytes()).hexdigest() for u in units}
            play('conflicting-installation', {'axiom_v2_base': str(base)+'-other'}, success=False)
            assert not Path(str(base)+'-other').exists()
            assert all(hashlib.sha512((Path('/etc/systemd/system')/u).read_bytes()).hexdigest() == v for u,v in unit_hashes.items())
            # Verify tamper refusal on a separate extraction; retain signed active history untouched.
            from lib.axiom_runtime.packaging import extract_package, PackageError
            tampered = work/'tamper-test'
            extract_package(archive, tampered, registry)
            (tampered/'scripts/axiom_runtime.py').write_bytes(b'altered\n')
            try:
                verify_installed(tampered, registry)
            except PackageError:
                record['checks']['tamper-rejected'] = {'passed': True}
            else:
                raise AssertionError('tampered_package_accepted')
            verify_installed(installed, registry, expected_release_id=package['release_id'])
            record['jwks_https_requests'] = list(visits)
            record['status'] = 'passed'
            record['remaining_scope'] = ['controlled update/recovery and actual backup/restore',
                'real enterprise SCM/CI/IdP qualification', 'full functional Goal and human acceptance']
            client.close()
    except Exception as error:
        record.update(status='failed', failure_type=type(error).__name__, failure=str(error))
        raise
    finally:
        record['final_failed_units'] = subprocess.getoutput('systemctl --failed --no-legend --plain')
        run(['journalctl', '--no-pager', '-u', units[0], '-u', units[1]], 'service-journal')
        # A fixed schema exposes startup categories without raw journal content.
        import re, runpy
        public_reasons=runpy.run_path(str(ROOT/'scripts/axiom_runtime.py'))['PUBLIC_FAILURE_REASONS']
        journal=(work/'service-journal.log').read_text(errors='replace')
        reasons=set()
        for value in re.findall(r'\[reason=([a-z0-9_]+)\]',journal):
            if value in public_reasons or value=='runtime_configuration_or_operation_failed' or re.fullmatch(r'runtime_os_error_[0-9]{1,4}',value):
                reasons.add(value)
        exceptions=sorted({kind for kind in ('PermissionError','FileNotFoundError','ModuleNotFoundError',
            'ImportError','psycopg.OperationalError','psycopg.ProgrammingError') if re.search(re.escape(kind)+r':',journal)})
        statuses=sorted({int(value) for value in re.findall(r'status=([0-9]{1,3})/[A-Z_]+',journal)})
        print(json.dumps({'service_startup_reasons':sorted(reasons),'exception_categories':exceptions,
                          'systemd_exit_statuses':statuses}),flush=True)
        # A stopped test IdP must not leave deceptively usable long-lived test services.
        run(['systemctl', 'disable', '--now', *units], 'stop-test-services', success=None)
        try:
            require_inputs_unchanged(package_inputs)
            record['checks']['package-inputs-preserved'] = {'passed': True}
        except (ValueError, OSError):
            record.update(status='failed', failure_type='CandidateInputChanged',
                          failure='native_candidate_input_changed')
            save()
            raise
        save()
        print(json.dumps({'qualification_status':record.get('status','failed'),
            'checks':{name:value.get('exit_code',value.get('passed')) for name,value in record['checks'].items()}}),flush=True)
    print(json.dumps({'status': record['status'], 'evidence': str(args.output), 'work_root': str(work)}))


if __name__ == '__main__':
    main()
