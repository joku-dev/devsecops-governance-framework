"""Bounded immutable legacy-history source port, without a new Trust decision.

Only a private configured resolver may call these factories after independently
verifying the Git origin/revision or the signed installed package. The supplied
identity and frozen Python types are binding data, never authentication by
themselves. No root, callback or authentication flag is a public selector.
Captures preserve original bodies and Trust decisions; native normalization and
custody belong to the importing job. A fixed source frontier says nothing about
unobserved writers or a later mutable HEAD.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import unicodedata
from typing import Callable

from jsonschema import Draft202012Validator

from .contracts import RuntimeFault, JobCancelled
from . import packaging

ROOTS = ('status/results', 'status/architecture-results', 'status/typed-evidence-results')
DOMAINS = ('devsecops', 'architecture', 'typed_evidence')
MAX_FILES = 10000
MAX_FILE_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_IDENTITY_BYTES = 64 * 1024
MAX_TREE_BYTES = 8 * 1024 * 1024
PROFILE = 'axiom-legacy-history-source-v1'
_AUXILIARY = ROOTS[2] + '/README.md'
_FACTORY = object()


@dataclass(frozen=True)
class SourceFile:
    path: str
    size: int
    sha256: str
    sha512: str
    domain: str
    mode: int


@dataclass(frozen=True)
class SourceSnapshot:
    source_id: str
    profile: str
    revision: str
    immutable_identity: bytes
    inventory: tuple[SourceFile, ...]
    reader: Callable[[str], bytes] = field(repr=False, compare=False)
    complete_roots: tuple[str, ...]
    _factory: object = field(default=None, init=False, repr=False, compare=False)
    _verify: Callable = field(default=None, init=False, repr=False, compare=False)


@dataclass(frozen=True)
class CapturedHistoryFile:
    path: str
    domain: str
    raw: bytes
    trust_payload: bytes | None
    gaps: tuple[str, ...]
    classification: str


@dataclass(frozen=True)
class LegacyCapture:
    descriptor: bytes
    files: tuple[CapturedHistoryFile, ...]
    frontier_digest: str
    inventory_complete: bool
    replay_context_complete: bool


def _fail(code):
    raise RuntimeFault('assurance_history_source_' + code, 409)


def _check(check):
    if check is not None and check():
        raise JobCancelled(cleanup_confirmed=True)


def _canonical(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, RecursionError):
        _fail('invalid_json')


def _json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                _fail('duplicate_json_key')
            result[key] = value
        return result
    def constant(_):
        _fail('nonfinite_json')
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=pairs, parse_constant=constant)
        # Also rejects overflowed float literals (1e999), invalid surrogates and
        # deeply nested representations before schema validation or persistence.
        _canonical(value)
        pending = [(value, 0)]
        while pending:
            item, depth = pending.pop()
            if depth > 64:
                _fail('json_depth')
            if type(item) is dict:
                pending.extend((child, depth + 1) for child in item.values())
            elif type(item) is list:
                pending.extend((child, depth + 1) for child in item)
        return value
    except (ValueError, TypeError, UnicodeError, RecursionError):
        _fail('invalid_json')


def _path(value):
    if (type(value) is not str or not value or len(value) > 1024
            or value != PurePosixPath(value).as_posix() or value.startswith('/')
            or '\\' in value or any(p in ('.', '..') for p in value.split('/'))
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        _fail('invalid_path')
    return value


def _domain(path):
    for root, domain in zip(ROOTS, DOMAINS):
        if path.startswith(root + '/'):
            return domain
    _fail('outside_roots')


def _selected(path):
    return any(path.startswith(root + '/') for root in ROOTS)


def _classification(path):
    if path == _AUXILIARY:
        return 'auxiliary'
    if path.endswith('.json'):
        return 'result'
    _fail('unexpected_member_kind')


def _identity(source_id, revision, authenticated_identity):
    if (type(source_id) is not str or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,255}', source_id)
            or type(revision) is not str or not re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}|[a-f0-9]{128}', revision)
            or type(authenticated_identity) is not bytes
            or not 1 <= len(authenticated_identity) <= MAX_IDENTITY_BYTES):
        _fail('invalid_identity')
    identity = _json(authenticated_identity)
    if type(identity) is not dict or not identity or _canonical(identity) != authenticated_identity:
        _fail('invalid_identity')
    common = {'kind', 'source_id', 'revision', 'origin_reference'}
    fields = common | ({'tree'} if identity.get('kind') == 'git'
                       else {'release_id', 'manifest_sha512'})
    if (identity.get('kind') not in ('git', 'installed-package') or set(identity) != fields
            or identity.get('source_id') != source_id or identity.get('revision') != revision
            or type(identity.get('origin_reference')) is not str
            or not re.fullmatch(r'[a-z][a-z0-9_-]{0,63}:[A-Za-z0-9._-]{1,192}', identity['origin_reference'])):
        _fail('invalid_identity')
    if identity['kind'] == 'git':
        if type(identity['tree']) is not str or not re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', identity['tree']):
            _fail('invalid_identity')
    elif any(type(identity[k]) is not str or not re.fullmatch('[a-f0-9]{128}', identity[k])
             for k in ('release_id', 'manifest_sha512')):
        _fail('invalid_identity')
    return identity


def _inventory(entries):
    entries = tuple(sorted(entries, key=lambda x: x.path))
    if len(entries) > MAX_FILES:
        _fail('file_count_limit')
    total, names, portable = 0, set(), set()
    for entry in entries:
        if type(entry) is not SourceFile:
            _fail('invalid_inventory')
        path = _path(entry.path)
        _classification(path)
        folded = unicodedata.normalize('NFC', path).casefold()
        if (path in names or folded in portable or entry.domain != _domain(path)
                or type(entry.mode) is not int or entry.mode not in (0o644, 0o755)
                or type(entry.size) is not int or not 0 <= entry.size <= MAX_FILE_BYTES
                or type(entry.sha256) is not str or not re.fullmatch('[a-f0-9]{64}', entry.sha256)
                or type(entry.sha512) is not str or not re.fullmatch('[a-f0-9]{128}', entry.sha512)):
            _fail('invalid_inventory')
        total += entry.size
        names.add(path)
        portable.add(folded)
    if total > MAX_TOTAL_BYTES:
        _fail('total_bytes_limit')
    return entries


def _file(path, raw, mode):
    return SourceFile(path, len(raw), hashlib.sha256(raw).hexdigest(),
                      hashlib.sha512(raw).hexdigest(), _domain(path), mode)


def _make(source_id, profile, revision, identity, entries, reader, verify):
    source = SourceSnapshot(source_id, profile, revision, _canonical(identity),
                            _inventory(entries), reader, ROOTS)
    object.__setattr__(source, '_factory', _FACTORY)
    object.__setattr__(source, '_verify', verify)
    return source


def _git(repository, arguments, maximum, check):
    _check(check)
    try:
        env = os.environ.copy()
        env.update(GIT_NO_REPLACE_OBJECTS='1', GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0')
        with subprocess.Popen(['git', '--no-replace-objects', '-C', str(repository), *arguments],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env) as process:
            raw = process.stdout.read(maximum + 1)
            if len(raw) > maximum:
                process.kill()
                process.wait()
                _fail('git_output_limit')
            if process.wait() != 0:
                _fail('git_unreadable')
    except OSError:
        _fail('git_unreadable')
    _check(check)
    return raw


def git_snapshot(repository: Path, revision: str, *, source_id: str,
                 authenticated_identity: bytes, check=None) -> SourceSnapshot:
    """Private resolver port: fixed commit/tree/blob reads, never working files."""
    identity = _identity(source_id, revision, authenticated_identity)
    if not re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', revision):
        _fail('git_revision_invalid')
    repository = Path(repository)
    if repository.is_symlink() or not repository.is_dir():
        _fail('git_repository_invalid')
    actual = _git(repository, ['rev-parse', '--verify', revision + '^{commit}'], 256, check).decode().strip()
    if actual != revision:
        _fail('git_revision_mismatch')
    tree = _git(repository, ['rev-parse', '--verify', revision + '^{tree}'], 256, check).decode().strip()
    if identity['kind'] != 'git' or identity['tree'] != tree:
        _fail('git_identity_mismatch')
    tree_raw = _git(repository, ['ls-tree', '-r', '-z', '-l', tree], MAX_TREE_BYTES, check)
    blobs = {}
    total = 0
    for item in tree_raw.split(b'\0'):
        if not item:
            continue
        try:
            head, raw_name = item.split(b'\t', 1)
            mode, kind, oid, size = head.split()
            path = raw_name.decode('utf-8')
        except (ValueError, UnicodeError):
            _fail('git_tree_invalid')
        if any(root == path or root.startswith(path + '/') for root in ROOTS):
            _fail('git_root_not_directory')
        if not _selected(path):
            continue
        _path(path)
        _classification(path)
        if mode not in (b'100644', b'100755') or kind != b'blob':
            _fail('git_member_kind')
        try:
            size = int(size)
            oid = oid.decode('ascii')
        except (ValueError, UnicodeError):
            _fail('git_tree_invalid')
        if (path in blobs or not re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', oid)
                or not 0 <= size <= MAX_FILE_BYTES):
            _fail('git_member_invalid')
        blobs[path] = (oid, size, int(mode, 8) & 0o777)
        total += size
        if len(blobs) > MAX_FILES or total > MAX_TOTAL_BYTES:
            _fail('inventory_limit')
    def read(path):
        if path not in blobs:
            _fail('unlisted_member')
        oid, size, _ = blobs[path]
        raw = _git(repository, ['cat-file', 'blob', oid], MAX_FILE_BYTES, check)
        blob = b'blob ' + str(len(raw)).encode() + b'\0' + raw
        hashed = hashlib.sha1(blob).hexdigest() if len(oid) == 40 else hashlib.sha256(blob).hexdigest()
        if len(raw) != size or hashed != oid:
            _fail('git_blob_mismatch')
        return raw
    def verify():
        # An absent root is proven empty by this complete immutable tree, not
        # by a failed directory listing or a mutable worktree observation.
        if _git(repository, ['ls-tree', '-r', '-z', '-l', tree], MAX_TREE_BYTES, check) != tree_raw:
            _fail('git_tree_changed')
    entries = [_file(path, read(path), blobs[path][2]) for path in sorted(blobs)]
    bound = {'resolver_identity': identity, 'commit': revision, 'tree': tree,
             'tree_listing_sha256': hashlib.sha256(tree_raw).hexdigest()}
    verify()
    return _make(source_id, 'pinned-git-tree-v1', revision, bound, entries, read, verify)


def _read_package(root, path, maximum, check):
    _check(check)
    descriptors = []
    try:
        descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        descriptors.append(descriptor)
        parts = _path(path).split('/')
        for part in parts[:-1]:
            descriptor = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            descriptors.append(descriptor)
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
        with os.fdopen(fd, 'rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or not 0 <= before.st_size <= maximum:
                _fail('package_member_limit')
            raw = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
        if (len(raw) != before.st_size or len(raw) > maximum
                or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            _fail('package_member_changed')
        _check(check)
        return raw, stat.S_IMODE(before.st_mode)
    except OSError:
        _fail('package_unreadable')
    finally:
        for fd in reversed(descriptors):
            os.close(fd)


def _package_names(root, check):
    names = set()
    pending = []
    try:
        pending.append((os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW), ''))
        visited = 0
        while pending:
            descriptor, prefix = pending.pop()
            try:
                _check(check)
                with os.scandir(descriptor) as entries:
                    for entry in entries:
                        visited += 1
                        if visited > packaging.MAX_FILES * 8:
                            _fail('package_inventory_limit')
                        path = _path(prefix + entry.name)
                        if entry.is_symlink():
                            _fail('package_link_or_special')
                        if entry.is_dir(follow_symlinks=False):
                            child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                            dir_fd=descriptor)
                            pending.append((child, path + '/'))
                        elif entry.is_file(follow_symlinks=False):
                            names.add(path)
                            if len(names) > packaging.MAX_FILES + 2:
                                _fail('package_inventory_limit')
                        else:
                            _fail('package_link_or_special')
            finally:
                os.close(descriptor)
    except OSError:
        _fail('package_unreadable')
    finally:
        for descriptor, _ in pending:
            os.close(descriptor)
    return names


def package_snapshot(root: Path, *, source_id: str, revision: str,
                     authenticated_identity: bytes, manifest, check=None) -> SourceSnapshot:
    """Bind complete installed payload after resolver's independent admission.

    ``manifest`` is the full authenticated MANIFEST.json['files'] sequence,
    never just the history subset. The resolver rechecks its signed manifest,
    signature and admitted release identity around capture; this factory checks
    physical payload closure and never treats arbitrary rows as authorization.
    """
    identity = _identity(source_id, revision, authenticated_identity)
    root = Path(root)
    if type(manifest) not in (list, tuple) or not 1 <= len(manifest) <= packaging.MAX_FILES:
        _fail('package_manifest_invalid')
    files, portable, total = {}, set(), 0
    for row in manifest:
        if type(row) is not dict or set(row) != {'path', 'mode', 'size', 'sha512'}:
            _fail('package_manifest_invalid')
        path = _path(row['path'])
        if any(history_root == path or history_root.startswith(path + '/') for history_root in ROOTS):
            _fail('package_root_not_directory')
        folded = unicodedata.normalize('NFC', path).casefold()
        if (path in files or folded in portable or path in (packaging.MANIFEST_NAME, packaging.SIGNATURE_NAME)
                or type(row['mode']) is not int or row['mode'] not in (0o644, 0o755)
                or type(row['size']) is not int or not 0 <= row['size'] <= packaging.MAX_FILE_BYTES
                or type(row['sha512']) is not str or not re.fullmatch('[a-f0-9]{128}', row['sha512'])):
            _fail('package_manifest_invalid')
        files[path] = dict(row)
        portable.add(folded)
        total += row['size']
    if total > packaging.MAX_TOTAL_BYTES:
        _fail('package_total_limit')
    selected = [row for path, row in files.items() if _selected(path)]
    if (len(selected) > MAX_FILES or any(row['size'] > MAX_FILE_BYTES for row in selected)
            or sum(row['size'] for row in selected) > MAX_TOTAL_BYTES):
        _fail('inventory_limit')
    sidecars = (packaging.MANIFEST_NAME, packaging.SIGNATURE_NAME)
    initial_sidecars = {p: _read_package(root, p, packaging.MAX_METADATA_BYTES, check) for p in sidecars}
    manifest_raw = initial_sidecars[packaging.MANIFEST_NAME][0]
    actual_manifest = _json(manifest_raw)
    manifest_digest = hashlib.sha512(manifest_raw).hexdigest()
    if (identity['kind'] != 'installed-package' or identity['manifest_sha512'] != manifest_digest
            or identity['release_id'] != manifest_digest or _canonical(actual_manifest) != manifest_raw
            or type(actual_manifest) is not dict or actual_manifest.get('files') != list(manifest)
            or type(actual_manifest.get('source')) is not dict
            or actual_manifest['source'].get('revision') != revision):
        _fail('package_identity_mismatch')
    expected = set(files) | set(sidecars)
    def read(path):
        if path not in files:
            _fail('unlisted_member')
        row = files[path]
        raw, mode = _read_package(root, path, MAX_FILE_BYTES if _selected(path)
                                  else packaging.MAX_FILE_BYTES, check)
        if len(raw) != row['size'] or mode != row['mode'] or hashlib.sha512(raw).hexdigest() != row['sha512']:
            _fail('package_content_mismatch')
        return raw
    def verify():
        if _package_names(root, check) != expected:
            _fail('package_missing_or_extra')
        for path in sorted(files):
            read(path)
        for path, before in initial_sidecars.items():
            if _read_package(root, path, packaging.MAX_METADATA_BYTES, check) != before:
                _fail('package_metadata_changed')
        if _package_names(root, check) != expected:
            _fail('package_missing_or_extra')
    verify()
    entries = [_file(path, read(path), files[path]['mode']) for path in sorted(files) if _selected(path)]
    bound = {'resolver_identity': identity,
             'manifest_files_sha256': hashlib.sha256(_canonical(list(files.values()))).hexdigest(),
             'installed_metadata': {p: hashlib.sha256(raw).hexdigest()
                                    for p, (raw, _) in initial_sidecars.items()}}
    return _make(source_id, 'admitted-package-manifest-v1', revision, bound, entries, read, verify)


def _trust(raw):
    value = _json(raw)
    if type(value) is not dict:
        _fail('result_not_object')
    if 'trust' not in value:
        return None, ('missing_trust', 'missing_replay_context')
    trust = value['trust']
    schema_path = Path(__file__).resolve().parents[3] / 'schemas/evidence-trust-record.schema.json'
    try:
        schema = _json(schema_path.read_bytes())
        if not Draft202012Validator(schema).is_valid(trust):
            _fail('malformed_trust')
    except OSError:
        _fail('trust_schema_unavailable')
    source = trust['capture']['source']
    gaps = []
    for key in ('provider', 'repository_id', 'commit_id', 'run_id', 'run_attempt', 'artifact_name'):
        if source.get(key) in (None, ''):
            gaps.append('missing_' + key)
    for key in ('evidence_type', 'produced_at'):
        if trust['capture'].get(key) in (None, ''):
            gaps.append('missing_' + key)
    return _canonical(trust), tuple(gaps)


def capture_legacy_source(trusted_source: SourceSnapshot, *, check=None) -> LegacyCapture:
    """Preserve every selected original, with explicit opaque/context gaps."""
    source = trusted_source
    if (type(source) is not SourceSnapshot or source._factory is not _FACTORY
            or source.complete_roots != ROOTS or not callable(source._verify)):
        _fail('factory_snapshot_required')
    _check(check)
    source._verify()
    entries = _inventory(source.inventory)
    captured = []
    for entry in entries:
        _check(check)
        try:
            raw = source.reader(entry.path)
        except OSError:
            _fail('member_unreadable')
        if (type(raw) is not bytes or len(raw) != entry.size
                or hashlib.sha256(raw).hexdigest() != entry.sha256
                or hashlib.sha512(raw).hexdigest() != entry.sha512):
            _fail('member_binding_mismatch')
        classification = _classification(entry.path)
        trust, gaps = (None, ()) if classification == 'auxiliary' else _trust(raw)
        if classification == 'result':
            classification = 'trust_record' if trust is not None else 'opaque_pretrust'
        captured.append(CapturedHistoryFile(entry.path, entry.domain, raw, trust, gaps, classification))
    source._verify()
    _check(check)
    complete = all(not member.gaps for member in captured)
    descriptor = _canonical({'profile': PROFILE, 'source_id': source.source_id,
        'source_profile': source.profile, 'revision': source.revision,
        'immutable_identity': _json(source.immutable_identity), 'complete_roots': list(ROOTS),
        'inventory_complete': True, 'replay_context_complete': complete,
        'files': [{'path': e.path, 'domain': e.domain, 'size': e.size, 'mode': e.mode, 'sha256': e.sha256,
                   'sha512': e.sha512, 'classification': c.classification, 'gaps': list(c.gaps)}
                  for e, c in zip(entries, captured)]})
    return LegacyCapture(descriptor, tuple(captured), hashlib.sha256(descriptor).hexdigest(), True, complete)
