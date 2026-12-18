"""Actual domain manual records retain their historical graph in signed recovery.

Synthetic provider observations; real OPA, durable handlers, encrypted receipts,
SQLite/PostgreSQL and fresh signed restore. No current-policy reevaluation,
pending-work replay, independent producer provenance or acceptance is claimed.
"""
from contextlib import contextmanager, ExitStack
from copy import deepcopy
import fcntl
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import test_axiom_runtime_native_domain_intake as domain_fixture
import test_axiom_runtime_native_result_restore as retained_fixture
from lib import native_manual_domain_result as core, native_manual_result as legacy_core
from lib.axiom_runtime import assessments, domain_reports, native_reports
from lib.axiom_runtime import native_result_intake as intake, snapshots, streaming_snapshots as streams
from lib.axiom_runtime.backups import BackupError
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import digest, RuntimeFault
from lib.axiom_runtime.snapshot_closure import validate_closure


PROFILES = (('devsecops', 'repository-model', 46),
            ('architecture', 'released-l1', 4),
            ('architecture', 'repository-model', 11))


@contextmanager
def observe_original_call(function, action):
    """Observe one original Python call without profiling its full closure.

    Runtime Python is 3.12+. Local monitoring leaves product code, source
    binding, cancellation callbacks and independent worker clocks unchanged.
    """
    import sys
    import threading
    monitor = sys.monitoring
    code = function.__code__
    owner = threading.get_ident()
    tool = None
    for candidate in reversed(range(6)):
        try:
            monitor.use_tool_id(candidate, 'axiom-test-original-call')
        except ValueError:
            continue
        tool = candidate
        break
    if tool is None:
        raise RuntimeError('No free monitoring tool for the explicit test observer')
    fired = False
    def started(observed, offset):
        nonlocal fired
        if observed is code and threading.get_ident() == owner and not fired:
            fired = True
            action()
    try:
        monitor.register_callback(tool, monitor.events.PY_START, started)
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)


class OriginalCallObserverTests(unittest.TestCase):
    def test_exact_original_boundary_is_once_and_leaves_profiler_untouched(self):
        import sys
        calls = []
        def original():
            calls.append('body')
        def unrelated():
            calls.append('unrelated')
        previous = sys.getprofile()
        with observe_original_call(original, lambda: calls.append('boundary')):
            unrelated(); original(); original()
        original()
        self.assertEqual(calls, ['unrelated', 'boundary', 'body', 'body', 'body'])
        self.assertIs(sys.getprofile(), previous)

    def test_other_thread_cannot_fire_the_invoking_threads_boundary(self):
        import threading
        calls = []
        def original():
            calls.append('body')
        with observe_original_call(original, lambda: calls.append('boundary')):
            worker = threading.Thread(target=original)
            worker.start(); worker.join(5); self.assertFalse(worker.is_alive())
            self.assertEqual(calls, ['body'])
            original()
        self.assertEqual(calls, ['body', 'boundary', 'body'])

    def test_callback_failure_releases_monitor_for_another_observation(self):
        def original():
            return True
        def fail():
            raise RuntimeError('SYNTHETIC-observer-failure')
        with self.assertRaisesRegex(RuntimeError, 'SYNTHETIC-observer-failure'):
            with observe_original_call(original, fail):original()
        seen = []
        with observe_original_call(original, lambda: seen.append(True)):
            self.assertTrue(original())
        self.assertEqual(seen, [True])


class NativeDomainRestoreFixture(retained_fixture.NativeResultRestoreFixture):
    """Reuse the existing signed codec/full physical-state comparison helpers."""
    def configure_domain(self, fixture):
        self.configure(fixture)

    def conflict_intake(self, report):
        # A deliberately different authenticated earlier variant creates an
        # actual conflict; it is not represented as a genuine succeeded parent.
        _, _, incoming, _ = intake._graph(self.fixture.app, self.repo, report['id'], profile=core.PROFILE)
        earlier = deepcopy(incoming)
        earlier['source']['evaluation_digest'] = '0' * 128
        del earlier['source']['semantic_digest']
        earlier['source']['semantic_digest'] = digest(earlier)
        core.validate_record(earlier)
        retained = self.fixture.app.evidence.put_deterministic(self.repo,
            purpose=intake.RECORD_PURPOSE, key=earlier['processing_key'],
            content=core.encoded(earlier, core.CAPS['record']),
            metadata=intake._metadata('recorded_manual_result', earlier['processing_key'], profile=core.PROFILE))
        done = self.fixture.run_intake(report)
        self.assertEqual(done['result']['outcome'], 'conflict')
        self.assertEqual(done['result']['record']['id'], retained['receipt']['id'])
        self.fixture.assert_finished_marker(done)
        return done

    def assert_profile(self, app, done, parent, domain, profile, count):
        entry = intake.read(app, app.jobs.get(done['id']))
        evaluation = parent['result']['evaluation']
        self.assertEqual(entry['domain'], domain)
        self.assertEqual(entry['profile'], profile)
        self.assertEqual(entry['summary'], evaluation['summary'])
        self.assertEqual(entry['decision'], evaluation['decision'])
        self.assertEqual(entry['catalog']['model_source_digest'], evaluation['binding']['source_digest'])
        self.assertEqual(len(entry['catalog']['ids']), count)
        if domain == 'devsecops':
            self.assertEqual(len(entry['controls']), 46)
            self.assertEqual(entry['gates'], [])
            self.assertIsNone(entry['baseline_id'])
        else:
            self.assertEqual(len(entry['requirements']), count)
            self.assertEqual({row['id'] for row in entry['gates']}, set(core.GATE_IDS))
            self.assertTrue(all(row['status'] == 'not_individually_assessed' for row in entry['requirements']))
            self.assertEqual(entry['baseline_id'], core.BASELINE['id'] if profile == 'released-l1' else None)
        _, finished = app.evidence.get(self.repo, done['result']['attempts']['finished']['id'])
        self.assertEqual(finished['metadata']['profile'], core.PROFILE)
        self.assertEqual(finished['metadata']['owned_core'], done['result']['record'])
        return entry

    @contextmanager
    def historical_only(self):
        # Reject any consultation of today's model, renderer, OPA, live-source
        # binding or current render ceilings. Retained protocol validation stays.
        with ExitStack() as stack:
            for module, name in ((domain_reports, '_catalog'), (domain_reports, 'render'),
                                 (assessments, 'assess'), (intake, 'source_binding'),
                                 (native_reports, 'source_binding')):
                stack.enter_context(patch.object(module, name,
                    side_effect=AssertionError('historical recovery used current ' + name)))
            stack.enter_context(patch.object(native_reports, 'PRIVATE_JSON_BYTES', 1))
            stack.enter_context(patch.object(native_reports, 'PUBLIC_TOTAL_BYTES', 1))
            yield

    def create_three_profiles(self):
        chains = []
        for domain, profile, count in PROFILES:
            with self.subTest(domain=domain, profile=profile):
                report = self.fixture.create_report(findings=True, domain=domain, profile=profile,
                    ci=(domain, profile) == ('architecture', 'repository-model'))
                parent = self.fixture.parent
                first = self.fixture.run_intake(report)
                duplicate = self.fixture.run_intake(report)
                self.assertEqual(first['result']['outcome'], 'recorded')
                self.assertEqual(duplicate['result']['outcome'], 'duplicate')
                self.assertEqual(duplicate['result']['record'], first['result']['record'])
                self.assertNotEqual(duplicate['result']['attempts'], first['result']['attempts'])
                self.assert_profile(self.app, first, parent, domain, profile, count)
                self.fixture.assert_finished_marker(duplicate)
                chains.append((first, parent, domain, profile, count))
        return chains


@unittest.skipUnless(domain_fixture.general_fixture.OPA.is_file(),
                     'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class NativeDomainSQLiteRestoreTests(NativeDomainRestoreFixture, unittest.TestCase):
    def setUp(self):
        fixture = domain_fixture.NativeDomainIntakeFixture(methodName='runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.configure_domain(fixture)

    def test_local_observer_reaches_real_cancellation_and_deadline_boundaries(self):
        import threading
        from types import SimpleNamespace
        report = self.fixture.create_report(domain='architecture', profile='repository-model')
        first = self.fixture.run_intake(report)
        history = intake.history(self.app, self.repo, profile=core.PROFILE)
        queued = self.fixture.enqueue_intake(report)
        stop = threading.Event(); observed = []
        def cancel():
            observed.append('cancel'); stop.set()
        with observe_original_call(intake._prior_owned, cancel):
            cancelled = self.app.jobs.run_one(self.app.handlers, stop_event=stop, lease_seconds=3)
        self.assertEqual(observed, ['cancel'], cancelled)
        self.assertEqual(cancelled['id'], queued['id'])
        self.assertEqual(cancelled['state'], 'cancelled', cancelled.get('error'))
        self.assertIsNone(cancelled['result'])
        queued = self.fixture.enqueue_intake(report)
        actual_time = intake.time; offset = [0]
        def expire():
            observed.append('deadline'); offset[0] = 100
        clock = SimpleNamespace(monotonic=lambda: actual_time.monotonic() + offset[0])
        with observe_original_call(intake._prior_owned, expire), patch.object(intake, 'time', clock):
            expired = self.app.jobs.run_one(self.app.handlers, lease_seconds=3)
        self.assertEqual(observed, ['cancel', 'deadline'], expired)
        self.assertEqual(expired['id'], queued['id'])
        self.assertEqual(expired['state'], 'failed', expired.get('error'))
        self.assertIn('deadline_exceeded', expired['error'])
        self.assertIsNone(expired['result'])
        self.assertEqual(intake.history(self.app, self.repo, profile=core.PROFILE), history)
        self.assertEqual(intake.read(self.app, first['id']), history['entries'][0])
        self.assertEqual(self.fixture.wire.writes, [])

    def test_all_three_domain_profiles_and_old16_exact_signed_sqlite_historical_restore(self):
        chains = self.create_three_profiles()
        old_report = self.fixture.create_report(profile='released-l1')
        old = self.fixture.run_intake(old_report, profile=legacy_core.PROFILE)
        old_history = intake.history(self.app, self.repo)
        history = intake.history(self.app, self.repo, profile=core.PROFILE)
        self.assertEqual(len(history['entries']), 3)
        self.assertEqual(len(old_history['entries']), 1)
        self.assertEqual(len(old_history['entries'][0]['controls']), 16)
        before = self.snapshot_values()
        self.app.jobs.store.session_put('domain-manual-session', {'must': 'reauthenticate'}, expires_at=4000000000)
        self.config['oidc']['grants'] = {}
        with self.historical_only():
            path, context = self.seal('all-domain-records.axs')
            target, _ = self.restore(path, context, name='fresh-domain-records')
            with create_runtime(target) as app:
                self.assert_values(app, before)
                self.assertIsNone(app.jobs.store.session_get('domain-manual-session'))
                self.assertEqual(intake.history(app, self.repo, profile=core.PROFILE), history)
                self.assertEqual(intake.history(app, self.repo), old_history)
                self.assertEqual(app.jobs.get(old['id']), old)
                for done, parent, domain, profile, count in chains:
                    self.assert_profile(app, done, parent, domain, profile, count)
        self.assertEqual(self.fixture.wire.writes, [])

    def test_conflict_attempts_and_failed_finished_owner_preserve_exact_terminal_history(self):
        report = self.fixture.create_report(domain='architecture', profile='repository-model')
        conflict = self.conflict_intake(report)
        # A real grant revocation after FINISHED leaves the job failed/null;
        # recovery must preserve its owned Core dependency, not upgrade state.
        actual = self.app.evidence.put_deterministic
        grants = deepcopy(self.config['oidc']['grants']['operator'])
        finished = []
        self.fixture.enqueue_intake(report)
        def revoke(*args, **kwargs):
            result = actual(*args, **kwargs)
            if kwargs['metadata'].get('phase') == 'finished':
                finished.append(result['receipt'])
                self.config['oidc']['grants']['operator'] = {self.repo: ['viewer']}
            return result
        try:
            with patch.object(self.app.evidence, 'put_deterministic', side_effect=revoke):
                failed = self.app.jobs.run_one(self.app.handlers)
        finally:
            self.config['oidc']['grants']['operator'] = grants
        self.assertEqual(failed['state'], 'failed')
        self.assertIsNone(failed['result'])
        self.assertEqual(len(finished), 1)
        self.assertEqual(finished[0]['metadata']['owned_core'], conflict['result']['record'])
        before = self.snapshot_values()
        history = intake.history(self.app, self.repo, profile=core.PROFILE)
        self.assertEqual(len(history['entries']), 1)
        self.assertEqual(history['entries'][0]['entry_kind'], 'conflict')
        with self.historical_only():
            path, context = self.seal('conflict-failed-owner.axs')
            target, _ = self.restore(path, context, name='fresh-conflict-failed')
            with create_runtime(target) as app:
                self.assert_values(app, before)
                self.assertEqual(app.jobs.get(failed['id']), failed)
                self.assertEqual(app.jobs.get(conflict['id']), conflict)
                self.assertEqual(intake.history(app, self.repo, profile=core.PROFILE), history)

    def test_missing_domain_record_started_finished_or_conflict_ref_blocks_capture(self):
        report = self.fixture.create_report()
        done = self.conflict_intake(report)
        result = done['result']
        refs = (result['record'], result['attempts']['started'], result['attempts']['finished'], result['conflict'])
        for index, ref in enumerate(refs):
            path = next(self.app.evidence.root.rglob(ref['id'] + '.receipt'))
            raw = path.read_bytes()
            path.unlink()
            try:
                with self.subTest(reference=index), self.assertRaises(BackupError):
                    self.seal('missing-domain-' + str(index) + '.axs')
            finally:
                path.write_bytes(raw)
                path.chmod(0o600)

    def test_domain_ci_archive_and_private_report_body_missing_block_capture(self):
        report = self.fixture.create_report(domain='architecture', profile='repository-model', ci=True)
        self.fixture.run_intake(report)
        _, archive = self.app.evidence.get(self.repo, self.fixture.capture['result']['archive_evidence_id'])
        ref = report['result']['native_export']['artifacts']['report.md']['reference']
        private = self.app.originals.get_receipt(self.repo, ref['id'])
        paths = (self.app.evidence.root / 'blobs' / (archive['content_digest']['value'] + '.blob'),
                 self.app.originals.root / 'objects' / (private['object_id'] + '.blob'))
        for index, path in enumerate(paths):
            raw = path.read_bytes()
            path.unlink()
            try:
                with self.subTest(body=index), self.assertRaises(BackupError):
                    self.seal('missing-domain-body-' + str(index) + '.axs')
            finally:
                path.write_bytes(raw)
                path.chmod(0o600)

    def test_signed_domain_semantic_tamper_refused_before_fresh_target_creation(self):
        done = self.fixture.run_intake(self.fixture.create_report())
        changed = deepcopy(done['result'])
        changed['attempts']['finished']['receipt_digest'] = '0' * 128
        with self.app.jobs.store.transaction() as session:
            raw = self.app.jobs.store.encode_document(changed, table='jobs', column='result', record_id=done['id'])
            session.execute('UPDATE axiom_runtime_jobs SET result=? WHERE id=?', (raw, done['id']))
            self.app.jobs._seal_state(session, done['id'])
        def ignore_native(app, job):
            if job['kind'] != intake.KIND:
                validate_closure(app, job)
        with self.assertRaises(BackupError):
            self.seal('domain-tampered-refused.axs', callback=ignore_native)
        # Only a deliberately bypassed fixture signs invalid contents. Actual
        # unpatched restore must enforce the mandatory semantic join itself.
        with patch.object(intake, 'validate_snapshot', return_value=True):
            path, context = self.seal('domain-signed-invalid.axs', callback=ignore_native)
        with self.assertRaises(BackupError):
            self.restore(path, context, name='must-not-exist-domain', callback=ignore_native)
        self.assertFalse((self.folder / 'must-not-exist-domain').exists())

    def test_legacy_v2_still_refuses_queued_cancelled_and_succeeded_domain_jobs(self):
        report = self.fixture.create_report(domain='architecture', profile='repository-model')
        queued = self.fixture.enqueue_intake(report)
        for state in ('queued', 'cancelled', 'succeeded'):
            if state != 'queued':
                app = create_runtime(self.config)
                self.fixture.use_application(app)
                self.app = app
                self.addCleanup(app.close)
                if state == 'cancelled':
                    app.jobs.cancel(queued['id'], actor=self.actor)
                else:
                    self.fixture.run_intake(report)
            self.app.close()
            with self.subTest(state=state), self.assertRaisesRegex(BackupError, 'native_result_stream_profile_required'):
                snapshots.backup_runtime(self.config, **self.options)

    def test_queue_v1_pending_domain_work_refused_without_job_event_or_receipt_loss(self):
        report = self.fixture.create_report(domain='architecture', profile='released-l1')
        queued = self.fixture.enqueue_intake(report)
        before = self.snapshot_values()
        self.app.close()
        path = self.folder / 'domain-pending-refused.axq'
        with self.assertRaisesRegex(BackupError, 'native_manual_pending_checkpoint_unsupported'):
            streams.backup_checkpoint(self.config, path, **self.options, validate_closure=validate_closure)
        self.assertFalse(path.exists())
        with create_runtime(self.config) as app:
            self.assert_values(app, before)
            self.assertEqual(app.jobs.get(queued['id'])['state'], 'queued')
            self.assertIsNone(app.jobs.get(queued['id'])['result'])


    def test_history_ciphertext_cap_precedes_owned_payload_decryption(self):
        from lib.axiom_runtime.store import Session
        self.fixture.run_intake(self.fixture.create_report(domain='architecture', profile='repository-model'))
        actual = self.app.jobs.store.decode_document
        actual_execute = Session.execute
        def bounded(*args, **kwargs):
            if kwargs.get('table') == 'jobs' and kwargs.get('column') == 'payload':
                raise AssertionError('Owned payload was decoded before its ciphertext cap')
            return actual(*args, **kwargs)
        class BoundedCursor:
            def __init__(self, cursor): self.cursor = cursor
            def check(self, row):
                if row is not None and 'payload' in row.keys() and row['payload'] is not None:
                    if len(row['payload'].encode()) > 1:
                        raise AssertionError('Oversized ciphertext crossed the database row boundary')
                return row
            def fetchone(self): return self.check(self.cursor.fetchone())
            def fetchall(self): return [self.check(row) for row in self.cursor.fetchall()]
            def __getattr__(self, name): return getattr(self.cursor, name)
        def observed_execute(session, *args, **kwargs):
            return BoundedCursor(actual_execute(session, *args, **kwargs))
        with patch.object(intake, 'SCAN_BYTES', 1), patch.object(Session,'execute',observed_execute), \
                patch.object(self.app.jobs.store, 'decode_document', side_effect=bounded):
            with self.assertRaisesRegex(RuntimeFault, 'native_manual_history_scan_limit'):
                intake.history(self.app, self.repo, profile=core.PROFILE)

    def test_history_limit_is_lazy_and_refreshed_entry_refs_remain_job_bound(self):
        completed = [self.fixture.run_intake(self.fixture.create_report(domain='architecture', profile='repository-model'))
                     for _ in range(3)]
        actual_decode = self.app.jobs.store.decode_document
        def no_unvisited_body(*args, **kwargs):
            if (kwargs.get('table'), kwargs.get('column'), kwargs.get('record_id')) == ('jobs', 'payload', completed[0]['id']):
                raise AssertionError('Early page limit decoded an unvisited older admission')
            return actual_decode(*args, **kwargs)
        with patch.object(intake, 'MAX_SCAN', 2), patch.object(self.app.jobs.store, 'decode_document', side_effect=no_unvisited_body):
            page = intake.history(self.app, self.repo, limit=1, profile=core.PROFILE)
        self.assertEqual(len(page['entries']), 1); self.assertIsNotNone(page['next_cursor'])
        entries = list(page['entries']); cursor = page['next_cursor']
        while cursor is not None:
            page = intake.history(self.app, self.repo, limit=1, cursor=cursor, profile=core.PROFILE)
            entries.extend(page['entries']); cursor = page['next_cursor']
        self.assertEqual(len(entries), 3)
        self.assertEqual(len({entry['record_reference']['id'] for entry in entries}), 3)
        actual_read = intake.read
        def changed_return(*args, **kwargs):
            # Genuine read still executes; only the returned refreshed reference
            # is changed to model the narrow cross-transaction return boundary.
            entry = deepcopy(actual_read(*args, **kwargs))
            entry['record_reference']['receipt_digest'] = '0' * 128
            return entry
        with patch.object(intake, 'read', side_effect=changed_return):
            with self.assertRaisesRegex(RuntimeFault, 'native_manual_source_changed'):
                intake.history(self.app, self.repo, profile=core.PROFILE)
        self.assertEqual(len(intake.history(self.app, self.repo, profile=core.PROFILE)['entries']), 3)

    def test_history_refresh_accepts_authenticated_metadata_advance_between_transactions(self):
        completed=self.fixture.run_intake(self.fixture.create_report(domain='architecture',profile='repository-model'))
        expected=intake.history(self.app,self.repo,profile=core.PROFILE)
        actual=intake._current_admission_job;advanced=[]
        def advance(jobs,repo,listing,remaining):
            if not advanced:
                with jobs.store.transaction() as session:
                    # Technical custody fixture, not a package admission claim.
                    jobs._event(session,completed['id'],'synthetic_metadata_advance','runtime',
                        {'synthetic':True})
                advanced.append(True)
            return actual(jobs,repo,listing,remaining)
        with patch.object(intake,'_current_admission_job',side_effect=advance):
            self.assertEqual(intake.history(self.app,self.repo,profile=core.PROFILE),expected)
        self.assertTrue(advanced)
        self.assertEqual(self.app.jobs.events(completed['id'])[-1]['kind'],'synthetic_metadata_advance')

    def test_history_refresh_refuses_raw_row_and_event_changes_before_profile_filter(self):
        completed=self.fixture.run_intake(self.fixture.create_report(domain='architecture',profile='repository-model'))
        actual=intake._current_admission_job
        foreign=self.app.jobs.register_repository({**self.fixture.repository,'native_id':'synthetic-foreign-history'})['id']
        for column in ('repository_id','state','payload','result','state_document','event_data'):
            with self.subTest(column=column):
                changed=[]
                def corrupt(jobs,repo,listing,remaining):
                    if not changed:
                        table='axiom_runtime_events' if column=='event_data' else 'axiom_runtime_jobs'
                        field='data' if column=='event_data' else column
                        key='job_id' if column=='event_data' else 'id'
                        with jobs.store.transaction() as session:
                            old=session.execute('SELECT '+field+' FROM '+table+' WHERE '+key+'=?',
                                (completed['id'],)).fetchall()
                            if column=='event_data':
                                old=session.execute('SELECT sequence,data FROM axiom_runtime_events WHERE job_id=? ORDER BY sequence',
                                    (completed['id'],)).fetchall()
                            changed.append((table,field,key,old))
                            session.execute('UPDATE '+table+' SET '+field+'=? WHERE '+key+'=?',
                                (foreign if column=='repository_id' else 'SYNTHETIC-raw-tamper',completed['id']))
                    return actual(jobs,repo,listing,remaining)
                try:
                    with patch.object(intake,'_current_admission_job',side_effect=corrupt),self.assertRaises(RuntimeFault):
                        # The visited domain row must authenticate even for the
                        # legacy requested profile that would filter it out.
                        intake.history(self.app,self.repo)
                finally:
                    if changed:
                        table,field,key,old=changed[0]
                        with self.app.jobs.store.transaction() as session:
                            if column=='event_data':
                                for event in old:
                                    session.execute('UPDATE axiom_runtime_events SET data=? WHERE job_id=? AND sequence=?',
                                        (event['data'],completed['id'],event['sequence']))
                            else:
                                session.execute('UPDATE '+table+' SET '+field+'=? WHERE '+key+'=?',
                                    (old[0][field],completed['id']))
                self.assertEqual(len(intake.history(self.app,self.repo,profile=core.PROFILE)['entries']),1)


@unittest.skipUnless(domain_fixture.general_fixture.OPA.is_file(),
                     'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class NativeDomainPostgreSQLRestoreTests(NativeDomainRestoreFixture, unittest.TestCase):
    # Fixed-table cleanup from the existing controlled snapshot fixture. No
    # inherited TestCase or imported global TestCase aliases cause rediscovery.
    reset_databases = retained_fixture.NativeResultPostgreSQLRestoreTests.reset_databases

    def setUp(self):
        from psycopg.conninfo import conninfo_to_dict
        selected = os.environ.get('AXIOM_STREAM_SNAPSHOT_TEST_CONFIG')
        if not selected:
            self.skipTest('Explicit dedicated PostgreSQL config not supplied')
        path = Path(selected)
        if not path.is_file() or path.is_symlink():
            raise RuntimeError('explicit_postgres_config_unavailable')
        if path.stat().st_uid != os.geteuid() or path.stat().st_mode & 0o077:
            raise RuntimeError('private_postgres_config_required')
        settings = json.loads(path.read_text())
        self.source_dsn, self.target_dsn = settings['source_dsn'], settings['target_dsn']
        if (conninfo_to_dict(self.source_dsn).get('dbname') != 'snapshot_source'
                or conninfo_to_dict(self.target_dsn).get('dbname') != 'snapshot_target'):
            raise RuntimeError('dedicated_snapshot_database_names_required')
        descriptor = os.open(path.parent / 'snapshot-tests.lock',
            os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.addCleanup(os.close, descriptor)
        self.addCleanup(self.reset_databases)
        self.reset_databases()
        fixture = domain_fixture.NativeDomainIntakeFixture(methodName='runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        providers, ci = fixture.app.providers, fixture.app.ci
        fixture.app.close()
        source = Path(fixture.config['state_root'])
        self.assertEqual(source, fixture.folder / 'state')
        for suffix in ('', '-wal', '-shm'):
            try:
                (source / ('runtime.sqlite3' + suffix)).unlink()
            except FileNotFoundError:
                pass
        fixture.config['database'] = {'driver': 'postgresql', 'dsn': self.source_dsn}
        app = create_runtime(fixture.config)
        app.providers, app.ci = providers, ci
        fixture.use_application(app)
        fixture.addCleanup(app.close)
        self.configure_domain(fixture)

    def test_real_postgres_three_profiles_ci_and_conflict_exact_signed_fresh_restore(self):
        chains = self.create_three_profiles()
        conflict_report = self.fixture.create_report(domain='architecture', profile='repository-model')
        conflict = self.conflict_intake(conflict_report)
        before = self.snapshot_values()
        history = intake.history(self.app, self.repo, profile=core.PROFILE)
        self.assertEqual(len(history['entries']), 4)
        self.assertEqual(sum(row['entry_kind'] == 'conflict' for row in history['entries']), 1)
        self.app.jobs.store.session_put('domain-pg-session', {'must': 'reauthenticate'}, expires_at=4000000000)
        self.config['oidc']['grants'] = {}
        with self.historical_only():
            path, context = self.seal('native-domain-postgres.axs')
            target, _ = self.restore(path, context, name='fresh-domain-postgres',
                database={'driver': 'postgresql', 'dsn': self.target_dsn})
            with create_runtime(target) as app:
                self.assertEqual(app.jobs.store.dialect, 'postgresql')
                self.assert_values(app, before)
                self.assertIsNone(app.jobs.store.session_get('domain-pg-session'))
                self.assertEqual(intake.history(app, self.repo, profile=core.PROFILE), history)
                self.assertEqual(app.jobs.get(conflict['id']), conflict)
                for done, parent, domain, profile, count in chains:
                    self.assert_profile(app, done, parent, domain, profile, count)
                self.assertFalse(history['official_latest'])
        self.assertEqual(self.fixture.wire.writes, [])

    def test_queue_anchored_four_profile_history_and_owned_core_without_nested_locks(self):
        from psycopg.conninfo import conninfo_to_dict, make_conninfo
        chains = self.create_three_profiles()
        conflict = self.conflict_intake(self.fixture.create_report(domain='architecture', profile='repository-model'))
        old = self.fixture.run_intake(self.fixture.create_report(profile='released-l1'), profile=legacy_core.PROFILE)
        domain_history = intake.history(self.app, self.repo, profile=core.PROFILE)
        old_history = intake.history(self.app, self.repo)
        self.assertEqual(len(domain_history['entries']), 4); self.assertEqual(len(old_history['entries']), 1)
        self.app.close()
        context = streams.checkpoint_context(self.config, **self.identity, signing_key_id=self.options['key_id'])
        path = self.folder / 'native-domain-queue-anchored.axq'
        streams.backup_checkpoint(self.config, path, **self.options, validate_closure=validate_closure)
        # Per-connection limits in this explicitly owned target test database;
        # no server/global setting and no relaxed runtime or anchor guard.
        target_dsn = make_conninfo(**{**conninfo_to_dict(self.target_dsn),
            'options': '-c statement_timeout=1500 -c lock_timeout=1500'})
        target = {**deepcopy(self.config), 'state_root': str(self.folder / 'fresh-queue-anchored-domain'),
                  'database': {'driver': 'postgresql', 'dsn': target_dsn}}
        self.config['oidc']['grants'] = {}; target['oidc']['grants'] = {}
        with self.historical_only():
            streams.restore_checkpoint(target, path, expected_context=context,
                encryption_key=self.options['encryption_key'], verifier=self.options['signer'], validate_closure=validate_closure)
            with create_runtime(target) as app:
                self.assertIsNotNone(app.jobs.get(chains[0][0]['id'])['recovery'])
                self.assertEqual(intake.history(app, self.repo, profile=core.PROFILE), domain_history)
                self.assertEqual(intake.history(app, self.repo), old_history)
                for done in [row[0] for row in chains] + [conflict, old]:
                    checked = []
                    token, reference = intake._prior_owned(app, self.repo, done['result']['processing_key'],
                        check=lambda: checked.append(True))
                    self.assertEqual(reference, done['result']['record'])
                    self.assertEqual(token, intake._admission_token(app, self.repo)); self.assertTrue(checked)
                first = intake.history(app, self.repo, limit=1, profile=core.PROFILE)
                self.assertIsNotNone(first['next_cursor'])
                with self.assertRaises(RuntimeFault):
                    intake.history(app, self.repo, cursor=first['next_cursor'])
                entries = list(first['entries']); cursor = first['next_cursor']
                for _ in range(4):
                    if cursor is None: break
                    page = intake.history(app, self.repo, limit=1, cursor=cursor, profile=core.PROFILE)
                    entries.extend(page['entries']); cursor = page['next_cursor']
                self.assertIsNone(cursor); self.assertEqual(entries, domain_history['entries'])
                # Even a different requested profile must authenticate the visited
                # latest old16 entry before filtering; never skip damaged refs.
                receipt = next(app.evidence.root.rglob(old['result']['record']['id'] + '.receipt'))
                raw = receipt.read_bytes(); receipt.unlink()
                try:
                    with self.assertRaises(RuntimeFault):intake.history(app, self.repo, limit=1, profile=core.PROFILE)
                finally:
                    receipt.write_bytes(raw); receipt.chmod(0o600)
                self.assertEqual(intake.history(app, self.repo, profile=core.PROFILE), domain_history)
        self.assertEqual(self.fixture.wire.writes, [])

    def test_admitted_queue_anchor_real_worker_callbacks_and_parallel_history_readers(self):
        from concurrent.futures import ThreadPoolExecutor
        import threading
        from psycopg.conninfo import conninfo_to_dict, make_conninfo
        from lib.axiom_runtime import recovery
        report = self.fixture.create_report(domain='architecture', profile='repository-model')
        first = self.fixture.run_intake(report)
        before = intake.history(self.app, self.repo, profile=core.PROFILE)
        self.app.close()
        context = streams.checkpoint_context(self.config, **self.identity, signing_key_id=self.options['key_id'])
        path = self.folder / 'callbacks-queue.axq'
        streams.backup_checkpoint(self.config, path, **self.options, validate_closure=validate_closure)
        target = {**deepcopy(self.config), 'state_root': str(self.folder / 'callbacks-target'),
                  'database': {'driver':'postgresql', 'dsn':make_conninfo(**{
                      **conninfo_to_dict(self.target_dsn),
                      'options':'-c statement_timeout=10000 -c lock_timeout=2000'})}}
        streams.restore_checkpoint(target, path, expected_context=context,
            encryption_key=self.options['encryption_key'], verifier=self.options['signer'], validate_closure=validate_closure)
        inventory = recovery.inventory(target, subject='operator')
        resumed = recovery.resume(target, source_config=self.config, subject='operator',
            checkpoint_id=self.identity['snapshot_id'], inventory_digest=inventory['inventory_digest'])
        self.assertEqual(resumed['state'], 'admitted')
        with create_runtime(target) as app:
            self.fixture.use_application(app)
            self.assertEqual(app.jobs.get(first['id'])['recovery']['state'], 'held')
            self.assertEqual(app.jobs.get(first['id'])['recovery']['reason'], 'recovery_human_decision_required')
            self.assertEqual(intake.read(app, first['id'], verify_originals=True), before['entries'][0])
            queued = self.fixture.enqueue_intake(report)
            heartbeat_seen = threading.Event(); observed_threads = set()
            actual_heartbeat = app.jobs._heartbeat
            def observed_heartbeat(*args, **kwargs):
                value = actual_heartbeat(*args, **kwargs)
                observed_threads.add(threading.current_thread().name)
                if threading.current_thread().name == 'axiom-job-lease': heartbeat_seen.set()
                return value
            actual_handler = app.handlers[intake.KIND]
            def synchronized_handler(job, cancellation):
                # Wait for the real renewal thread; keep the genuine callback,
                # publication guard and native handler fully active.
                self.assertTrue(heartbeat_seen.wait(5))
                return actual_handler(job, cancellation)
            with patch.object(app.jobs, '_heartbeat', side_effect=observed_heartbeat), ThreadPoolExecutor(max_workers=2) as pool:
                reads = [pool.submit(intake.history, app, self.repo, profile=core.PROFILE) for _ in range(2)]
                done = app.jobs.run_one({**app.handlers, intake.KIND:synchronized_handler}, lease_seconds=3)
                for pending in reads:
                    page = pending.result(timeout=30)
                    self.assertIn(page['entries'][0]['intake_job_id'], (first['id'], done['id']))
                    page['entries'][0]['intake_job_id'] = first['id']
                    self.assertEqual(page, before)
            self.assertEqual(done['id'], queued['id']); self.assertEqual(done['state'], 'succeeded', done.get('error'))
            self.assertEqual(done['result']['outcome'], 'duplicate')
            self.assertEqual(done['result']['record'], first['result']['record'])
            self.assertIn('axiom-job-lease', observed_threads)
            after = intake.history(app, self.repo, profile=core.PROFILE)
            expected = deepcopy(before); expected['entries'][0]['intake_job_id'] = done['id']
            self.assertEqual(after, expected)
            # Cancellation travels through run_one's real callback while the
            # prior-owned scan is active; no inert lambda replaces it.
            cancelled_job = self.fixture.enqueue_intake(report)
            stop = threading.Event(); entered_prior = []
            def cancel_during_prior():
                entered_prior.append(True); stop.set()
            # Observe the real call boundary without replacing a source-bound
            # product helper (which must correctly fail its reload guard).
            with observe_original_call(intake._prior_owned, cancel_during_prior):
                cancelled = app.jobs.run_one(app.handlers, stop_event=stop, lease_seconds=3)
            self.assertTrue(entered_prior, {
                'phase': 'cancellation_boundary_not_reached',
                'claimed_expected_job': cancelled is not None and cancelled['id'] == cancelled_job['id'],
                'state': cancelled.get('state') if cancelled is not None else None,
                'error': cancelled.get('error') if cancelled is not None else None,
            })
            self.assertEqual(cancelled['id'], cancelled_job['id'])
            self.assertEqual(cancelled['state'], 'cancelled', cancelled.get('error'))
            self.assertIsNone(cancelled['result'])
            self.assertEqual(intake.read(app, first['id']), before['entries'][0])
            # Lose renewal in the real background thread at the genuine prior
            # boundary. The unchanged worker callback must fence the handler;
            # it must not manufacture a terminal result from a lost lease.
            lost_job = self.fixture.enqueue_intake(report)
            fail_renewal = threading.Event(); renewal_failed = threading.Event()
            entered_loss = []
            def failed_renewal(*args, **kwargs):
                if threading.current_thread().name == 'axiom-job-lease' and fail_renewal.is_set():
                    renewal_failed.set(); raise OSError('SYNTHETIC-heartbeat-unavailable')
                return actual_heartbeat(*args, **kwargs)
            def lose_at_prior():
                entered_loss.append(True); fail_renewal.set()
                self.assertTrue(renewal_failed.wait(5))
            # This scenario proves lease loss at the real publication path.
            # Keep its independent handler deadline from expiring before the
            # injection on a slow/profiling-heavy host. Worker/PG lease clocks,
            # real renewal failures and the genuine callbacks remain active.
            # The next scenario explicitly injects and verifies deadline loss.
            from types import SimpleNamespace
            lease_observed_at = intake.time.monotonic()
            lease_clock = SimpleNamespace(monotonic=lambda: lease_observed_at)
            with observe_original_call(intake._prior_owned, lose_at_prior):
                with patch.object(app.jobs,'_heartbeat',side_effect=failed_renewal), \
                        patch.object(intake, 'time', lease_clock):
                    lost = app.jobs.run_one(app.handlers,lease_seconds=3)
            self.assertTrue(entered_loss, {
                'phase': 'loss_injection_boundary_not_reached',
                'claimed_expected_job': lost is not None and lost['id'] == lost_job['id'],
                'state': lost.get('state') if lost is not None else None,
                'error': lost.get('error') if lost is not None else None,
                'injected_renewal_failure_seen': renewal_failed.is_set(),
            })
            self.assertTrue(renewal_failed.is_set(), 'real renewal thread did not reach the injected failure')
            self.assertEqual(lost['id'],lost_job['id']);self.assertEqual(lost['state'],'running')
            self.assertIsNone(lost['result'])
            app.jobs.cancel(lost['id'],actor=self.actor)
            import time
            until=time.monotonic()+5
            while time.time() <= lost['lease_until'] and time.monotonic()<until: time.sleep(.02)
            app.jobs.recover()
            self.assertEqual(app.jobs.get(lost['id'])['state'],'outcome_unknown')
            self.assertEqual(app.jobs.get(lost['id'])['recovery']['state'],'held')
            # Advance only the native handler's monotonic clock at the same
            # real boundary. Genuine callback/PG lease checks remain active;
            # this is deterministic deadline injection, not a 90-second timing claim.
            deadline_job=self.fixture.enqueue_intake(report)
            actual_time=intake.time;offset=[0];entered_deadline=[]
            proxy=SimpleNamespace(monotonic=lambda:actual_time.monotonic()+offset[0])
            def expire_at_prior():
                entered_deadline.append(True);offset[0]=100
            with observe_original_call(intake._prior_owned, expire_at_prior):
                with patch.object(intake,'time',proxy):
                    expired=app.jobs.run_one(app.handlers,lease_seconds=3)
            self.assertTrue(entered_deadline)
            self.assertEqual(expired['id'],deadline_job['id']);self.assertEqual(expired['state'],'failed')
            self.assertIn('deadline_exceeded',expired['error']);self.assertIsNone(expired['result'])
            self.assertEqual(intake.read(app,first['id'],verify_originals=True),before['entries'][0])
        self.assertEqual(self.fixture.wire.writes, [])
