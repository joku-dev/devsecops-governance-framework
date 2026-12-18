"""Synthetic deterministic counterprobes. No PostgreSQL or original history runs."""
from contextlib import redirect_stderr
import ast
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import create_autospec, patch

import schema4_postgres_fixture as fixture
import schema4_postgres_observation as subject
import test_axiom_runtime_schema4_postgres_fixture as guard_fixtures

NONCE = '83d69b23fc9683c7fe108635f86480f3'
CLAIM = 'AXIOM exclusive schema4 SYN test ' + NONCE
NAMES = {kind: 'axiom_schema4_test_' + kind + '_' + NONCE[:8] for kind in fixture.KINDS}
DSN = 'host=127.0.0.1 port=5432 dbname=axiom_test user=postgres password=SYNTHETIC-only'
STAMP = datetime(2026, 12, 15, tzinfo=timezone.utc)
SECRET = 'SYNTHETIC-must-never-be-rendered-password'


class AdminDouble:
    def __init__(self):
        self.info = SimpleNamespace(host='127.0.0.1', port=5432, server_version=170012)
        self.closed, self.statements = False, []
        self.identity = ('axiom_test', 'postgres', True)
        self.databases = [(10 + n, name, fixture.OWNER, CLAIM) for n, name in enumerate(NAMES.values())]
        self.role = (9, False, False, False, False, False)
        self.activity = [(10, 71, STAMP, 'client backend', 'idle', True)]

    def execute(self, query, parameters=None):
        self.statements.append((query, parameters))
        if query.startswith('SELECT current_database'):
            return SimpleNamespace(fetchone=lambda: self.identity)
        if query.startswith('SELECT oid,datname'):
            return SimpleNamespace(fetchall=lambda: self.databases)
        if query.startswith('SELECT oid,rolsuper'):
            return SimpleNamespace(fetchone=lambda: self.role)
        if query == subject.ADMIN_QUERY:
            return SimpleNamespace(fetchall=lambda: self.activity)
        raise AssertionError('unexpected synthetic admin SQL')

    def close(self):
        self.closed = True


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='axiom-SYN-schema4-observer-')
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / 'safe'
        self.observation = subject.Observation(self.directory, 'a' * 40, 'b' * 40)
        self.addCleanup(self.observation.finish)

    def validated(self, db=None, **changes):
        db = db or AdminDouble()
        with patch('psycopg.connect', return_value=db) as connect, \
             patch.object(self.observation, 'install_profile'), patch.object(subject.threading, 'Thread'):
            self.observation.start(changes.get('dsn', DSN), changes.get('names', NAMES),
                                   changes.get('nonce', NONCE), changes.get('claim', CLAIM),
                                   expected_port=changes.get('expected_port', 5432))
        # No worker was started by the synthetic double. All reads below are explicit.
        self.observation.thread = None
        return db, connect

    def test_existing_control_binding_is_read_only_separate_and_exact(self):
        db, connect = self.validated()
        self.assertEqual(self.observation.oids, dict(zip(fixture.KINDS, range(10, 14))))
        self.assertEqual(connect.call_count, 1)
        self.assertEqual(connect.call_args.kwargs['options'], '-c lock_timeout=1500 -c statement_timeout=2000')
        self.assertTrue(all(query.startswith('SELECT ') for query, _ in db.statements))
        self.assertNotIn(SECRET, (self.directory / 'binding.json').read_text())
        self.assertEqual(fixture._OBSERVATION, self.observation)
        self.observation.finish()
        self.assertTrue(db.closed)
        self.assertIsNone(fixture._OBSERVATION)

    def test_wrong_endpoint_nonce_names_and_options_refuse_before_connect(self):
        variants = [dict(dsn=DSN.replace('127.0.0.1', 'foreign.invalid')),
                    dict(dsn=DSN.replace('dbname=axiom_test', 'dbname=' + NAMES['main'])),
                    dict(dsn=DSN + ' options=-crole=postgres'), dict(expected_port=1234),
                    dict(nonce='f' * 32), dict(names={**NAMES, 'main': 'foreign'})]
        for variant in variants:
            with self.subTest(variant=variant), patch('psycopg.connect') as connect:
                with self.assertRaises(ValueError):
                    self.observation.start(variant.get('dsn', DSN), variant.get('names', NAMES),
                        variant.get('nonce', NONCE), CLAIM, expected_port=variant.get('expected_port', 5432))
                connect.assert_not_called()

    def test_wrong_control_database_claim_owner_or_role_refuses(self):
        variants = [lambda db: setattr(db, 'identity', (NAMES['main'], 'postgres', True)),
                    lambda db: setattr(db.info, 'port', 1234),
                    lambda db: setattr(db, 'databases', [(10, NAMES['main'], fixture.OWNER, CLAIM)]),
                    lambda db: setattr(db, 'role', (9, False, True, False, False, False)),
                    lambda db: setattr(db, 'role', (9, 0, False, False, False, False))]
        for mutate in variants:
            db = AdminDouble(); mutate(db)
            with self.subTest(mutate=mutate), patch('psycopg.connect', return_value=db):
                with self.assertRaises(ValueError):
                    self.observation.start(DSN, NAMES, NONCE, CLAIM)
            db.close()

    def test_sampling_redacts_values_and_does_not_skip_background_or_other_owner(self):
        db, _ = self.validated()
        db.activity = [(10, 71, STAMP, 'autovacuum worker', None, False),
                       (10, 72, SECRET, SECRET, SECRET, SECRET)]
        self.observation.sample()
        raw = (self.directory / 'admin.jsonl').read_text()
        self.assertNotIn(SECRET, raw)
        rows = json.loads(raw)['rows']
        self.assertEqual(rows[0]['backend_type'], 'autovacuum worker')
        self.assertIs(rows[0]['role_equals_owner'], False)
        self.assertEqual(rows[1]['backend_type'], 'unknown')
        self.assertIsNone(rows[1]['backend_start'])
        self.assertEqual(db.statements[-1], (subject.ADMIN_QUERY, (9, [10, 11, 12, 13])))

    def test_foreign_oid_and_excess_rows_never_enter_output(self):
        db, _ = self.validated()
        for rows in [[(99, 71, STAMP, 'client backend', 'idle', False)], db.activity * 66]:
            db.activity = rows
            with self.assertRaises(ValueError):
                self.observation.sample()
        self.assertEqual(self.observation.admin.count, 0)

    def test_first_guard_only_is_bounded_redacted_and_does_not_wait(self):
        self.validated()
        self.observation.guard('main', NONCE[:8], SECRET,
            [(71, SECRET, SECRET, SECRET)] * 9, 100, 120)
        first = self.observation.first_guard
        self.assertTrue(self.observation.wake.is_set())
        self.assertTrue(first['truncated'])
        self.assertEqual(len(first['rows']), 8)
        self.assertEqual(first['phase'], 'unknown')
        self.observation.guard('main', NONCE[:8], 'empty', [(72, '', '', STAMP)], 130, 140)
        self.assertIs(self.observation.first_guard, first)
        self.assertNotIn(SECRET, json.dumps(first))
        self.assertIsNone(first['rows'][0]['backend_start'])

    def test_missing_guard_clock_is_explicit_and_never_forms_a_bracket(self):
        self.validated()
        self.observation.guard('main', NONCE[:8], 'empty', [(71, '', '', None)], None, None)
        guard = self.observation.first_guard
        self.assertIn('guard_time_unavailable', self.observation.state['errors'])
        self.assertIsNone(guard['started_ns'])
        samples = [{'started_ns': start, 'finished_ns': start + 1,
                    'rows': [{'database_oid': 10, 'pid': 71, 'backend_start': 'A',
                              'backend_type': 'client backend', 'role_equals_owner': True}]} for start in (80, 130)]
        self.assertEqual(subject.generation(guard, samples, 10)[0]['relation'], 'candidate_pid_only')

    def test_expired_window_and_sample_event_limits_are_explicit(self):
        self.validated()
        self.observation.started_ns = time.monotonic_ns() - subject.WINDOW_NS
        self.observation.guard('main', NONCE[:8], 'empty', [], 1, 2)
        self.assertIsNone(self.observation.first_guard)
        self.assertIn('guard_outside_window', self.observation.state['errors'])
        self.observation.events.maximum = 1
        self.observation.event('open', {'pid': 71})
        self.observation.event('close_return', {'pid': 71})
        self.assertEqual(self.observation.events.count, 1)
        self.assertIn('lifecycle_budget_reached', self.observation.state['errors'])
        self.observation.admin.bytes_maximum = 1
        self.observation.sample()
        self.assertEqual(self.observation.admin.count, 0)
        self.assertIn('sample_budget_reached', self.observation.state['errors'])

    def test_worker_failure_and_close_error_are_redacted(self):
        db, _ = self.validated()
        with patch.object(self.observation, 'sample', side_effect=RuntimeError(SECRET)), \
             patch.object(db, 'close', side_effect=RuntimeError(SECRET)), redirect_stderr(io.StringIO()) as stderr:
            self.observation.worker()
            self.observation.finish()
        self.assertNotIn(SECRET, stderr.getvalue())
        summary = (self.directory / 'summary.json').read_text()
        self.assertNotIn(SECRET, summary)
        self.assertIn('admin_observation_failed', summary)
        self.assertIn('admin_close_failed', summary)

    def test_timeout_and_missing_samples_are_distinct_safe_states(self):
        self.validated()
        with patch.object(self.observation, 'sample', side_effect=TimeoutError(SECRET)):
            self.observation.worker()
        self.observation.finish()
        summary = (self.directory / 'summary.json').read_text()
        self.assertIn('admin_timeout', summary)
        self.assertIn('no_admin_samples', summary)
        self.assertNotIn(SECRET, summary)

    def test_existing_profile_is_preserved(self):
        callback = lambda frame, event, arg: None
        previous = sys.getprofile()
        try:
            sys.setprofile(callback)
            self.observation.install_profile()
            self.assertIs(sys.getprofile(), callback)
            self.assertIn('existing_profile_preserved', self.observation.state['errors'])
        finally:
            sys.setprofile(previous)

    def test_harness_keeps_success_failure_error_and_skip_status(self):
        def good(test): pass
        def bad(test): test.fail('SYNTHETIC expected assertion')
        def error(test): raise RuntimeError('SYNTHETIC expected error')
        def skipped(test): test.skipTest('SYNTHETIC expected skip')
        history = type('NativePostgreSQLAssuranceHistoryTests', (unittest.TestCase,),
                       {'test_good': good, 'test_bad': bad, 'test_error': error, 'test_skip': skipped})
        producer = type('SyntheticLaterProducer', (unittest.TestCase,), {'test_good': good})
        suite = unittest.TestSuite([history('test_good'), history('test_bad'), history('test_error'),
                                   history('test_skip'), producer('test_good')])
        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=self.observation.result_class()).run(suite)
        self.assertEqual((result.testsRun, len(result.failures), len(result.errors), len(result.skipped)), (5, 1, 1, 1))
        self.assertTrue(self.observation.closed)
        self.assertEqual(self.observation.state['end_reason'], 'history_class_finished')

    def test_harness_diagnostic_finish_exception_cannot_replace_success(self):
        case = unittest.FunctionTestCase(lambda: None)
        with patch.object(self.observation, 'finish', side_effect=RuntimeError(SECRET)):
            result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=self.observation.result_class()).run(case)
        self.assertEqual((result.testsRun, len(result.errors), len(result.failures)), (1, 0, 0))
        self.assertIn('harness_observation_failed', self.observation.state['errors'])


class FailureBoundaryTests(unittest.TestCase):
    def test_setup_interrupts_reraise_same_exception_after_resource_cleanup(self):
        for interruption in (KeyboardInterrupt(SECRET), SystemExit(29)):
            db = AdminDouble()
            prior_profile, prior_thread_profile, prior_hook = sys.getprofile(), threading.getprofile(), fixture._OBSERVATION
            def fail_start(thread):
                raise interruption
            with self.subTest(kind=type(interruption).__name__), tempfile.TemporaryDirectory() as temp, \
                 patch('psycopg.connect', return_value=db), patch.object(threading.Thread, 'start', new=fail_start):
                with self.assertRaises(type(interruption)) as caught:
                    subject.start_observation(Path(temp) / 'safe', 'a' * 40, 'b' * 40, DSN, NAMES, NONCE, CLAIM)
                self.assertIs(caught.exception, interruption)
                self.assertTrue(db.closed)
                self.assertIs(sys.getprofile(), prior_profile)
                self.assertIs(threading.getprofile(), prior_thread_profile)
                self.assertIs(fixture._OBSERVATION, prior_hook)
                summary = (Path(temp) / 'safe' / 'summary.json').read_text()
                self.assertIn('setup_interrupted', summary)
                self.assertNotIn(SECRET, summary)

    def test_partial_stream_setup_closes_first_stream_and_preserves_abort(self):
        original_lines, made = subject.Lines, []
        interruption = KeyboardInterrupt('SYNTHETIC stream setup abort')
        def lines(*args):
            if made:
                raise interruption
            writer = original_lines(*args); made.append(writer)
            return writer
        with tempfile.TemporaryDirectory() as temp, patch.object(subject, 'Lines', side_effect=lines):
            with self.assertRaises(KeyboardInterrupt) as caught:
                subject.start_observation(Path(temp) / 'safe', 'a' * 40, 'b' * 40, DSN, NAMES, NONCE, CLAIM)
            self.assertIs(caught.exception, interruption)
            self.assertTrue(made[0].stream.closed)

    def test_actual_workflow_setup_abort_still_removes_private_portal(self):
        import yaml
        source = Path(__file__).resolve().parents[2] / '.github/workflows/axiom-runtime.yml'
        workflow = yaml.safe_load(source.read_text())
        step = next(s for s in workflow['jobs']['postgres']['steps']
                    if s.get('name') == 'Qualify explicit schema4 accepted history and producer compatibility')
        code = '\n'.join(step['run'].splitlines()[1:-1])
        tree = ast.parse(code)
        # Execute the actual workflow's protection boundary, not a copied implementation.
        boundary = next(n for n in tree.body if isinstance(n, ast.Try) and any(
            isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id == 'start_observation'
            for c in ast.walk(ast.Module(body=n.body, type_ignores=[]))))
        for interruption in (KeyboardInterrupt('SYNTHETIC abort'), SystemExit(29)):
            with self.subTest(kind=type(interruption).__name__), tempfile.TemporaryDirectory() as temp, \
                 patch.dict(os.environ, {'RUNNER_TEMP': temp}):
                portal = Path(temp) / 'SYN-private-portal'; portal.write_text('SYNTHETIC config'); portal.chmod(0o600)
                abort = create_autospec(subject.start_observation, side_effect=interruption)
                checked = []
                ns = {'observation': None, 'start_observation': abort, 'load': lambda **kw: checked.append(kw),
                      'Path': Path, 'os': os, 'sys': sys, 'path': portal,
                      'base': DSN.replace('port=5432', 'port=5433'), 'names': NAMES, 'nonce': NONCE, 'claim': CLAIM}
                with self.assertRaises(type(interruption)) as caught:
                    exec(compile(ast.Module(body=[boundary], type_ignores=[]), '<actual-workflow-boundary>', 'exec'), ns)
                self.assertIs(caught.exception, interruption)
                abort.assert_called_once()
                self.assertEqual(abort.call_args.kwargs['expected_port'], 5433)
                self.assertFalse(portal.exists())
                self.assertEqual(checked, [{'empty': True}])

    def test_broken_diagnostic_clock_preserves_acceptance_and_single_refusal(self):
        doubles = guard_fixtures.BackendDiagnosticReaderTests(methodName='runTest'); doubles.setUp()
        try:
            for occupied in (False, True):
                for ticks in ((RuntimeError(SECRET), 120), (100, RuntimeError(SECRET)),
                              (RuntimeError(SECRET), RuntimeError(SECRET))):
                    db = doubles.connection(72, [(71, 'client backend', 'idle', STAMP)] if occupied else [])
                    with self.subTest(occupied=occupied), patch.object(fixture.time, 'monotonic_ns', side_effect=ticks), \
                         patch.object(fixture, '_OBSERVATION') as hook:
                        doubles.use(db, refused=occupied)
                        if occupied:
                            times = hook.guard.call_args.args[-2:]
                            self.assertIn(None, times)
                        else:
                            hook.guard.assert_not_called()
                    self.assertTrue(db.closed)
                    self.assertEqual(sum(q.startswith('SELECT pid,backend_type,state,backend_start') for q in db.statements), 1)
        finally:
            doubles.doCleanups()

    def test_real_unstarted_thread_failure_closes_admin_and_restores_hooks(self):
        db = AdminDouble()
        unstarted = []
        prior_profile, prior_thread_profile = sys.getprofile(), threading.getprofile()
        prior_hook = fixture._OBSERVATION
        def fail_start(thread):
            self.assertIsInstance(thread, threading.Thread)
            self.assertIsNone(thread.ident)
            unstarted.append(thread)
            raise RuntimeError(SECRET)
        with tempfile.TemporaryDirectory() as temp, patch('psycopg.connect', return_value=db), \
             patch.object(threading.Thread, 'start', new=fail_start), redirect_stderr(io.StringIO()) as stderr:
            recorder = subject.start_observation(Path(temp) / 'safe', 'a' * 40, 'b' * 40, DSN, NAMES, NONCE, CLAIM)
            self.assertIsInstance(recorder, subject.Unavailable)
            self.assertTrue(db.closed)
            self.assertEqual(len(unstarted), 1)
            self.assertFalse(unstarted[0].is_alive())
            self.assertIs(sys.getprofile(), prior_profile)
            self.assertIs(threading.getprofile(), prior_thread_profile)
            self.assertIs(fixture._OBSERVATION, prior_hook)
            summary = json.loads((Path(temp) / 'safe' / 'summary.json').read_text())
            self.assertIsNone(summary['observer_thread_started'])
            self.assertIsNone(summary['observer_thread_alive'])
            self.assertEqual(summary['observer_thread_handle_status'], 'unknown')
            self.assertIn('observer_thread_start_unknown', summary['errors'])
            self.assertIn('setup_observation_failed', summary['errors'])
            self.assertNotIn(SECRET, json.dumps(summary) + stderr.getvalue())
            result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=recorder.result_class()).run(
                unittest.FunctionTestCase(lambda: None))
            self.assertTrue(result.wasSuccessful())

    def test_successful_empty_guard_does_not_consult_diagnostic_capability(self):
        doubles = guard_fixtures.BackendDiagnosticReaderTests(methodName='runTest'); doubles.setUp()
        try:
            db = doubles.connection(72, [])
            with patch.object(fixture, '_OBSERVATION') as hook:
                doubles.use(db, refused=False)
                hook.guard.assert_not_called()
            self.assertEqual(sum(q.startswith('SELECT pid,backend_type,state,backend_start') for q in db.statements), 1)
            self.assertTrue(db.closed)
        finally:
            doubles.doCleanups()

    def test_diagnostic_exception_keeps_exact_single_guard_query_and_refusal(self):
        doubles = guard_fixtures.BackendDiagnosticReaderTests(methodName='runTest'); doubles.setUp()
        try:
            db = doubles.connection(72, [(71, 'client backend', 'idle', STAMP)])
            hook = SimpleNamespace(guard=lambda *args: (_ for _ in ()).throw(RuntimeError(SECRET)))
            with patch.object(fixture, '_OBSERVATION', hook):
                diagnostic = doubles.use(db, refused=True)
            queries = [q for q in db.statements if q.startswith('SELECT pid,backend_type,state,backend_start')]
            self.assertEqual(queries, ['SELECT pid,backend_type,state,backend_start FROM pg_stat_activity '
                                      'WHERE datname=current_database() AND pid<>pg_backend_pid() ORDER BY pid LIMIT 9'])
            self.assertEqual(diagnostic['rows'][0]['pid'], 71)
            self.assertTrue(db.closed)
        finally:
            doubles.doCleanups()

    def test_factory_setup_failure_never_exports_driver_error_or_changes_harness(self):
        with tempfile.TemporaryDirectory() as temp, patch('psycopg.connect', side_effect=RuntimeError(SECRET)), \
             redirect_stderr(io.StringIO()) as stderr:
            recorder = subject.start_observation(Path(temp) / 'safe', 'a' * 40, 'b' * 40, DSN, NAMES, NONCE, CLAIM)
            self.assertIsInstance(recorder, subject.Unavailable)
            self.assertIs(recorder.result_class(), unittest.TextTestResult)
            self.assertNotIn(SECRET, stderr.getvalue())
            self.assertNotIn(SECRET, (Path(temp) / 'safe' / 'summary.json').read_text())


class GenerationTests(unittest.TestCase):
    def guard(self, stamp=None):
        return {'started_ns': 100, 'finished_ns': 120, 'rows': [{'pid': 71, 'backend_start': stamp}]}

    def sample(self, start, end, stamp, *, pid=71, oid=10):
        return {'started_ns': start, 'finished_ns': end, 'rows': [{'database_oid': oid, 'pid': pid,
            'backend_start': stamp, 'backend_type': 'client backend', 'role_equals_owner': True}]}

    def relation(self, samples, stamp=None):
        return subject.generation(self.guard(stamp), samples, 10)[0]

    def test_pid_only_missing_pre_observation_and_pid_reuse_remain_candidates(self):
        for samples in [[self.sample(130, 140, 'A')],
                        [self.sample(80, 90, 'A'), self.sample(130, 140, 'B')],
                        [self.sample(90, 110, 'A'), self.sample(130, 140, 'A')],
                        [self.sample(80, 90, None), self.sample(130, 140, None)]]:
            with self.subTest(samples=samples):
                result = self.relation(samples)
                self.assertEqual(result['relation'], 'candidate_pid_only')
                self.assertIsNone(result['admin_backend_start'])

    def test_only_exact_start_or_full_query_bracket_proves_generation(self):
        exact = self.relation([self.sample(130, 140, 'A')], 'A')
        bracket = self.relation([self.sample(80, 90, 'A'), self.sample(130, 140, 'A')])
        self.assertEqual((exact['relation'], exact['basis']), ('same_generation', 'exact_start'))
        self.assertEqual((bracket['relation'], bracket['basis']), ('same_generation', 'admin_bracket'))
        self.assertEqual(self.relation([self.sample(130, 140, 'B')], 'A')['relation'], 'candidate_pid_only')

    def test_other_database_or_pid_and_vanished_backend_are_not_observed(self):
        for samples in [[], [self.sample(130, 140, 'A', oid=99)], [self.sample(130, 140, 'A', pid=72)]]:
            self.assertEqual(self.relation(samples)['relation'], 'not_observed')
