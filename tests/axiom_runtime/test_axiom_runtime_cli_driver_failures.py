"""Actual CLI failure presentation with explicitly synthetic dependency faults.

Real Psycopg exception classes; only connect is replaced. Minimal lease answers
reach later errors, not a real database, lock, owner or production acceptance.
"""
import base64
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CANARY = 'SYNTHETIC-PRIVATE-DRIVER-ERROR'


def synthetic_fault_probe(mode, config_path, observations_path):
    sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'services/control-center-api')]
    calls = []
    if mode == 'sqlite_without_driver':
        class NoOptionalDriver:
            def find_spec(self, fullname, path=None, target=None):
                if fullname == 'psycopg' or fullname.startswith('psycopg.'):
                    raise AssertionError('SQLite failure tried to import optional driver')
        sys.meta_path.insert(0, NoOptionalDriver())
    else:
        import psycopg

        class Cursor:
            def __init__(self, value): self.value = value
            def fetchone(self): return self.value

        class Connection:
            def __init__(self, index): self.index = index

            def execute(self, query, parameters=()):
                row = {'event': 'execute', 'connection': self.index, 'sql': query}
                calls.append(row)
                if self.index == 1:
                    if query == 'SET statement_timeout = 5000':
                        row['SYN_response'] = None
                        return Cursor(None)
                    if ('pg_try_advisory_lock' in query
                            or 'SELECT EXISTS(SELECT 1 FROM pg_locks' in query):
                        row['SYN_response'] = [True]
                        return Cursor((True,))
                    raise AssertionError('Unexpected synthetic lease SQL')
                if mode == 'bootstrap_cleanup':
                    if not query.startswith('SELECT 1 FROM pg_tables '):
                        raise AssertionError('Unexpected synthetic bootstrap SQL')
                    row['SYN_response'] = None
                    return Cursor(None)
                row['fault'] = 'psycopg.ProgrammingError'
                raise psycopg.ProgrammingError(CANARY)

            def close(self):
                row = {'event': 'close', 'connection': self.index}
                calls.append(row)
                if self.index == 2 and mode == 'bootstrap_cleanup':
                    row['fault'] = 'psycopg.OperationalError'
                    raise psycopg.OperationalError(CANARY)

        def connect(*args, **kwargs):
            index = 1 + sum(row['event'] == 'connect' for row in calls)
            row = {'event': 'connect', 'connection': index}
            calls.append(row)
            if mode == 'lease_connect' or index == 2 and mode.endswith('_connect'):
                row['fault'] = 'psycopg.OperationalError'
                raise psycopg.OperationalError(CANARY)
            if index == 2 and mode == 'unexpected_exception':
                row['fault'] = 'builtins.RuntimeError'
                raise RuntimeError('SYNTHETIC-unexpected-programming-error')
            return Connection(index)

        psycopg.connect = connect
    args = ['worker', '--config', config_path, '--once']
    if mode.startswith('operator_'):
        from lib.axiom_runtime.contracts import repository_identity
        config = json.loads(Path(config_path).read_text())
        repository_id = repository_identity(config['repositories'][0])[0]
        config['oidc']['grants'] = {'SYN-operator': {repository_id: ['operator']}}
        Path(config_path).write_text(json.dumps(config))
        args = ['recover-original-attempts', '--config', config_path,
                '--repository-id', repository_id, '--subject', 'SYN-operator',
                '--idempotency-key', 'SYN-only']
    sys.argv = [str(ROOT/'scripts/axiom_runtime.py'), *args]
    try:
        runpy.run_path(sys.argv[0], run_name='__main__')
    finally:
        Path(observations_path).write_text(json.dumps({
            'mode': mode, 'inputs': 'synthetic', 'calls': calls,
            'real_driver_exception_classes': mode != 'sqlite_without_driver',
            'real_database_or_network_access': False,
            'optional_driver_loaded': 'psycopg' in sys.modules,
            'only_dependency_replaced': 'psycopg.connect' if mode != 'sqlite_without_driver' else None}))


class CLIDriverFailureTests(unittest.TestCase):
    def invoke(self, mode):
        with tempfile.TemporaryDirectory(prefix='axiom-SYN-driver-error-') as name:
            folder = Path(name)
            state = folder/'state'; state.mkdir(mode=0o700)
            config = {'state_root': str(state), 'database': {
                'driver': 'postgresql', 'dsn': 'host=do-not-connect.invalid dbname=SYN_ONLY'},
                'evidence_key_base64': base64.b64encode(bytes(range(32))).decode(),
                'repositories': [{'provider': 'github', 'instance': 'https://github.invalid',
                                  'native_id': '1', 'path': 'SYN/project'}],
                'oidc': {'issuer': 'https://issuer.invalid', 'audience': 'SYN-audience',
                         'jwks_url': 'https://issuer.invalid/jwks'},
                'originals': {'quota_bytes': 64*1024**2, 'max_original_bytes': 32*1024**2,
                              'deployment_id': 'SYN-deployment', 'key_id': 'SYN-master'}}
            if mode == 'sqlite_without_driver':
                config['database'] = {'driver': 'sqlite'}
                broken = state/'runtime.sqlite3'
                broken.write_bytes(('SYNTHETIC-not-SQLite-'+CANARY).encode())
                broken.chmod(0o600)
            path = folder/'runtime.json'; path.write_text(json.dumps(config)); path.chmod(0o600)
            observations = folder/'observations.json'
            result = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()),
                '--SYN-fault-probe', mode, str(path), str(observations)],
                capture_output=True, timeout=15,
                env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
            self.assertTrue(observations.is_file(), result.stderr)
            return result, json.loads(observations.read_text()), str(folder)

    def assert_bounded(self, result, private_root):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b'')
        self.assertLess(len(result.stderr), 1024)
        self.assertIn(b'[reason=runtime_configuration_or_operation_failed]', result.stderr)
        for private in (CANARY, private_root, 'Traceback', 'do-not-connect.invalid'):
            self.assertNotIn(private.encode(), result.stderr)

    def test_driver_faults_at_lease_late_connect_statement_and_cleanup_are_bounded(self):
        for mode in ('lease_connect', 'bootstrap_connect', 'bootstrap_statement',
                     'bootstrap_cleanup', 'operator_connect', 'operator_statement'):
            with self.subTest(mode=mode):
                result, observations, private_root = self.invoke(mode)
                self.assert_bounded(result, private_root)
                calls = observations['calls']
                self.assertTrue(any(row.get('fault') for row in calls))
                if mode != 'lease_connect':
                    self.assertTrue(any(row['event'] == 'close' and row['connection'] == 1 for row in calls))
                if mode in ('bootstrap_statement', 'operator_statement', 'bootstrap_cleanup'):
                    self.assertTrue(any(row['event'] == 'close' and row['connection'] == 2 for row in calls))
                if mode == 'bootstrap_statement':
                    self.assertTrue(any('pg_tables' in row.get('sql', '') for row in calls))

    def test_sqlite_failure_does_not_import_optional_postgres_driver(self):
        result, observations, private_root = self.invoke('sqlite_without_driver')
        self.assert_bounded(result, private_root)
        self.assertFalse(observations['optional_driver_loaded'])

    def test_unexpected_programming_error_is_not_converted_to_operating_failure(self):
        result, observations, _ = self.invoke('unexpected_exception')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b'Traceback', result.stderr)
        self.assertIn(b'SYNTHETIC-unexpected-programming-error', result.stderr)
        self.assertNotIn(b'[reason=runtime_configuration_or_operation_failed]', result.stderr)
        self.assertTrue(any(row.get('fault') == 'builtins.RuntimeError' for row in observations['calls']))


if __name__ == '__main__':
    if sys.argv[1:2] == ['--SYN-fault-probe']:
        synthetic_fault_probe(*sys.argv[2:])
    else:
        unittest.main()
