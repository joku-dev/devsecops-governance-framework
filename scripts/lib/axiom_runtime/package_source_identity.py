"""Verified installed bytes joined to a full, data-only Git dependency closure.

A manifest source label alone never establishes Git membership.  The opt-in
collector context is separate from manual native-result business eligibility.
"""
from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path
import shutil
import selectors
import signal
import stat
import subprocess
import sys
import time
import tempfile

from lib.consumer_github import AccessFailure
from . import packaging

APP_ROOT = Path(__file__).resolve().parents[3]
MAX_FILES = 12000
MAX_FILE_BYTES = 32 * 1024**2
MAX_BYTES = 256 * 1024**2
_TOKEN = object()


def fail(code):
    raise AccessFailure('installed_source_' + code)


def _read(root, name):
    path = root / name
    if path.is_symlink() or any(parent.is_symlink() for parent in path.parents):
        fail('unsafe_file')
    try:
        before = path.stat()
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_FILE_BYTES:
            fail('file_limit')
        with path.open('rb') as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
        after = path.stat()
    except OSError:
        fail('file_unavailable')
    if len(raw) > MAX_FILE_BYTES or (before.st_dev, before.st_ino, before.st_size,
        before.st_mtime_ns, before.st_mode) != (after.st_dev, after.st_ino,
        after.st_size, after.st_mtime_ns, after.st_mode):
        fail('file_changed')
    return raw, 0o755 if before.st_mode & 0o111 else 0o644


def _closure(root, check):
    # Preflight the exact existing fingerprint selection before its byte reads.
    from lib.portable_intake.operations import application_fingerprints
    names = ('scripts','schemas','model','policies','architecture','releases',
        'pipeline-baseline','.github','.agents','docs/governance/source-documents',
        'docs/foundation','config','infra')
    paths = set()
    for name in names:
        directory = root / name
        if directory.is_symlink(): fail('unsafe_file')
        for path in directory.rglob('*'):
            check()
            if path.is_symlink(): fail('unsafe_file')
            if path.is_file() and _required(path.relative_to(root).as_posix()):
                paths.add(path.relative_to(root).as_posix())
                if len(paths) > MAX_FILES: fail('file_count_limit')
    paths.update(p.relative_to(root).as_posix() for p in root.glob('requirements*'))
    paths.update(name for name in ('.gitattributes','.gitmodules','pyproject.toml',
        'setup.cfg','.python-version') if (root / name).exists())
    # Existing selector reads only our bounded private materialization. It can
    # never allocate an arbitrarily growing donor file between stat and read.
    result = {}; total = 0
    with tempfile.TemporaryDirectory(prefix='axiom-dependency-data-') as scratch:
        snapshot = Path(scratch)
        for name in sorted(paths):
            check(); raw, mode = _read(root, name); total += len(raw)
            if total > MAX_BYTES: fail('byte_limit')
            target = snapshot / name; target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(raw); target.chmod(mode)
            result[name] = (hashlib.sha256(raw).hexdigest(),mode)
        fingerprints = application_fingerprints(snapshot)
        if set(fingerprints) != set(result) or any(fingerprints[name] != result[name][0] for name in result):
            fail('dependency_selection_changed')
    for name, binding in result.items():
        check(); raw, mode = _read(root, name)
        if (hashlib.sha256(raw).hexdigest(),mode) != binding: fail('dependency_changed')
    return result


def _required(name):
    broad = ('config/', 'infra/', '.github/')
    if name.startswith(broad): return True
    selected = ('scripts/','schemas/','model/','policies/','architecture/','releases/',
        'pipeline-baseline/','.agents/','docs/governance/source-documents/','docs/foundation/')
    if name.startswith(selected):
        return '__pycache__' not in Path(name).parts and not name.endswith('.pyc')
    return '/' not in name and (name.startswith('requirements') or name in
        ('.gitattributes','.gitmodules','pyproject.toml','setup.cfg','.python-version'))


class VerifiedInstalledSourceContext:
    def __init__(self, token, root, trust_file, check):
        if token is not _TOKEN: fail('factory_required')
        self.root, self.trust_file = root, trust_file
        self._callback = check or (lambda: None)
        self._deadline = time.monotonic() + 90
        self._reference = None
        self._source_root = None
        self._identity = None
        self._git_binary = shutil.which('git')
        if not self._git_binary: fail('git_unavailable')

    def _check(self):
        if time.monotonic() > self._deadline: fail('deadline_exceeded')
        self._callback()

    @classmethod
    def from_installed(cls, app_root, trust_file, *, check=None):
        supplied, trust = Path(app_root), Path(trust_file)
        if (not supplied.is_absolute() or supplied.is_symlink()
                or supplied.resolve() != APP_ROOT or not trust.is_absolute()
                or trust.is_symlink() or not trust.is_file()):
            fail('trusted_paths_required')
        context = cls(_TOKEN, APP_ROOT, trust.resolve(), check)
        context._verify()
        return context

    def _helpers(self, files):
        from . import evidence_assurance
        from . import crypto, contracts
        from lib.portable_intake import operations
        from lib import consumer_intake
        modules = [sys.modules[__name__], packaging, operations, consumer_intake,
            evidence_assurance, crypto, contracts]
        caller = sys.modules.get('portable_consumer_intake')
        main = sys.modules.get('__main__')
        if main and Path(getattr(main, '__file__', '/')).name == 'portable_consumer_intake.py': caller = main
        if caller is not None:
            if Path(caller.__file__).resolve() != self.root / 'scripts/portable_consumer_intake.py': fail('caller_origin_invalid')
            modules.append(caller)
        for module in modules:
            self._check(); path = Path(module.__file__)
            if path.is_symlink() or not path.resolve().is_relative_to(self.root): fail('helper_origin_invalid')
            name = path.resolve().relative_to(self.root).as_posix()
            if name not in files: fail('helper_not_packaged')
            raw, _ = _read(self.root, name)
            if not evidence_assurance._loaded_matches_source(module, raw): fail('loaded_helper_changed')

    def _verify(self):
        self._check()
        registry = packaging.load_trust_registry(self.trust_file)
        verified = packaging.verify_installed(self.root, registry)
        raw, _ = _read(self.root, packaging.MANIFEST_NAME)
        signature, _ = _read(self.root, packaging.SIGNATURE_NAME)
        trust, _ = _read(self.trust_file.parent, self.trust_file.name)
        manifest = packaging._json(raw)
        files = packaging._validate_manifest(manifest)
        if hashlib.sha512(raw).hexdigest() != verified['release_id']: fail('manifest_changed')
        self._helpers(files)
        identity = {'profile':'axiom-verified-installed-source-v1',
            'release_id':verified['release_id'], 'manifest_sha256':hashlib.sha256(raw).hexdigest(),
            'signature_sha256':hashlib.sha256(signature).hexdigest(),
            'trust_registry_sha256':hashlib.sha256(trust).hexdigest(),
            'source_revision':manifest['source']['revision'], 'revision_is_content_proof':False}
        if self._identity is not None and identity != self._identity: fail('package_identity_changed')
        self._identity, self._manifest_files = identity, files
        self._check()

    def describe(self):
        self._deadline = time.monotonic() + 90
        self._verify()
        return dict(self._identity, dependency_closure_bound=self._reference is not None)

    def _git(self, root, *arguments, input_bytes=None, maximum=MAX_FILE_BYTES):
        self._check()
        env = {key:os.environ[key] for key in ('PATH','SYSTEMROOT','TMPDIR') if key in os.environ}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
            GIT_CONFIG_SYSTEM='/dev/null', GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0',
            GIT_NO_REPLACE_OBJECTS='1', GIT_ASKPASS='/bin/false', SSH_ASKPASS='/bin/false')
        process = None; input_file = None; completed_successfully = False
        deadline = min(self._deadline, time.monotonic()+30)
        try:
            if input_bytes is not None:
                if len(input_bytes) > MAX_FILES*130: fail('git_input_limit')
                input_file = tempfile.TemporaryFile()
                input_file.write(input_bytes); input_file.seek(0)
            process = subprocess.Popen([self._git_binary, '--no-pager', '-c','core.hooksPath=/dev/null',
                '-c','core.fsmonitor=false','-c','core.attributesFile=/dev/null',
                '-c','protocol.file.allow=never', '-C',str(root), *arguments],
                env=env, stdin=input_file if input_file is not None else subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, start_new_session=True)
            chunks = []; sizes = {'out':0, 'err':0}
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ, 'out')
                selector.register(process.stderr, selectors.EVENT_READ, 'err')
                while selector.get_map():
                    self._check()
                    if time.monotonic() > deadline: fail('git_deadline_exceeded')
                    for key, _ in selector.select(.1):
                        block = os.read(key.fileobj.fileno(), 65536)
                        if not block: selector.unregister(key.fileobj); continue
                        sizes[key.data] += len(block)
                        if sizes[key.data] > (maximum if key.data == 'out' else 65536): fail('git_output_limit')
                        if key.data == 'out': chunks.append(block)
            if process.wait(timeout=max(.01,deadline-time.monotonic())): fail('git_operation_failed')
            self._check()
            completed_successfully = True
            return b''.join(chunks)
        except (OSError, subprocess.SubprocessError): fail('git_operation_failed')
        finally:
            if input_file is not None: input_file.close()
            if process is not None:
                if not completed_successfully:
                    try: os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError: pass
                    process.wait(timeout=5)
                process.stdout.close(); process.stderr.close()

    def _git_closure(self, root, *, revision=None):
        if root.is_symlink() or not (root / '.git').is_dir() or (root / '.git').is_symlink(): fail('controlled_checkout_required')
        head = self._git(root, 'rev-parse','--verify','HEAD').decode().strip()
        if revision is not None and head != revision: fail('source_revision_mismatch')
        raw = self._git(root, 'ls-tree','-rz','--full-tree',head)
        entries = raw.split(b'\0')[:-1]
        if len(entries) > MAX_FILES: fail('git_inventory_limit')
        tree = {}
        for entry in entries:
            header, name = entry.split(b'\t',1)
            mode, kind, oid = header.split(b' ')
            name = name.decode('utf-8')
            if kind != b'blob' or mode not in (b'100644', b'100755'): fail('git_special_entry')
            tree[name] = (0o755 if mode == b'100755' else 0o644, oid.decode())
        closure = _closure(root, self._check)
        if set(closure) != {name for name in tree if _required(name)}:
            fail('git_dependency_set_mismatch')
        names = sorted(closure)
        for name in names:
            if name not in tree or tree[name][0] != closure[name][1]: fail('git_dependency_mismatch')
        identifiers = ''.join(tree[name][1]+'\n' for name in names).encode('ascii')
        sizes = self._git(root, 'cat-file', '--batch-check=%(objectname) %(objecttype) %(objectsize)', input_bytes=identifiers)
        rows = sizes.splitlines(); total = 0; expected = []
        if len(rows) != len(names): fail('git_dependency_mismatch')
        for name, row in zip(names, rows):
            parts = row.split(b' ')
            if len(parts) != 3 or parts[0].decode('ascii') != tree[name][1] or parts[1] != b'blob' or not parts[2].isdigit(): fail('git_dependency_mismatch')
            size = int(parts[2]); total += size
            if size > MAX_FILE_BYTES or total > MAX_BYTES: fail('byte_limit')
            expected.append(size)
        payload = self._git(root, 'cat-file', '--batch', input_bytes=identifiers, maximum=MAX_BYTES+MAX_FILES*130)
        data = io.BytesIO(payload)
        for name, size in zip(names, expected):
            self._check(); header = data.readline(256)
            if header != (tree[name][1]+' blob '+str(size)+'\n').encode('ascii'): fail('git_dependency_mismatch')
            raw = data.read(size)
            if len(raw) != size or data.read(1) != b'\n' or hashlib.sha256(raw).hexdigest() != closure[name][0]: fail('git_dependency_mismatch')
        if data.read(1): fail('git_dependency_mismatch')
        if self._git(root,'rev-parse','--verify','HEAD').decode().strip() != head: fail('checkout_changed')
        return closure

    def bind_source_checkout(self, source_root):
        self._deadline = time.monotonic() + 90
        self._verify()
        root = Path(source_root)
        if not root.is_absolute() or root.is_symlink(): fail('controlled_checkout_required')
        root = root.resolve()
        closure = self._git_closure(root, revision=self._identity['source_revision'])
        for name, entry in self._manifest_files.items():
            if not _required(name): continue  # Built web/service payload is outside legacy execution closure.
            if name not in closure: fail('packaged_dependency_missing')
            raw, mode = _read(self.root, name)
            if (hashlib.sha256(raw).hexdigest(), mode) != closure[name]: fail('packaged_dependency_mismatch')
        if not closure or not any(name.startswith('scripts/') for name in closure): fail('dependency_closure_missing')
        self._verify()
        if closure != _closure(root,self._check): fail('checkout_changed')
        self._source_root, self._reference = root, closure
        return self.describe()

    def require_compatible(self, current_central_root):
        self._deadline = time.monotonic() + 90
        self._verify()
        if self._reference is None: fail('source_checkout_binding_required')
        if self._git_closure(self._source_root, revision=self._identity['source_revision']) != self._reference:
            fail('reference_checkout_changed')
        candidate = Path(current_central_root)
        if not candidate.is_absolute() or candidate.is_symlink(): fail('controlled_checkout_required')
        if self._git_closure(candidate.resolve()) != self._reference:
            raise AccessFailure('application_update_required')
        self._verify()
