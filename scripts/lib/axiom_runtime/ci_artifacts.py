"""Bounded acquisition and archive verification shared by every CI adapter.

Downloads retain their original bytes. Archive safety and content hashes do not
prove producer identity, job association, governance acceptance or latest state.
"""
from __future__ import annotations

from dataclasses import dataclass
import io
import http.client
import time
from pathlib import PurePosixPath
import stat
from typing import TYPE_CHECKING
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener
import zipfile
import zlib

from lib.portable.adapters import NoRedirect
from .contracts import JobCancelled, RuntimeFault
from .http_deadlines import _DeadlineHTTPSHandler

if TYPE_CHECKING:
    from .ci import CIObservation

MAX_ARCHIVE_BYTES = 16 * 1024 * 1024
MAX_EXPANDED_BYTES = 16 * 1024 * 1024
MAX_MEMBERS = 256


def streaming_timeout(seconds):
    """Only operator-configured streaming downloads may exceed five minutes."""
    if type(seconds) is not int or not 1 <= seconds <= 1800:
        raise RuntimeFault('ci_download_deadline_invalid', 503)
    return seconds


def https_origin(url, *, origin_only=False):
    try:
        parsed = urlsplit(url)
        if (type(url) is not str or parsed.scheme != 'https' or not parsed.hostname
                or parsed.username is not None or parsed.password is not None or parsed.port == 0
                or parsed.fragment or any(char.isspace() or ord(char) < 32 for char in url)
                or chr(92) in url or '%' in parsed.netloc
                or origin_only and (parsed.path or parsed.query)):
            raise ValueError()
        return 'https://' + parsed.netloc
    except (ValueError, TypeError, AttributeError):
        raise RuntimeFault('ci_download_origin_invalid', 503) from None


class HTTPSArtifactTransport:
    """Explicit origins, TLS verification, no proxy inheritance or bearer redirects."""

    def __init__(self, *, total_timeout=60.0):
        if type(total_timeout) not in (int, float) or not 0 < total_timeout <= 300:
            raise RuntimeFault('ci_download_deadline_invalid', 503)
        self.total_timeout = total_timeout

    def download(self, url, *, headers, redirect_origins=(), cancelled=lambda: False):
        output = io.BytesIO()
        self.download_to(url, output, maximum_bytes=MAX_ARCHIVE_BYTES, headers=headers,
                         redirect_origins=redirect_origins, cancelled=cancelled)
        return output.getvalue()

    def download_to(self, url, sink, *, maximum_bytes, headers, redirect_origins=(),
                    cancelled=lambda: False, stream_timeout_seconds=None):
        # Trusted composition selects this bounded streaming port. No request
        # can enlarge the existing byte-returning download contract.
        if (type(maximum_bytes) is not int or not 1 <= maximum_bytes <= 2 * 1024**3 + 128 * 1024**2
                or not callable(getattr(sink, 'write', None))):
            raise RuntimeFault('ci_download_budget_invalid', 503)
        https_origin(url)
        if type(redirect_origins) not in (list, tuple) or len(redirect_origins) > 16:
            raise RuntimeFault('ci_download_origins_invalid', 503)
        allowed = {https_origin(origin, origin_only=True) for origin in redirect_origins}
        timeout = self.total_timeout if stream_timeout_seconds is None else streaming_timeout(stream_timeout_seconds)
        deadline = time.monotonic() + timeout
        def check():
            if cancelled():
                raise JobCancelled(cleanup_confirmed=True)
            if time.monotonic() >= deadline:
                raise RuntimeFault('ci_download_deadline_exceeded', 504)
        opener = build_opener(NoRedirect, ProxyHandler({}), _DeadlineHTTPSHandler(check, deadline))
        selected_headers = dict(headers)
        for hop in range(4):
            check()
            try:
                with opener.open(Request(url, headers=selected_headers, method='GET'), timeout=min(10, max(.001, deadline - time.monotonic()))) as response:
                    if response.status != 200:
                        raise RuntimeFault('ci_download_status_invalid', 502)
                    total = 0
                    while True:
                        check()
                        chunk = response.read(min(65536, maximum_bytes + 1 - total))
                        if not chunk:
                            return total
                        total += len(chunk)
                        if total > maximum_bytes:
                            raise RuntimeFault('ci_archive_byte_limit', 413)
                        if sink.write(chunk) != len(chunk):
                            raise RuntimeFault('ci_download_sink_incomplete', 503)
            except HTTPError as error:
                try:
                    if error.code not in (301, 302, 303, 307, 308):
                        raise RuntimeFault('ci_download_http_' + str(error.code), 503) from None
                    target = error.headers.get('Location', '')
                    if https_origin(target) not in allowed:
                        raise RuntimeFault('ci_download_redirect_not_allowed', 502)
                    if hop == 3:
                        raise RuntimeFault('ci_download_redirect_limit', 502)
                    url = target
                    # Signed storage URLs receive no deployment credential, even
                    # when a redirect returns to the original API origin.
                    selected_headers = {'Accept': 'application/octet-stream', 'User-Agent': 'axiom-runtime/2'}
                finally:
                    error.close()
            except (URLError, TimeoutError, OSError, http.client.HTTPException):
                raise RuntimeFault('ci_download_transport_failed', 502) from None
        raise RuntimeFault('ci_download_redirect_limit', 502)


@dataclass(frozen=True)
class CIJob:
    id: str
    name: str
    status: str


@dataclass(frozen=True)
class CIArtifact:
    id: str
    name: str
    job_id: str | None
    run_id: str
    revision: str
    expired: bool
    digest: str | None = None


@dataclass(frozen=True)
class CICatalog:
    observation: CIObservation
    jobs: tuple[CIJob, ...]
    artifacts: tuple[CIArtifact, ...]


def verified_members(raw, *, cancelled=lambda: False):
    """Validate the entire ZIP in memory before storing anything; never extract."""
    if type(raw) is not bytes or len(raw) > MAX_ARCHIVE_BYTES:
        raise RuntimeFault('ci_archive_byte_limit', 413)
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos = archive.infolist()
            if not infos or len(infos) > MAX_MEMBERS:
                raise RuntimeFault('ci_archive_member_limit', 413)
            names, folded, files, total = set(), set(), [], 0
            for info in infos:
                if cancelled():
                    raise JobCancelled(cleanup_confirmed=True)
                name = info.filename
                path = PurePosixPath(name.rstrip('/'))
                mode = info.external_attr >> 16
                if (not name or len(name) > 512 or info.orig_filename != name
                        or path.is_absolute() or chr(92) in name or ':' in name or '%' in name
                        or any(ord(char) < 32 or ord(char) == 127 for char in name)
                        or any(part in ('', '.', '..') for part in name.rstrip('/').split('/'))
                        or str(path) != name.rstrip('/') or info.flag_bits & 1
                        or stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)
                        or stat.S_ISDIR(mode) and not info.is_dir()
                        or stat.S_ISREG(mode) and info.is_dir()
                        or info.is_dir() and (info.file_size != 0 or info.CRC != 0)
                        or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    raise RuntimeFault('ci_archive_unsafe_member', 422)
                normalized = str(path)
                if normalized in names or normalized.casefold() in folded:
                    raise RuntimeFault('ci_archive_duplicate_member', 422)
                names.add(normalized)
                folded.add(normalized.casefold())
                total += info.file_size
                if (total > MAX_EXPANDED_BYTES or info.file_size > MAX_EXPANDED_BYTES
                        or info.file_size > max(1, info.compress_size) * 1000):
                    raise RuntimeFault('ci_archive_expansion_limit', 413)
                if not info.is_dir():
                    files.append(info)
            # Refuse file/directory conflicts independent of archive ordering.
            file_names = {info.filename for info in files}
            if any(str(parent) in file_names for info in infos for parent in PurePosixPath(info.filename).parents):
                raise RuntimeFault('ci_archive_path_conflict', 422)
            members = []
            for info in files:
                if cancelled():
                    raise JobCancelled(cleanup_confirmed=True)
                with archive.open(info) as stream:
                    content = stream.read(info.file_size + 1)
                if len(content) != info.file_size:
                    raise RuntimeFault('ci_archive_size_mismatch', 422)
                members.append((info.filename, content))
            if not members:
                raise RuntimeFault('ci_archive_empty', 422)
            return members
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError, ValueError, zlib.error) as error:
        if isinstance(error, RuntimeFault):
            raise
        raise RuntimeFault('ci_archive_invalid', 422) from None
