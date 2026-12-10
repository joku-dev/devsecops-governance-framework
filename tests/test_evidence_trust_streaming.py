"""The common digest helper must consume bounded chunks of actual file bytes."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib.evidence_trust import compute_sha256


class EvidenceTrustStreamingTests(unittest.TestCase):
    def test_digest_of_original_larger_than16mib_uses_bounded_reads(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'original.bin'
            chunk = b'actual original bytes\n' * 32768
            expected = hashlib.sha256()
            with path.open('wb') as stream:
                for _ in range(32): stream.write(chunk); expected.update(chunk)
            self.assertGreater(path.stat().st_size, 16 * 1024**2)
            opened = path.open('rb'); reads = []
            class Reader:
                def __enter__(self): return self
                def __exit__(self, *_): opened.close()
                def read(self, size=-1):
                    if not 0 < size <= 1024**2: raise AssertionError('unbounded original read')
                    reads.append(size)
                    return opened.read(size)
            class Original:
                def open(self, mode):
                    if mode != 'rb': raise AssertionError('unexpected mode')
                    return Reader()
                def read_bytes(self): raise AssertionError('whole-file allocation forbidden')
            self.assertEqual(expected.hexdigest(), compute_sha256(Original()))
            self.assertGreater(len(reads), 16)
            self.assertTrue(opened.closed)


if __name__ == '__main__': unittest.main()
