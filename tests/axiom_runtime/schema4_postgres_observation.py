"""Bounded SYN CI diagnostics, never an admission or result-status capability.

Only the existing CI setup administrator may open the separate control DB.
Nothing here grants privileges to the owner or changes a runtime module.
"""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
import unittest

import schema4_postgres_fixture as fixture

SAMPLES, SAMPLE_BYTES = 3000, 16 * 1024 * 1024
EVENTS, EVENT_BYTES = 4096, 4 * 1024 * 1024
WINDOW_NS, PERIOD = 60 * 10**9, .02
SAFE_FILES = ('binding.json', 'admin.jsonl', 'lifecycle.jsonl', 'summary.json')
ADMIN_QUERY = ('SELECT datid,pid,backend_start,backend_type,state,usesysid=%s '
               'FROM pg_stat_activity WHERE datid=ANY(%s) ORDER BY datid,pid LIMIT 65')


def failure_code(error, phase):
    import psycopg
    timeouts = (TimeoutError, psycopg.errors.QueryCanceled,
                getattr(psycopg.errors, 'ConnectionTimeout', TimeoutError))
    return phase + '_timeout' if isinstance(error, timeouts) else phase + '_observation_failed'


class Lines:
    def __init__(self, path, count, size):
        self.maximum, self.bytes_maximum = count, size
        self.count, self.bytes, self.exhausted = 0, 0, False
        self.lock = threading.Lock()
        self.stream = path.open('x')

    def append(self, value):
        raw = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n'
        size = len(raw.encode())
        with self.lock:
            if self.stream.closed or self.count >= self.maximum or self.bytes + size > self.bytes_maximum:
                self.exhausted = True
                return False
            self.stream.write(raw)
            self.stream.flush()
            self.count += 1
            self.bytes += size
            return True

    def status(self):
        return {'records': self.count, 'bytes': self.bytes, 'exhausted': self.exhausted}

    def close(self):
        with self.lock:
            self.stream.close()


def generation(guard, samples, oid):
    """PID alone never establishes a generation; samples carry whole query bounds."""
    answers = []
    for row in guard['rows']:
        sightings = [(sample, value) for sample in samples for value in sample['rows']
                     if value['database_oid'] == oid and value['pid'] == row['pid']]
        exact = [(sample, value) for sample, value in sightings
                 if row['backend_start'] is not None and value['backend_start'] == row['backend_start']]
        bracket = []
        if (row['backend_start'] is None and type(guard['started_ns']) is int and
            type(guard['finished_ns']) is int):
            before = [(s, v) for s, v in sightings if s['finished_ns'] <= guard['started_ns'] and v['backend_start']]
            after = [(s, v) for s, v in sightings if s['started_ns'] >= guard['finished_ns'] and v['backend_start']]
            prior_starts = {value['backend_start'] for _, value in before}
            bracket = [(sample, value) for sample, value in after if value['backend_start'] in prior_starts]
        matched = exact or bracket
        answers.append({'pid': row['pid'], 'relation': 'same_generation' if matched else
                        'candidate_pid_only' if sightings else 'not_observed',
                        'basis': 'exact_start' if exact else 'admin_bracket' if bracket else 'unknown',
                        'admin_backend_start': matched[-1][1]['backend_start'] if matched else None,
                        'backend_type': matched[-1][1]['backend_type'] if matched else None,
                        'role_equals_owner': matched[-1][1]['role_equals_owner'] if matched else None})
    return answers


class Observation:
    def __init__(self, directory, source, workflow):
        self.directory = Path(directory)
        self.directory.mkdir(mode=0o700)
        self.state = {'profile': 'SYN-schema4-ci-observation-v1', 'status': 'not_started',
                      'source_sha': source if re.fullmatch('[0-9a-f]{40}', source) else None,
                      'workflow_sha': workflow if re.fullmatch('[0-9a-f]{40}', workflow) else None,
                      'errors': [], 'phase': 'initial_preflight', 'correlation_is_authority': False}
        self.admin = self.events = None
        try:
            self.admin = Lines(self.directory / 'admin.jsonl', SAMPLES, SAMPLE_BYTES)
            self.events = Lines(self.directory / 'lifecycle.jsonl', EVENTS, EVENT_BYTES)
        except BaseException:
            for stream in (self.admin, self.events):
                if stream is not None:
                    try:
                        stream.close()
                    except BaseException:
                        pass
            raise
        self.samples, self.clients = [], {}
        self.first_guard = None
        self.stop_event, self.wake = threading.Event(), threading.Event()
        self.thread, self.db, self.started_ns = None, None, None
        self.thread_started = False
        self.lock = threading.Lock()
        self.oids, self.names, self.owner_oid, self.nonce = {}, {}, None, None
        self.profile_installed, self.closed = False, False
        if self.state['source_sha'] is None or self.state['workflow_sha'] is None:
            self.error('source_binding_unavailable')

    def error(self, code):
        if code not in self.state['errors'] and len(self.state['errors']) < 8:
            self.state['errors'].append(code)

    def write(self, name, value):
        (self.directory / name).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')

    def start(self, dsn, names, nonce, claim, *, expected_port=5432):
        import psycopg
        from psycopg.conninfo import conninfo_to_dict
        parts = conninfo_to_dict(dsn)
        if (type(expected_port) is not int or not 1 <= expected_port <= 65535 or
            set(parts) - {'host', 'port', 'dbname', 'user', 'password'} or
            tuple(parts.get(k) for k in ('host', 'port', 'dbname', 'user')) !=
                ('127.0.0.1', str(expected_port), 'axiom_test', 'postgres') or
            not re.fullmatch('[0-9a-f]{32}', nonce) or
            claim != 'AXIOM exclusive schema4 SYN test ' + nonce or
            names != {kind: 'axiom_schema4_test_' + kind + '_' + nonce[:8] for kind in fixture.KINDS}):
            raise ValueError('diagnostic_scope_refused')
        # New diagnostic connection only: existing owner/runtime limits unchanged.
        self.db = psycopg.connect(dsn, autocommit=True, connect_timeout=5,
                                 options='-c lock_timeout=1500 -c statement_timeout=2000')
        if ((self.db.info.host, self.db.info.port) != ('127.0.0.1', expected_port) or
            not 170000 <= self.db.info.server_version < 180000 or
            self.db.execute('SELECT current_database(),current_user,rolsuper FROM pg_roles WHERE rolname=current_user').fetchone()
                != ('axiom_test', 'postgres', True)):
            raise ValueError('diagnostic_control_refused')
        rows = self.db.execute("SELECT oid,datname,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') "
                               'FROM pg_database WHERE datname=ANY(%s)', (list(names.values()),)).fetchall()
        if (len(rows) != 4 or {r[1] for r in rows} != set(names.values()) or
            any(type(r[0]) is not int or r[0] <= 0 or r[2:] != (fixture.OWNER, claim) for r in rows)):
            raise ValueError('diagnostic_database_refused')
        role = self.db.execute('SELECT oid,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls '
                               'FROM pg_roles WHERE rolname=%s', (fixture.OWNER,)).fetchone()
        if not role or type(role[0]) is not int or role[0] <= 0 or len(role) != 6 or any(v is not False for v in role[1:]):
            raise ValueError('diagnostic_owner_refused')
        self.oids = {kind: next(r[0] for r in rows if r[1] == name) for kind, name in names.items()}
        if len(set(self.oids.values())) != 4:
            raise ValueError('diagnostic_oid_refused')
        self.names, self.nonce, self.owner_oid = names, nonce[:8], role[0]
        self.started_ns = time.monotonic_ns()
        self.state.update(status='observing', task_database_oids=self.oids,
                          control_database='axiom_test', nonce=self.nonce,
                          window_started_ns=self.started_ns, window_limit_ns=self.started_ns + WINDOW_NS,
                          loopback_port=expected_port,
                          run_id=self.run_number('GITHUB_RUN_ID'),
                          run_attempt=self.run_number('GITHUB_RUN_ATTEMPT'),
                          owner_privileges_unchanged=True)
        self.write('binding.json', {key: value for key, value in self.state.items() if key != 'errors'})
        self.install_profile()
        if fixture._OBSERVATION is not None:
            raise ValueError('diagnostic_recorder_already_installed')
        fixture._OBSERVATION = self
        self.thread = threading.Thread(target=self.worker, name='SYN-schema4-control-observer', daemon=True)
        try:
            self.thread.start()
        except BaseException:
            # CPython may already have spawned a native thread while start()
            # is interrupted in _started.wait(), before ident becomes visible.
            self.thread_started = True if self.thread.ident is not None else None
            if self.thread_started is None:
                self.error('observer_thread_start_unknown')
            raise
        self.thread_started = True

    @staticmethod
    def run_number(key):
        value = os.environ.get(key, '')
        return int(value) if re.fullmatch('[1-9][0-9]{0,19}', value) else None

    def active(self):
        return self.started_ns is not None and not self.stop_event.is_set() and time.monotonic_ns() - self.started_ns < WINDOW_NS

    def sample(self):
        started = time.monotonic_ns()
        rows = self.db.execute(ADMIN_QUERY, (self.owner_oid, list(self.oids.values()))).fetchall()
        finished = time.monotonic_ns()
        if len(rows) > 65:
            raise ValueError('diagnostic_rows_refused')
        projected = []
        for oid, pid, stamp, kind, state, owner in rows:
            if oid not in self.oids.values() or fixture._pid(pid) is None:
                raise ValueError('diagnostic_row_refused')
            projected.append({'database_oid': oid, 'pid': pid, 'backend_start': fixture._started(stamp),
                'backend_type': kind if type(kind) is str and kind in fixture._BACKEND_TYPES else 'unknown',
                'state': state if type(state) is str and state in fixture._STATES else 'unknown',
                'role_equals_owner': owner if type(owner) is bool else None})
        value = {'started_ns': started, 'finished_ns': finished, 'rows': projected,
                 'row_limit_reached': len(rows) == 65}
        if len(rows) == 65:
            self.error('row_limit_reached')
        if not self.admin.append(value):
            self.error('sample_budget_reached')
            self.stop_event.set()
            return
        self.samples.append(value)

    def worker(self):
        try:
            while self.active():
                self.sample()
                if self.admin.count >= SAMPLES:
                    self.error('sample_budget_reached')
                    break
                self.wake.wait(PERIOD)
                self.wake.clear()
            if not self.stop_event.is_set() and not self.active():
                self.error('observation_window_ended')
        except Exception as error:
            self.error(failure_code(error, 'admin'))
        finally:
            self.stop_event.set()
            try:
                self.db.close()
            except Exception:
                self.error('admin_close_failed')

    def guard(self, kind, nonce, phase, rows, started, finished):
        if nonce != self.nonce or kind not in self.oids:
            return
        if not self.active():
            self.error('guard_outside_window')
            return
        with self.lock:
            if self.first_guard is not None:
                return
            safe = []
            if type(rows) is not list or len(rows) > 9:
                self.error('guard_shape_unavailable')
                return
            if type(started) is not int or type(finished) is not int or not 0 <= started <= finished:
                self.error('guard_time_unavailable')
                started = finished = None
            for row in rows[:8]:
                if type(row) not in (tuple, list) or len(row) != 4:
                    self.error('guard_shape_unavailable')
                    return
                pid, backend_type, state, stamp = row
                safe.append({'pid': fixture._pid(pid), 'backend_start': fixture._started(stamp),
                             'raw_start_null': stamp is None,
                             'raw_start_valid_type': type(stamp) is datetime})
            self.first_guard = {'database_role': kind, 'phase': phase if phase in fixture._PHASES else 'unknown',
                                'started_ns': started, 'finished_ns': finished,
                                'rows': safe, 'truncated': len(rows) > 8}
        # Wake an already connected reader. Never await it in the refusal path.
        self.wake.set()

    def install_profile(self):
        import psycopg
        from lib.axiom_runtime.store import PostgresStore
        if sys.getprofile() is not None or threading.getprofile() is not None:
            self.error('existing_profile_preserved')
            return
        self.codes = (psycopg.Connection.connect.__code__, psycopg.Connection.close.__code__, psycopg.Cursor.fetchone.__code__)
        self.origins = (fixture.Mapping.connection.__wrapped__.__code__, PostgresStore._connect.__code__)
        self.remember = fixture._remember_connection.__code__
        self.profile_installed = True
        sys.setprofile(self.profile)
        threading.setprofile(self.profile)

    def event(self, event, record, **extra):
        if not self.events.append({'event': event, 'at_ns': time.monotonic_ns(), 'phase': self.state['phase'],
            'thread_name': 'heartbeat' if threading.current_thread().name == 'axiom-job-lease' else
                           'main' if threading.current_thread() is threading.main_thread() else 'other',
            **record, **extra}):
            self.error('lifecycle_budget_reached')

    def profile(self, frame, event, arg):
        caller = None
        try:
            code = frame.f_code
            if code not in self.codes:
                return
            if not self.active() or self.events.exhausted:
                sys.setprofile(None)
                return
            if code is self.codes[0] and event == 'return':
                import psycopg
                if not isinstance(arg, psycopg.Connection):
                    return
                kind = next((k for k, name in self.names.items() if name == arg.info.dbname), None)
                if kind is None:
                    return
                caller = frame.f_back
                origin = ('mapping' if caller and caller.f_code is self.origins[0] else
                          'runtime' if caller and caller.f_code is self.origins[1] else 'other')
                record = {'pid': fixture._pid(arg.info.backend_pid), 'database_role': kind,
                          'origin': origin, 'backend_start': None}
                self.clients[id(arg)] = record
                self.event('open', record)
            elif code is self.codes[1]:
                db = frame.f_locals.get('self')
                record = self.clients.get(id(db))
                if record is not None and event in ('call', 'return'):
                    self.event('close_' + event, record, actual_closed=db.closed)
                    if event == 'return' and db.closed:
                        self.clients.pop(id(db), None)
            elif code is self.codes[2] and event == 'return':
                caller = frame.f_back
                if caller and caller.f_code is self.remember and type(arg) is tuple and len(arg) == 1:
                    record = self.clients.get(id(caller.f_locals.get('db')))
                    if record is not None:
                        record['backend_start'] = fixture._started(arg[0])
                        self.event('existing_helper_start', record)
        except Exception:
            self.error('lifecycle_observation_failed')
        finally:
            del caller
            del frame

    def result_class(self):
        observation = self
        class Result(unittest.TextTestResult):
            def startTest(self, test):
                try:
                    if test.__class__.__name__ != 'NativePostgreSQLAssuranceHistoryTests':
                        observation.finish('history_class_finished')
                    else:
                        observation.state['phase'] = test._testMethodName if re.fullmatch('test_[a-z0-9_]{1,180}', test._testMethodName) else 'unknown'
                except Exception:
                    observation.error('harness_observation_failed')
                super().startTest(test)
        return Result

    def finish(self, reason='step_finally'):
        if self.closed:
            return
        self.closed = True
        try:
            self.stop_event.set()
            self.wake.set()
            if fixture._OBSERVATION is self:
                fixture._OBSERVATION = None
            if self.profile_installed:
                if sys.getprofile() == self.profile:
                    sys.setprofile(None)
                if threading.getprofile() == self.profile:
                    threading.setprofile(None)
            if self.thread is not None and self.thread_started:
                self.thread.join(timeout=8)
            elif self.db is not None:
                try:
                    self.db.close()
                except Exception:
                    self.error('admin_close_failed')
            alive = None if self.thread is not None and self.thread_started is None else (
                self.thread is not None and self.thread.is_alive())
            if self.admin.count == 0:
                self.error('no_admin_samples')
            self.state.update(status='finished', end_reason=reason, finished_ns=time.monotonic_ns(),
                observer_thread_started=self.thread_started, observer_thread_alive=alive,
                observer_thread_handle_status='unknown' if alive is None else 'running' if alive else 'closed',
                samples=self.admin.status(), lifecycle=self.events.status(),
                remaining_client_records=len(self.clients), first_guard=self.first_guard,
                generation=generation(self.first_guard, self.samples, self.oids[self.first_guard['database_role']]) if self.first_guard else [])
            if alive:
                self.error('observer_not_stopped')
            self.write('summary.json', self.state)
            self.admin.close()
            self.events.close()
        except Exception:
            # Diagnostic failures must never replace a test result/exception.
            print('schema4_observation_finalization_unavailable', file=sys.stderr)
        finally:
            for stream in (self.admin, self.events):
                try:
                    stream.close()
                except Exception:
                    pass


class Unavailable:
    def result_class(self):
        return unittest.TextTestResult

    def finish(self, reason='step_finally'):
        pass


def start_observation(directory, source, workflow, dsn, names, nonce, claim, *, expected_port=5432):
    observation = None
    try:
        observation = Observation(directory, source, workflow)
        observation.start(dsn, names, nonce, claim, expected_port=expected_port)
        return observation
    except Exception as error:
        print('schema4_observation_unavailable', file=sys.stderr)
        if observation is not None:
            observation.error(failure_code(error, 'setup'))
            observation.finish('setup_unavailable')
        return Unavailable()
    except BaseException:
        if observation is not None:
            observation.error('setup_interrupted')
            try:
                observation.finish('setup_interrupted')
            except BaseException:
                pass
        raise
