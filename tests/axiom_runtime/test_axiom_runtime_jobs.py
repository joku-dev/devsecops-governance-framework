"""Operational invariants of the shared runtime service (no provider credentials)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from lib.axiom_runtime.contracts import JobCancelled, MutationNotStarted, RuntimeFault, digest, repository_identity
from lib.axiom_runtime.jobs import RuntimeJobs
from lib.axiom_runtime.store import PostgresStore, SQLiteStore


class RuntimeJobsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="axiom-runtime-jobs-")
        self.path = Path(self.folder.name) / "state.sqlite3"
        self.store = SQLiteStore(self.path)
        self.jobs = RuntimeJobs(self.store)
        self.repository = self.jobs.register_repository({
            "provider": "gitlab", "instance": "https://gitlab.example.test", "native_id": "42",
            "path": "group/nested/service", "name": "Service", "default_branch": "main",
        })

    def tearDown(self):
        self.store.close()
        self.folder.cleanup()

    def submit(self, kind="evaluate", *, key="request-1", payload=None, actor="operator"):
        return self.jobs.submit(kind, self.repository["id"], payload or {"revision": "a" * 40, "mode": "report-only"},
                                idempotency_key=key, actor=actor)

    def approved(self, *, key="request-1"):
        job = self.submit("apply_proposal", key=key)
        return self.jobs.approve(job["id"], actor="reviewer", plan_digest=job["plan_digest"])

    def assertFault(self, code, function, *args, **kwargs):
        with self.assertRaises(RuntimeFault) as raised:
            function(*args, **kwargs)
        self.assertEqual(raised.exception.code, code)
        return raised.exception

    def test_file_worker_keeps_wal_open_without_pinning_or_sharing_a_transaction(self):
        connections = []
        connect = self.store._connect

        def observe():
            connection = connect()
            connections.append(connection)
            return connection

        job = self.submit()
        with patch.object(self.store, "_connect", side_effect=observe):
            with self.store.heartbeat_transactions() as checkpoint:
                keeper, = connections
                self.assertFalse(keeper.in_transaction)
                with checkpoint() as first:
                    self.assertIsNot(first.connection, keeper)
                    self.assertEqual(self.jobs._row(first, job["id"])["state"], "queued")
                with self.assertRaises(sqlite3.ProgrammingError):
                    first.connection.execute("SELECT 1")
                with ThreadPoolExecutor(max_workers=1) as pool:
                    pool.submit(self.jobs.cancel, job["id"], actor="operator").result(timeout=10)
                with checkpoint() as second:
                    self.assertIsNot(second.connection, first.connection)
                    self.assertIsNot(second.connection, keeper)
                    self.assertEqual(self.jobs._row(second, job["id"])["state"], "cancelled")
                self.assertGreater(Path(str(self.path) + "-wal").stat().st_size, 0)
                with closing(connect()) as external:
                    external.execute("PRAGMA busy_timeout=0")
                    self.assertEqual(tuple(external.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()), (0, 0, 0))
                self.assertFalse(keeper.in_transaction)
            with self.assertRaises(sqlite3.ProgrammingError):
                keeper.execute("SELECT 1")

    def test_file_worker_rollback_abort_and_lost_operating_lease(self):
        job = self.submit()
        with patch.object(self.store, "runtime_lease", spec=["assert_current"]) as lease:
            lease.assert_current.side_effect = RuntimeFault("synthetic_lost", 409)
            with patch.object(self.store, "_connect") as connect:
                with self.assertRaises(RuntimeFault):
                    with self.store.heartbeat_transactions():
                        self.fail("admitted a stale worker")
                connect.assert_not_called()
            lease.assert_current.side_effect = None
            with self.assertRaisesRegex(RuntimeError, "worker abort"):
                with self.store.heartbeat_transactions() as checkpoint:
                    with self.assertRaisesRegex(RuntimeError, "roll back"):
                        with checkpoint() as session:
                            session.execute("UPDATE axiom_runtime_jobs SET state='cancelled' WHERE id=?", (job["id"],))
                            raise RuntimeError("roll back")
                    with checkpoint() as session:
                        self.assertEqual(self.jobs._row(session, job["id"])["state"], "queued")
                    lease.assert_current.side_effect = RuntimeFault("synthetic_lost", 409)
                    with self.assertRaises(RuntimeFault):
                        with checkpoint():
                            self.fail("reused a stale operating lease")
                    raise RuntimeError("worker abort")
        self.assertFalse(Path(str(self.path) + "-wal").exists())
        self.assertEqual(self.jobs.get(job["id"])["state"], "queued")

    def test_memory_worker_retains_only_the_existing_database_keeper(self):
        store = SQLiteStore(":memory:")
        self.addCleanup(store.close)
        with patch.object(store, "_connect", wraps=store._connect) as connect:
            with store.heartbeat_transactions() as checkpoint:
                connect.assert_not_called()
                with checkpoint() as session:
                    self.assertIsNot(session.connection, store._keeper)
            self.assertEqual(connect.call_count, 1)
        self.assertEqual(store._keeper.execute("SELECT 1").fetchone()[0], 1)

    def test_native_identity_survives_rename_and_distinguishes_instances(self):
        renamed = dict(self.repository, path="other/nested/service")
        saved = self.jobs.register_repository(renamed)
        self.assertEqual(saved["id"], self.repository["id"])
        self.assertEqual(saved["path"], "other/nested/service")
        other = dict(renamed, instance="https://second.gitlab.example.test")
        self.assertNotEqual(repository_identity(other)[0], saved["id"])
        other = dict(renamed, native_id="43")
        self.assertNotEqual(repository_identity(other)[0], saved["id"])
        normalized = dict(renamed, instance="https://GITLAB.EXAMPLE.TEST:443/")
        self.assertEqual(repository_identity(normalized)[0], saved["id"])

    def test_repository_identity_rejects_credentials_and_remote_plaintext(self):
        for endpoint in ("https://user:secret@example.test", "http://example.test", "https://example.test/?token=secret", "file:///tmp/repo"):
            self.assertFault("repository_instance_invalid", repository_identity, dict(self.repository, instance=endpoint))

    def test_persistent_idempotency_is_actor_repository_and_payload_bound(self):
        original = self.submit()
        restarted = RuntimeJobs(SQLiteStore(self.path))
        same = restarted.submit("evaluate", self.repository["id"], original["payload"], idempotency_key="request-1", actor="operator")
        self.assertEqual(original["id"], same["id"])
        self.assertEqual(len(restarted.events(original["id"])), 1)
        self.assertFault("idempotency_conflict", self.submit, payload={"revision": "b" * 40})
        self.assertFault("idempotency_conflict", self.submit, kind="prepare_proposal")
        self.assertNotEqual(original["id"], self.submit(actor="other-operator")["id"])
        another = self.jobs.register_repository(dict(self.repository, native_id="43"))
        separate = self.jobs.submit("evaluate", another["id"], original["payload"], idempotency_key="request-1", actor="operator")
        self.assertNotEqual(original["id"], separate["id"])

    def test_submit_freezes_nested_payload_and_digest(self):
        payload = {"context": {"revision": "a" * 40}, "inputs": [1, 2]}
        job = self.submit(payload=payload)
        payload["context"]["revision"] = "b" * 40
        payload["inputs"].append(3)
        saved = self.jobs.get(job["id"])
        self.assertEqual(saved["payload"]["inputs"], [1, 2])
        self.assertEqual(saved["payload"]["context"]["revision"], "a" * 40)
        self.assertEqual(saved["plan_digest"], digest({"kind": "evaluate", "repository_id": self.repository["id"], "payload": saved["payload"]}))

    def test_closed_job_kinds_and_report_only_boundary(self):
        self.assertFault("job_kind_unsupported", self.submit, kind="run_shell")
        self.assertFault("job_payload_forbidden", self.submit, payload={"argv": ["sh", "-c", "true"]})
        for payload in ({"mode": "block-on-error"}, {"blocking": True}, {"fail_on_findings": True}):
            self.assertFault("blocking_activation_not_authorized", self.submit, payload=payload)
        self.assertFault("payload_invalid", self.submit, payload={"numeric": float("nan")})

    def test_missing_repository_and_job_are_explicit(self):
        self.assertEqual(self.assertFault("repository_not_found", self.jobs.repository, "missing").status, 404)
        self.assertEqual(self.assertFault("job_not_found", self.jobs.get, "job_missing").status, 404)
        self.assertFault("repository_not_found", self.jobs.submit, "evaluate", "missing", {}, idempotency_key="key", actor="operator")

    def test_receipt_scan_observes_stop_and_revocation_with_fresh_lease(self):
        self.jobs.clock = lambda: 100.0
        for reason in ('stop', 'revoke'):
            job = self.approved(key=reason)
            stop = threading.Event()
            checks = []

            def handler(running, cancelled):
                checks.append(cancelled.receipt_scan())
                if reason == 'stop':
                    stop.set()
                else:
                    self.jobs.revoke(running['id'], actor='reviewer')
                checks.append(cancelled.receipt_scan())
                if checks[-1]:
                    raise JobCancelled(cleanup_confirmed=True)
                return {}

            result = self.jobs.run_one({'apply_proposal': handler}, stop_event=stop)
            self.assertEqual(result['id'], job['id'])
            self.assertEqual(result['state'], 'cancelled')
            self.assertEqual(checks, [False, True])

    def test_receipt_scan_fails_closed_after_background_lease_loss(self):
        self.jobs.clock = lambda: 100.0
        job = self.submit()
        checked = []
        heartbeat = self.jobs._heartbeat
        failed = threading.Event()

        def renew(*args, **kwargs):
            if threading.current_thread().name == 'axiom-job-lease':
                thread.append(threading.current_thread())
                failed.set()
                raise RuntimeFault('worker_lease_lost', 409)
            return heartbeat(*args, **kwargs)

        def handler(running, cancelled):
            if failed.wait(timeout=5):
                # The event precedes the renewal thread's lost flag. Wait for
                # that thread to exit before testing the synchronous callback.
                thread[0].join(timeout=5)
                try:
                    cancelled.receipt_scan()
                except RuntimeFault as error:
                    checked.append(error.code)
                    raise
            return {}

        thread = []
        with patch.object(self.jobs, '_heartbeat', side_effect=renew):
            result = self.jobs.run_one({'evaluate': handler}, lease_seconds=0.3)
        self.assertEqual(checked, ['worker_lease_lost'])
        self.assertEqual(result['id'], job['id'])
        self.assertEqual(result['state'], 'running')


    def test_mutation_waits_for_exact_separate_approval(self):
        job = self.submit("apply_proposal")
        self.assertEqual(job["state"], "awaiting_approval")
        self.assertIsNone(self.jobs.run_one({"apply_proposal": lambda *_: self.fail("unapproved execution")}))
        self.assertFault("self_approval_forbidden", self.jobs.approve, job["id"], actor="operator", plan_digest=job["plan_digest"])
        self.assertFault("approval_plan_changed", self.jobs.approve, job["id"], actor="reviewer", plan_digest="0" * 128)
        self.jobs.approve(job["id"], actor="reviewer", plan_digest=job["plan_digest"])
        result = self.jobs.run_one({"apply_proposal": lambda *_: {"provider_state": "confirmed"}})
        self.assertEqual(result["state"], "succeeded")
        self.assertEqual(result["result"], {"provider_state": "confirmed"})

    def test_revocation_blocks_queued_mutation_and_preserves_audit_history(self):
        job = self.approved()
        self.jobs.revoke(job["id"], actor="reviewer")
        self.assertEqual(self.jobs.get(job["id"])["state"], "awaiting_approval")
        self.assertIsNone(self.jobs.run_one({"apply_proposal": lambda *_: self.fail("revoked execution")}))
        self.jobs.approve(job["id"], actor="second-reviewer", plan_digest=job["plan_digest"])
        events = self.jobs.events(job["id"])
        self.assertEqual([e["kind"] for e in events], ["submitted", "approved", "approval_revoked", "approved"])
        self.assertEqual([e["sequence"] for e in events], [1, 2, 3, 4])
        self.assertEqual(events[1]["actor"], "reviewer")

    def test_unknown_remote_effect_is_not_replayed(self):
        self.approved()
        calls = []
        def partial(job, check):
            calls.append(job["id"])
            raise TimeoutError("private token must not enter audit")
        result = self.jobs.run_one({"apply_proposal": partial})
        self.assertEqual(result["state"], "outcome_unknown")
        self.assertEqual(result["error"], "handler_failed")
        self.assertIsNone(self.jobs.run_one({"apply_proposal": partial}))
        self.assertEqual(len(calls), 1)
        self.assertNotIn("private token", json.dumps(self.jobs.events(result["id"])))

    def test_verified_preflight_failure_and_read_failure_are_failed(self):
        self.approved()
        def before_write(*_):
            raise MutationNotStarted("proposal_revision_changed", 409)
        mutation = self.jobs.run_one({"apply_proposal": before_write})
        self.assertEqual((mutation["state"], mutation["error"]), ("failed", "proposal_revision_changed"))
        self.submit(key="read")
        def fail_read(*_):
            raise ValueError("bad evidence")
        self.assertEqual(self.jobs.run_one({"evaluate": fail_read})["state"], "failed")

    def test_queued_cancel_is_immediate_and_never_executes(self):
        job = self.submit()
        self.assertEqual(self.jobs.cancel(job["id"], actor="operator")["state"], "cancelled")
        self.assertIsNone(self.jobs.run_one({"evaluate": lambda *_: self.fail("cancelled execution")}))

    def test_running_cancellation_requires_actual_handler_cleanup(self):
        job = self.submit()
        started = threading.Event()
        cancelled = threading.Event()
        def handler(job, check):
            started.set()
            self.assertTrue(cancelled.wait(5))
            self.assertTrue(check())
            # The root application's process supervisor performs this cleanup;
            # this callback represents the confirmed completion boundary.
            raise JobCancelled(cleanup_confirmed=True)
        with ThreadPoolExecutor(max_workers=1) as pool:
            running = pool.submit(self.jobs.run_one, {"evaluate": handler})
            self.assertTrue(started.wait(5))
            requested = self.jobs.cancel(job["id"], actor="operator")
            self.assertEqual(requested["state"], "cancellation_requested")
            cancelled.set()
            self.assertEqual(running.result(timeout=5)["state"], "cancelled")

    def test_cancel_racing_completed_work_does_not_fabricate_cancellation(self):
        job = self.submit()
        def completed(job, check):
            self.jobs.cancel(job["id"], actor="operator")
            return {"completed": True}
        result = self.jobs.run_one({"evaluate": completed})
        self.assertEqual(result["state"], "succeeded")
        self.assertTrue(result["cancellation_requested"])

    def test_unconfirmed_cleanup_is_unknown(self):
        self.submit()
        def handler(*_):
            raise JobCancelled()
        result = self.jobs.run_one({"evaluate": handler})
        self.assertEqual((result["state"], result["error"]), ("outcome_unknown", "cleanup_unconfirmed"))

    def test_worker_stop_event_requests_cancellation_of_active_work(self):
        job = self.submit()
        stopped = threading.Event()
        def handler(job, check):
            stopped.set()
            self.assertTrue(check())
            raise JobCancelled(cleanup_confirmed=True)
        result = self.jobs.run_one({"evaluate": handler}, stop_event=stopped)
        self.assertEqual(result["state"], "cancelled")
        self.assertTrue(result["cancellation_requested"])
        self.assertIsNone(self.jobs.run_one({"evaluate": handler}, stop_event=stopped))

    def test_payload_budget_reports_413_instead_of_generic_invalid(self):
        with patch("lib.axiom_runtime.contracts.MAX_PAYLOAD_BYTES", 10):
            error = self.assertFault("payload_too_large", self.submit, payload={"content": "x" * 11})
            self.assertEqual(error.status, 413)

    def test_revocation_during_running_mutation_signals_cancellation(self):
        job = self.approved()
        def handler(job, check):
            self.jobs.revoke(job["id"], actor="reviewer")
            self.assertTrue(check())
            raise JobCancelled(cleanup_confirmed=True)
        result = self.jobs.run_one({"apply_proposal": handler})
        self.assertEqual(result["state"], "cancelled")
        self.assertTrue(result["approval"]["revoked"])

    def test_expired_read_lease_recovers_but_mutation_becomes_unknown(self):
        clock = [1000.0]
        jobs = RuntimeJobs(self.store, clock=lambda: clock[0])
        read = self.submit()
        claimed, token = jobs._claim("worker-read", 10)
        self.assertEqual(claimed["id"], read["id"])
        self.assertEqual(jobs.recover(), [])
        clock[0] += 11
        self.assertEqual(jobs.recover(), [read["id"]])
        self.assertEqual(jobs.get(read["id"])["state"], "queued")
        self.assertFault("worker_lease_lost", jobs._finish, read["id"], token, state="succeeded", result={})
        jobs.cancel(read["id"], actor="operator")
        mutation = self.approved(key="mutation-after-read")
        jobs._claim("worker-mutation", 10)
        clock[0] += 11
        self.assertEqual(jobs.recover(), [mutation["id"]])
        self.assertEqual(jobs.get(mutation["id"])["state"], "outcome_unknown")
        self.assertIsNone(jobs._claim("other-worker", 10))

    def test_expired_cancel_is_unknown_without_cleanup_proof(self):
        clock = [1000.0]
        jobs = RuntimeJobs(self.store, clock=lambda: clock[0])
        job = self.submit()
        jobs._claim("worker", 10)
        jobs.cancel(job["id"], actor="operator")
        clock[0] += 11
        jobs.recover()
        self.assertEqual(jobs.get(job["id"])["state"], "outcome_unknown")

    def test_worker_claim_is_lease_fenced(self):
        job = self.submit()
        claimed, token = self.jobs._claim("worker", 300)
        self.assertNotIn("claim_token", claimed)
        self.assertFault("worker_lease_lost", self.jobs._finish, job["id"], "wrong-token", state="succeeded", result={})
        self.assertEqual(self.jobs.get(job["id"])["state"], "running")
        self.assertFalse(self.jobs._heartbeat(job["id"], token, 300))
        self.jobs._finish(job["id"], token, state="succeeded", result={})

    def test_twenty_repositories_parallel_workers_claim_each_job_once(self):
        repositories = [self.jobs.register_repository(dict(self.repository, native_id=str(100 + index))) for index in range(20)]
        expected = set()
        for repository in repositories:
            expected.add(self.jobs.submit("evaluate", repository["id"], {"revision": "a" * 40}, idempotency_key="portfolio", actor="operator")["id"])
        calls, guard = [], threading.Lock()
        def handler(job, check):
            with guard:
                calls.append(job["id"])
            self.assertFalse(check())
            return {"repository_id": job["repository_id"]}
        def worker(index):
            service = RuntimeJobs(SQLiteStore(self.path))
            while service.run_one({"evaluate": handler}, worker_id="worker-" + str(index)) is not None:
                pass
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(worker, range(4)))
        self.assertEqual(set(calls), expected)
        self.assertEqual(len(calls), 20)
        self.assertTrue(all(self.jobs.get(job_id)["state"] == "succeeded" for job_id in expected))

    def test_same_idempotency_key_concurrent_submissions_return_one_job(self):
        def submit(_):
            return RuntimeJobs(SQLiteStore(self.path)).submit("evaluate", self.repository["id"], {"revision": "a" * 40}, idempotency_key="same", actor="operator")["id"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            identifiers = list(pool.map(submit, range(12)))
        self.assertEqual(len(set(identifiers)), 1)
        self.assertEqual(len(self.jobs.events(identifiers[0])), 1)

    def test_list_jobs_is_bounded_and_survives_restart(self):
        first = self.submit()
        second = self.submit(key="second")
        restarted = RuntimeJobs(SQLiteStore(self.path))
        self.assertEqual(restarted.list_jobs(self.repository["id"], limit=1)[0]["id"], second["id"])
        self.assertEqual(len(restarted.list_jobs(self.repository["id"])), 2)
        self.assertFault("job_list_limit_invalid", restarted.list_jobs, self.repository["id"], limit=101)

    def test_schema_version_mismatch_is_explicit_and_preserves_existing_data(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("UPDATE axiom_runtime_schema SET version=999")
        self.assertFault("runtime_state_migration_required", SQLiteStore, self.path)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("SELECT version FROM axiom_runtime_schema").fetchone()[0], 999)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM axiom_runtime_repositories").fetchone()[0], 1)

    def test_durable_sessions_are_single_use_when_popped(self):
        sealed = {"kind": "login-state", "nonce": "n", "ciphertext": "ciphertext-only"}
        self.store.session_put("one-time-state", sealed, expires_at=time.time() + 300)
        restarted = SQLiteStore(self.path)
        self.assertEqual(restarted.session_get("one-time-state"), sealed)
        def pop(_):
            return SQLiteStore(self.path).session_pop("one-time-state")
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(pop, range(2)))
        self.assertEqual(sum(value is not None for value in outcomes), 1)
        self.assertIsNone(restarted.session_get("one-time-state"))

    def test_expired_and_logged_out_sessions_cannot_be_used(self):
        self.store.session_put("expiring", {"ciphertext": "sealed"}, expires_at=time.time() + 300)
        self.assertFault("session_exists", self.store.session_put, "expiring", {}, expires_at=time.time() + 300)
        with patch("lib.axiom_runtime.store.time.time", return_value=time.time() + 600):
            self.assertIsNone(self.store.session_pop("expiring"))
        self.store.session_put("logout", {}, expires_at=time.time() + 300)
        self.store.session_delete("logout")
        self.assertIsNone(self.store.session_get("logout"))

    def test_unknown_handler_does_not_report_execution_success(self):
        job = self.approved()
        result = self.jobs.run_one({})
        self.assertEqual((result["state"], result["error"]), ("failed", "handler_unavailable"))
        self.assertEqual(result["id"], job["id"])

    def test_runtime_state_does_not_modify_legacy_tables(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("CREATE TABLE legacy_results (value TEXT)")
            connection.execute("INSERT INTO legacy_results VALUES ('immutable')")
        SQLiteStore(self.path)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("SELECT value FROM legacy_results").fetchone()[0], "immutable")


@unittest.skipUnless(importlib.util.find_spec("cryptography"), "Runtime cryptography dependency is not installed")
class EncryptedRuntimeJobsTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="axiom-runtime-encrypted-")
        self.path = Path(self.folder.name) / "encrypted.sqlite3"
        self.key = os.urandom(32)
        self.store = SQLiteStore(self.path, encryption_key=self.key)
        self.jobs = RuntimeJobs(self.store)
        self.repository = self.jobs.register_repository({"provider": "gitlab", "instance": "https://gitlab.example.test",
            "native_id": "42", "path": "SECRET_REPOSITORY_PATH"})

    def tearDown(self):
        self.store.close()
        self.folder.cleanup()

    def test_sqlite_heartbeat_authenticates_payload_once_per_transaction(self):
        from lib.axiom_runtime.jobs import _heartbeat_scope

        job = self.jobs.submit("evaluate", self.repository["id"], {"items": ["synthetic"]},
                               idempotency_key="pulse", actor="operator")
        _, token = self.jobs._claim("synthetic-worker", 300)
        with patch.object(self.store, "decode_document", wraps=self.store.decode_document) as decode:
            for expected in (1, 2):
                self.assertFalse(self.jobs._heartbeat(job["id"], token, 300))
                self.assertEqual(sum(call.kwargs.get("column") == "payload"
                                     for call in decode.call_args_list), expected)
                self.assertIsNone(getattr(_heartbeat_scope, "binding", None))
        with self.assertRaises(RuntimeFault) as lost:
            self.jobs._heartbeat(job["id"], "wrong-token", 300)
        self.assertEqual(lost.exception.code, "worker_lease_lost")
        self.assertIsNone(getattr(_heartbeat_scope, "binding", None))
        self.jobs.cancel(job["id"], actor="operator")
        self.assertTrue(self.jobs._heartbeat(job["id"], token, 300))

    def test_sqlite_heartbeat_rechecks_identity_and_changed_bytes_before_sealing(self):
        job = self.jobs.submit("evaluate", self.repository["id"], {"items": ["original"]},
                               idempotency_key="pulse", actor="operator")
        _, token = self.jobs._claim("synthetic-worker", 300)
        seal = self.jobs._seal_state
        replacement = self.store.encode_document({"items": ["changed"]}, table="jobs",
                                                 column="payload", record_id=job["id"])
        for column, value, code in (("actor", "other", "job_metadata_integrity_failed"),
                                    ("payload", replacement, "job_payload_binding_failed"),
                                    ("header", replacement, "database_document_integrity_failed")):
            def tamper(session, job_id):
                session.execute("UPDATE axiom_runtime_jobs SET " + column + "=? WHERE id=?", (value, job_id))
                seal(session, job_id)

            with self.subTest(column=column), patch.object(self.jobs, "_seal_state", side_effect=tamper):
                with self.assertRaises(RuntimeFault) as caught:
                    self.jobs._heartbeat(job["id"], token, 300)
                self.assertEqual(caught.exception.code, code)
            self.assertEqual(self.jobs.get(job["id"])["payload"], {"items": ["original"]})
            self.assertFalse(self.jobs._heartbeat(job["id"], token, 300))

    def test_sqlite_heartbeat_binding_cannot_cross_owner_session_thread_or_scope(self):
        job = self.jobs.submit("evaluate", self.repository["id"], {}, idempotency_key="pulse", actor="operator")
        other = RuntimeJobs(self.store)
        with self.store.transaction() as session:
            with self.jobs._locked_heartbeat(session, job["id"]) as row:
                with patch.object(self.jobs, "_validate_header", wraps=self.jobs._validate_header) as validate:
                    self.jobs._recheck_header(session, row)
                    validate.assert_not_called()
                    self.jobs._recheck_header(object(), row)
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        pool.submit(self.jobs._recheck_header, session, row).result()
                    self.assertEqual(validate.call_count, 2)
                with patch.object(other, "_validate_header", wraps=other._validate_header) as validate:
                    other._recheck_header(session, row)
                    validate.assert_called_once_with(row)
            with patch.object(self.jobs, "_validate_header", wraps=self.jobs._validate_header) as validate:
                self.jobs._recheck_header(session, row)
                validate.assert_called_once_with(row)


    def test_encrypted_wal_recovers_commits_after_worker_process_exit(self):
        import subprocess
        job = self.jobs.submit("evaluate", self.repository["id"], {"input": "SECRET_REQUEST"},
                               idempotency_key="interrupted", actor="operator")
        script = """
import os, sys
sys.path.insert(0, sys.argv[1])
from lib.axiom_runtime.store import SQLiteStore
from lib.axiom_runtime.jobs import RuntimeJobs
jobs = RuntimeJobs(SQLiteStore(sys.argv[2], encryption_key=sys.stdin.buffer.read()))
def handler(job, cancelled):
    if cancelled():
        raise AssertionError('unexpected cancellation')
    jobs.store.session_put('committed', {'value':'SECRET_COMMIT'}, expires_at=4102444800)
    os._exit(73)
jobs.run_one({'evaluate': handler})
"""
        run = subprocess.run([sys.executable, "-I", "-B", "-c", script,
                              str(Path(sys.modules[SQLiteStore.__module__].__file__).resolve().parents[2]), str(self.path)],
                             input=self.key, timeout=30, capture_output=True)
        self.assertEqual(run.returncode, 73, run.stderr)
        wal = Path(str(self.path) + "-wal")
        self.assertGreater(wal.stat().st_size, 0)
        self.assertEqual(wal.stat().st_mode & 0o077, 0)
        self.assertNotIn(b"SECRET_", wal.read_bytes())
        with closing(SQLiteStore(self.path, encryption_key=self.key)) as reopened:
            self.assertEqual(reopened.session_pop("committed")["value"], "SECRET_COMMIT")
            self.assertIsNone(reopened.session_pop("committed"))
            self.assertEqual(RuntimeJobs(reopened).get(job["id"])["state"], "running")

    def test_database_and_wal_never_contain_document_plaintext(self):
        job = self.jobs.submit("intake_evidence", self.repository["id"], {"content": "SECRET_EVIDENCE_PAYLOAD"}, idempotency_key="key", actor="operator")
        result = self.jobs.run_one({"intake_evidence": lambda *_: {"details": "SECRET_EVIDENCE_RESULT"}})
        self.store.session_put("session", {"details": "SECRET_SESSION_PAYLOAD"}, expires_at=time.time() + 300)
        with self.store.transaction() as session:
            self.jobs._row(session, job["id"], locked=True)
            self.jobs._event(session, job["id"], "domain_event", "operator", {"details": "SECRET_EVENT_PAYLOAD"})
        restarted = RuntimeJobs(SQLiteStore(self.path, encryption_key=self.key))
        self.assertEqual(restarted.get(job["id"])["payload"]["content"], "SECRET_EVIDENCE_PAYLOAD")
        self.assertEqual(restarted.get(job["id"])["result"], {"details": "SECRET_EVIDENCE_RESULT"})
        self.assertEqual(restarted.events(job["id"])[-1]["data"], {"details": "SECRET_EVENT_PAYLOAD"})
        self.assertEqual(restarted.repositories()[0]["path"], "SECRET_REPOSITORY_PATH")
        self.assertEqual(restarted.store.session_pop("session")["details"], "SECRET_SESSION_PAYLOAD")
        self.assertEqual(result["state"], "succeeded")
        for path in self.path.parent.glob(self.path.name + "*"):
            self.assertNotIn(b"SECRET_", path.read_bytes(), str(path))

    def test_idempotency_works_with_randomized_document_encryption(self):
        arguments = ("evaluate", self.repository["id"], {"content": "same"})
        first = self.jobs.submit(*arguments, idempotency_key="key", actor="operator")
        second = self.jobs.submit(*arguments, idempotency_key="key", actor="operator")
        self.assertEqual(first["id"], second["id"])

    def test_swapped_record_or_field_ciphertext_is_rejected(self):
        first = self.jobs.submit("evaluate", self.repository["id"], {"input": "first"}, idempotency_key="first", actor="operator")
        second = self.jobs.submit("evaluate", self.repository["id"], {"input": "second"}, idempotency_key="second", actor="operator")
        with self.store.transaction() as session:
            raw = session.execute("SELECT payload FROM axiom_runtime_jobs WHERE id=?", (first["id"],)).fetchone()["payload"]
            session.execute("UPDATE axiom_runtime_jobs SET payload=? WHERE id=?", (raw, second["id"]))
        with self.assertRaises(RuntimeFault) as raised:
            self.jobs.get(second["id"])
        self.assertEqual(raised.exception.code, "database_document_integrity_failed")
        with self.store.transaction() as session:
            session.execute("UPDATE axiom_runtime_jobs SET result=? WHERE id=?", (raw, first["id"]))
        with self.assertRaises(RuntimeFault) as raised:
            self.jobs.get(first["id"])
        # Execution state authenticates the result ciphertext before decryption.
        self.assertEqual(raised.exception.code, "job_execution_integrity_failed")

    def test_wrong_key_and_plaintext_downgrade_are_rejected(self):
        job = self.jobs.submit("evaluate", self.repository["id"], {}, idempotency_key="key", actor="operator")
        other = RuntimeJobs(SQLiteStore(self.path, encryption_key=os.urandom(32)))
        with self.assertRaises(RuntimeFault) as raised:
            other.get(job["id"])
        self.assertEqual(raised.exception.code, "database_document_integrity_failed")
        with self.store.transaction() as session:
            session.execute("UPDATE axiom_runtime_jobs SET payload='{}' WHERE id=?", (job["id"],))
        with self.assertRaises(RuntimeFault) as raised:
            self.jobs.get(job["id"])
        self.assertEqual(raised.exception.code, "database_plaintext_document_rejected")

    def test_session_ciphertext_cannot_be_replayed_under_another_id(self):
        self.store.session_put("first-session", {"secret": "sealed"}, expires_at=time.time() + 300)
        self.store.session_put("second-session", {}, expires_at=time.time() + 300)
        with self.store.transaction() as session:
            raw = session.execute("SELECT document FROM axiom_runtime_sessions WHERE id='first-session'").fetchone()["document"]
            session.execute("UPDATE axiom_runtime_sessions SET document=? WHERE id='second-session'", (raw,))
        with self.assertRaises(RuntimeFault) as raised:
            self.store.session_pop("second-session")
        self.assertEqual(raised.exception.code, "database_document_integrity_failed")

    def assertIntegrityFault(self, operation):
        with self.assertRaises(RuntimeFault) as raised:
            operation()
        self.assertEqual(raised.exception.status, 503)
        self.assertIn(raised.exception.code, {
            "job_metadata_integrity_failed", "job_payload_binding_failed",
            "job_approval_integrity_failed", "job_approval_history_mismatch",
            "job_event_integrity_failed", "database_document_integrity_failed", "job_execution_integrity_failed",
        })

    def test_sql_identity_reassignment_cannot_expose_payload_events_or_execution(self):
        second = self.jobs.register_repository(dict(self.repository, native_id="other"))
        job = self.jobs.submit("evaluate", self.repository["id"], {"private": "ONLY_REPO_A"}, idempotency_key="protected", actor="operator")
        columns = [("repository_id", second["id"]), ("kind", "intake_source"),
                   ("actor", "other-actor"), ("plan_digest", "0" * 128),
                   ("request_digest", "0" * 128), ("idempotency_key", "another"),
                   ("created_at", 123.0)]
        for column, value in columns:
            with self.subTest(column=column):
                with self.store.transaction() as session:
                    before = session.execute("SELECT " + column + " FROM axiom_runtime_jobs WHERE id=?", (job["id"],)).fetchone()[column]
                    session.execute("UPDATE axiom_runtime_jobs SET " + column + "=? WHERE id=?", (value, job["id"]))
                self.assertIntegrityFault(lambda: self.jobs.get(job["id"]))
                self.assertIntegrityFault(lambda: self.jobs.events(job["id"]))
                self.assertIntegrityFault(lambda: self.jobs.list_jobs(second["id"] if column == "repository_id" else self.repository["id"]))
                self.assertIntegrityFault(lambda: self.jobs._claim("worker", 300))
                self.assertIntegrityFault(lambda: self.jobs.cancel(job["id"], actor="operator"))
                with self.store.transaction() as session:
                    session.execute("UPDATE axiom_runtime_jobs SET state='running',lease_until=0 WHERE id=?", (job["id"],))
                self.assertIntegrityFault(self.jobs.recover)
                with self.store.transaction() as session:
                    session.execute("UPDATE axiom_runtime_jobs SET " + column + "=?,state='queued',lease_until=NULL WHERE id=?", (before, job["id"]))
        self.assertEqual(self.jobs.get(job["id"])["payload"], {"private": "ONLY_REPO_A"})

    def test_sql_kind_downgrade_cannot_avoid_mutation_approval(self):
        job = self.jobs.submit("apply_proposal", self.repository["id"], {"proposal_job_id": "bound-plan"}, idempotency_key="mutation", actor="operator")
        with self.store.transaction() as session:
            session.execute("UPDATE axiom_runtime_jobs SET kind='evaluate',state='queued' WHERE id=?", (job["id"],))
        called = []
        self.assertIntegrityFault(lambda: self.jobs.run_one({"evaluate": lambda *_: called.append(True) or {}}))
        self.assertEqual(called, [])

    def test_forged_approval_columns_are_not_authority(self):
        job = self.jobs.submit("apply_proposal", self.repository["id"], {}, idempotency_key="mutation", actor="operator")
        self.jobs.approve(job["id"], actor="reviewer", plan_digest=job["plan_digest"])
        with self.store.transaction() as session:
            session.execute("UPDATE axiom_runtime_approvals SET actor='forged-reviewer' WHERE job_id=?", (job["id"],))
        self.assertIntegrityFault(lambda: self.jobs.get(job["id"]))
        called = []
        self.assertIntegrityFault(lambda: self.jobs.run_one({"apply_proposal": lambda *_: called.append(True) or {}}))
        self.assertEqual(called, [])

    def test_approval_ciphertext_from_another_job_is_rejected(self):
        first = self.jobs.submit("apply_proposal", self.repository["id"], {}, idempotency_key="first", actor="operator")
        second = self.jobs.submit("apply_proposal", self.repository["id"], {}, idempotency_key="second", actor="operator")
        for job in (first, second):
            self.jobs.approve(job["id"], actor="reviewer", plan_digest=job["plan_digest"])
        with self.store.transaction() as session:
            raw = session.execute("SELECT document FROM axiom_runtime_approvals WHERE job_id=?", (first["id"],)).fetchone()["document"]
            session.execute("UPDATE axiom_runtime_approvals SET document=? WHERE job_id=?", (raw, second["id"]))
        self.assertIntegrityFault(lambda: self.jobs.get(second["id"]))

    def test_old_approval_replay_conflicts_with_authenticated_revocation_event(self):
        job = self.jobs.submit("apply_proposal", self.repository["id"], {}, idempotency_key="mutation", actor="operator")
        self.jobs.approve(job["id"], actor="reviewer", plan_digest=job["plan_digest"])
        with self.store.transaction(write=False) as session:
            old = dict(session.execute("SELECT * FROM axiom_runtime_approvals WHERE job_id=?", (job["id"],)).fetchone())
        self.jobs.revoke(job["id"], actor="reviewer")
        with self.store.transaction() as session:
            session.execute("UPDATE axiom_runtime_approvals SET revoked_at=NULL,revoked_by=NULL,document=? WHERE job_id=?", (old["document"], job["id"]))
            session.execute("UPDATE axiom_runtime_jobs SET state='queued',cancellation_requested=0 WHERE id=?", (job["id"],))
        self.assertIntegrityFault(lambda: self.jobs.get(job["id"]))
        self.assertIntegrityFault(lambda: self.jobs._claim("worker", 300))

    def test_event_kind_actor_timestamp_and_sequence_are_authenticated(self):
        job = self.jobs.submit("evaluate", self.repository["id"], {}, idempotency_key="event", actor="operator")
        for column, value in (("kind", "approved"), ("actor", "forged-reviewer"), ("timestamp", 1.0), ("sequence", 10)):
            with self.subTest(column=column):
                with self.store.transaction() as session:
                    before = session.execute("SELECT " + column + " FROM axiom_runtime_events WHERE job_id=?", (job["id"],)).fetchone()[column]
                    session.execute("UPDATE axiom_runtime_events SET " + column + "=? WHERE job_id=?", (value, job["id"]))
                self.assertIntegrityFault(lambda: self.jobs.events(job["id"]))
                with self.store.transaction() as session:
                    session.execute("UPDATE axiom_runtime_events SET " + column + "=? WHERE job_id=?", (before, job["id"]))

    def test_schema_one_requires_explicit_migration_without_rewriting_history(self):
        job = self.jobs.submit("evaluate", self.repository["id"], {"private": "preserve"}, idempotency_key="old", actor="operator")
        with self.store.transaction() as session:
            raw = dict(session.execute("SELECT * FROM axiom_runtime_jobs WHERE id=?", (job["id"],)).fetchone())
            session.execute("UPDATE axiom_runtime_schema SET version=1")
        with self.assertRaises(RuntimeFault) as raised:
            SQLiteStore(self.path, encryption_key=self.key)
        self.assertEqual(raised.exception.code, "runtime_state_migration_required")
        with self.store.transaction(write=False) as session:
            self.assertEqual(dict(session.execute("SELECT * FROM axiom_runtime_jobs WHERE id=?", (job["id"],)).fetchone()), raw)
            self.assertEqual(session.execute("SELECT version FROM axiom_runtime_schema").fetchone()["version"], 1)

    def test_sql_requeue_cannot_repeat_an_already_completed_mutation(self):
        job = self.jobs.submit("apply_proposal", self.repository["id"], {}, idempotency_key="once", actor="operator")
        self.jobs.approve(job["id"], actor="reviewer", plan_digest=job["plan_digest"])
        calls = []
        handler = lambda job, check: calls.append(job["id"]) or {"applied": True}
        self.assertEqual(self.jobs.run_one({"apply_proposal": handler})["state"], "succeeded")
        with self.store.transaction() as session:
            session.execute("UPDATE axiom_runtime_jobs SET state='queued' WHERE id=?", (job["id"],))
        self.assertIntegrityFault(lambda: self.jobs.run_one({"apply_proposal": handler}))
        self.assertEqual(calls, [job["id"]])

    def test_sql_execution_state_result_lease_and_cancel_changes_are_rejected(self):
        job = self.jobs.submit("evaluate", self.repository["id"], {}, idempotency_key="state", actor="operator")
        changes = [("state", "succeeded"), ("updated_at", 0.0), ("attempt", 42),
                   ("result", '{"fake":"success"}'), ("error", "forged-error"),
                   ("worker_id", "other-worker"), ("lease_until", 0.0),
                   ("claim_token", "forged-lease"), ("cancellation_requested", 1)]
        for column, value in changes:
            with self.subTest(column=column):
                with self.store.transaction() as session:
                    before = session.execute("SELECT " + column + " FROM axiom_runtime_jobs WHERE id=?", (job["id"],)).fetchone()[column]
                    session.execute("UPDATE axiom_runtime_jobs SET " + column + "=? WHERE id=?", (value, job["id"]))
                self.assertIntegrityFault(lambda: self.jobs.get(job["id"]))
                self.assertIntegrityFault(lambda: self.jobs.events(job["id"]))
                self.assertIntegrityFault(lambda: self.jobs.list_jobs(self.repository["id"]))
                if column != "state":
                    self.assertIntegrityFault(lambda: self.jobs._claim("worker", 300))
                with self.store.transaction() as session:
                    session.execute("UPDATE axiom_runtime_jobs SET " + column + "=? WHERE id=?", (before, job["id"]))

    def test_state_snapshot_replay_does_not_match_current_authenticated_event_tail(self):
        job = self.jobs.submit("apply_proposal", self.repository["id"], {}, idempotency_key="state-replay", actor="operator")
        self.jobs.approve(job["id"], actor="reviewer", plan_digest=job["plan_digest"])
        with self.store.transaction(write=False) as session:
            old = dict(session.execute("SELECT * FROM axiom_runtime_jobs WHERE id=?", (job["id"],)).fetchone())
        self.jobs.run_one({"apply_proposal": lambda *_: {"applied": True}})
        fields = ["state", "updated_at", "attempt", "result", "error", "worker_id", "lease_until", "claim_token", "cancellation_requested", "state_document"]
        with self.store.transaction() as session:
            session.execute("UPDATE axiom_runtime_jobs SET " + ",".join(field + "=?" for field in fields) + " WHERE id=?", [old[field] for field in fields] + [job["id"]])
        self.assertIntegrityFault(lambda: self.jobs.get(job["id"]))
        self.assertIntegrityFault(lambda: self.jobs._claim("worker", 300))

    def test_deleted_event_tail_invalidates_execution_state(self):
        job = self.jobs.submit("evaluate", self.repository["id"], {}, idempotency_key="tail", actor="operator")
        self.jobs.cancel(job["id"], actor="operator")
        with self.store.transaction() as session:
            session.execute("DELETE FROM axiom_runtime_events WHERE job_id=? AND sequence=2", (job["id"],))
        self.assertIntegrityFault(lambda: self.jobs.get(job["id"]))
        self.assertIntegrityFault(lambda: self.jobs.events(job["id"]))


@unittest.skipUnless(os.environ.get("AXIOM_RUNTIME_TEST_POSTGRES_DSN"), "PostgreSQL integration DSN is not configured")
class PostgreSQLRuntimeJobsTests(unittest.TestCase):
    def test_transactional_backend_and_fenced_parallel_claims(self):
        key = os.urandom(32)
        store = PostgresStore(os.environ["AXIOM_RUNTIME_TEST_POSTGRES_DSN"], encryption_key=key)
        jobs = RuntimeJobs(store)
        native = "test-" + str(time.time_ns())
        repository = jobs.register_repository({"provider": "gitlab", "instance": "https://gitlab.example.test", "native_id": native, "path": "test/service"})
        expected = {jobs.submit("evaluate", repository["id"], {"case": index}, idempotency_key="key-" + str(index), actor="test-operator")["id"] for index in range(20)}
        seen, guard = [], threading.Lock()
        def handler(job, check):
            with guard:
                seen.append(job["id"])
            return {"checked": not check()}
        def worker(index):
            service = RuntimeJobs(PostgresStore(os.environ["AXIOM_RUNTIME_TEST_POSTGRES_DSN"], encryption_key=key))
            while service.run_one({"evaluate": handler}, worker_id="pg-" + str(index)) is not None:
                pass
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(worker, range(4)))
        self.assertEqual(set(seen), expected)
        self.assertEqual(len(seen), 20)
        job_id = next(iter(expected))
        self.assertEqual(jobs.get(job_id)["result"], {"checked": True})
        with store.transaction(write=False) as session:
            row = session.execute("SELECT payload,result FROM axiom_runtime_jobs WHERE id=?", (job_id,)).fetchone()
            self.assertEqual(json.loads(row["payload"])["encryption"], "A256GCM")
            self.assertEqual(json.loads(row["result"])["encryption"], "A256GCM")
        self._check_locked_event_summary(store, jobs, job_id)
        session_id = "pg-session-" + native
        store.session_put(session_id, {"ciphertext": "sealed-login"}, expires_at=time.time() + 300)
        self.assertEqual(store.session_pop(session_id), {"ciphertext": "sealed-login"})
        self.assertIsNone(store.session_pop(session_id))

    def _check_locked_event_summary(self, store, jobs, job_id):
        # Exercise the locked writer path on the real database. Never commit
        # corrupted events or leave them visible to the other test cases.
        with store.transaction() as session:
            locked = jobs._row(session, job_id, locked=True)
            events = session.execute(
                "SELECT sequence,data FROM axiom_runtime_events WHERE job_id=? ORDER BY sequence",
                (job_id,)).fetchall()
            self.assertGreaterEqual(len(events), 3)
            with patch.object(session, 'execute', wraps=session.execute) as query:
                tail, count = jobs._event_summary(session, locked)
                self.assertEqual(query.call_count, 1)
                self.assertEqual((tail['sequence'], tail['data'], count),
                                 (events[-1]['sequence'], events[-1]['data'], len(events)))
            for change, parameters, expected_count in (
                ("DELETE FROM axiom_runtime_events WHERE job_id=? AND sequence=2", (job_id,), count - 1),
                ("UPDATE axiom_runtime_events SET data='changed' WHERE job_id=? AND sequence=?", (job_id, count), count),
                ("DELETE FROM axiom_runtime_events WHERE job_id=?", (job_id,), 0),
            ):
                with self.subTest(change=change):
                    session.execute('SAVEPOINT original_events')
                    try:
                        session.execute(change, parameters)
                        changed_tail, actual_count = jobs._event_summary(session, locked)
                        self.assertEqual(actual_count, expected_count)
                        if expected_count:
                            self.assertEqual(changed_tail['sequence'], count)
                        else:
                            self.assertIsNone(changed_tail)
                        with self.assertRaises(RuntimeFault) as failure:
                            jobs._validate_state(session, locked)
                        self.assertEqual(failure.exception.code, 'job_execution_integrity_failed')
                    finally:
                        session.execute('ROLLBACK TO SAVEPOINT original_events')
                        session.execute('RELEASE SAVEPOINT original_events')
                    jobs._validate_state(session, locked)


if __name__ == "__main__":
    unittest.main()
