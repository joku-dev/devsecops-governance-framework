"""Synthetic child failures. No live database, keys or provider access."""
import io
import subprocess
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

import test_axiom_runtime_producer_semantic_claim as producer


class ProducerDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.run_child = self.enterContext(patch.object(producer.subprocess, 'run'))
        self.real_cleanup = producer._clean_producer_database
        self.clean = self.enterContext(patch.object(producer, '_clean_producer_database'))
        self.ok = subprocess.CompletedProcess([], 0, '', '')

    def invoke(self, postgres=True):
        producer._run_producers((('a', 'old'), ('b', 'new')), 'key', 'dir', {}, postgres)

    def test_timeout_remains_primary_when_preflight_refuses(self):
        timeout = subprocess.TimeoutExpired([], 600, stderr=(
            b'SYN producer stage claims\nSYN producer stage history_capture\n'
            b'SYN producer stage SYNTHETIC-password\n\xff'))
        self.run_child.side_effect = [self.ok, timeout]
        self.clean.side_effect = RuntimeError('SYNTHETIC-password')
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            self.invoke()
        self.assertIs(caught.exception, timeout)
        self.assertEqual(timeout.__notes__, [
            'SYN producer new timed out, last stage history_capture',
            'SYN schema4 producer cleanup also failed'])
        self.clean.assert_called_once_with()
        self.assertEqual([call.kwargs['timeout'] for call in self.run_child.call_args_list], [600, 600])

    def test_first_child_failure_stops_second_and_hides_untrusted_output(self):
        self.run_child.return_value = subprocess.CompletedProcess(
            [], 7, 'SYNTHETIC-password', 'SYN producer stage claims\nSYNTHETIC-password')
        with self.assertRaisesRegex(AssertionError, '^SYN producer old exited 7, last stage claims$'):
            self.invoke()
        self.run_child.assert_called_once()
        self.clean.assert_called_once_with()

    def test_success_cannot_mask_failed_cleanup(self):
        self.run_child.return_value = self.ok
        self.clean.side_effect = RuntimeError('explicit_schema4_disposable_postgres_refused')
        with self.assertRaisesRegex(RuntimeError, 'explicit_schema4_disposable_postgres_refused'):
            self.invoke()
        self.assertEqual([c.args[0][-1] for c in self.run_child.call_args_list], ['old', 'new'])
        self.clean.assert_called_once_with()

    def test_sqlite_timeout_without_progress_does_not_touch_postgres(self):
        self.run_child.side_effect = subprocess.TimeoutExpired([], 600)
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            self.invoke(postgres=False)
        self.assertEqual(caught.exception.__notes__, ['SYN producer old timed out, last stage unknown'])
        self.clean.assert_not_called()

    def test_guard_sequence_and_preflight_refusal(self):
        with patch('schema4_postgres_fixture.load') as load:
            self.real_cleanup()
            mapping = load.return_value
            mapping.clean.assert_called_once_with(('main',))
            mapping.preflight.assert_called_once_with(('main',), empty=True)
            mapping.reset_mock()
            load.side_effect = RuntimeError('refused')
            with self.assertRaisesRegex(RuntimeError, 'refused'):
                self.real_cleanup()
            mapping.clean.assert_not_called()

    def test_progress_is_opt_in_and_limited_to_known_labels(self):
        with patch.dict(producer.os.environ, {}, clear=True), redirect_stderr(io.StringIO()) as out:
            producer._stage('opening')
            self.assertEqual(out.getvalue(), '')
            producer.os.environ['AXIOM_PRODUCER_COMPAT_POSTGRES'] = '1'
            for label in producer._STAGES:
                producer._stage(label)
                self.assertEqual(producer._last_stage(out.getvalue()), label)
        self.assertEqual(producer._last_stage('SYN producer stage claims extra'), 'unknown')
