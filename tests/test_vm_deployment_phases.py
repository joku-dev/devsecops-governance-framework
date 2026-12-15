"""SYNTHETIC controller events only. Never invoke a deployment or require Ansible."""
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / 'tests/integration'
spec = importlib.util.spec_from_file_location('vm_harness', INTEGRATION / 'run_vm_deployment.py')
harness = importlib.util.module_from_spec(spec)
saved_path = sys.path.copy()
try:
    spec.loader.exec_module(harness)
finally:
    sys.path[:] = saved_path

VALIDATED = ('validation', 'ok')
UNLOCK = ('unlock', 'ok')
REFUSED = ('recovery_refusal', 'failed')
RECOVERED = ('recovery_smoke', 'ok')
COLLISION = ('import', 'failed')
ACTIVATED = [('activate_smoke', 'ok'), ('receipt', 'ok')]
CALLBACK = INTEGRATION / 'vm_callbacks/axiom_vm_phases.py'
PHASES = ast.literal_eval(next(node.value for node in ast.parse(CALLBACK.read_text()).body
                              if isinstance(node, ast.Assign) and node.targets[0].id == 'PHASES'))


class VmPhases(unittest.TestCase):
    def test_closed_vocabulary_tracks_real_tasks(self):
        def task_names(node):
            if isinstance(node, list):
                for child in node:
                    yield from task_names(child)
            elif isinstance(node, dict):
                if 'name' in node:
                    yield node['name']
                for child in node.values():
                    yield from task_names(child)

        names = [name for path in (ROOT / 'infra/ansible').glob('*.yml')
                 for name in task_names(yaml.safe_load(path.read_text()))]
        self.assertEqual(len(PHASES), len(set(PHASES.values())))
        for name, phase in PHASES.items():
            self.assertEqual(names.count(name), 1, name)
            self.assertRegex(phase, r'^[a-z_]+$')

    def test_expected_refusals(self):
        for phase in ('activate_smoke', 'activate_start'):
            harness.check_action(1, 'install', 2, [VALIDATED, (phase, 'failed'),
                                                   ('recovery_disable', 'ok'), REFUSED, UNLOCK])
            harness.check_action(6, 'update', 2, [VALIDATED, (phase, 'failed'), RECOVERED, REFUSED, UNLOCK])
        harness.check_action(8, 'import-drafts', 2, [COLLISION, RECOVERED, REFUSED, UNLOCK])
        harness.check_action(9, 'import-drafts', 2, [('backup_verify', 'failed'), RECOVERED, REFUSED, UNLOCK])
        harness.check_action(11, 'rollback', 2, [VALIDATED, ('schema_guard', 'failed'), UNLOCK])

    def test_early_failure_or_incomplete_rescue_is_not_a_refusal(self):
        for events in (
            [('backup_verify', 'failed'), RECOVERED, REFUSED, UNLOCK],
            [('import', 'unreachable'), RECOVERED, REFUSED, UNLOCK],
            [COLLISION, REFUSED, UNLOCK],
            [COLLISION, ('recovery_smoke', 'skipped'), REFUSED, UNLOCK],
            [COLLISION, REFUSED, RECOVERED, UNLOCK],
            [COLLISION, RECOVERED, ('recovery_refusal', 'unreachable'), UNLOCK],
            [COLLISION, RECOVERED, REFUSED],
        ):
            with self.subTest(events=events), self.assertRaises(AssertionError):
                harness.check_action(8, 'import-drafts', 2, events)
        for code in (-15, 0, 1, 4, 124, 250):
            with self.subTest(code=code), self.assertRaises(AssertionError):
                harness.check_action(8, 'import-drafts', code, [COLLISION, RECOVERED, REFUSED, UNLOCK])
        with self.assertRaises(AssertionError):
            harness.check_action(11, 'rollback', 2, [('validation', 'failed'), UNLOCK])

    def test_positive_completion_is_required(self):
        harness.check_action(3, 'install', 0, [VALIDATED, ('unchanged_smoke', 'ok'), UNLOCK])
        harness.check_action(7, 'import-drafts', 0, [('import', 'ok'), *ACTIVATED, UNLOCK])
        for number, action, events in (
            (2, 'install', [*ACTIVATED, UNLOCK]),
            (3, 'install', [VALIDATED, *ACTIVATED, UNLOCK]),
            (4, 'update', [VALIDATED, ('receipt', 'ok'), UNLOCK]),
            (5, 'rollback', [VALIDATED, ('backup', 'failed'), *ACTIVATED, UNLOCK]),
            (7, 'import-drafts', [*ACTIVATED, UNLOCK]),
        ):
            with self.subTest(number=number), self.assertRaises(AssertionError):
                harness.check_action(number, action, 0, events)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.output = io.StringIO()

    def observe(self, packets, terminate=False):
        child = """
import os, signal, sys, time
print('AXIOM_VM_PHASE SYNTHETIC_PRIVATE', flush=True)
print('SYNTHETIC_STDERR', file=sys.stderr, flush=True)
for packet in sys.argv[2:]:
    os.write(int(os.environ['AXIOM_VM_PHASE_FD']), packet.replace('@', str(time.monotonic_ns())).encode())
if sys.argv[1] == 'kill':
    os.kill(os.getpid(), signal.SIGTERM)
"""
        log = self.directory / f'{len(list(self.directory.iterdir()))}.log'
        with contextlib.redirect_stdout(self.output):
            harness.observe_action([sys.executable, '-B', '-c', child, 'kill' if terminate else 'ok', *packets],
                                   {}, log, 2, 'install', 'a'*40, frozenset(PHASES.values()))
        return log

    def records(self):
        return [json.loads(line.split(' ', 1)[1]) for line in self.output.getvalue().splitlines()
                if line.startswith('AXIOM_VM_PHASE ')]

    def test_private_stream_and_monotonic_durations(self):
        log = self.observe([f'{phase} {status} @' for phase, result in [VALIDATED, *ACTIVATED, UNLOCK]
                            for status in ('start', result)])
        self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)
        self.assertIn('SYNTHETIC_PRIVATE', log.read_text())
        self.assertIn('SYNTHETIC_STDERR', log.read_text())
        self.assertNotIn('SYNTHETIC', self.output.getvalue())
        rows = self.records()
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[-1]['exit_code'], 0)
        self.assertEqual(rows[-1]['duration_ns'], rows[-1]['offset_ns'])
        for start, end in zip(rows[1:-1:2], rows[2:-1:2]):
            self.assertEqual(start['phase'], end['phase'])
            self.assertGreaterEqual(end['duration_ns'], 0)
            self.assertEqual(end['offset_ns'] - start['offset_ns'], end['duration_ns'])

    def test_abort_leaves_an_open_phase_without_success(self):
        with self.assertRaisesRegex(AssertionError, 'incomplete phase'):
            self.observe(['validation start @'], terminate=True)
        self.assertEqual([r['status'] for r in self.records()], ['start', 'start', 'exit'])
        self.assertLess(self.records()[-1]['exit_code'], 0)
        self.assertNotIn('expected exit', self.output.getvalue())

    def test_bad_channel_or_forged_stdout_cannot_satisfy_gate(self):
        for packets in ([], ['unknown start @'], ['unlock success @'], ['unlock ok @'],
                        ['validation start @', 'unlock start @'], ['unlock start 1'],
                        ['unlock start @', 'unlock ok @', 'unlock start @'], ['x'*100]):
            with self.subTest(packets=packets), self.assertRaises((ValueError, AssertionError)):
                self.observe(packets)
        self.assertNotIn('SYNTHETIC', self.output.getvalue())
        self.assertNotIn('expected exit', self.output.getvalue())
