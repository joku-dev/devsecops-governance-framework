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

    def test_timing_is_bounded_numeric_and_does_not_replace_primary_timeout(self):
        line = b'SYN producer ms history_capture 1 32 21 9 10 2 3 4 5\n'
        timeout = subprocess.TimeoutExpired([], 600, stderr=(
            line * 300 + b'SYN producer ms history_capture 1 79 31 12 20 3 8 7 6\n'
            b'SYN producer ms history_capture 1 1234567890 0 0 0 0 0 0 0\n'
            b'SYN producer ms claims 1 1 2 3 4 5 6 7 8 SYNTHETIC-token\n'
            b'SYN producer ms secret 1 1 2 3 4 5 6 7 8\n'
            b'SYN producer ms claims 1 1 2 3 4 5 6 7 \xff\n'
            b'SYN producer stage race_setup\n'
            b'SYN producer ms race_setup 1 1 2 3 4 5 6 7 8'))
        self.run_child.side_effect = [self.ok, timeout]
        self.clean.side_effect = RuntimeError('SYNTHETIC-password')
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            self.invoke()
        self.assertIs(caught.exception, timeout)
        stage, timing, cleanup = timeout.__notes__
        self.assertIn('last stage race_setup', stage)
        self.assertEqual(timing.split(': ')[1], 'history_capture 1 79 31 12 20 3 8 7 6')
        self.assertEqual(cleanup, 'SYN schema4 producer cleanup also failed')
        self.clean.assert_called_once_with()

    def test_timing_is_reconstructed_only_for_new_postgres_child(self):
        timed = subprocess.CompletedProcess([], 0, '',
            'SYNTHETIC-password\nSYN producer ms claims 0 42 17 0 0 0 0 0 0\n')
        self.run_child.return_value = timed
        with redirect_stderr(io.StringIO()) as out:
            self.invoke(postgres=False)
            self.assertEqual(out.getvalue(), '')
            self.invoke()
        self.assertEqual(len(out.getvalue().splitlines()), 1)
        self.assertNotIn('password', out.getvalue())
        self.assertIn('claims 0 42 17 0 0 0 0 0 0', out.getvalue())

    def test_unavailable_monitor_retains_clock_and_existing_tool(self):
        import schema4_producer_timing as timing
        from unittest.mock import Mock
        occupied = Mock()
        occupied.use_tool_id.side_effect = ValueError('occupied')
        for monitor in (None, occupied):
            with patch.object(timing.sys, 'monitoring', monitor, create=True), redirect_stderr(io.StringIO()) as out:
                observation = timing.Timing()
                observation.attach(lambda: None, lambda: None, lambda: None)
                observation.mark('opening')
                observation.close()
            self.assertIn('opening 0 ', timing.summary(out.getvalue(), producer._STAGES))
        occupied.register_callback.assert_not_called()
        occupied.free_tool_id.assert_not_called()

    def test_local_monitor_measures_completed_calls_and_leaves_other_threads_out(self):
        import sys
        import threading
        import schema4_producer_timing as timing
        if not hasattr(sys, 'monitoring') or sys.monitoring.get_tool(4) is not None:
            observation = timing.Timing()
            observation.attach(lambda: None, lambda: None, lambda: None)
            self.assertIsNone(observation.monitor)
            with redirect_stderr(io.StringIO()) as out:
                observation.mark('claims')
            self.assertIn('claims 0 ', timing.summary(out.getvalue(), producer._STAGES))
            return
        def execute(query):
            if query == 'fail':
                raise ValueError('SYNTHETIC-secret')
            return True
        def closure():
            return execute('SYNTHETIC-password')
        def heartbeat():
            closure()
            return execute('COMMIT')
        observation = timing.Timing()
        with redirect_stderr(io.StringIO()) as out:
            try:
                observation.attach(execute, closure, heartbeat)
                observation.mark('claims')
                observation.last -= 31_000_000_000
                with self.assertRaises(ValueError):
                    execute('fail')
                self.assertTrue(heartbeat())
                self.assertEqual(len(out.getvalue().splitlines()), 2)
                thread = threading.Thread(target=heartbeat)
                thread.start()
                thread.join()
                self.assertEqual(observation.calls, {'sql': 1, 'commit': 1})
            finally:
                observation.close()
            heartbeat()
            self.assertEqual(observation.calls, {'sql': 1, 'commit': 1})
        self.assertIsNone(sys.monitoring.get_tool(4))
        self.assertNotIn('SYNTHETIC', out.getvalue())
        self.assertIn('claims 1 ', timing.summary(out.getvalue(), producer._STAGES))
