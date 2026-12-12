"""Real durable claim fencing across short local publication operations."""
from pathlib import Path
import sys
import tempfile
import threading
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from lib.axiom_runtime.jobs import RuntimeJobs
from lib.axiom_runtime.store import SQLiteStore
from lib.axiom_runtime.contracts import RuntimeFault


class PublicationGuardTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.store=SQLiteStore(Path(temporary.name)/'state.sqlite3');self.addCleanup(self.store.close)
        self.jobs=RuntimeJobs(self.store)
        self.repo=self.jobs.register_repository({'provider':'github','instance':'https://github.com','native_id':'77','path':'test/repo'})['id']
        self.job=self.jobs.submit('intake_evidence',self.repo,{'fixture':'publication'},idempotency_key='one',actor='operator')

    def test_handler_receives_unserialized_guard_and_can_checkpoint_inside_it(self):
        def handler(job,cancelled):
            self.assertNotIn('claim_token',job)
            with cancelled.publication_guard():
                self.assertFalse(cancelled())
                self.assertFalse(cancelled())
            return {'published':True}
        result=self.jobs.run_one({'intake_evidence':handler})
        self.assertEqual(result['state'],'succeeded')
        self.assertEqual(result['result'],{'published':True})

    def test_saved_guard_cannot_publish_after_job_completed(self):
        saved=[]
        def handler(job,cancelled):
            saved.append(cancelled.publication_guard)
            return {'done':True}
        self.jobs.run_one({'intake_evidence':handler})
        with self.assertRaises(RuntimeFault) as raised:
            with saved[0]():self.fail('stale guard entered')
        self.assertEqual(raised.exception.code,'worker_lease_lost')

    def test_cancelled_job_cannot_enter_publication(self):
        published=[]
        def handler(job,cancelled):
            self.jobs.cancel(job['id'],actor='operator')
            with cancelled.publication_guard():published.append(True)
            return {}
        result=self.jobs.run_one({'intake_evidence':handler})
        self.assertEqual(result['state'],'cancelled');self.assertEqual(published,[])

    def test_nested_guard_is_rejected_without_deadlock(self):
        def handler(job,cancelled):
            with cancelled.publication_guard():
                with self.assertRaises(RuntimeFault) as raised:
                    with cancelled.publication_guard():pass
                self.assertEqual(raised.exception.code,'publication_guard_nested')
            return {'done':True}
        self.assertEqual(self.jobs.run_one({'intake_evidence':handler})['state'],'succeeded')

    def test_stop_request_checkpoint_inside_guard_does_not_open_another_transaction(self):
        stop=threading.Event()
        def handler(job,cancelled):
            with cancelled.publication_guard():
                stop.set()
                self.assertTrue(cancelled())
            return {'completed_before_stop':True}
        result=self.jobs.run_one({'intake_evidence':handler},stop_event=stop)
        self.assertEqual(result['state'],'succeeded')

    def test_expired_claim_is_not_resurrected_by_publication(self):
        at=[100.0];self.jobs.clock=lambda:at[0]
        published=[]
        def handler(job,cancelled):
            at[0]+=11
            with cancelled.publication_guard():published.append(True)
            return {}
        result=self.jobs.run_one({'intake_evidence':handler},lease_seconds=10)
        self.assertEqual(published,[]);self.assertEqual(result['state'],'running')
        self.jobs.recover();self.assertEqual(self.jobs.get(self.job['id'])['state'],'queued')
