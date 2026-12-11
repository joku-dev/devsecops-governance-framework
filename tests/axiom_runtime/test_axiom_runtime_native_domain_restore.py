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
from lib.axiom_runtime.contracts import digest
from lib.axiom_runtime.snapshot_closure import validate_closure


PROFILES = (('devsecops', 'repository-model', 46),
            ('architecture', 'released-l1', 4),
            ('architecture', 'repository-model', 11))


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
