"""Short-lived read model for repository reviews, separate from approval evidence."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path
import re
import stat
import tempfile

from .application import strict_json
from .contracts import RuntimeFault, canonical_json, digest, repository_identity
from .permissions import read_private_configuration

REFRESH_SECONDS = 600
MAX_AGE = 780
_STATES = {'APPROVED', 'COMMENTED', 'CHANGES_REQUESTED', 'DISMISSED', 'PENDING'}


def _check(condition):
    if not condition:
        raise ValueError('review_snapshot_invalid')


def _validate(data, repository_id):
    _check(type(data) is dict and set(data) == {'repository_id', 'checked_at', 'partial', 'rows'})
    _check(data['repository_id'] == repository_id and type(data['partial']) is bool)
    _check(type(data['rows']) is list and len(data['rows']) <= 5)
    stamp = data['checked_at']
    _check(type(stamp) is str and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)', stamp))
    measured = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
    _check(0 <= (datetime.now(timezone.utc) - measured).total_seconds() <= MAX_AGE)
    numbers = set()
    for row in data['rows']:
        _check(type(row) is dict and set(row) == {'number', 'head', 'base', 'draft', 'states', 'participants'})
        number = row['number']
        _check(type(number) is int and 0 < number < 2**53 and number not in numbers)
        numbers.add(number)
        _check(type(row['draft']) is bool)
        for sha in (row['head'], row['base']):
            _check(type(sha) is str and re.fullmatch('[a-f0-9]{40}', sha) and sha != '0' * 40)
        states = row['states']
        _check(type(states) is dict and states.keys() <= _STATES)
        _check(all(type(count) is int and count > 0 for count in states.values()) and sum(states.values()) <= 1000)
        _check(type(row['participants']) is int and 0 <= row['participants'] <= states.get('APPROVED', 0))
    return data


@dataclass(frozen=True)
class ReviewSource:
    repository_id: str
    path: str
    directory: Path
    settings: dict

    @property
    def binding(self):
        return digest([self.repository_id, self.path, self.settings])

    def snapshot(self):
        info = self.directory.lstat()
        _check(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077)
        return self.directory / (self.repository_id + '.reviews.json')

    def read(self):
        try:
            path = self.snapshot()
            _check(path.lstat().st_nlink == 1)
            record = strict_json(read_private_configuration(path, maximum_bytes=8192))
            _check(type(record) is dict and set(record) == {'binding', 'data'} and record['binding'] == self.binding)
            return _validate(record['data'], self.repository_id)
        except (ValueError, OSError, TypeError, RecursionError):
            raise RuntimeFault('github_reviews_unavailable', 503) from None

    def write(self, snapshot, data):
        payload = canonical_json({'binding': self.binding, 'data': _validate(data, self.repository_id)})
        with tempfile.NamedTemporaryFile(dir=self.directory, delete=False) as file:
            tmp = Path(file.name)
            try:
                file.write(payload.encode('utf-8'))
                file.flush()
                os.replace(tmp, snapshot)
            finally:
                tmp.unlink(missing_ok=True)


def configured_sources(config):
    raw = config.get('github_review_sources', {})
    if not isinstance(raw, dict):
        raise RuntimeFault('github_review_configuration_invalid')
    if not raw:
        return {}
    from .github_review_reader import validate_github_review_settings
    repositories = {repository_identity(row)[0]: row for row in config['repositories']}
    sources = {}
    for key, entry in raw.items():
        if key not in repositories or type(entry) is not dict:
            raise RuntimeFault('github_review_configuration_invalid')
        settings = dict(entry)
        directory = settings.pop('cache_dir', None)
        if type(directory) is not str or '\x00' in directory or not Path(directory).is_absolute():
            raise RuntimeFault('github_review_configuration_invalid')
        repository = repositories[key]
        validate_github_review_settings(repository, settings)
        sources[key] = ReviewSource(key, repository['path'], Path(directory), settings)
    return sources


def _authorized(config, repository_id, subject):
    from .bootstrap import configured_policy
    user = configured_policy(config).principal({'sub': subject}, config['oidc']['issuer'])
    if not user.permits(repository_id, 'operator'):
        raise RuntimeFault('operator_authority_required', 403)
    source = configured_sources(config).get(repository_id)
    if source is None:
        raise RuntimeFault('github_reviews_not_configured', 404)
    repository, = [r for r in config['repositories'] if repository_identity(r)[0] == repository_id]
    return source, repository, user.actor


def refresh(config, repository_id, subject):
    """Single writer per repository. Failed or revoked reads invalidate the last copy."""
    from .bootstrap import load_config
    from .github_review_reader import read_github_reviews
    source, repository, actor = _authorized(config, repository_id, subject)
    snapshot = source.snapshot()
    lock = snapshot.with_suffix('.lock')
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        _check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.geteuid())
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            data = read_github_reviews(repository, source.settings)
            current = load_config(config['_config_path'])
            if _authorized(current, repository_id, subject) != (source, repository, actor):
                raise RuntimeFault('github_review_configuration_changed', 409)
            source.write(snapshot, data)
            return {'checked_at': data['checked_at'], 'count': len(data['rows']), 'partial': data['partial']}
        except BaseException:
            snapshot.unlink(missing_ok=True)
            raise
    finally:
        os.close(fd)
