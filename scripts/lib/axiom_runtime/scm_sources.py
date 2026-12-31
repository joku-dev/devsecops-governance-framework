"""Read-only SCM source adapters with exact commit, tree and Git blob custody.

Provider observation is separate from signed producer provenance. Only configured
origins/credentials are used; response URLs and branch names are not selectors.
The 32 MiB source budget is explicit and does not change proposal/CI budgets.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
from pathlib import PurePosixPath
import re
from urllib.parse import quote, urlencode

from lib.portable_intake.operations import SCM
from .contracts import JobCancelled, RuntimeFault, repository_identity

MAX_SOURCE_BYTES = 32 * 1024 * 1024
MAX_SOURCE_RESPONSE_BYTES = 48 * 1024 * 1024


def validate_selector(value):
    if (type(value) is not dict or set(value) != {'commit', 'path'}
            or type(value['commit']) is not str
            or not re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', value['commit'])
            or type(value['path']) is not str):
        raise RuntimeFault('scm_source_selector_invalid')
    path = value['path']
    parts = PurePosixPath(path).parts
    if (not path or len(path) > 512 or len(parts) > 16 or str(PurePosixPath(path)) != path
            or path.startswith('/') or any(ord(char) < 33 or char in "\\:%?#" for char in path)
            or any(part in ('', '.', '..', '.git') for part in parts)):
        raise RuntimeFault('scm_source_path_invalid')
    return dict(value)


def _mapping(value):
    if type(value) is not dict:
        raise RuntimeFault('scm_source_response_invalid', 502)
    return value


def _blob_id(value):
    if type(value) is not str or not re.fullmatch('[a-f0-9]{40}', value):
        raise RuntimeFault('scm_source_git_sha1_required', 502)
    return value


def git_blob_sha1(raw: bytes) -> str:
    """Git object identity for SHA-1 repositories, separate from evidence digests."""
    return hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()


def _content(value, blob_id):
    _mapping(value)
    size = value.get('size')
    encoded = value.get('content')
    if (type(size) is not int or not 0 <= size <= MAX_SOURCE_BYTES
            or value.get('encoding') != 'base64' or type(encoded) is not str
            or len(encoded) > MAX_SOURCE_RESPONSE_BYTES):
        raise RuntimeFault('scm_source_content_invalid', 502)
    try:
        raw = base64.b64decode(encoded.replace('\n', '').replace('\r', ''), validate=True)
    except (ValueError, binascii.Error):
        raise RuntimeFault('scm_source_content_invalid', 502) from None
    if (len(raw) != size or len(raw) > MAX_SOURCE_BYTES
            or git_blob_sha1(raw) != blob_id):
        raise RuntimeFault('scm_source_blob_mismatch', 409)
    return raw


def _github(client, scm, selector):
    commit, path = selector['commit'], selector['path']
    observed = _mapping(client.get(scm.route + '/git/commits/' + commit))
    if observed.get('sha') != commit:
        raise RuntimeFault('scm_source_commit_mismatch', 409)
    tree_id = _blob_id(_mapping(observed.get('tree')).get('sha'))
    parts = path.split('/')
    for index, name in enumerate(parts):
        tree = _mapping(client.get(scm.route + '/git/trees/' + tree_id))
        entries = tree.get('tree')
        if (tree.get('sha') != tree_id or tree.get('truncated') is not False
                or type(entries) is not list or len(entries) > 10000
                or any(type(row) is not dict for row in entries)):
            raise RuntimeFault('scm_source_tree_incomplete', 409)
        matches = [row for row in entries if row.get('path') == name]
        if len(matches) != 1:
            raise RuntimeFault('scm_source_tree_path_missing', 404)
        entry = matches[0]
        identity = _blob_id(entry.get('sha'))
        if index < len(parts) - 1:
            if entry.get('type') != 'tree' or entry.get('mode') != '040000':
                raise RuntimeFault('scm_source_not_regular', 409)
            tree_id = identity
        elif entry.get('type') != 'blob' or entry.get('mode') not in ('100644', '100755'):
            raise RuntimeFault('scm_source_not_regular', 409)
    value = _mapping(client.get(scm.route + '/git/blobs/' + identity))
    if value.get('sha') != identity:
        raise RuntimeFault('scm_source_blob_mismatch', 409)
    return _content(value, identity), identity


def _gitlab(client, scm, selector):
    commit, path = selector['commit'], selector['path']
    observed = _mapping(client.get(scm.route + '/repository/commits/' + commit))
    if observed.get('id') != commit:
        raise RuntimeFault('scm_source_commit_mismatch', 409)
    parent = str(PurePosixPath(path).parent)
    query = {'ref': commit, 'recursive': 'false'}
    if parent != '.':
        query['path'] = parent
    entries = client.pages(scm.route + '/repository/tree?' + urlencode(query))
    if any(type(row) is not dict for row in entries):
        raise RuntimeFault('scm_source_tree_incomplete', 409)
    matches = [row for row in entries if row.get('path') == path]
    if len(matches) != 1:
        raise RuntimeFault('scm_source_tree_path_missing', 404)
    entry = matches[0]
    if entry.get('type') != 'blob' or entry.get('mode') not in ('100644', '100755'):
        raise RuntimeFault('scm_source_not_regular', 409)
    identity = _blob_id(entry.get('id'))
    value = _mapping(client.get(scm.route + '/repository/files/' + quote(path, safe='') + '?' + urlencode({'ref': commit})))
    if (value.get('file_path') != path or value.get('commit_id') != commit
            or value.get('blob_id') != identity):
        raise RuntimeFault('scm_source_file_context_mismatch', 409)
    return _content(value, identity), identity


def read_source(registry, repository, selector, *, cancelled):
    from .providers import HTTPSJSONTransport, ProviderHTTPError, _Client
    selector = validate_selector(selector)
    repository_id, profile, config, _, _, _ = registry._selection(repository)
    if cancelled():
        raise JobCancelled(cleanup_confirmed=True)
    # The larger explicit budget applies only to this read-only source port.
    transport = registry.transport
    if type(transport) is HTTPSJSONTransport:
        transport = HTTPSJSONTransport(total_timeout=transport.total_timeout,
                                       max_response_bytes=MAX_SOURCE_RESPONSE_BYTES)
    client = _Client(profile, config, transport, cancelled)
    scm = SCM(profile, client)
    adapters = {'github': _github, 'gitlab': _gitlab}
    selected = adapters.get(profile['provider'])
    if selected is None:
        raise RuntimeFault('scm_source_provider_unsupported', 503)
    try:
        scm.check_identity()
        raw, blob_id = selected(client, scm, selector)
        if cancelled():
            raise JobCancelled(cleanup_confirmed=True)
    except (RuntimeFault, JobCancelled):
        raise
    except ProviderHTTPError as error:
        raise RuntimeFault('scm_source_http_' + str(error.status), 404 if error.status == 404 else 502) from None
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        raise RuntimeFault('scm_source_response_invalid', 502) from None
    return raw, {'schema_version': 1, 'profile': 'scm-original-v1',
        'repository_id': repository_id, 'repository': repository_identity(repository)[1],
        'commit': selector['commit'], 'path': selector['path'], 'git_blob_sha1': blob_id,
        'content_sha512': 'sha512:' + hashlib.sha512(raw).hexdigest(),
        'sha256': 'sha256:' + hashlib.sha256(raw).hexdigest(), 'size_bytes': len(raw),
        'custody': 'provider_observed_repository_commit_blob',
        'producer_attestation': 'not_verified', 'governance_assessment': False,
        'blocking_authorized': False}
