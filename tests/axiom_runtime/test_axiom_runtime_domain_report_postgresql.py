"""Synthetic observations/provider; actual general reports and fresh PG recovery.

One composed case, no inherited predecessor tests. Only explicitly provisioned
snapshot_source/snapshot_target databases under the established exclusive lock.
"""
from copy import deepcopy
import fcntl
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import test_axiom_runtime_domain_report_jobs as domain_fixture
import test_axiom_runtime_domain_report_snapshots as snapshot_fixture
import test_axiom_runtime_consolidated_postgresql as pg_fixture
from lib.axiom_runtime import assessments, domain_reports, native_report_jobs, native_reports
from lib.axiom_runtime import streaming_snapshots
from lib.axiom_runtime.bootstrap import create_runtime
from lib.axiom_runtime.contracts import canonical_json
from lib.axiom_runtime.snapshot_closure import validate_closure


class DomainReportPostgreSQLTests(unittest.TestCase):
    # Reuse fixed-table cleanup only; no imported TestCase global or inherited
    # tests can silently execute the older105-chain PG case a second time.
    reset_databases = pg_fixture.ConsolidatedPostgreSQLTests.reset_databases

    def setUp(self):
        import psycopg
        from psycopg.conninfo import conninfo_to_dict
        selected = os.environ.get('AXIOM_STREAM_SNAPSHOT_TEST_CONFIG')
        if not selected: self.skipTest('Explicit dedicated PostgreSQL config not supplied')
        path = Path(selected)
        if not path.is_file(): raise RuntimeError('explicit_postgres_config_unavailable')
        settings = json.loads(path.read_text())
        self.source_dsn, self.target_dsn = settings['source_dsn'], settings['target_dsn']
        if (conninfo_to_dict(self.source_dsn).get('dbname') != 'snapshot_source'
                or conninfo_to_dict(self.target_dsn).get('dbname') != 'snapshot_target'):
            raise RuntimeError('dedicated_snapshot_database_names_required')
        descriptor = os.open(path.parent / 'snapshot-tests.lock', os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        self.addCleanup(os.close, descriptor)  # Final cleanup releases exclusive DB ownership.
        self.addCleanup(self.reset_databases); self.reset_databases()
        self.fixture = domain_fixture.GeneralReportFixture()
        self.addCleanup(self.fixture.doCleanups); self.fixture.setUp()
        fixture = self.fixture
        providers, ci = fixture.app.providers, fixture.app.ci
        fixture.app.close()
        source = Path(fixture.config['state_root']); self.assertEqual(source, fixture.folder / 'state')
        for suffix in ('', '-wal', '-shm'):
            try: (source / ('runtime.sqlite3' + suffix)).unlink()
            except FileNotFoundError: pass
        fixture.config['database'] = {'driver': 'postgresql', 'dsn': self.source_dsn}
        fixture.app = create_runtime(fixture.config)
        fixture.app.providers, fixture.app.ci = providers, ci
        self.assertEqual(fixture.app.jobs.store.dialect, 'postgresql')

    def test_all_general_profiles_ci_input_private_reports_reviewed_apply_signed_fresh_pg_restore(self):
        fixture = self.fixture; chains = []; capture = None
        for domain in ('devsecops', 'architecture'):
            for profile in ('released-l1', 'repository-model'):
                with self.subTest(domain=domain, profile=profile):
                    if (domain, profile) == ('devsecops', 'released-l1'):
                        parent, capture = fixture.create_ci_parent(domain, profile)
                    else: parent = fixture.create_parent(domain, profile, findings=True)
                    self.assertNotIn('assessment_evidence_id', parent['result'])
                    proposal = fixture.prepare_report(parent)
                    applied = snapshot_fixture.reviewed_apply(fixture, proposal, key='pg-' + domain + '-' + profile)
                    raw = {name: native_report_jobs.artifact(fixture.app, proposal, name)[0]
                           for name in native_reports.ARTIFACT_NAMES}
                    self.assertEqual(raw['assessment.json'], canonical_json(parent['result']).encode())
                    self.assertEqual(proposal['result']['native_export']['profile'], domain_reports.PROFILE)
                    chains.append((parent, proposal, applied, raw, deepcopy(proposal['result']['plan']['files'])))
        self.assertIsNotNone(capture)
        jobs = {row['id']: fixture.app.jobs.get(row['id']) for row in fixture.app.jobs.list_jobs(fixture.repo)}
        events = {identifier: fixture.app.jobs.events(identifier) for identifier in jobs}
        evidence = {row['id']: fixture.app.evidence.get(fixture.repo, row['id'])
                    for row in fixture.app.evidence.list(fixture.repo)}
        originals = {identifier: native_report_jobs._receipt_digest(fixture.app.originals.get_receipt(fixture.repo, identifier))
                     for identifier in fixture.app.originals.receipt_ids(fixture.repo)}
        fixture.app.jobs.store.session_put('domain-pg-session', {'synthetic': 'must-reauthenticate'}, expires_at=4000000000)
        fixture.app.close()
        options = snapshot_fixture.snapshot_options(fixture.folder, fixture.config, name='domain-report-postgresql')
        identity = {k: options[k] for k in ('deployment_id', 'runtime_revision', 'snapshot_id')}
        context = streaming_snapshots.snapshot_context(fixture.config, **identity, signing_key_id=options['key_id'])
        path = fixture.folder / 'general-reports.axs'
        # Full historical recovery must neither rerun OPA nor reevaluate a
        # stored report under today's renderer/defaults/grants.
        fixture.config['oidc']['grants'] = {}
        with patch.object(domain_reports, 'render', side_effect=AssertionError('historical render')), \
             patch.object(native_reports, 'source_binding', side_effect=AssertionError('historical source policy')), \
             patch.object(assessments, 'assess', side_effect=AssertionError('historical OPA')), \
             patch.object(domain_reports, 'DESCRIPTION', 'A later description'):
            sealed = streaming_snapshots.backup_runtime(fixture.config, path, **options, validate_closure=validate_closure)
            self.assertTrue(sealed['created'])
            target = {**deepcopy(fixture.config), 'state_root': str(fixture.folder / 'fresh-general-pg'),
                      'database': {'driver': 'postgresql', 'dsn': self.target_dsn}}
            restored = streaming_snapshots.restore_runtime(target, path, expected_context=context,
                encryption_key=options['encryption_key'], verifier=options['signer'], validate_closure=validate_closure)
            self.assertEqual(restored['jobs'], len(jobs)); self.assertFalse(restored['sessions_restored'])
            app = create_runtime(target); self.addCleanup(app.close)
            self.assertIsNone(app.jobs.store.session_get('domain-pg-session'))
            self.assertEqual({row['id']: app.jobs.get(row['id']) for row in app.jobs.list_jobs(fixture.repo)}, jobs)
            self.assertEqual({identifier: app.jobs.events(identifier) for identifier in jobs}, events)
            self.assertEqual({row['id']: app.evidence.get(fixture.repo, row['id']) for row in app.evidence.list(fixture.repo)}, evidence)
            self.assertEqual({identifier: native_report_jobs._receipt_digest(app.originals.get_receipt(fixture.repo, identifier))
                              for identifier in app.originals.receipt_ids(fixture.repo)}, originals)
            for parent, proposal, applied, private, public in chains:
                for job in (parent, proposal, applied): validate_closure(app, app.jobs.get(job['id']))
                for name, raw in private.items():
                    self.assertEqual(native_report_jobs.artifact(app, app.jobs.get(proposal['id']), name)[0], raw)
                self.assertEqual(app.jobs.get(proposal['id'])['result']['plan']['files'], public)
            app.evidence.get(fixture.repo, capture['result']['archive_evidence_id'])
            for row in capture['result']['members']: app.evidence.get(fixture.repo, row['evidence_id'])
            for identifier in originals: app.originals.verify_closure(fixture.repo, identifier, check=app.assert_operating_lease)
            app.originals.assert_quiescent()


if __name__ == '__main__': unittest.main()
