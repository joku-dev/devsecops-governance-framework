"""Native manual receipts require historical semantic joins in signed recovery.

Actual temporary SQLite/PostgreSQL states; provider observations are fixtures.
No current policy/render/grant reevaluation and no pending replay claim.
"""
from copy import deepcopy
import fcntl
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import test_axiom_runtime_native_result_intake as fixture_module
import test_axiom_runtime_domain_report_snapshots as snapshot_fixture
import test_axiom_runtime_consolidated_postgresql as pg_fixture
from lib import native_manual_result as core
from lib.axiom_runtime import assessments, domain_reports, native_report_jobs, native_reports
from lib.axiom_runtime import native_result_intake as intake, snapshots, streaming_snapshots as streams
from lib.axiom_runtime.backups import BackupError
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import canonical_json, digest, principal_key
from lib.axiom_runtime.snapshot_closure import validate_closure


class NativeResultRestoreFixture:
    def configure(self, fixture):
        self.fixture = fixture
        for name in ('app', 'repo', 'actor', 'folder', 'config'):
            setattr(self, name, getattr(fixture, name))
        self.options = snapshot_fixture.snapshot_options(self.folder, self.config, name='native-manual-intake')
        self.identity = {k: self.options[k] for k in ('deployment_id', 'runtime_revision', 'snapshot_id')}

    def seal(self, name='manual.axs', *, callback=validate_closure):
        self.fixture.app.close()
        context = streams.snapshot_context(self.config, **self.identity, signing_key_id=self.options['key_id'])
        path = self.folder / name
        result = streams.backup_runtime(self.config, path, **self.options, validate_closure=callback)
        self.assertTrue(result['created'])
        return path, context

    def restore(self, path, context, *, name='fresh-manual', callback=validate_closure, database=None):
        target = {**deepcopy(self.config), 'state_root': str(self.folder / name)}
        if database is not None: target['database'] = database
        answer = streams.restore_runtime(target, path, expected_context=context,
            encryption_key=self.options['encryption_key'], verifier=self.options['signer'], validate_closure=callback)
        self.assertTrue(answer['restored']); self.assertFalse(answer['sessions_restored'])
        return target, answer

    def conflict_intake(self, report):
        # Explicit negative fixture: old authenticated variant, not a forged
        # succeeded parent/remote producer or previously accepted history row.
        _, _, incoming, _ = intake._graph(self.fixture.app, self.repo, report['id'])
        earlier = deepcopy(incoming); earlier['source']['evaluation_digest'] = '0' * 128
        del earlier['source']['semantic_digest']; earlier['source']['semantic_digest'] = digest(earlier)
        core.validate_record(earlier)
        self.fixture.app.evidence.put_deterministic(self.repo, purpose=intake.RECORD_PURPOSE,
            key=earlier['processing_key'], content=core.encoded(earlier, core.CAPS['record']),
            metadata=intake._metadata('recorded_manual_result', earlier['processing_key']))
        result = self.fixture.run_intake(report)
        self.assertEqual(result['result']['outcome'], 'conflict')
        return result

    def snapshot_values(self):
        app = self.fixture.app
        jobs = {row['id']: app.jobs.get(row['id']) for row in app.jobs.list_jobs(self.repo)}
        events = {identifier: app.jobs.events(identifier) for identifier in jobs}
        evidence = {row['id']: app.evidence.get(self.repo, row['id']) for row in app.evidence.list(self.repo)}
        originals = {identifier: app.originals.get_receipt(self.repo, identifier)
                     for identifier in app.originals.receipt_ids(self.repo)}
        return jobs, events, evidence, originals

    def assert_values(self, app, expected):
        jobs, events, evidence, originals = expected
        self.assertEqual({row['id']: app.jobs.get(row['id']) for row in app.jobs.list_jobs(self.repo)}, jobs)
        self.assertEqual({identifier: app.jobs.events(identifier) for identifier in jobs}, events)
        self.assertEqual({row['id']: app.evidence.get(self.repo, row['id']) for row in app.evidence.list(self.repo)}, evidence)
        self.assertEqual({identifier: app.originals.get_receipt(self.repo, identifier)
                          for identifier in app.originals.receipt_ids(self.repo)}, originals)
        for job in jobs.values(): validate_closure(app, job)


@unittest.skipUnless(fixture_module.general.OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class NativeResultSQLiteRestoreTests(NativeResultRestoreFixture, unittest.TestCase):
    def setUp(self):
        fixture = fixture_module.NativeManualIntakeFixture()
        fixture.setUp(); self.addCleanup(fixture.doCleanups); self.configure(fixture)

    def test_signed_sqlite_ci_report_record_redelivery_and_exact_historical_fresh_restore(self):
        report = self.fixture.create_report(findings=True, ci=True)
        first = self.fixture.run_intake(report); second = self.fixture.run_intake(report)
        self.assertEqual(first['result']['outcome'], 'recorded'); self.assertEqual(second['result']['outcome'], 'duplicate')
        before = self.snapshot_values(); history = intake.history(self.app, self.repo)
        self.assertEqual(len(history['entries']), 1); self.assertEqual(len(history['entries'][0]['controls']), 16)
        self.app.jobs.store.session_put('native-manual-session', {'must': 'reauthenticate'}, expires_at=4000000000)
        self.config['oidc']['grants'] = {}
        with patch.object(intake, 'source_binding', side_effect=AssertionError('historical current source')), \
             patch.object(domain_reports, 'render', side_effect=AssertionError('historical render')), \
             patch.object(assessments, 'assess', side_effect=AssertionError('historical OPA')):
            path, context = self.seal(); target, _ = self.restore(path, context)
            with create_runtime(target) as app:
                self.assert_values(app, before)
                self.assertIsNone(app.jobs.store.session_get('native-manual-session'))
                self.assertEqual(intake.history(app, self.repo), history)
                self.assertEqual(app.jobs.get(first['id'])['result'], first['result'])
        self.assertEqual(self.fixture.wire.writes, [])

    def test_signed_sqlite_conflict_receipt_attempts_and_original_variant_survive_restore(self):
        report = self.fixture.create_report(); conflict = self.conflict_intake(report)
        before = self.snapshot_values(); history = intake.history(self.app, self.repo)
        self.assertEqual(history['entries'][0]['entry_kind'], 'conflict')
        self.assertIsNotNone(conflict['result']['conflict'])
        path, context = self.seal(); target, _ = self.restore(path, context)
        with create_runtime(target) as app:
            self.assert_values(app, before); self.assertEqual(intake.history(app, self.repo), history)
            self.assertEqual(app.jobs.get(conflict['id'])['result'], conflict['result'])

    def test_missing_owned_record_started_finished_and_conflict_refs_block_capture(self):
        report = self.fixture.create_report(); completed = self.conflict_intake(report)
        result = completed['result']
        references = [result['record'], result['attempts']['started'], result['attempts']['finished'], result['conflict']]
        for index, reference in enumerate(references):
            path = next(self.app.evidence.root.rglob(reference['id'] + '.receipt')); raw = path.read_bytes()
            path.unlink()
            try:
                with self.subTest(slot=index), self.assertRaises(BackupError): self.seal('missing-' + str(index) + '.axs')
            finally: path.write_bytes(raw); path.chmod(0o600)

    def test_actual_raw_ci_archive_or_private_report_body_missing_blocks_historical_capture(self):
        report = self.fixture.create_report(ci=True); self.fixture.run_intake(report)
        archive = self.app.evidence.get(self.repo, self.fixture.capture['result']['archive_evidence_id'])[1]
        reference = report['result']['native_export']['artifacts']['report.md']['reference']
        private = self.app.originals.get_receipt(self.repo, reference['id'])
        paths = [self.app.evidence.root / 'blobs' / (archive['content_digest']['value'] + '.blob'),
                 self.app.originals.root / 'objects' / (private['object_id'] + '.blob')]
        for index, path in enumerate(paths):
            raw = path.read_bytes(); path.unlink()
            try:
                with self.subTest(body=index), self.assertRaises(BackupError): self.seal('body-' + str(index) + '.axs')
            finally: path.write_bytes(raw); path.chmod(0o600)

    def test_correctly_signed_semantic_tamper_cannot_bypass_custom_callback_or_mutate_target(self):
        report = self.fixture.create_report(); completed = self.fixture.run_intake(report)
        changed = deepcopy(completed['result']); changed['attempts']['finished']['receipt_digest'] = '0' * 128
        with self.app.jobs.store.transaction() as session:
            raw = self.app.jobs.store.encode_document(changed, table='jobs', column='result', record_id=completed['id'])
            session.execute('UPDATE axiom_runtime_jobs SET result=? WHERE id=?', (raw, completed['id']))
            self.app.jobs._seal_state(session, completed['id'])
        def ignore_new_kind(app, job):
            if job['kind'] != intake.KIND: validate_closure(app, job)
        with self.assertRaises(BackupError): self.seal('tampered-refused.axs', callback=ignore_new_kind)
        # Deliberately sign an invalid fixture; this is never a successful real
        # backup claim. Unpatched restore must reject before target creation.
        with patch.object(intake, 'validate_snapshot', return_value=True):
            path, context = self.seal('signed-invalid.axs', callback=ignore_new_kind)
        with self.assertRaises(BackupError): self.restore(path, context, name='must-not-exist', callback=ignore_new_kind)
        self.assertFalse((self.folder / 'must-not-exist').exists())

    def test_legacy_v2_refuses_real_queued_cancelled_and_succeeded_native_jobs(self):
        report = self.fixture.create_report(); queued = self.fixture.enqueue_intake(report)
        self.app.close()
        with self.assertRaisesRegex(BackupError, 'native_result_stream_profile_required'):
            snapshots.backup_runtime(self.config, **self.options)
        self.fixture.use_application(create_runtime(self.config)); self.app = self.fixture.app; self.addCleanup(self.app.close)
        self.app.jobs.cancel(queued['id'], actor=self.actor); self.app.close()
        with self.assertRaisesRegex(BackupError, 'native_result_stream_profile_required'):
            snapshots.backup_runtime(self.config, **self.options)
        self.fixture.use_application(create_runtime(self.config)); self.app = self.fixture.app; self.addCleanup(self.app.close)
        self.fixture.run_intake(report); self.app.close()
        with self.assertRaisesRegex(BackupError, 'native_result_stream_profile_required'):
            snapshots.backup_runtime(self.config, **self.options)

    def test_queue_v1_pending_native_work_explicitly_refused_without_status_or_input_loss(self):
        report = self.fixture.create_report(); queued = self.fixture.enqueue_intake(report)
        saved = self.app.jobs.get(queued['id']); self.app.close(); path = self.folder / 'not-replay-admitted.axq'
        with self.assertRaisesRegex(BackupError, 'native_manual_pending_checkpoint_unsupported'):
            streams.backup_checkpoint(self.config, path, **self.options, validate_closure=validate_closure)
        self.assertFalse(path.exists())
        with create_runtime(self.config) as app:
            self.assertEqual(app.jobs.get(queued['id']), saved)
            self.assertIsNone(app.jobs.get(queued['id'])['result'])


@unittest.skipUnless(fixture_module.general.OPA.is_file(), 'Pinned OPA required; set AXIOM_RUNTIME_TEST_OPA')
class NativeResultPostgreSQLRestoreTests(NativeResultRestoreFixture, unittest.TestCase):
    reset_databases = pg_fixture.ConsolidatedPostgreSQLTests.reset_databases

    def setUp(self):
        from psycopg.conninfo import conninfo_to_dict
        selected = os.environ.get('AXIOM_STREAM_SNAPSHOT_TEST_CONFIG')
        if not selected: self.skipTest('Explicit dedicated PostgreSQL config not supplied')
        path = Path(selected)
        if not path.is_file() or path.is_symlink(): raise RuntimeError('explicit_postgres_config_unavailable')
        if path.stat().st_uid != os.geteuid() or path.stat().st_mode & 0o077: raise RuntimeError('private_postgres_config_required')
        settings = json.loads(path.read_text()); self.source_dsn, self.target_dsn = settings['source_dsn'], settings['target_dsn']
        if (conninfo_to_dict(self.source_dsn).get('dbname') != 'snapshot_source'
                or conninfo_to_dict(self.target_dsn).get('dbname') != 'snapshot_target'):
            raise RuntimeError('dedicated_snapshot_database_names_required')
        descriptor = os.open(path.parent / 'snapshot-tests.lock', os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB); self.addCleanup(os.close, descriptor)
        self.addCleanup(self.reset_databases); self.reset_databases()
        fixture = fixture_module.NativeManualIntakeFixture(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        providers, ci = fixture.app.providers, fixture.app.ci; fixture.app.close()
        source = Path(fixture.config['state_root'])
        for suffix in ('', '-wal', '-shm'):
            try: (source / ('runtime.sqlite3' + suffix)).unlink()
            except FileNotFoundError: pass
        fixture.config['database'] = {'driver': 'postgresql', 'dsn': self.source_dsn}
        app = create_runtime(fixture.config); app.providers, app.ci = providers, ci
        fixture.use_application(app); fixture.addCleanup(app.close); self.configure(fixture)

    def test_real_postgres_ci_parent_native_record_redelivery_signed_fresh_restore(self):
        report = self.fixture.create_report(findings=True, ci=True)
        first = self.fixture.run_intake(report); duplicate = self.fixture.run_intake(report)
        self.assertEqual(first['result']['outcome'], 'recorded'); self.assertEqual(duplicate['result']['outcome'], 'duplicate')
        history = intake.history(self.app, self.repo); self.assertEqual(len(history['entries'][0]['controls']), 16)
        before = self.snapshot_values(); self.config['oidc']['grants'] = {}
        with patch.object(intake, 'source_binding', side_effect=AssertionError('historical current source')), \
             patch.object(assessments, 'assess', side_effect=AssertionError('historical OPA')), \
             patch.object(domain_reports, 'render', side_effect=AssertionError('historical render')):
            path, context = self.seal('native-manual-postgres.axs')
            target, _ = self.restore(path, context, database={'driver': 'postgresql', 'dsn': self.target_dsn})
            with create_runtime(target) as app:
                self.assertEqual(app.jobs.store.dialect, 'postgresql'); self.assert_values(app, before)
                self.assertEqual(intake.history(app, self.repo), history)
                self.assertFalse(history['official_latest'])
        self.assertEqual(self.fixture.wire.writes, [])
