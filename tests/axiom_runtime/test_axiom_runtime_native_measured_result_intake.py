"""Real durable measured/consolidated candidate chains; provider input is SYNTHETIC.

No hosted producer provenance, official/latest update or acceptance is claimed.
"""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'services/control-center-api'),
    str(ROOT/'services/control-center-api/tests'), str(Path(__file__).resolve().parent)]
import test_axiom_runtime_native_report_jobs as fixture
from lib import native_manual_measured_result as core
from lib.axiom_runtime import native_result_intake as intake, native_reports, native_report_jobs
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json, digest, principal_key


class MeasuredIntakeFixture(unittest.TestCase):
    """Composition only: never inherit the existing fixture's test suite."""
    def setUp(self):
        self.fixture = fixture.NativeReportFixture(methodName='runTest')
        self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        for name in ('app', 'repo', 'actor', 'folder', 'config', 'repository'):
            setattr(self, name, getattr(self.fixture, name))
        self.counter = 0

    def report(self, kind='assess_measured', *, full=False):
        self.parent = self.fixture.create_parent(kind, full=full)
        return self.fixture.prepare_report(self.parent)

    def enqueue(self, report, *, actor=None):
        self.counter += 1; actor = actor or self.actor; key = 'SYNTHETIC-measured-intake-'+str(self.counter)
        prepared = self.app.prepare_submission(intake.KIND, self.repo,
            {'profile': core.PROFILE, 'report_job_id': report['id']}, actor=actor, idempotency_key=key)
        return self.app.jobs.submit(intake.KIND, self.repo, prepared, actor=actor, idempotency_key=key)

    def run_intake(self, report, *, actor=None, expected='succeeded'):
        queued = self.enqueue(report, actor=actor)
        result = self.app.jobs.run_one(self.app.handlers, worker_id='SYNTHETIC-measured-intake')
        self.assertEqual(result['id'], queued['id']); self.assertEqual(result['state'], expected, result.get('error'))
        return result

    def concurrent_redelivery(self, report, *, force_record_inventory_race=False, force_finished_inventory_race=False):
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import contextmanager
        from threading import Barrier, Event, Lock, get_ident
        from lib.axiom_runtime.evidence import EvidenceError
        queued = [self.enqueue(report), self.enqueue(report)]
        barrier = Barrier(2); original = self.app.evidence.put_deterministic; faults = {}
        roles = {}; role_lock = Lock()
        self.assertFalse(force_record_inventory_race and force_finished_inventory_race)
        ordered_race = force_record_inventory_race or force_finished_inventory_race
        target_purpose = intake.ATTEMPT_PURPOSE if force_finished_inventory_race else intake.RECORD_PURPOSE
        target_phase = 'finished' if force_finished_inventory_race else None
        target_preflight = Event(); competing_start_published = Event(); refused_worker_done = Event()
        publication_order = []
        def business_records():
            return [record for record in self.app.evidence.list(self.repo)
                if record['metadata'].get('_deterministic_receipt', {}).get('purpose') == intake.RECORD_PURPOSE]
        def publication(*args, **kwargs):
            # Both real workers have passed genuine source/helper checks and
            # _prior_owned before the first slot. Never mock a checked helper.
            if kwargs['purpose'] == intake.ATTEMPT_PURPOSE and kwargs['metadata'].get('phase') == 'started':
                if ordered_race:
                    with role_lock:
                        roles[get_ident()] = 'refused' if not roles else 'survivor'
                    if roles[get_ident()] == 'survivor':
                        self.assertTrue(target_preflight.wait(timeout=60))
                else:
                    barrier.wait(timeout=60)
            if ordered_race and roles[get_ident()] == 'survivor' and kwargs['purpose'] == intake.RECORD_PURPOSE:
                self.assertTrue(refused_worker_done.wait(timeout=60))
                publication_order.append('survivor_record')
            if (ordered_race and roles[get_ident()] == 'refused'
                    and kwargs['purpose'] == target_purpose
                    and kwargs['metadata'].get('phase') == target_phase):
                guard = kwargs['publish_guard']
                @contextmanager
                def ordered_guard():
                    # The real RECORD or FINISHED preflight has finished. Let the other
                    # genuine worker publish its own STARTED receipt before
                    # this unchanged guard rechecks the inventory. No DB
                    # fence or filesystem lock is held while scheduling.
                    publication_order.append('target_preflight')
                    target_preflight.set()
                    self.assertTrue(competing_start_published.wait(timeout=60))
                    with guard():
                        yield
                kwargs['publish_guard'] = ordered_guard
            try:
                result = original(*args, **kwargs)
                if (ordered_race and roles[get_ident()] == 'survivor'
                        and kwargs['purpose'] == intake.ATTEMPT_PURPOSE
                        and kwargs['metadata'].get('phase') == 'started'):
                    publication_order.append('competing_started')
                    competing_start_published.set()
                return result
            except EvidenceError as error:
                faults[get_ident()] = (type(error), str(error), kwargs['purpose'], kwargs['metadata'].get('phase'))
                raise
        def worker(index):
            value = None
            try:
                value = self.app.jobs.run_one(self.app.handlers, worker_id='SYNTHETIC-race-'+str(index))
                return value, get_ident()
            finally:
                if ordered_race and roles.get(get_ident()) == 'refused':
                    try:
                        if force_finished_inventory_race:
                            # Real run_one has finalized the refused job. The
                            # survivor is still stopped before RECORD, so an
                            # already-written core is not an accepted result.
                            self.assertIsNotNone(value)
                            self.assertEqual(value['state'], 'failed')
                            self.assertEqual(value['error'], 'native_manual_stored_contract_invalid')
                            self.assertIsNone(value['result'])
                            self.assertEqual(faults.get(get_ident()), (EvidenceError,
                                'evidence_deterministic_state_changed', intake.ATTEMPT_PURPOSE, 'finished'))
                            started = intake._slot_id(self.repo, intake.ATTEMPT_PURPOSE,
                                core.key([value['id'], value['attempt'], 'started']))
                            self.assertEqual(self.app.evidence._record(self.repo, started)['metadata']['phase'], 'started')
                            finished = intake._slot_id(self.repo, intake.ATTEMPT_PURPOSE,
                                core.key([value['id'], value['attempt'], 'finished']))
                            with self.assertRaises(EvidenceError) as absent:
                                self.app.evidence._record(self.repo, finished)
                            self.assertEqual(str(absent.exception), 'evidence_not_found')
                            self.assertEqual(len(business_records()), 1)
                            self.assertEqual(intake.history(self.app, self.repo, profile=core.PROFILE)['entries'], [])
                        publication_order.append('refused_worker_terminal')
                    finally:
                        refused_worker_done.set()
        with patch.object(self.app.evidence, 'put_deterministic', side_effect=publication), ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker, i) for i in range(2)]
            pairs = [future.result(timeout=150) for future in futures]
        results = [row for row, _ in pairs]
        self.assertEqual(len({thread for _, thread in pairs}), 2)
        self.assertEqual({row['id'] for row in results}, {row['id'] for row in queued})
        summary = [{name: row[name] for name in ('id', 'state', 'error')} for row in results]
        self.assertTrue(any(row['state'] == 'succeeded' for row in results), summary)
        for row, thread in pairs:
            fault = faults.get(thread)
            if row['state'] == 'succeeded':
                self.assertIsNone(fault, summary)
                continue
            self.assertEqual(row['state'], 'failed', summary); self.assertIsNone(row['result'])
            if row['error'] == 'native_manual_admission_changed':
                self.assertIsNone(fault, summary)
            else:
                # The existing boundary wraps EvidenceError as stored-contract
                # failure. STARTED, RECORD and FINISHED
                # preflights can be invalidated by a genuine competing STARTED
                # publication. Require the exact underlying refusal and slot;
                # a generic outer code is never sufficient evidence.
                self.assertEqual(row['error'], 'native_manual_stored_contract_invalid', summary)
                self.assertIn(fault, (
                    (EvidenceError, 'evidence_deterministic_state_changed', intake.ATTEMPT_PURPOSE, 'started'),
                    (EvidenceError, 'evidence_deterministic_state_changed', intake.RECORD_PURPOSE, None),
                    (EvidenceError, 'evidence_deterministic_state_changed', intake.ATTEMPT_PURPOSE, 'finished')), summary)
                # A RECORD/FINISHED refusal retains its genuine STARTED receipt,
                # but never gets a FINISHED witness or accepted history entry.
                phase = 'started' if fault[2:] == (intake.ATTEMPT_PURPOSE, 'started') else 'finished'
                if phase == 'finished':
                    started = intake._slot_id(self.repo, intake.ATTEMPT_PURPOSE,
                        core.key([row['id'], row['attempt'], 'started']))
                    self.app.evidence._record(self.repo, started)
                refused = intake._slot_id(self.repo, intake.ATTEMPT_PURPOSE,
                    core.key([row['id'], row['attempt'], phase]))
                with self.assertRaises(EvidenceError) as absent:
                    self.app.evidence._record(self.repo, refused)
                self.assertEqual(str(absent.exception), 'evidence_not_found')
        if ordered_race:
            refused_pairs = [(row, thread) for row, thread in pairs if roles[thread] == 'refused']
            self.assertEqual(len(refused_pairs), 1)
            refused, thread = refused_pairs[0]
            self.assertEqual(refused['state'], 'failed', summary)
            self.assertEqual(faults[thread], (EvidenceError, 'evidence_deterministic_state_changed',
                target_purpose, target_phase), summary)
            self.assertEqual(publication_order, ['target_preflight', 'competing_started',
                'refused_worker_terminal', 'survivor_record'])
        self.assertEqual(len(business_records()), 1)
        before = intake.history(self.app, self.repo, profile=core.PROFILE)
        self.assertEqual(len(before['entries']), 1)
        accepted = {row['id'] for row in results if row['state'] == 'succeeded'}
        self.assertIn(before['entries'][0]['intake_job_id'], accepted)
        retry = self.run_intake(report)
        self.assertEqual(retry['result']['outcome'], 'duplicate')
        page = intake.history(self.app, self.repo, profile=core.PROFILE)
        self.assertEqual(len(page['entries']), 1)
        self.assertEqual(len(business_records()), 1)
        self.assertEqual(page['entries'][0]['record_reference'], before['entries'][0]['record_reference'])
        for row in results:
            if row['state'] == 'succeeded': self.assertEqual(row['result']['record'], retry['result']['record'])
            intake.validate_snapshot(self.app, row)
        intake.validate_snapshot(self.app, retry)
        return retry

    def signed_restore(self):
        from lib.axiom_runtime.bootstrap import create_runtime
        from lib.axiom_runtime import streaming_snapshots as streams, measured_assurance, consolidated_assurance
        from lib.axiom_runtime.snapshot_closure import validate_closure
        from test_axiom_runtime_domain_report_snapshots import snapshot_options
        for kind in ('assess_measured', 'assess_consolidated'):
            self.run_intake(self.report(kind, full=kind == 'assess_consolidated'))
        expected = intake.history(self.app, self.repo, profile=core.PROFILE)
        self.config['streaming_snapshot'] = {'max_bytes': 256 * 1024**2}
        options = snapshot_options(self.folder, self.config, name='SYNTHETIC-measured-history')
        identity = {key: options[key] for key in ('deployment_id', 'runtime_revision', 'snapshot_id')}
        self.config['oidc']['grants'].clear(); self.app.close()
        archive = self.folder/'SYNTHETIC-measured-history.axs'
        with ExitStack() as stack:
            for module, name in ((native_reports, 'render'), (native_reports, 'viewmodel'), (native_reports, 'native'),
                    (measured_assurance, 'assess_measured'), (consolidated_assurance, 'assess_consolidation'),
                    (intake, 'source_binding')):
                stack.enter_context(patch.object(module, name, side_effect=AssertionError('historical reinterpretation')))
            context = streams.snapshot_context(self.config, **identity, signing_key_id=options['key_id'])
            captured = streams.backup_runtime(self.config, archive, **options, validate_closure=validate_closure)
            self.assertTrue(captured['created'])
            target = {**deepcopy(self.config), 'state_root': str(self.folder/'SYNTHETIC-fresh-restored')}
            if hasattr(self, 'target_dsn'): target['database'] = {'driver': 'postgresql', 'dsn': self.target_dsn}
            restored = streams.restore_runtime(target, archive, expected_context=context,
                encryption_key=options['encryption_key'], verifier=options['signer'], validate_closure=validate_closure)
            self.assertTrue(restored['restored']); self.assertFalse(restored['sessions_restored'])
            with create_runtime(target) as application:
                self.assertEqual(intake.history(application, self.repo, profile=core.PROFILE), expected)
                for job in application.jobs.list_jobs(self.repo): validate_closure(application, application.jobs.get(job['id']))


class NativeMeasuredIntakeTests(MeasuredIntakeFixture):
    def test_concurrent_sqlite_delivery_and_explicit_redelivery_keep_one_business_record(self):
        self.concurrent_redelivery(self.report())

    def test_competing_started_publication_invalidates_real_record_preflight_without_duplicate_history(self):
        self.concurrent_redelivery(self.report(), force_record_inventory_race=True)

    def test_competing_started_publication_invalidates_real_finished_preflight_without_duplicate_history(self):
        self.concurrent_redelivery(self.report(), force_finished_inventory_race=True)

    def test_signed_fresh_sqlite_restore_keeps_both_families_without_current_model_or_original_actor_grant(self):
        self.signed_restore()

    def test_existing_authenticated_job_and_history_routes_accept_both_profiles_and_enforce_current_read_acl(self):
        import time
        from fastapi import FastAPI
        from axiom_control_center.runtime_api import create_runtime_api
        from axiom_control_center.runtime_auth import AccessPolicy, JwtAccessVerifier
        from test_runtime_api import SigningFixture, request
        signing = SigningFixture(); issuer = 'https://identity.example'
        grants = {'operator': {self.repo: ['operator', 'viewer']}, 'current-reader': {self.repo: ['viewer']}}
        verifier = JwtAccessVerifier(issuer=issuer, audience='axiom', jwks_url=issuer+'/jwks',
            policy=AccessPolicy(grants), jwks_loader=signing.jwks)
        api = FastAPI(); api.include_router(create_runtime_api(self.app.jobs, verifier, application=self.app))
        def call(path, *, subject='operator', **kwargs):
            # Real report/job work can outlive the fixture's normal token TTL.
            # Authenticate each request afresh so ACL assertions test authority,
            # while the separate expired-token assertion still tests expiry.
            token = signing.token(issuer=issuer, audience='axiom', subject=subject)
            return request(api, path, token=token, **kwargs)
        for i, kind in enumerate(('assess_measured', 'assess_consolidated')):
            report = self.report(kind, full=kind == 'assess_consolidated')
            answer = call('/jobs', method='POST',
                headers={'Idempotency-Key': 'SYNTHETIC-measured-api-'+str(i)},
                body={'kind': intake.KIND, 'repository_id': self.repo,
                    'payload': {'profile': core.PROFILE, 'report_job_id': report['id']}})
            self.assertEqual(answer.status_code, 202, answer.text)
            result = self.app.jobs.run_one(self.app.handlers)
            self.assertEqual(result['state'], 'succeeded', result.get('error'))
            self.assertEqual(answer.json()['job']['id'], result['id'])
            saved = call('/jobs/'+report['id']+'/native-result')
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()['native_result_candidates'][0]['recorded_projection']['source_kind'], kind)
        # The historical actor may retire, but today's requesting principal must
        # independently retain current read access to this repository.
        self.config['oidc']['grants'].pop('operator')
        verifier.policy = AccessPolicy({'current-reader': {self.repo: ['viewer']}})
        history_path = '/repositories/'+self.repo+'/native-manual-results?profile='+core.PROFILE
        page = call(history_path, subject='current-reader')
        self.assertEqual(page.status_code, 200, page.text)
        self.assertEqual({row['recorded_projection']['source_kind'] for row in page.json()['entries']},
            {'assess_measured', 'assess_consolidated'})
        self.assertFalse(page.json()['official_latest'])
        self.assertEqual(call(history_path).status_code, 404)
        self.assertEqual(call(history_path, subject='ungranted').status_code, 404)
        foreign = self.app.jobs.register_repository({**self.repository, 'native_id': 'foreign-api'})['id']
        self.assertEqual(call(history_path.replace(self.repo, foreign), subject='current-reader').status_code, 404)
        denied = call('/jobs', method='POST', subject='current-reader',
            headers={'Idempotency-Key': 'SYNTHETIC-viewer-cannot-intake'},
            body={'kind': intake.KIND, 'repository_id': self.repo,
                'payload': {'profile': core.PROFILE, 'report_job_id': report['id']}})
        self.assertEqual(denied.status_code, 403)
        expired = signing.token(issuer=issuer, audience='axiom', subject='current-reader',
            expires=int(time.time()) - 60)
        rejected = request(api, history_path, token=expired)
        self.assertEqual(rejected.status_code, 401)
        self.assertEqual(rejected.json()['detail']['code'], 'invalid_access_token')

    def test_actual_measured94_and_consolidated105_reports_enter_durable_16_plus16_history(self):
        for kind, full in (('assess_measured', False), ('assess_consolidated', True)):
            with self.subTest(kind=kind):
                report = self.report(kind, full=full)
                with patch.object(self.app.originals, 'open_verified', side_effect=AssertionError('prepare body opened')):
                    payload = intake.prepare(self.app, self.repo,
                        {'profile': core.PROFILE, 'report_job_id': report['id']}, actor=self.actor)
                self.assertEqual(payload['profile'], core.PROFILE)
                completed = self.run_intake(report)
                entry = intake.read(self.app, completed)
                projection = entry['recorded_projection']
                self.assertEqual(len(projection['technical']), 16); self.assertEqual(len(projection['assurance']), 16)
                self.assertEqual(projection['coverage']['measured_original_count'], 105 if full else 94)
                self.assertEqual(projection['source_kind'], kind)
                self.assertEqual(completed['result']['outcome'], 'recorded')
                page = intake.history(self.app, self.repo, profile=core.PROFILE)
                self.assertIn(entry, page['entries']); self.assertFalse(page['official_latest'])
                self.assertEqual(page['profile'], core.HISTORY_PROFILE)
                intake.validate_snapshot(self.app, completed)

    def test_redelivery_and_new_authorized_actor_preserve_one_business_record(self):
        report = self.report(); first = self.run_intake(report)
        actor = principal_key('https://identity.example', 'second-operator')
        self.config['oidc']['grants']['second-operator'] = {self.repo: ['operator', 'viewer']}
        for result in (self.run_intake(report), self.run_intake(report, actor=actor)):
            self.assertEqual(result['result']['outcome'], 'duplicate')
            self.assertEqual(result['result']['record'], first['result']['record'])
            self.assertNotEqual(result['result']['attempts']['started'], first['result']['attempts']['started'])
            intake.validate_snapshot(self.app, result)
        self.assertEqual(len(intake.history(self.app, self.repo, profile=core.PROFILE)['entries']), 1)

    def test_history_uses_retained_semantics_without_current_assessment_renderer_or_original_actor_grant(self):
        report = self.report(); completed = self.run_intake(report)
        expected = intake.read(self.app, completed)
        self.config['oidc']['grants'].clear()
        from lib.axiom_runtime import measured_assurance, consolidated_assurance
        with ExitStack() as stack:
            for module, name in ((native_reports, 'render'), (native_reports, 'viewmodel'), (native_reports, 'native'),
                    (measured_assurance, 'assess_measured'), (consolidated_assurance, 'assess_consolidation'),
                    (intake, 'source_binding')):
                stack.enter_context(patch.object(module, name, side_effect=AssertionError('current interpretation used')))
            stack.enter_context(patch.object(self.app, 'authorize', side_effect=AssertionError('old actor reauthorized')))
            stack.enter_context(patch.object(self.app.originals, 'open_verified', side_effect=AssertionError('original body rehashed')))
            stack.enter_context(patch.object(native_report_jobs, '_parent', side_effect=AssertionError('private parent reopened')))
            self.assertEqual(intake.read(self.app, completed), expected)
            self.assertEqual(intake.history(self.app, self.repo, profile=core.PROFILE)['entries'], [expected])

    def test_wrong_profile_cross_repository_and_extra_authority_are_refused(self):
        report = self.report(); foreign = self.app.jobs.register_repository({**self.repository, 'native_id': '999'})['id']
        for profile in (intake.PROFILE, intake.domain_core.PROFILE):
            with self.subTest(profile=profile), self.assertRaises(RuntimeFault):
                intake.prepare(self.app, self.repo, {'profile': profile, 'report_job_id': report['id']}, actor=self.actor)
        for repo, payload in ((foreign, {'profile': core.PROFILE, 'report_job_id': report['id']}),
                (self.repo, {'profile': core.PROFILE, 'report_job_id': report['id'], 'official_latest': True})):
            with self.subTest(repository=repo), self.assertRaises(RuntimeFault):
                intake.prepare(self.app, repo, payload, actor=self.actor)
        unauthorized = principal_key('https://identity.example', 'ungranted')
        with self.assertRaises(RuntimeFault):
            intake.prepare(self.app, self.repo, {'profile': core.PROFILE, 'report_job_id': report['id']}, actor=unauthorized)

    def test_corrupted_parent_assessment_ciphertext_prevents_all_attempt_publication(self):
        report = self.report(); self.enqueue(report)
        _, receipt = self.app.evidence.get(self.repo, self.parent['result']['assessment_evidence_id'])
        path = self.app.evidence.root/'blobs'/(receipt['content_digest']['value']+'.blob')
        raw = path.read_bytes(); path.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        with patch.object(self.app.evidence, 'put_deterministic', side_effect=AssertionError('publication before closure')) as retained:
            failed = self.app.jobs.run_one(self.app.handlers)
        retained.assert_not_called(); self.assertEqual(failed['state'], 'failed'); self.assertIsNone(failed['result'])

    def test_cancellation_after_started_slot_never_creates_history(self):
        report = self.report(); queued = self.enqueue(report); actual = self.app.evidence.put_deterministic
        def cancel(*args, **kwargs):
            result = actual(*args, **kwargs)
            if kwargs['metadata'].get('phase') == 'started': self.app.jobs.cancel(queued['id'], actor=self.actor)
            return result
        with patch.object(self.app.evidence, 'put_deterministic', side_effect=cancel):
            result = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(result['state'], 'cancelled'); self.assertIsNone(result['result'])
        self.assertEqual(intake.history(self.app, self.repo, profile=core.PROFILE)['entries'], [])
        intake.validate_snapshot(self.app, result)

    def test_authenticated_prior_semantic_variant_is_conflict_without_overwriting_history(self):
        report = self.report(); _, _, incoming, _ = intake._graph(self.app, self.repo, report['id'], profile=core.PROFILE)
        prior = deepcopy(incoming); prior['source']['model_source_digest'] = '0'*128
        prior['source'].pop('semantic_digest'); prior['source']['semantic_digest'] = digest(prior); core.validate_record(prior)
        existing = self.app.evidence.put_deterministic(self.repo, purpose=intake.RECORD_PURPOSE,
            key=prior['processing_key'], content=core.encoded(prior, core.CAPS['record']),
            metadata=intake._metadata('recorded_manual_result', prior['processing_key'], profile=core.PROFILE))
        done = self.run_intake(report); self.assertEqual(done['result']['outcome'], 'conflict')
        self.assertEqual(done['result']['record']['id'], existing['receipt']['id'])
        entry = intake.read(self.app, done); self.assertEqual(entry['entry_kind'], 'conflict')
        self.assertEqual(entry['commitments']['model_source_digest'], '0'*128)
        intake.validate_snapshot(self.app, done)

    def test_missing_owned_record_and_corrupt_finished_receipt_fail_history(self):
        report = self.report(); done = self.run_intake(report)
        path = next(self.app.evidence.root.rglob(done['result']['record']['id']+'.receipt'))
        raw = path.read_bytes(); path.unlink()
        with self.assertRaises(RuntimeFault):intake.history(self.app, self.repo, profile=core.PROFILE)
        path.write_bytes(raw); path.chmod(0o600)
        finish = next(self.app.evidence.root.rglob(done['result']['attempts']['finished']['id']+'.receipt'))
        raw = finish.read_bytes(); finish.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        with self.assertRaises(RuntimeFault):intake.validate_snapshot(self.app, done)


class NativeMeasuredPostgreSQLTests(MeasuredIntakeFixture):
    """Only explicitly provisioned disposable snapshot_source/target databases."""
    def setUp(self):
        from test_axiom_runtime_consolidated_postgresql import ConsolidatedPostgreSQLTests
        pg = ConsolidatedPostgreSQLTests(methodName='runTest')
        self.addCleanup(pg.doCleanups); pg.setUp()
        self.target_dsn = pg.target_dsn
        self.fixture = fixture.NativeReportFixture(methodName='runTest')
        self.fixture.chain = pg.fixture
        for name in ('app', 'repo', 'actor', 'folder', 'config'):
            setattr(self.fixture, name, getattr(pg.fixture, name))
            setattr(self, name, getattr(pg.fixture, name))
        self.repository = pg.fixture.base.repository; self.fixture.repository = self.repository
        self.counter = 0

    def test_concurrent_postgresql_delivery_and_explicit_redelivery_keep_one_business_record(self):
        self.concurrent_redelivery(self.report())

    def test_signed_fresh_postgresql_restore_keeps_measured_and_consolidated_history(self):
        self.signed_restore()
