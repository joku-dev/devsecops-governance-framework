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
from lib.axiom_measurements.diagnostics import TAIL_BYTES, CONTEXT_BYTES, NATIVE_CONTEXT_PREFIX, native_intake_context, summarize


class ExistingLogDiagnostics(unittest.TestCase):
    def test_structured_context_survives_later_cleanup_without_bigger_tail_or_second_read(self):
        context = {'profile': 'axiom-native-intake-test/1', 'source_kind': 'assess_consolidated',
                   'job_error': 'native_manual_deadline_exceeded', 'elapsed_seconds': 91.25,
                   'phase_seconds': {'run_one': 90.75}, 'state': 'failed'}
        raw = ('2026-12-14T01:00:00Z '+NATIVE_CONTEXT_PREFIX+json.dumps(context)+'\n').encode()
        raw += b'container cleanup\n' * (TAIL_BYTES // 8)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'log'; path.write_bytes(raw)
            result = summarize(path, 'synthetic context before cleanup')
            self.assertTrue(result['tail_truncated']); self.assertEqual(result['inspected_tail_bytes'], TAIL_BYTES)
            self.assertEqual(result['native_intake_context']['source_kind'], 'assess_consolidated')
            self.assertEqual(result['native_intake_context']['job_error'], 'native_manual_deadline_exceeded')
            self.assertIsNone(result['native_intake_context']['handler_seconds'])
            self.assertEqual(result['source_log']['sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(path.read_bytes(), raw)

    def test_context_projection_discards_private_unknown_and_nonfinite_fields(self):
        raw = {'profile': 'axiom-native-intake-test/1', 'source_kind': 'SYN_PRIVATE',
            'job_error': 'SYN_PRIVATE', 'payload': 'SYN_PRIVATE', 'actor': 'SYN_PRIVATE',
            'report_job_id': '/SYN_PRIVATE', 'elapsed_seconds': float('nan'),
            'phase_seconds': {'run_one': 10**400, 'enqueue': -1},
            'events': [{'kind': 'started', 'actor': 'SYN_PRIVATE', 'data': 'SYN_PRIVATE', 'sequence': 1}],
            'receipt_slots': [{'slot': 'started', 'phase': 'started', 'raw_body': 'SYN_PRIVATE', 'present': True}]}
        value = native_intake_context(raw)
        self.assertNotIn('SYN_PRIVATE', json.dumps(value, allow_nan=False))
        self.assertIsNone(value['source_kind']); self.assertIsNone(value['elapsed_seconds'])
        self.assertIsNone(value['phase_seconds']['run_one'])
        self.assertEqual(value['events'], [{'sequence': 1, 'kind': 'started'}])
        self.assertIsNone(value['receipt_slots'][0]['phase'])
        self.assertIsNone(native_intake_context({'profile': 'unrecognized'}))

    def test_last_invalid_or_oversized_context_does_not_promote_older_context(self):
        valid = NATIVE_CONTEXT_PREFIX+json.dumps({'profile': 'axiom-native-intake-test/1', 'state': 'failed'})+'\n'
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'log'
            for suffix in ('{bad json}', json.dumps({'profile': 'axiom-native-intake-test/1', 'extra': 'X'*CONTEXT_BYTES})):
                path.write_text(valid+NATIVE_CONTEXT_PREFIX+suffix+'\n')
                result = summarize(path, 'synthetic invalid last context')
                self.assertTrue(result['native_context_marker_seen'])
                self.assertIsNone(result['native_intake_context'])

    def test_context_line_split_across_hash_chunks_has_one_consistent_observation(self):
        prefix = b'x\n' * (512*1024-5)
        body = NATIVE_CONTEXT_PREFIX+json.dumps({'profile': 'axiom-native-intake-test/1', 'state': 'failed'})
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'log'; path.write_bytes(prefix+body.encode())
            result=summarize(path, 'synthetic split context')
            self.assertEqual(result['native_intake_context']['state'], 'failed')
            self.assertEqual(result['source_log']['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_long_timestamp_prefix_cannot_leave_older_context_claimed_current(self):
        first = NATIVE_CONTEXT_PREFIX+json.dumps({'profile': 'axiom-native-intake-test/1', 'state': 'failed'})+'\n'
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'log'
            for length in (300, CONTEXT_BYTES+100):
                path.write_text(first+'2026-12-14T'+'x'*length+' '+NATIVE_CONTEXT_PREFIX+
                    json.dumps({'profile': 'axiom-native-intake-test/1', 'padding': 'X'*CONTEXT_BYTES})+'\n')
                result = summarize(path, 'synthetic overlong prefix')
                self.assertIsNone(result['native_intake_context'])
                self.assertEqual(result['native_context_prefix_unresolved'], length>CONTEXT_BYTES)
            path.write_text(first+'2026-12-14T01:00:00Z container cleanup '+'X'*(CONTEXT_BYTES*2)+'\n')
            result = summarize(path, 'synthetic long ordinary cleanup')
            self.assertEqual(result['native_intake_context']['state'], 'failed')
            self.assertFalse(result['native_context_prefix_unresolved'])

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
