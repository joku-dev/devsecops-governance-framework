"""Synthetic log fixtures only; no provider call, test execution or usage claim."""
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from lib.axiom_measurements.diagnostics import TAIL_BYTES, summarize


class ExistingLogDiagnostics(unittest.TestCase):
    def test_failure_identity_last_success_duration_and_private_excerpt(self):
        raw = ('test_before (case.Synthetic) ... ok\n'
               'FAIL: test_after (case.Synthetic)\n'
               'Traceback (most recent call last):\n  File "fixture.py", line 3\n'
               'AssertionError: SYNTHETIC_PRIVATE_DETAIL\nRan 2 tests in 1.250s\nFAILED (failures=1)\n')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'stderr.log'; path.write_text(raw)
            result = summarize(path, 'synthetic focused test')
            self.assertEqual(result['affected_test'], 'test_after (case.Synthetic)')
            self.assertEqual(result['last_successful_test'], 'test_before (case.Synthetic)')
            self.assertEqual(result['test_suite_seconds'], 1.25)
            self.assertEqual(result['error_type'], 'AssertionError')
            self.assertEqual(result['source_log']['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertNotIn('SYNTHETIC_PRIVATE_DETAIL', json.dumps(result))
            self.assertIn('SYNTHETIC_PRIVATE_DETAIL', summarize(path, 'test', private_excerpt=True)['private_excerpt'])
            self.assertEqual(path.read_text(), raw)
            self.assertEqual(result, summarize(path, 'synthetic focused test'))

    def test_gh_timestamp_and_unknown_progress_do_not_invent_test_or_wall_time(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'log'
            path.write_text('2026-12-14T01:00:00Z Ran 1 test in 0.125s\n2026-12-14T01:00:00Z OK\n')
            self.assertEqual(summarize(path, 'phase')['test_suite_seconds'], .125)
            path.write_text('....\nwaiting for worker\n')
            result = summarize(path, 'worker')
            for key in ('affected_test', 'last_successful_test', 'error_type', 'test_suite_seconds'):
                self.assertIsNone(result[key])
            path.write_text('Exception: SYN explicit base exception\n')
            self.assertEqual(summarize(path, 'phase')['error_type'], 'Exception')

    def test_hash_and_tail_cannot_diverge_between_two_reads(self):
        raw = b'SYN completed initial log\n'
        class AppendOnRewind(io.BytesIO):
            def seek(self, offset, whence=0):
                super().seek(0, 2)
                self.write(b'ValueError: SYN later writer\n')
                return super().seek(offset, whence)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'log'; path.write_bytes(raw)
            with patch.object(Path, 'open', return_value=AppendOnRewind(raw)):
                result = summarize(path, 'synthetic read race')
            self.assertEqual(result['source_log']['sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(result['source_log']['bytes'], len(raw))
            self.assertIsNone(result['error_type'])

    def test_bounded_tail_and_safe_command_reproduction_never_execute(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'log'; path.write_bytes(b'X' * (TAIL_BYTES + 50) + b'\nValueError: SYN failure\n')
            command = Path(folder) / 'command.json'
            command.write_text(json.dumps(['python', 'a file.py', '$(touch SHOULD_NOT_EXIST)']))
            result = summarize(path, 'phase', command_file=command)
            self.assertTrue(result['tail_truncated'])
            self.assertEqual(result['inspected_tail_bytes'], TAIL_BYTES)
            self.assertFalse(result['execution_performed'] or result['usage_recorded'])
            self.assertIn("'$(touch SHOULD_NOT_EXIST)'", result['reproduction_command'])
            command.write_text(json.dumps({'shell': 'invalid'}))
            with self.assertRaises(ValueError): summarize(path, 'phase', command_file=command)
            command.write_bytes(b'X' * (TAIL_BYTES + 1))
            with self.assertRaisesRegex(ValueError, 'bounded command file'):
                summarize(path, 'phase', command_file=command)
            command.unlink(); command.symlink_to(path)
            with self.assertRaisesRegex(ValueError, 'regular command file'):
                summarize(path, 'phase', command_file=command)

    def test_rejects_symlink_and_unbounded_phase(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'log'; path.write_text('ok')
            link = Path(folder) / 'link'; link.symlink_to(path)
            with self.assertRaises(ValueError): summarize(link, 'phase')
            for phase in ('', 'x' * 161, 'phase\nnext'):
                with self.assertRaises(ValueError): summarize(path, phase)

    def test_actual_cli_has_private_exclusive_output_and_never_opens_store(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder); log = folder / 'log'; log.write_text('ValueError: SYNTHETIC_PRIVATE_DETAIL\n')
            destination = folder / 'diagnostic.json'; store = folder / 'must-not-create.sqlite3'
            args = [sys.executable, '-B', str(ROOT / 'scripts/axiom_measurements.py'), '--store', str(store),
                    'diagnose', '--log', str(log), '--phase', 'synthetic CLI', '--output', str(destination)]
            result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(store.exists())
            self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)
            self.assertNotIn('SYNTHETIC_PRIVATE_DETAIL', result.stdout)
            original = destination.read_bytes()
            self.assertNotEqual(subprocess.run(args, cwd=ROOT, capture_output=True).returncode, 0)
            self.assertEqual(destination.read_bytes(), original)
            args[-1] = str(ROOT / '.diagnostic-output-must-be-refused.json')
            self.assertNotEqual(subprocess.run(args, cwd=ROOT, capture_output=True).returncode, 0)
            self.assertFalse(Path(args[-1]).exists())


if __name__ == '__main__':
    unittest.main()
