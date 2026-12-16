"""Recoverable publication for the existing POSIX requirement authoring operator.

Writers cooperate through one lock. A prepared journal restores before-images;
a committed journal verifies after-images. Individual replacements are atomic,
not the simultaneous visibility of the entire working tree to other readers.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import stat


WRITE_ROOTS = ('model/requirements/', 'docs/governance/requirements/',
               'docs/publishing/governance-requirement-catalog/',
               'docs/governance/review-packets/OPA-', 'policies/opa/')
MAX_JOURNAL = 128 * 1024 * 1024


class Publication:
    def __init__(self, root, *, read_only=False):
        self.root = Path(root).absolute()
        self.state = self.root / '.local/requirement-lifecycle'
        self.journal = self.state / 'publication.json'
        self.observed = {}
        self.pending = {}
        self.lock = None
        self.read_only = read_only

    def path(self, path, *, writable=False):
        path = Path(path)
        if path.is_absolute():
            path = path.relative_to(self.root)
        if not path.parts or '..' in path.parts:
            raise ValueError('publication path must stay in the repository')
        if writable and not any(path.as_posix().startswith(p) for p in WRITE_ROOTS):
            raise ValueError('publication target is outside requirement authoring scope')
        for parent in (self.root, *(self.root / Path(*path.parts[:i]) for i in range(1, len(path.parts) + 1))):
            if parent.is_symlink():
                raise ValueError('publication paths must not follow symlinks')
        return self.root / path

    def _mkdir(self, path):
        if not path.exists():
            self._mkdir(path.parent)
            path.mkdir(mode=0o700 if path == self.state else 0o755)
            self._sync(path.parent)

    @staticmethod
    def _sync(path):
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def __enter__(self):
        self.path(self.state / 'lock')
        if not self.read_only:
            self._mkdir(self.state)
        if stat.S_IMODE(self.state.stat().st_mode) != 0o700:
            raise ValueError('publication state must be private (0700)')
        flags = os.O_RDONLY if self.read_only else os.O_CREAT | os.O_RDWR
        self.lock = os.open(self.state / 'lock', flags | os.O_NOFOLLOW, 0o600)
        try:
            info = os.fstat(self.lock)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
                raise ValueError('publication lock must be a private regular file owned by the operator')
            fcntl.flock(self.lock, (fcntl.LOCK_SH if self.read_only else fcntl.LOCK_EX) | fcntl.LOCK_NB)
        except BaseException:
            os.close(self.lock)
            self.lock = None
            raise
        return self

    def __exit__(self, *exc):
        if self.lock is not None:
            os.close(self.lock)
            self.lock = None

    def require_clean(self):
        self.path(self.journal)
        if self.journal.exists():
            raise ValueError('requirement publication incomplete; inspect and run recover-publication')

    def _image(self, path):
        path = self.path(path)
        if not path.exists():
            return None
        if not path.is_file():
            raise ValueError('publication input/target must be a regular file')
        return (path.read_bytes(), stat.S_IMODE(path.stat().st_mode))

    def observe(self, path):
        path = self.path(path)
        self.observed.setdefault(path, self._image(path))

    def put(self, path, data):
        if self.read_only:
            raise ValueError('read-only publication guard cannot stage writes')
        path = self.path(path, writable=True)
        self.observe(path)
        if data is not None and type(data) is not bytes:
            raise ValueError('publication bytes required')
        self.pending[path] = data

    def _replace(self, path, image):
        path = self.path(path, writable=True)
        if image is None:
            if path.exists():
                path.unlink()
                self._sync(path.parent)
            return
        self._mkdir(path.parent)
        temporary = self.path(self.state / 'content.tmp')
        fd = os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(image[0])
                os.fchmod(stream.fileno(), image[1])
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
            self._sync(path.parent)
            self._sync(self.state)
        finally:
            temporary.unlink(missing_ok=True)

    def _save(self, record):
        data = (json.dumps(record, sort_keys=True) + '\n').encode()
        if len(data) > MAX_JOURNAL:
            raise ValueError('publication journal exceeds 128 MiB')
        temporary = self.path(self.state / 'journal.tmp')
        fd = os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, self.journal)
        self._sync(self.state)

    @staticmethod
    def _encode(image):
        return None if image is None else {'bytes': base64.b64encode(image[0]).decode('ascii'), 'mode': image[1]}

    @staticmethod
    def _decode(image):
        if image is None:
            return None
        if (type(image) is not dict or set(image) != {'bytes', 'mode'}
                or type(image['mode']) is not int or image['mode'] not in range(0o1000)
                or type(image['bytes']) is not str):
            raise ValueError('invalid publication image')
        return base64.b64decode(image['bytes'], validate=True), image['mode']

    def _verify_inputs(self):
        self.require_clean()
        if any(self._image(path) != image for path, image in self.observed.items()):
            raise ValueError('publication input changed during preparation')

    def _has_state(self):
        self.path(self.state / 'lock')
        try:
            self.state.stat()
        except FileNotFoundError:
            return False
        return True

    @contextmanager
    def read_snapshot(self):
        """Keep results private until this guard exits successfully."""
        if not self.read_only:
            raise ValueError('read snapshot requires a read-only publication guard')
        if self._has_state():
            with self:
                self.require_clean()
                yield self
                self._verify_inputs()
            return
        # The first cooperating writer creates persistent state before editing.
        # A fresh export can therefore be read without creating a lock in it.
        yield self
        self._verify_inputs()
        if self._has_state():
            raise ValueError('publication state appeared during read; retry')

    def commit(self):
        if self.lock is None or self.read_only:
            raise ValueError('publication commit requires a writer lock')
        self._verify_inputs()
        entries = []
        for path, data in sorted(self.pending.items()):
            before = self.observed[path]
            after = None if data is None else (data, before[1] if before else 0o644)
            if before != after:
                entries.append({'path': path.relative_to(self.root).as_posix(),
                                'before': self._encode(before), 'after': self._encode(after)})
        if not entries:
            return
        record = {'version': 1, 'state': 'prepared', 'entries': entries}
        self._save(record)
        for entry in entries:
            if self._image(self.root / entry['path']) != self._decode(entry['before']):
                raise ValueError('publication target changed before replacement; preserve journal and edits')
            self._replace(self.root / entry['path'], self._decode(entry['after']))
        if any(self._image(self.root / e['path']) != self._decode(e['after']) for e in entries):
            raise ValueError('publication target changed before commit; preserve journal and edits')
        record['state'] = 'committed'
        self._save(record)
        self.journal.unlink()
        self._sync(self.state)

    def recover(self):
        if self.lock is None or self.read_only:
            raise ValueError('publication recovery requires a writer lock')
        self.path(self.journal)
        if not self.journal.exists():
            return 'clean'
        if self.journal.stat().st_size > MAX_JOURNAL:
            raise ValueError('publication journal exceeds 128 MiB')
        record = json.loads(self.journal.read_bytes())
        if (type(record) is not dict or set(record) != {'version', 'state', 'entries'} or record['version'] != 1
                or record['state'] not in {'prepared', 'committed'} or type(record['entries']) is not list):
            raise ValueError('invalid publication journal')
        entries = []
        for row in record['entries']:
            if type(row) is not dict or set(row) != {'path', 'before', 'after'} or type(row['path']) is not str:
                raise ValueError('invalid publication entry')
            path = self.path(row['path'], writable=True)
            before, after = self._decode(row['before']), self._decode(row['after'])
            if path in [e[0] for e in entries]:
                raise ValueError('duplicate publication target')
            current = self._image(path)
            if current not in (before, after) or (record['state'] == 'committed' and current != after):
                raise ValueError('publication recovery conflicts with current files; preserve journal and edits')
            entries.append((path, before, after))
        if record['state'] == 'prepared':
            for path, before, _ in reversed(entries):
                self._replace(path, before)
        self.journal.unlink()
        self._sync(self.state)
        return 'rolled_back' if record['state'] == 'prepared' else 'committed'
