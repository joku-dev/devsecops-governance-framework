"""Actual gated same-content queue restore; isolated local operator fixtures."""
from copy import deepcopy
from contextlib import closing, nullcontext
import base64
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PrivateKey

from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import RuntimeFault, principal_key, repository_identity
from lib.axiom_runtime.crypto import CryptographySigner, KeyRegistry, TrustKey
from lib.axiom_runtime import recovery, streaming_snapshots as streams
from lib.axiom_runtime.snapshot_closure import validate_closure
from lib.axiom_runtime.snapshots import RuntimeLease
from lib.axiom_runtime.store import SQLiteStore
from lib.axiom_runtime.jobs import RuntimeJobs


class RecoveryFixture:
    def initialize(self):
        temp = tempfile.TemporaryDirectory(prefix='axiom-queue-recovery-')
        self.addCleanup(temp.cleanup); self.folder = Path(temp.name)
        self.repo = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '543', 'path': 'isolated/recovery'}
        self.repo_id = repository_identity(self.repo)[0]
        self.actor = principal_key('https://identity.example', 'operator')
        self.reviewer = principal_key('https://identity.example', 'reviewer')
        self.config = {'state_root': str(self.folder / 'source'), 'database': {'driver': 'sqlite'},
            'evidence_key_base64': base64.b64encode(os.urandom(32)).decode(), 'repositories': [self.repo],
            'oidc': {'issuer': 'https://identity.example', 'audience': 'test', 'jwks_url': 'https://identity.example/jwks',
                'grants': {'operator': {self.repo_id: ['operator']}, 'reviewer': {self.repo_id: ['reviewer']}}},
            'originals': {'deployment_id': 'queue-test', 'key_id': 'runtime-1', 'quota_bytes': 128 * 1024**2,
                'max_original_bytes': 2 * 1024**3 + 128 * 1024**2}, 'streaming_snapshot': {'max_bytes': 256 * 1024**2}}
        self.app = create_runtime(self.config); self.addCleanup(lambda: self.app.close())
        private = MLDSA65PrivateKey.generate(); self.private = self.folder / 'private-key'
        self.private.write_bytes(private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        self.private.chmod(0o600)
        self.public = self.folder / 'public-key'
        self.public.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        self.public.chmod(0o600)
        self.signer = CryptographySigner(KeyRegistry({'queue-test': TrustKey('queue-test', self.public, '2020-01-01T00:00:00Z', '2035-01-01T00:00:00Z')}))
        self.backup_key = os.urandom(32); self.context = None

    def queue_evidence(self, key='input'):
        payload = {'content_base64': base64.b64encode(b'actual queued evidence').decode(), 'metadata': {'origin': 'declared-fixture'}}
        prepared = self.app.prepare_submission('intake_evidence', self.repo_id, payload, actor=self.actor, idempotency_key=key)
        return self.app.jobs.submit('intake_evidence', self.repo_id, prepared, actor=self.actor, idempotency_key=key)

    def target(self, name='target'):
        return {**deepcopy(self.config), 'state_root': str(self.folder / name)}

    def capture(self):
        self.app.close()
        self.context = streams.checkpoint_context(self.config, deployment_id='queue-test', runtime_revision='b' * 40,
            snapshot_id='queue-1', signing_key_id='queue-test')
        path = self.folder / 'queue.checkpoint'
        result = streams.backup_checkpoint(self.config, path, deployment_id='queue-test', runtime_revision='b' * 40,
            snapshot_id='queue-1', encryption_key=self.backup_key, signer=self.signer, key_id='queue-test',
            private_key_path=self.private, validate_closure=validate_closure)
        self.assertEqual(result['profile'], recovery.PROFILE)
        return path

    def restore(self, path, target=None):
        return streams.restore_checkpoint(target or self.target(), path, expected_context=self.context,
            encryption_key=self.backup_key, verifier=self.signer, validate_closure=validate_closure)

    def resume(self, target=None, **changes):
        config = target or self.target()
        inventory = recovery.inventory(config, subject='operator')
        return recovery.resume(config, source_config=self.config, subject='operator', checkpoint_id='queue-1',
            inventory_digest=inventory['inventory_digest'], **changes)


class InstalledManifestRecoveryTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        from lib.axiom_runtime import packaging
        self.packaging = packaging
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.enterContext(patch.object(recovery, 'ROOT', root))
        self.manifest = root / packaging.MANIFEST_NAME
        self.sidecar = root / packaging.SIGNATURE_NAME
        self.sidecar.write_bytes(b'fixture')
        self.rows = []
        for name in ('scripts/axiom_runtime.py', 'services/control-center-api/requirements-runtime.lock'):
            self.payload = root / name
            self.payload.parent.mkdir(parents=True, exist_ok=True)
            self.payload.write_bytes(b'original')
            self.payload.chmod(0o644)
            self.rows.append(dict(path=name, **recovery._file_hash(self.payload)))
        self.data = dict(schema_version=1, profile=packaging.PACKAGE_PROFILE,
                         entrypoint=self.rows[0]['path'], web_root=None, files=self.rows,
                         source=dict(revision='a' * 40, revision_is_content_proof=False,
                                     selection='indexed-worktree-and-explicit-candidate-files',
                                     release_admission=dict(registry=None, included=[], excluded=[])))
        self.manifest.write_bytes(recovery.canonical_bytes(self.data))
        recovery._cached_manifest_entries.cache_clear()
        self.addCleanup(recovery._cached_manifest_entries.cache_clear)
        self.validate = self.enterContext(patch.object(packaging, '_validate_manifest',
                                                      wraps=packaging._validate_manifest))

    def test_equal_bytes_reuse_only_validation_and_preserve_binding(self):
        from lib.axiom_runtime.contracts import digest
        records = {row['path']: {k: v for k, v in row.items() if k != 'path'} for row in self.rows}
        for path in (self.manifest, self.sidecar):
            records[path.name] = recovery._file_hash(path)
        expected = dict(profile='axiom-runtime-content-binding-v1',
                        kind='installed-manifest-content', digest=digest(records))
        recovery.assert_package(expected)
        self.manifest.write_bytes(recovery.canonical_bytes(self.data))
        recovery.assert_package(expected)
        self.assertEqual(self.validate.call_count, 1)
        self.payload.write_bytes(b'modified')
        with self.assertRaisesRegex(RuntimeFault, 'package_content_mismatch'):
            recovery.package_binding()
        self.payload.write_bytes(b'original')
        self.sidecar.write_bytes(b'changed')
        with self.assertRaisesRegex(RuntimeFault, 'package_changed'):
            recovery.assert_package(expected)
        self.assertEqual(self.validate.call_count, 1)

    def test_changed_bytes_cannot_reuse_validation(self):
        original = recovery.package_binding()
        self.data['source']['revision'] = 'b' * 40
        changed = recovery.canonical_bytes(self.data)
        self.manifest.write_bytes(changed)
        with self.assertRaisesRegex(RuntimeFault, 'package_changed'):
            recovery.assert_package(original)
        self.assertEqual(self.validate.call_count, 2)
        self.manifest.write_bytes(changed + b' ')
        with self.assertRaisesRegex(RuntimeFault, 'package_manifest_invalid'):
            recovery.package_binding()
        self.rows[1]['path'] = '../escape'
        self.manifest.write_bytes(recovery.canonical_bytes(self.data))
        for _ in range(2):
            with self.assertRaisesRegex(self.packaging.PackageError, 'package_unsafe_path'):
                recovery.package_binding()
        self.assertEqual(self.validate.call_count, 5)
        self.assertEqual(recovery._cached_manifest_entries.cache_info().currsize, 1)


class QueueRecoveryTests(RecoveryFixture, unittest.TestCase):
    def setUp(self): self.initialize()

    def test_actual_queue_roundtrip_boot_gate_resume_and_real_handler(self):
        submitted = self.queue_evidence(); events = self.app.jobs.events(submitted['id'])
        path = self.capture(); self.restore(path)
        target = self.target(); app = create_runtime(target)
        try:
            preserved = app.jobs.get(submitted['id'])
            self.assertEqual(preserved['payload'], submitted['payload'])
            self.assertEqual(preserved['plan_digest'], submitted['plan_digest'])
            self.assertEqual(app.jobs.events(submitted['id'])[:len(events)], events)
            self.assertEqual(preserved['recovery']['state'], 'blocked')
            self.assertNotIn(recovery.ANCHOR, app.jobs.repository(self.repo_id))
            for operation in (lambda: app.jobs.run_one(app.handlers), lambda: app.jobs.recover(), lambda: app.jobs._claim('bypass', 300)):
                with self.assertRaises(RuntimeFault): operation()
        finally: app.close()
        result = self.resume(); self.assertEqual(result['resumable_job_ids'], [submitted['id']])
        app = create_runtime(target)
        try:
            actual = app.jobs.run_one(app.handlers)
            self.assertEqual(actual['id'], submitted['id']); self.assertEqual(actual['state'], 'succeeded', actual.get('error'))
            raw, _ = app.evidence.get(self.repo_id, actual['result']['id'])
            self.assertEqual(raw, b'actual queued evidence')
        finally: app.close()
        # A normal restart in this already admitted epoch does not need new consent.
        app = create_runtime(target)
        try: self.assertIsNone(app.jobs.run_one(app.handlers))
        finally: app.close()
        source = create_runtime(self.config)
        try:
            with self.assertRaisesRegex(RuntimeFault, 'source_retired'): source.jobs.run_one(source.handlers)
        finally: source.close()

    def test_native_measured_import_then_real_checkpoint_restore_resume(self):
        from lib.axiom_runtime import measured_assurance, consolidated_assurance
        self.assertTrue(measured_assurance._LOADED_MATCHES)
        self.assertTrue(consolidated_assurance._LOADED_MATCHES)
        self.test_actual_queue_roundtrip_boot_gate_resume_and_real_handler()

    def test_measured_registry_body_and_defaults_drift_remain_fail_closed(self):
        from unittest.mock import patch
        from lib import measured_l1
        from lib.axiom_runtime import measured_assurance
        self.assertTrue(measured_assurance._LOADED_MATCHES)
        recovery.package_binding()
        changed = {**measured_l1.LEGACY_FILES, 'image-invented': ('untrusted',)}
        for attribute, value in (('LEGACY_FILES', changed), ('digest', lambda raw: 'incorrect')):
            with self.subTest(attribute=attribute), patch.object(measured_l1, attribute, value):
                with self.assertRaisesRegex(RuntimeFault, 'recovery_helper_reload_required'):
                    recovery.package_binding()
        with patch.object(measured_l1.digest, '__defaults__', (b'',)):
            with self.assertRaisesRegex(RuntimeFault, 'recovery_helper_reload_required'):
                recovery.package_binding()
        recovery.package_binding()

    def test_finished_original_stage_is_preserved_and_real_worker_publishes(self):
        with self.app.originals.begin(self.repo_id, maximum_bytes=23, actor=self.actor, idempotency_key='upload',
                attempt_id='attempt', check=self.app.assert_operating_lease) as upload:
            upload.write(b'actual original payload'); facts = upload.finish()
        payload = self.app.prepare_submission('import_original', self.repo_id, {'staged_facts': facts},
            actor=self.actor, idempotency_key='upload')
        job = self.app.jobs.submit('import_original', self.repo_id, payload, actor=self.actor, idempotency_key='upload')
        path = self.capture(); self.restore(path); self.resume()
        app = create_runtime(self.target())
        try:
            actual = app.jobs.run_one(app.handlers)
            self.assertEqual(actual['id'], job['id']); self.assertEqual(actual['state'], 'succeeded', actual.get('error'))
            with app.originals.open_verified(self.repo_id, facts['staged_id']) as original:
                self.assertEqual(original.stream.read(), b'actual original payload')
        finally: app.close()

    def test_source_change_after_checkpoint_blocks_resume_without_retirement(self):
        self.queue_evidence(); path = self.capture(); self.restore(path)
        self.app = create_runtime(self.config)
        self.queue_evidence('later'); self.app.close()
        with self.assertRaisesRegex(RuntimeFault, 'source_changed_since_checkpoint'): self.resume()
        inventory = recovery.inventory(self.target(), subject='operator')
        self.assertEqual(inventory['state'], 'blocked')

    def test_lost_anchor_with_retained_authenticated_marker_is_not_a_new_runtime(self):
        job = self.queue_evidence(); path = self.capture(); self.restore(path)
        config = self.target()
        with RuntimeLease(config['state_root'], exclusive=True, database=config['database']) as lease:
            store = recovery.ExistingStore(config, lease)
            try:
                with store.transaction() as session:
                    row = session.execute('SELECT document FROM axiom_runtime_repositories WHERE id=?', (self.repo_id,)).fetchone()
                    document = store.decode_document(row['document'], table='repositories', column='document', record_id=self.repo_id)
                    document.pop(recovery.ANCHOR)
                    encoded = store.encode_document(document, table='repositories', column='document', record_id=self.repo_id)
                    session.execute('UPDATE axiom_runtime_repositories SET document=? WHERE id=?', (encoded, self.repo_id))
            finally: store.close()
        with self.assertRaisesRegex(RuntimeFault, 'anchor_history_mismatch'): create_runtime(config)

    def test_current_grants_inventory_digest_and_private_source_scope_are_required(self):
        self.queue_evidence(); path = self.capture(); self.restore(path)
        value = recovery.inventory(self.target(), subject='operator')
        with self.assertRaisesRegex(RuntimeFault, 'inventory_changed'):
            recovery.resume(self.target(), source_config=self.config, subject='operator', checkpoint_id='queue-1', inventory_digest='0' * 128)
        denied = self.target(); denied['oidc']['grants']['operator'] = {}
        with self.assertRaisesRegex(RuntimeFault, 'operator_authority_required'): recovery.inventory(denied, subject='operator')
        wrong = deepcopy(self.config); wrong['state_root'] = str(self.folder / 'other')
        with self.assertRaises(RuntimeFault):
            recovery.resume(self.target(), source_config=wrong, subject='operator', checkpoint_id='queue-1', inventory_digest=value['inventory_digest'])

    def test_existing_terminal_profile_refuses_recovery_anchors(self):
        self.queue_evidence(); path = self.capture(); self.restore(path)
        with self.assertRaisesRegex(RuntimeFault, 'queue_checkpoint_profile_required'):
            recovery.require_terminal_snapshot(self.target())

    def mutation(self):
        parent = self.queue_evidence('parent')
        self.app.jobs.run_one(self.app.handlers)
        proposal = self.app.jobs.submit('prepare_proposal', self.repo_id,
            {'evaluation_job_id': parent['id']}, actor=self.actor, idempotency_key='synthetic-parent')
        self.app.jobs.run_one({'prepare_proposal': lambda job, cancelled: {'fixture': 'isolated nonremote proposal parent'}})
        job = self.app.jobs.submit('apply_proposal', self.repo_id, {'proposal_job_id': proposal['id']},
            actor=self.actor, idempotency_key='mutation')
        self.app.jobs.approve(job['id'], actor=self.reviewer, plan_digest=job['plan_digest'])
        return job

    def test_old_approval_is_really_revoked_then_new_independent_review_claims_once(self):
        job = self.mutation(); path = self.capture(); self.restore(path)
        app = create_runtime(self.target())
        try:
            with self.assertRaises(RuntimeFault):
                app.jobs.approve(job['id'], actor=self.reviewer, plan_digest=job['plan_digest'])
        finally: app.close()
        result = self.resume(); self.assertEqual(result['old_approvals_invalidated'], [job['id']])
        app = create_runtime(self.target())
        try:
            current = app.jobs.get(job['id']); self.assertEqual(current['state'], 'awaiting_approval')
            self.assertTrue(current['approval']['revoked'])
            self.assertEqual(current['recovery']['reason'], 'recovery_fresh_review_required')
            with self.assertRaisesRegex(RuntimeFault, 'self_approval_forbidden'):
                app.jobs.approve(job['id'], actor=self.actor, plan_digest=job['plan_digest'])
            fresh = app.jobs.approve(job['id'], actor=self.reviewer, plan_digest=job['plan_digest'])
            self.assertNotIn('recovery', fresh)
            self.assertEqual(len([event for event in app.jobs.events(job['id']) if event['kind'] == 'approved']), 2)
            calls = []
            actual = app.jobs.run_one({'apply_proposal': lambda current, cancelled: calls.append(current['id']) or {'test_handler_executed': True}})
            self.assertEqual(actual['state'], 'succeeded'); self.assertEqual(calls, [job['id']])
            self.assertIsNone(app.jobs.run_one({'apply_proposal': lambda *_: self.fail('unexpected replay')}))
        finally: app.close()

    def test_expired_mutation_and_unknown_acknowledgement_never_allow_replay(self):
        job = self.mutation(); self.app.jobs.clock = lambda: 0
        claimed, token = self.app.jobs._claim('crashed-worker', 1)
        self.assertEqual(claimed['id'], job['id'])
        path = self.capture(); self.restore(path)
        with self.assertRaisesRegex(RuntimeFault, 'unknown_outcomes_acknowledgement_required'): self.resume()
        result = self.resume(reconcile_unknown_job_ids=[job['id']])
        self.assertEqual(result['unknown_job_ids'], [job['id']])
        app = create_runtime(self.target())
        try:
            self.assertEqual(app.jobs.get(job['id'])['state'], 'outcome_unknown')
            self.assertIsNone(app.jobs.run_one({'apply_proposal': lambda *_: self.fail('uncertain mutation replayed')}))
            for operation in (lambda: app.jobs._finish(job['id'], token, state='succeeded', result={}),
                              lambda: app.jobs._heartbeat(job['id'], token, 300)):
                with self.assertRaises(RuntimeFault): operation()
            with self.assertRaises(RuntimeFault):
                with app.jobs._publication_guard(job['id'], token, 300): self.fail('stale publication admitted')
        finally: app.close()

    def test_expired_read_claim_recovers_under_new_token_and_real_handler(self):
        job = self.queue_evidence(); self.app.jobs.clock = lambda: 0
        _, token = self.app.jobs._claim('crashed-reader', 1)
        path = self.capture(); self.restore(path); self.resume()
        app = create_runtime(self.target())
        try:
            actual = app.jobs.run_one(app.handlers)
            self.assertEqual(actual['id'], job['id']); self.assertEqual(actual['attempt'], 2)
            self.assertEqual(actual['state'], 'succeeded')
            with self.assertRaises(RuntimeFault): app.jobs._finish(job['id'], token, state='succeeded', result={})
        finally: app.close()

    def test_source_retired_crash_retry_preserves_gate_and_denies_another_target(self):
        self.queue_evidence(); path = self.capture(); self.restore(path)
        def crash(): raise SystemExit('isolated cutover crash')
        with self.assertRaises(SystemExit): self.resume(_after_source_retired=crash)
        self.assertEqual(recovery.inventory(self.target(), subject='operator')['state'], 'blocked')
        self.assertEqual(recovery.inventory(self.config, subject='operator')['state'], 'retired')
        self.resume()
        other = self.target('other-target'); self.restore(path, other)
        with self.assertRaisesRegex(RuntimeFault, 'source_retired_for_another_target'): self.resume(other)

    def test_tagless_partial_upload_preserved_then_scoped_discard_and_resume(self):
        # Simulate the supported on-disk state left by a dead upload process.
        key = 'custody-v1:' + 'f' * 128
        upload = self.app.originals.begin(self.repo_id, maximum_bytes=64, actor=self.actor,
            idempotency_key=key, attempt_id='interrupted', check=self.app.assert_operating_lease)
        upload.write(b'opaque partial'); upload.stream.flush(); os.fsync(upload.stream.fileno())
        upload.stream.close(); upload.stream = None; upload.finished = True
        path = self.capture(); self.restore(path)
        inventory = recovery.inventory(self.target(), subject='operator')
        entry = inventory['pending_inputs']['entries'][0]
        self.assertFalse(entry['finished']); self.assertTrue(entry['needs_reconciliation'])
        self.assertEqual((Path(self.target()['state_root']) / 'originals/staging' / (entry['object_id'] + '.data')).read_bytes(),
                         (Path(self.config['state_root']) / 'originals/staging' / (entry['object_id'] + '.data')).read_bytes())
        with self.assertRaisesRegex(RuntimeFault, 'pending_input_reconciliation_required'): self.resume()
        arguments = {'subject': 'operator', 'checkpoint_id': 'queue-1', 'inventory_digest': inventory['inventory_digest'],
            'repository_id': self.repo_id, 'actor': self.actor, 'idempotency_key': key, 'attempt_id': 'interrupted'}
        with self.assertRaises(RuntimeFault): recovery.discard_attempt(self.target(), **{**arguments, 'actor': 'foreign'})
        discarded = recovery.discard_attempt(self.target(), **arguments)
        self.assertTrue(discarded['discarded']); self.assertIn('completed_evidence_id', discarded)
        self.resume()

    def test_live_source_lease_excludes_resume_and_existing_target_is_preserved(self):
        self.queue_evidence(); path = self.capture(); self.restore(path)
        with RuntimeLease(self.config['state_root'], database=self.config['database']):
            with self.assertRaises(Exception): self.resume()
        with self.assertRaises(Exception): self.restore(path)
        self.assertEqual(recovery.inventory(self.target(), subject='operator')['state'], 'blocked')

    def test_missing_schema_row_is_never_repaired_during_gated_boot(self):
        self.queue_evidence(); path = self.capture(); self.restore(path)
        target = Path(self.target()['state_root']) / 'runtime.sqlite3'
        with closing(sqlite3.connect(target)) as db, db: db.execute('DELETE FROM axiom_runtime_schema')
        with self.assertRaisesRegex(RuntimeFault, 'schema_mismatch'): create_runtime(self.target())
        with closing(sqlite3.connect(target)) as db, db: self.assertEqual(db.execute('SELECT * FROM axiom_runtime_schema').fetchall(), [])

    def test_terminal_marker_and_untrusted_sql_classifiers_never_allow_legacy_fallback(self):
        job = self.queue_evidence()
        with self.app.jobs.store.transaction(write=False) as session:
            old_document = session.execute('SELECT document FROM axiom_runtime_repositories WHERE id=?', (self.repo_id,)).fetchone()['document']
        path = self.capture()
        for index, variant in enumerate(('anchor', 'event_kind', 'job_kind', 'job_repository', 'job_state')):
            with self.subTest(variant=variant):
                target = self.target('replay-' + str(index)); self.restore(path, target)
                app = create_runtime(target)
                try: app.jobs.cancel(job['id'], actor=self.actor)
                finally: app.close()
                database = Path(target['state_root']) / 'runtime.sqlite3'
                # Replay a genuine pre-checkpoint ciphertext, without a new MAC.
                with closing(sqlite3.connect(database)) as db, db:
                    db.execute('UPDATE axiom_runtime_repositories SET document=? WHERE id=?', (old_document, self.repo_id))
                    if variant == 'event_kind':
                        db.execute("UPDATE axiom_runtime_events SET kind='ordinary' WHERE kind='recovery_required'")
                    elif variant == 'job_kind':
                        db.execute("UPDATE axiom_runtime_jobs SET kind='inspect_ci' WHERE id=?", (job['id'],))
                    elif variant == 'job_repository':
                        db.execute("UPDATE axiom_runtime_jobs SET repository_id='hidden-repository' WHERE id=?", (job['id'],))
                    elif variant == 'job_state':
                        db.execute("UPDATE axiom_runtime_jobs SET state='succeeded' WHERE id=?", (job['id'],))
                with self.assertRaises(RuntimeFault): create_runtime(target)
                with RuntimeLease(target['state_root'], exclusive=True, database=target['database']) as lease:
                    store = recovery.ExistingStore(target, lease); jobs = RuntimeJobs(store)
                    try:
                        operations = (
                            lambda: jobs.submit('intake_evidence', self.repo_id, {'new': True}, actor=self.actor, idempotency_key='new'),
                            lambda: jobs.register_repository(self.repo), lambda: jobs.repositories(),
                            lambda: jobs.repository(self.repo_id), lambda: jobs.get(job['id']),
                            lambda: jobs.list_jobs(self.repo_id), lambda: jobs.events(job['id']),
                            lambda: jobs._claim('bypass', 300), lambda: jobs.recover(),
                            lambda: jobs._heartbeat(job['id'], 'old', 300),
                            lambda: jobs._finish(job['id'], 'old', state='succeeded', result={}))
                        for operation in operations:
                            with self.assertRaises(RuntimeFault): operation()
                        with self.assertRaises(RuntimeFault):
                            with jobs._publication_guard(job['id'], 'old', 300): self.fail('publication escaped broken closure')
                    finally: store.close()
                with self.assertRaises(RuntimeFault): recovery.inventory(target, subject='operator')

    def test_global_marker_header_check_never_decodes_historical_payloads_inside_fence(self):
        from unittest.mock import patch
        old_ids = set()
        for index in range(3):
            job = self.app.jobs.submit('inspect_ci', self.repo_id, {'isolated_fixture': 'x' * (4 * 1024**2)},
                actor=self.actor, idempotency_key='large-history-' + str(index))
            self.app.jobs.run_one({'inspect_ci': lambda job, cancelled: {'fixture_only': True}})
            old_ids.add(job['id'])
        current = self.app.jobs.submit('inspect_ci', self.repo_id, {'small': True}, actor=self.actor, idempotency_key='small')
        original_decode = self.app.jobs.store.decode_document
        original_connect = self.app.jobs.store._connect
        in_fence = [False]; foreign = []; queries = []
        def decode(value, *, table, column, record_id):
            if in_fence[0] and table == 'jobs' and column in ('payload', 'result') and record_id in old_ids:
                foreign.append((column, record_id))
            return original_decode(value, table=table, column=column, record_id=record_id)
        def connect():
            db = original_connect()
            db.set_trace_callback(lambda query: queries.append(query) if in_fence[0] else None)
            return db
        def handler(job, cancelled):
            in_fence[0] = True
            try:
                with cancelled.publication_guard(): self.assertFalse(cancelled())
            finally: in_fence[0] = False
            return {'fixture_only': True}
        with patch.object(self.app.jobs.store, 'decode_document', side_effect=decode), patch.object(self.app.jobs.store, '_connect', side_effect=connect):
            actual = self.app.jobs.run_one({'inspect_ci': handler})
        self.assertEqual(actual['id'], current['id']); self.assertEqual(actual['state'], 'succeeded')
        self.assertEqual(foreign, [])
        scans = [query for query in queries if query.startswith('SELECT id,kind,repository_id')]
        self.assertTrue(scans)
        self.assertTrue(all('payload' not in query and 'result' not in query for query in scans))

    def test_configuration_subset_cannot_authorize_state_root_wide_recovery(self):
        other = {**self.repo, 'native_id': '544', 'path': 'isolated/other'}
        other_id = repository_identity(other)[0]
        self.config['repositories'].append(other)
        self.config['oidc']['grants']['operator'][other_id] = ['operator']
        self.app.jobs.register_repository(other)
        self.queue_evidence(); path = self.capture(); self.restore(path)
        target = self.target(); current = recovery.inventory(target, subject='operator')
        reduced_source = deepcopy(self.config); reduced_target = deepcopy(target)
        for value in (reduced_source, reduced_target):
            value['repositories'] = [self.repo]
            value['oidc']['grants']['operator'].pop(other_id)
        with self.assertRaisesRegex(RuntimeFault, 'configuration_repository_mismatch'):
            recovery.inventory(reduced_target, subject='operator')
        with self.assertRaisesRegex(RuntimeFault, 'configuration_repository_mismatch'):
            recovery.resume(reduced_target, source_config=reduced_source, subject='operator', checkpoint_id='queue-1',
                inventory_digest=current['inventory_digest'])

    def test_queue_signature_tag_truncation_and_context_fail_before_target_creation(self):
        import struct
        from lib.axiom_runtime.crypto import canonical_bytes
        from lib.axiom_runtime.backups import BackupError
        self.queue_evidence(); path = self.capture(); raw = path.read_bytes()
        length = struct.unpack('>I', raw[len(streams.QUEUE_MAGIC):len(streams.QUEUE_MAGIC) + 4])[0]
        offset = len(streams.QUEUE_MAGIC) + 4
        header = json.loads(raw[offset:offset + length]); body = raw[offset + length:]
        variants = [raw[:-1], raw[:offset + length] + bytes([body[0] ^ 1]) + body[1:]]
        wrong = deepcopy(header); wrong['signature']['key_id'] = 'foreign'
        encoded = canonical_bytes(wrong); variants.append(streams.QUEUE_MAGIC + struct.pack('>I', len(encoded)) + encoded + body)
        wrong = deepcopy(header); wrong.pop('signature'); wrong['tag'] = ('00' if wrong['tag'][:2] != '00' else '01') + wrong['tag'][2:]
        wrong['signature'] = self.signer.sign(canonical_bytes(wrong), streams.QUEUE_SIGNING_CONTEXT, key_id='queue-test', private_key_path=self.private)
        encoded = canonical_bytes(wrong); variants.append(streams.QUEUE_MAGIC + struct.pack('>I', len(encoded)) + encoded + body)
        for index, content in enumerate(variants):
            with self.subTest(index=index):
                selected = self.folder / ('bad-' + str(index)); selected.write_bytes(content); selected.chmod(0o600)
                target = self.target('bad-target-' + str(index))
                with self.assertRaises(BackupError): self.restore(selected, target)
                self.assertFalse(Path(target['state_root']).exists())

    def test_large_finished_input_checkpoint_resume_actual_worker_capacity(self):
        import hashlib, resource, shutil, sys, time
        size = int(os.environ.get('AXIOM_QUEUE_RECOVERY_CAPACITY_BYTES', str(24 * 1024**2 + 11)))
        free = shutil.disk_usage(self.folder).free
        required = max(38 * 1024**3 if size >= 2 * 1024**3 else 0, 12 * size + 512 * 1024**2)
        if free < required: self.fail('insufficient isolated scratch capacity for explicit test')
        self.app.close()
        self.config['originals']['quota_bytes'] = 3 * size + 32 * 1024**2
        self.config['streaming_snapshot']['max_bytes'] = 3 * size + 32 * 1024**2
        self.app = create_runtime(self.config)
        started = time.monotonic(); block = os.urandom(1024**2); expected = hashlib.sha512()
        with self.app.originals.begin(self.repo_id, maximum_bytes=size, expected_size=size, actor=self.actor,
                idempotency_key='large-input', attempt_id='capacity', check=self.app.assert_operating_lease) as upload:
            left = size
            while left:
                chunk = block[:min(left, len(block))]; upload.write(chunk); expected.update(chunk); left -= len(chunk)
            facts = upload.finish()
        prepared = self.app.prepare_submission('import_original', self.repo_id, {'staged_facts': facts}, actor=self.actor, idempotency_key='large-input')
        job = self.app.jobs.submit('import_original', self.repo_id, prepared, actor=self.actor, idempotency_key='large-input')
        path = self.capture(); self.assertGreater(path.stat().st_size, size)
        self.restore(path); self.resume()
        app = create_runtime(self.target())
        try:
            actual = app.jobs.run_one(app.handlers); self.assertEqual(actual['id'], job['id'])
            self.assertEqual(actual['state'], 'succeeded', actual.get('error'))
            digest = hashlib.sha512(); count = 0
            with app.originals.open_verified(self.repo_id, facts['staged_id']) as original:
                while chunk := original.stream.read(1024**2): digest.update(chunk); count += len(chunk)
            self.assertEqual(count, size); self.assertEqual(digest.hexdigest(), expected.hexdigest())
        finally: app.close()
        scale = 1024**2 if sys.platform == 'darwin' else 1024
        print(json.dumps({'queue_original_bytes': size, 'checkpoint_bytes': path.stat().st_size,
            'peak_rss_mib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / scale,
            'seconds': round(time.monotonic() - started, 3), 'scratch_free_before': free,
            'scratch_required': required, 'profile': recovery.PROFILE, 'scope': 'single original pending-input queue checkpoint'}), flush=True)

    def test_restored_review_is_held_but_fresh_independent_successor_executes(self):
        imported = []
        def complete(kind, payload, key, actor=None):
            actor = actor or self.actor
            prepared = self.app.prepare_submission(kind, self.repo_id, payload, actor=actor, idempotency_key=key)
            submitted = self.app.jobs.submit(kind, self.repo_id, prepared, actor=actor, idempotency_key=key)
            actual = self.app.jobs.run_one(self.app.handlers)
            self.assertEqual(actual['id'], submitted['id']); self.assertEqual(actual['state'], 'succeeded', actual.get('error'))
            return actual
        for version, days in (('1', '30'), ('2', '90')):
            raw = ('[DSCB-L1-REQ-001] Retain evidence for ' + days + ' days.\n').encode()
            imported.append(complete('intake_source', {'source_id': 'DECLARED-POLICY', 'format': 'text', 'version': version,
                'source_path': 'incoming/policy.txt', 'content_base64': base64.b64encode(raw).decode()}, 'source-' + version))
        comparison = complete('compare_sources', {'old_source_job_id': imported[0]['id'], 'new_source_job_id': imported[1]['id']}, 'comparison')
        payload = {'comparison_job_id': comparison['id'], 'comparison_digest': comparison['result']['comparison']['comparison_digest'],
            'decision': 'recommend_approval', 'rationale': 'Independent recommendation for the exact comparison; owner decision remains external.'}
        prepared = self.app.prepare_submission('record_source_review', self.repo_id, payload, actor=self.reviewer, idempotency_key='old-review')
        old = self.app.jobs.submit('record_source_review', self.repo_id, prepared, actor=self.reviewer, idempotency_key='old-review')
        self.queue_evidence('later-readonly')
        path = self.capture(); self.restore(path); self.resume()
        self.app = create_runtime(self.target())
        held = self.app.jobs.get(old['id']); self.assertEqual(held['recovery']['reason'], 'recovery_human_decision_required')
        # A held early item must not starve a later explicitly admitted reader.
        actual = self.app.jobs.run_one(self.app.handlers); self.assertEqual(actual['kind'], 'intake_evidence')
        self.assertEqual(self.app.jobs.get(old['id'])['state'], 'queued')
        self.assertIsNone(self.app.jobs.run_one(self.app.handlers))
        self.app.jobs.cancel(old['id'], actor=self.actor)
        fresh = complete('record_source_review', payload, 'fresh-review', actor=self.reviewer)
        self.assertNotEqual(fresh['id'], old['id']); self.assertNotIn('recovery', fresh)
        self.assertEqual(fresh['actor'], self.reviewer)
        self.assertFalse(fresh['result']['derivation_authorized'])
        self.assertEqual(self.app.jobs.get(old['id'])['state'], 'cancelled')

    def test_retired_source_refuses_new_intake_before_reservation_but_keeps_read_inventory(self):
        from lib.axiom_runtime.original_intake import begin_intake, recover_inputs
        self.queue_evidence(); path = self.capture(); self.restore(path); self.resume()
        source = create_runtime(self.config)
        try:
            staging = Path(self.config['state_root']) / 'originals/staging'
            before = sorted(staging.iterdir())
            self.assertEqual(recover_inputs(source, self.repo_id, actor=self.actor, idempotency_key='new-upload'), [])
            with self.assertRaisesRegex(RuntimeFault, 'recovery_source_retired'):
                with begin_intake(source, self.repo_id, actor=self.actor, idempotency_key='new-upload', expected_size=1) as upload:
                    upload.write(b'x')
            self.assertEqual(sorted(staging.iterdir()), before)
        finally: source.close()
        self.assertEqual(recovery.inventory(self.config, subject='operator')['state'], 'retired')


class PostgreSQLQueueRecoveryTests(RecoveryFixture, unittest.TestCase):
    """Explicit config only, exclusive disposable source/target DB ownership."""
    mutation = QueueRecoveryTests.mutation
    test_actual_queue_roundtrip_boot_gate_resume_and_real_handler = QueueRecoveryTests.test_actual_queue_roundtrip_boot_gate_resume_and_real_handler
    test_finished_original_stage_is_preserved_and_real_worker_publishes = QueueRecoveryTests.test_finished_original_stage_is_preserved_and_real_worker_publishes
    test_source_change_after_checkpoint_blocks_resume_without_retirement = QueueRecoveryTests.test_source_change_after_checkpoint_blocks_resume_without_retirement
    test_old_approval_is_really_revoked_then_new_independent_review_claims_once = QueueRecoveryTests.test_old_approval_is_really_revoked_then_new_independent_review_claims_once
    test_expired_mutation_and_unknown_acknowledgement_never_allow_replay = QueueRecoveryTests.test_expired_mutation_and_unknown_acknowledgement_never_allow_replay
    test_expired_read_claim_recovers_under_new_token_and_real_handler = QueueRecoveryTests.test_expired_read_claim_recovers_under_new_token_and_real_handler
    test_tagless_partial_upload_preserved_then_scoped_discard_and_resume = QueueRecoveryTests.test_tagless_partial_upload_preserved_then_scoped_discard_and_resume
    test_restored_review_is_held_but_fresh_independent_successor_executes = QueueRecoveryTests.test_restored_review_is_held_but_fresh_independent_successor_executes
    test_large_finished_input_checkpoint_resume_actual_worker_capacity = QueueRecoveryTests.test_large_finished_input_checkpoint_resume_actual_worker_capacity
    test_retired_source_refuses_new_intake_before_reservation_but_keeps_read_inventory = QueueRecoveryTests.test_retired_source_refuses_new_intake_before_reservation_but_keeps_read_inventory

    def test_worker_reuses_transport_but_rechecks_committed_cancel_and_each_transaction(self):
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import patch
        from lib.axiom_runtime.contracts import JobCancelled
        from psycopg.pq import TransactionStatus

        jobs = self.app.jobs
        queued = self.queue_evidence()
        sessions, identifiers, observations = [], [], []
        original = recovery.assert_execution

        def observe(service, session, row, **kwargs):
            result = original(service, session, row, **kwargs)
            sessions.append(session)
            identifiers.append(session.execute('SELECT txid_current() AS id').fetchone()['id'])
            return result

        def handler(job, check):
            with patch.object(recovery, 'assert_execution', side_effect=observe):
                observations.append(check())
                self.assertEqual(sessions[-1].connection.info.transaction_status, TransactionStatus.IDLE)
                with ThreadPoolExecutor(max_workers=1) as pool:
                    observations.append(pool.submit(check).result(timeout=10))
                observations.append(check())
            jobs.cancel(job['id'], actor=self.actor)
            with patch.object(recovery, 'assert_execution', side_effect=observe):
                observations.append(check())
            raise JobCancelled(cleanup_confirmed=True)

        done = jobs.run_one({queued['kind']: handler})
        self.assertEqual((done['id'], done['state']), (queued['id'], 'cancelled'))
        self.assertEqual(observations, [False, False, False, True])
        self.assertEqual(len(set(identifiers)), 4)
        self.assertEqual(len({id(session) for session in sessions}), 4)
        self.assertIs(sessions[0].connection, sessions[2].connection)
        self.assertIs(sessions[0].connection, sessions[3].connection)
        self.assertIsNot(sessions[0].connection, sessions[1].connection)
        self.assertTrue(all(session.connection.closed for session in sessions))

    def test_checkpoint_error_rolls_back_discards_transport_and_reauthenticates_history(self):
        jobs = self.app.jobs
        first = self.queue_evidence('first')
        other = self.queue_evidence('other')
        with jobs.store.heartbeat_transactions() as checkpoint:
            with checkpoint() as session:
                recovery.assert_anchor_closure(jobs, session)
                initial = session.connection
            with self.assertRaisesRegex(RuntimeError, 'synthetic rollback'):
                with checkpoint() as session:
                    self.assertIs(session.connection, initial)
                    session.execute('DELETE FROM axiom_runtime_events WHERE job_id=?', (first['id'],))
                    raise RuntimeError('synthetic rollback')
            self.assertTrue(initial.closed)
            with checkpoint() as session:
                replacement = session.connection
                self.assertIsNot(replacement, initial)
                recovery.assert_anchor_closure(jobs, session)
                self.assertEqual(session.execute(
                    'SELECT count(*) AS n FROM axiom_runtime_events WHERE job_id=?',
                    (first['id'],)).fetchone()['n'], 1)
            with jobs.store.transaction() as writer:
                writer.execute('DELETE FROM axiom_runtime_events WHERE job_id=?', (other['id'],))
            with self.assertRaises(RuntimeFault) as refused:
                with checkpoint() as session:
                    self.assertIs(session.connection, replacement)
                    recovery.assert_anchor_closure(jobs, session)
            self.assertEqual(refused.exception.code, 'job_execution_integrity_failed')
            self.assertTrue(replacement.closed)

    def test_checkpoint_scope_releases_on_abort_and_keeps_nested_work_separate(self):
        store = self.app.jobs.store
        with self.assertRaisesRegex(RuntimeError, 'synthetic abort'):
            with store.heartbeat_transactions() as checkpoint:
                with checkpoint() as outer:
                    with checkpoint() as inner:
                        self.assertIsNot(outer.connection, inner.connection)
                    self.assertTrue(inner.connection.closed)
                self.assertFalse(outer.connection.closed)
                raise RuntimeError('synthetic abort')
        self.assertTrue(outer.connection.closed)
        with checkpoint() as late:
            self.assertIsNot(late.connection, outer.connection)
        self.assertTrue(late.connection.closed)


    def test_anchor_stream_checks_every_row_once_and_releases_connection_on_failure(self):
        import psycopg
        from unittest.mock import patch
        identifiers = sorted(self.queue_evidence('stream-' + str(n))['id'] for n in range(5))
        original = psycopg.Cursor.stream
        queries, observed, closed = [], [], []

        def track(cursor, query, *, size):
            queries.append((query, size))
            try:
                yield from original(cursor, query, size=size)
            finally:
                closed.append(cursor)

        check = self.app.jobs._validate_metadata_state
        def validate(session, row):
            observed.append(row['id'])
            self.assertIn('_snapshot_events', row)
            self.assertNotIn('payload', row)
            self.assertNotIn('result', row)
            return check(session, row)

        with patch.object(psycopg.Cursor, 'stream', track), patch.object(
                self.app.jobs, '_validate_metadata_state', side_effect=validate):
            with self.app.jobs.store.transaction(write=False) as session:
                recovery.assert_anchor_closure(self.app.jobs, session)
                recovery.assert_anchor_closure(self.app.jobs, session)
                self.assertEqual(observed, identifiers)
                self.assertEqual(len(queries), 1)
                self.assertEqual(queries[0][1], 1)
                self.assertIn('ORDER BY j.id', queries[0][0])
                self.assertEqual(session.execute('SELECT 1 AS value').fetchone()['value'], 1)
            for position in (0, 2, 4):
                observed.clear()
                with self.assertRaisesRegex(RuntimeFault, 'job_metadata_integrity_failed'):
                    with self.app.jobs.store.transaction() as session:
                        session.execute('UPDATE axiom_runtime_jobs SET actor=? WHERE id=?',
                                        ('synthetic-mismatch', identifiers[position]))
                        try:
                            recovery.assert_anchor_closure(self.app.jobs, session)
                        finally:
                            self.assertFalse(getattr(session, '_recovery_closure_checked', False))
                            self.assertNotEqual(session.connection.info.transaction_status,
                                                psycopg.pq.TransactionStatus.ACTIVE)
                self.assertEqual(observed, identifiers[:position])
            self.assertEqual(len(queries), 4)
            self.assertEqual(len(closed), 4)
            self.assertTrue(all(cursor.closed for cursor in closed))
        # Corruptions rolled back and each fresh transaction must revalidate.
        with self.app.jobs.store.transaction(write=False) as session:
            recovery.assert_anchor_closure(self.app.jobs, session)
            self.assertTrue(session._recovery_closure_checked)

    def test_global_event_groups_match_point_reads_and_keep_empty_chains_visible(self):
        jobs = self.app.jobs
        first, second = (self.queue_evidence(key)['id'] for key in ('one', 'two'))
        jobs.cancel(first, actor=self.actor)
        with jobs.store.transaction(write=False) as session:
            with recovery._anchor_rows(jobs, session) as rows:
                projected = list(rows)
            self.assertEqual([row['id'] for row in projected], sorted([first, second]))
            for row in projected:
                point = jobs._row(session, row['id'])
                self.assertEqual(row['_snapshot_events'], point['_snapshot_events'])
                self.assertEqual([e['sequence'] for e in row['_snapshot_events']],
                                 [1, 2] if row['id'] == first else [1])
        with self.assertRaisesRegex(RuntimeFault, 'job_execution_integrity_failed'):
            with jobs.store.transaction() as session:
                session.execute('DELETE FROM axiom_runtime_events WHERE job_id=?', (second,))
                with recovery._anchor_rows(jobs, session) as rows:
                    events = {row['id']: row['_snapshot_events'] for row in rows}
                self.assertEqual(events[second], [])
                recovery.assert_anchor_closure(jobs, session)
        # Replacing an earlier event leaves both the count and tail unchanged.
        with self.assertRaisesRegex(RuntimeFault, 'job_event_integrity_failed'):
            with jobs.store.transaction() as session:
                session.execute('UPDATE axiom_runtime_events SET actor=? WHERE job_id=? AND sequence=1',
                                ('synthetic-mismatch', first))
                recovery.assert_anchor_closure(jobs, session)

    def test_anchor_stream_missing_events_never_queries_the_busy_connection(self):
        import psycopg
        from unittest.mock import patch
        self.queue_evidence('missing-projection')
        original = psycopg.Cursor.stream
        def incomplete(cursor, query, *, size):
            with closing(original(cursor, query, size=size)) as rows:
                for row in rows:
                    del row['_snapshot_events']
                    yield row
        with patch.object(psycopg.Cursor, 'stream', incomplete):
            with self.assertRaisesRegex(RuntimeFault, 'job_event_integrity_failed'):
                with self.app.jobs.store.transaction(write=False) as session:
                    with patch.object(self.app.jobs, '_validate_metadata_state',
                                      side_effect=AssertionError('event query fallback')):
                        recovery.assert_anchor_closure(self.app.jobs, session)

    def test_global_closure_keeps_one_statement_snapshot_across_legitimate_cancel(self):
        from unittest.mock import patch
        job = self.queue_evidence('global-interleave')
        writer = RuntimeJobs(self.app.jobs.store)
        validate = self.app.jobs._validate_metadata_state
        committed = []
        def interleave(session, row):
            if row['id'] == job['id'] and not committed:
                writer.cancel(job['id'], actor=self.actor)
                committed.append(job['id'])
            return validate(session, row)
        with patch.object(self.app.jobs, '_validate_metadata_state', side_effect=interleave):
            with self.app.jobs.store.transaction(write=False) as session:
                recovery.assert_anchor_closure(self.app.jobs, session)
        self.assertEqual(committed, [job['id']])
        self.assertEqual(self.app.jobs.get(job['id'])['state'], 'cancelled')
        projection = self.app.jobs._snapshot_columns(headers_only=True)
        self.assertNotIn('j.payload', projection); self.assertNotIn('j.result', projection)
        self.assertIn('e.data', projection); self.assertNotIn("e.kind=", projection)

    def test_read_ports_keep_job_events_and_approval_in_one_snapshot(self):
        from unittest.mock import patch
        writer = RuntimeJobs(self.app.jobs.store)
        for port in ('get', 'list_jobs', 'events'):
            with self.subTest(port=port):
                job = self.app.jobs.submit('apply_proposal', self.repo_id, {}, actor=self.actor, idempotency_key=port)
                validate = self.app.jobs._validate_state
                committed = []
                def interleave(session, row):
                    if row['id'] == job['id'] and not committed:
                        writer.approve(job['id'], actor=self.reviewer, plan_digest=job['plan_digest'])
                        committed.append(job['id'])
                    return validate(session, row)
                with patch.object(self.app.jobs, '_validate_state', side_effect=interleave):
                    if port == 'list_jobs': value = next(row for row in self.app.jobs.list_jobs(self.repo_id) if row['id'] == job['id'])
                    else: value = getattr(self.app.jobs, port)(job['id'])
                self.assertEqual(committed, [job['id']])
                if port == 'events': self.assertEqual([row['kind'] for row in value], ['submitted'])
                else:
                    self.assertEqual(value['state'], 'awaiting_approval'); self.assertIsNone(value['approval'])
                    self.assertNotIn('_snapshot_events', value); self.assertNotIn('_snapshot_approval', value)
                current = self.app.jobs.get(job['id'])
                self.assertEqual(current['state'], 'queued'); self.assertEqual(current['approval']['actor'], self.reviewer)
                writer.cancel(job['id'], actor=self.actor)

    def test_gated_heartbeat_takes_anchor_before_own_job_and_real_cancel_does_not_deadlock(self):
        from concurrent.futures import ThreadPoolExecutor
        import threading, time
        import psycopg
        from unittest.mock import patch
        job = self.queue_evidence('lock-order'); path = self.capture(); self.restore(path); self.resume()
        app = create_runtime(self.target())
        try:
            claimed, token = app.jobs._claim('lock-order-worker', 300)
            self.assertEqual(claimed['id'], job['id'])
            store = app.jobs.store; original_connect = store._connect
            heartbeat_pid = []; connected = threading.Event(); first_observation = threading.Event()
            def connect():
                connection = original_connect()
                if threading.current_thread().name.startswith('lock-order-heartbeat'):
                    heartbeat_pid.append(connection.info.backend_pid); connected.set()
                    # Force the first observation before this connection starts
                    # its heartbeat transaction, rather than relying on timing.
                    if not first_observation.wait(5):
                        connection.close()
                        raise RuntimeError('heartbeat_first_observation_timeout')
                return connection
            with patch.object(store, '_connect', side_effect=connect), ThreadPoolExecutor(max_workers=1, thread_name_prefix='lock-order-heartbeat') as pool:
                try:
                    with store.transaction() as session:
                        session.execute('SELECT id FROM axiom_runtime_repositories ORDER BY id FOR UPDATE').fetchall()
                        future = pool.submit(app.jobs._heartbeat, job['id'], token, 300)
                        self.assertTrue(connected.wait(5))
                        deadline = time.monotonic() + 5; waiting = False
                        while time.monotonic() < deadline:
                            # PG17 caches query activity within a transaction:
                            # https://www.postgresql.org/docs/17/monitoring-stats.html
                            session.execute('SELECT pg_stat_clear_snapshot()')
                            activity = session.execute('SELECT wait_event_type,query FROM pg_stat_activity WHERE pid=?', (heartbeat_pid[0],)).fetchone()
                            first_observation.set()
                            if activity and activity['wait_event_type'] == 'Lock' and 'axiom_runtime_repositories' in activity['query']:
                                waiting = True; break
                            time.sleep(0.01)
                        self.assertTrue(waiting, 'actual heartbeat did not reach blocked anchor acquisition')
                        # No UPDATE: prove the blocked heartbeat has not prelocked its
                        # job. Old Job->Repo order fails NOWAIT here; no deadlock wait.
                        session.execute('SELECT id FROM axiom_runtime_jobs WHERE id=? FOR UPDATE NOWAIT', (job['id'],)).fetchone()
                finally:
                    # Release the real connection even if observation/assertions fail.
                    first_observation.set()
                self.assertFalse(future.result(timeout=10))
            with ThreadPoolExecutor(max_workers=2) as pool:
                heartbeat = pool.submit(app.jobs._heartbeat, job['id'], token, 300)
                cancelled = pool.submit(app.jobs.cancel, job['id'], actor=self.actor)
                self.assertIn(heartbeat.result(timeout=10), (True, False))
                self.assertEqual(cancelled.result(timeout=10)['state'], 'cancellation_requested')
            actual = app.jobs._finish(job['id'], token, state='cancelled')
            self.assertEqual(actual['state'], 'cancelled')
            self.assertEqual(app.jobs.events(job['id'])[-1]['kind'], 'cancelled')
        finally: app.close()

    def setUp(self):
        import fcntl
        import psycopg
        from psycopg.conninfo import conninfo_to_dict
        selected = os.environ.get('AXIOM_STREAM_SNAPSHOT_TEST_CONFIG')
        if not selected: self.skipTest('Explicit dedicated PostgreSQL config not supplied')
        path = Path(selected)
        if not path.is_file(): raise RuntimeError('explicit_postgres_config_unavailable')
        settings = json.loads(path.read_text()); self.source_dsn = settings['source_dsn']; self.target_dsn = settings['target_dsn']
        if (conninfo_to_dict(self.source_dsn).get('dbname') != 'snapshot_source'
                or conninfo_to_dict(self.target_dsn).get('dbname') != 'snapshot_target'):
            raise RuntimeError('dedicated_snapshot_database_names_required')
        lock = os.open(path.parent / 'snapshot-tests.lock', os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(lock, fcntl.LOCK_EX); self.addCleanup(os.close, lock)
        for dsn, expected in ((self.source_dsn, 'snapshot_source'), (self.target_dsn, 'snapshot_target')):
            with psycopg.connect(dsn, autocommit=True) as db:
                if db.execute('SELECT current_database()').fetchone()[0] != expected: raise RuntimeError('isolated_database_required')
                db.execute('DROP TABLE IF EXISTS ' + ','.join(reversed(streams.legacy.TABLES)))
        self.initialize(); self.app.close()
        for suffix in ('', '-wal', '-shm'):
            try: (Path(self.config['state_root']) / ('runtime.sqlite3' + suffix)).unlink()
            except FileNotFoundError: pass
        self.config['database'] = {'driver': 'postgresql', 'dsn': self.source_dsn}
        self.app = create_runtime(self.config)

    def target(self, name='target'):
        return {**super().target(name), 'database': {'driver': 'postgresql', 'dsn': self.target_dsn}}


if __name__ == '__main__': unittest.main()
