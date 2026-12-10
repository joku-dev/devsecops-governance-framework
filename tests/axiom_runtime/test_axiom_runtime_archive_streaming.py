"""Large ZIP verification keeps metadata and member reads bounded."""
import hashlib
import io
from pathlib import Path
import stat
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from lib.axiom_runtime.archive_streaming import ArchiveLimits, MAX_ARCHIVE_BYTES, verify_archive
from lib.axiom_runtime.ci_artifacts import verified_members
from lib.axiom_runtime.contracts import JobCancelled, RuntimeFault


class ArchiveStreamingTests(unittest.TestCase):
    def limits(self, **changes):
        return ArchiveLimits(**{'max_archive_bytes': 64 * 1024**2, 'max_expanded_bytes': 128 * 1024**2,
                               'max_member_bytes': 64 * 1024**2, 'max_members': 128, **changes})

    def archive(self, rows):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for name, value in rows: archive.writestr(name, value)
        raw.seek(0); return raw

    def test_actual_32mib_member_streams_and_old_profile_remains_bounded(self):
        with tempfile.TemporaryFile() as raw:
            piece = b'large-image-layer' * 4096
            count = 32 * 1024**2 // len(piece) + 1
            expected = hashlib.sha512()
            with zipfile.ZipFile(raw, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
                with archive.open('images/subject.tar', 'w') as output:
                    for _ in range(count): output.write(piece); expected.update(piece)
            result = verify_archive(raw, limits=self.limits())
            self.assertGreater(result['expanded_bytes'], 32 * 1024**2)
            self.assertEqual(result['members'][0]['content_digest']['value'], expected.hexdigest())
            raw.seek(0)
            with self.assertRaises(RuntimeFault): verified_members(raw.read())

    def test_metadata_count_is_rejected_before_zip_objects_are_loaded(self):
        raw = self.archive([('safe.txt', b'raw')]).getvalue()
        value = bytearray(raw); offset = value.rfind(zipfile.stringEndArchive)
        struct.pack_into('<HH', value, offset + 8, 4097, 4097)
        with patch('lib.axiom_runtime.archive_streaming.zipfile.ZipFile', side_effect=AssertionError('must not allocate')):
            with self.assertRaisesRegex(RuntimeFault, 'directory_invalid'):
                verify_archive(io.BytesIO(value), limits=self.limits())

    def test_forged_smaller_eocd_count_cannot_bypass_object_precount(self):
        raw = self.archive([('one', b'a'), ('two', b'b')]).getvalue()
        value = bytearray(raw); offset = value.rfind(zipfile.stringEndArchive)
        struct.pack_into('<HH', value, offset + 8, 1, 1)
        with patch('lib.axiom_runtime.archive_streaming.zipfile.ZipFile', side_effect=AssertionError('must not allocate')):
            with self.assertRaisesRegex(RuntimeFault, 'directory_invalid'):
                verify_archive(io.BytesIO(value), limits=self.limits(max_members=1))

    def test_standard_zip64_eocd_uses_physical_locator_not_private_cpython_location(self):
        # A tiny standard-produced ZIP64 reproduces the genuine >2GiB layout.
        with patch.object(zipfile, 'ZIP64_LIMIT', 0):
            raw = self.archive([('subject.tar', b'actual ZIP64 content')]).getvalue()
        self.assertIn(b'PK\x06\x06', raw)
        self.assertIn(b'PK\x06\x07', raw)
        result = verify_archive(io.BytesIO(raw), limits=self.limits())
        self.assertEqual(result['members'][0]['size_bytes'], len(b'actual ZIP64 content'))
        self.assertEqual(result['members'][0]['sha256'], hashlib.sha256(b'actual ZIP64 content').hexdigest())
        # The locator must point to the exact physical fixed ZIP64 record.
        corrupt = bytearray(raw); position = corrupt.rfind(b'PK\x06\x07')
        struct.pack_into('<Q', corrupt, position + 8, 1)
        with self.assertRaisesRegex(RuntimeFault, 'directory_invalid'):
            verify_archive(io.BytesIO(corrupt), limits=self.limits())

    def test_member_aggregate_and_count_operator_limits_are_enforced(self):
        for changes in ({'max_member_bytes': 2}, {'max_expanded_bytes': 4}, {'max_members': 1}):
            with self.subTest(changes=changes):
                with self.assertRaises(RuntimeFault):
                    verify_archive(self.archive([('a', b'abc'), ('b', b'def')]), limits=self.limits(**changes))

    def test_unsafe_aliases_links_and_file_directory_conflicts(self):
        link = zipfile.ZipInfo('link'); link.create_system = 3; link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for rows in ([('../escape', b'x')], [('a', b'x'), ('A', b'y')],
                     [('e\u0301', b'x'), ('\u00e9', b'y')], [('a', b'x'), ('a/b', b'y')], [(link, b'target')]):
            with self.subTest(rows=rows):
                with self.assertRaises(RuntimeFault): verify_archive(self.archive(rows), limits=self.limits())

    def test_crc_corruption_and_trailing_content_are_rejected(self):
        raw = self.archive([('subject', b'meaningful original subject')]).getvalue()
        value = bytearray(raw)
        start = 30 + len('subject')
        value[start] ^= 0x40
        for changed in (bytes(value), raw + b'UNVERIFIED-TRAILER'):
            with self.assertRaises(RuntimeFault): verify_archive(io.BytesIO(changed), limits=self.limits())

    def test_cancel_and_invalid_budgets_are_not_silent(self):
        with self.assertRaises(JobCancelled):
            verify_archive(self.archive([('a', b'x')]), limits=self.limits(), cancelled=lambda: True)
        with self.assertRaises(RuntimeFault):
            verify_archive(self.archive([('a', b'x')]), limits=self.limits(max_archive_bytes=MAX_ARCHIVE_BYTES + 1))


if __name__ == '__main__': unittest.main()
