"""Same actual proof jobs on an explicitly supplied own disposable native PG."""
import os
import unittest
from test_axiom_runtime_assurance_proofs import run_isolated


@unittest.skipUnless(os.environ.get('AXIOM_PROOF_TEST_POSTGRES_DSN'), 'own disposable PostgreSQL DSN not configured')
class NativePostgreSQLAssuranceProofTests(unittest.TestCase):
    def test_native_pg_roles_and_real_signatures(self): run_isolated('positive_roles', postgres=True)
    def test_native_pg_duplicate_conflict_invalid(self): run_isolated('duplicate_conflict_invalid', postgres=True)
    def test_native_pg_independent_process_races(self): run_isolated('independent_process_races', postgres=True)
    def test_native_pg_atomic_cancel_lease_crash(self): run_isolated('atomic_cancel_lease_crash', postgres=True)
    def test_native_pg_indexed_and_aead_tamper(self): run_isolated('indexed_and_aead_tamper', postgres=True)
    def test_native_pg_process_death_publication(self): run_isolated('process_death_publication_boundaries', postgres=True)
    def test_native_pg_signed_fresh_restore(self): run_isolated('signed_restore_and_bad_closure', postgres=True)
    def test_native_pg_queued_input_closure(self): run_isolated('queued_input_closure', postgres=True)
