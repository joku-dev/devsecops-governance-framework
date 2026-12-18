"""Bounded seekable ZIP verification for the versioned large-original profile.

No extraction, caller paths or whole-member buffers. The complete central
metadata is bounded BEFORE ZipFile loads it; every member is CRC-checked through
EOF before facts are returned. The caller retains the verified private stream.
"""
from dataclasses import dataclass
import hashlib
from pathlib import PurePosixPath
import stat
import struct
import unicodedata
import zipfile
import zlib
from .contracts import JobCancelled, RuntimeFault

CHUNK_BYTES = 1024 * 1024
MAX_ARCHIVE_BYTES = 2 * 1024**3 + 128 * 1024**2
MAX_MEMBER_BYTES = 2 * 1024**3
MAX_EXPANDED_BYTES = 16 * 1024**3
MAX_MEMBERS = 4096
MAX_DIRECTORY_BYTES = 4 * 1024**2


@dataclass(frozen=True)
class ArchiveLimits:
    max_archive_bytes: int
    max_expanded_bytes: int
    max_member_bytes: int
    max_members: int = 1024

    def validate(self):
        for value, maximum in ((self.max_archive_bytes, MAX_ARCHIVE_BYTES),
                               (self.max_expanded_bytes, MAX_EXPANDED_BYTES),
                               (self.max_member_bytes, MAX_MEMBER_BYTES),
                               (self.max_members, MAX_MEMBERS)):
            if type(value) is not int or not 1 <= value <= maximum:
                raise RuntimeFault('ci_streaming_budget_invalid', 503)
        return self


def _check(cancelled):
    if cancelled(): raise JobCancelled(cleanup_confirmed=True)


def _directory(source, size, limits):
    # Parse the bounded physical tail. _EndRecData64's private LOCATION field
    # has different meanings across supported CPython releases; it cannot bind
    # the actual classical EOCD or ZIP64 end positions for this contract.
    tail_size = min(size, 65535 + 22)
    source.seek(size - tail_size)
    tail = source.read(tail_size)
    offset = tail.rfind(b'PK\x05\x06')
    if offset < 0 or len(tail) - offset < 22:
        raise RuntimeFault('ci_streaming_directory_invalid', 422)
    signature, disk, directory_disk, disk_entries, entries, directory_size, directory_start, comment_size = struct.unpack_from('<4s4H2LH', tail, offset)
    end_position = size - tail_size + offset
    if (signature != b'PK\x05\x06' or disk != 0 or directory_disk != 0
            or disk_entries != entries or offset + 22 + comment_size != len(tail)):
        raise RuntimeFault('ci_streaming_directory_invalid', 422)
    directory_end = end_position
    locator_position = end_position - 20
    source.seek(max(0, locator_position))
    locator = source.read(20) if locator_position >= 0 else b''
    if locator[:4] == b'PK\x06\x07':
        _, zip64_disk, zip64_position, disk_count = struct.unpack('<4sLQL', locator)
        if zip64_disk != 0 or disk_count != 1 or zip64_position < 0 or zip64_position + 56 > locator_position:
            raise RuntimeFault('ci_streaming_directory_invalid', 422)
        source.seek(zip64_position)
        record = source.read(56)
        if len(record) != 56:
            raise RuntimeFault('ci_streaming_directory_invalid', 422)
        (zip64_signature, record_size, made, needed, zip64_disk, zip64_directory_disk,
         zip64_disk_entries, zip64_entries, zip64_size, zip64_start) = struct.unpack('<4sQ2H2L4Q', record)
        # The supported stdlib ZIP64 shape has the fixed44-byte end record.
        # Reject opaque extensible/multidisk records before any parser allocation.
        if (zip64_signature != b'PK\x06\x06' or record_size != 44
                or zip64_position + 12 + record_size != locator_position
                or zip64_disk != 0 or zip64_directory_disk != 0 or zip64_disk_entries != zip64_entries
                or entries != min(zip64_entries, 0xffff)
                or directory_size != min(zip64_size, 0xffffffff)
                or directory_start != min(zip64_start, 0xffffffff)):
            raise RuntimeFault('ci_streaming_directory_invalid', 422)
        entries, directory_size, directory_start = zip64_entries, zip64_size, zip64_start
        directory_end = zip64_position
    elif entries == 0xffff or directory_size == 0xffffffff or directory_start == 0xffffffff:
        raise RuntimeFault('ci_streaming_directory_invalid', 422)
    if (not 1 <= entries <= limits.max_members or directory_size > MAX_DIRECTORY_BYTES
            or directory_start + directory_size != directory_end):
        raise RuntimeFault('ci_streaming_directory_invalid', 422)
    source.seek(directory_start)
    remaining = directory_size; count = 0
    # Count actual bounded records; a forged EOCD count cannot cause ZipFile
    # to construct more metadata objects than the operator permits.
    while remaining:
        if remaining < zipfile.sizeCentralDir:
            raise RuntimeFault('ci_streaming_directory_invalid', 422)
        header = source.read(zipfile.sizeCentralDir)
        if len(header) != zipfile.sizeCentralDir or header[:4] != zipfile.stringCentralDir:
            raise RuntimeFault('ci_streaming_directory_invalid', 422)
        name_bytes, extra_bytes, comment_bytes = struct.unpack_from('<HHH', header, 28)
        variable = name_bytes + extra_bytes + comment_bytes
        record_bytes = zipfile.sizeCentralDir + variable
        count += 1
        if record_bytes > remaining or count > limits.max_members:
            raise RuntimeFault('ci_streaming_directory_invalid', 422)
        source.seek(variable, 1); remaining -= record_bytes
    if count != entries:
        raise RuntimeFault('ci_streaming_directory_invalid', 422)
    source.seek(0)


def verify_archive(source, *, limits, cancelled=lambda: False):
    limits.validate(); _check(cancelled)
    try:
        source.seek(0, 2); size = source.tell(); source.seek(0)
        if size > limits.max_archive_bytes or size < zipfile.sizeEndCentDir:
            raise RuntimeFault('ci_archive_byte_limit', 413)
        _directory(source, size, limits)
        archive_digest = hashlib.sha256()
        remaining = size
        while remaining:
            _check(cancelled); chunk = source.read(min(CHUNK_BYTES, remaining))
            if not chunk: raise RuntimeFault('ci_archive_size_mismatch', 422)
            archive_digest.update(chunk); remaining -= len(chunk)
        source.seek(0)
        with zipfile.ZipFile(source) as archive:
            infos = archive.infolist()
            if not 1 <= len(infos) <= limits.max_members:
                raise RuntimeFault('ci_archive_member_limit', 413)
            names, folded, files, total = set(), set(), [], 0
            for info in infos:
                _check(cancelled)
                name = info.filename; path = PurePosixPath(name.rstrip('/')); mode = info.external_attr >> 16
                if (not name or len(name) > 512 or info.orig_filename != name
                        or path.is_absolute() or any(char in name for char in ('\\', ':', '%'))
                        or any(ord(char) < 32 or ord(char) == 127 for char in name)
                        or any(part in ('', '.', '..') for part in name.rstrip('/').split('/'))
                        or str(path) != name.rstrip('/') or info.flag_bits & 1
                        or stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)
                        or stat.S_ISDIR(mode) and not info.is_dir() or stat.S_ISREG(mode) and info.is_dir()
                        or info.is_dir() and (info.file_size != 0 or info.CRC != 0)
                        or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    raise RuntimeFault('ci_archive_unsafe_member', 422)
                normalized = str(path); alias = unicodedata.normalize('NFC', normalized).casefold()
                if normalized in names or alias in folded:
                    raise RuntimeFault('ci_archive_duplicate_member', 422)
                names.add(normalized); folded.add(alias)
                total += info.file_size
                # This separate profile uses explicit absolute budgets, allowing
                # legitimate highly compressible image TARs without changing v1.
                if info.file_size > limits.max_member_bytes or total > limits.max_expanded_bytes:
                    raise RuntimeFault('ci_archive_expansion_limit', 413)
                if not info.is_dir(): files.append(info)
            file_names = {info.filename for info in files}
            if any(str(parent) in file_names for info in infos for parent in PurePosixPath(info.filename).parents):
                raise RuntimeFault('ci_archive_path_conflict', 422)
            if not files: raise RuntimeFault('ci_archive_empty', 422)
            members = []
            for info in files:
                actual = 0; sha512 = hashlib.sha512(); sha256 = hashlib.sha256()
                with archive.open(info) as reader:
                    while True:
                        _check(cancelled); chunk = reader.read(CHUNK_BYTES)
                        if not chunk: break
                        actual += len(chunk)
                        if actual > info.file_size or actual > limits.max_member_bytes:
                            raise RuntimeFault('ci_archive_size_mismatch', 422)
                        sha512.update(chunk); sha256.update(chunk)
                if actual != info.file_size: raise RuntimeFault('ci_archive_size_mismatch', 422)
                members.append({'name': info.filename, 'size_bytes': actual,
                    'content_digest': {'algorithm': 'sha512', 'value': sha512.hexdigest()}, 'sha256': sha256.hexdigest()})
            return {'schema_version': 1, 'profile': 'ci-original-archive-stream-v1',
                    'archive_size_bytes': size, 'archive_sha256': 'sha256:' + archive_digest.hexdigest(),
                    'members': members, 'expanded_bytes': total}
    except (RuntimeFault, JobCancelled):
        raise
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError, ValueError, zlib.error, TypeError):
        raise RuntimeFault('ci_archive_invalid', 422) from None
    finally:
        source.seek(0)
