"""Real durable measured/consolidated candidate chains; provider input is SYNTHETIC.

No hosted producer provenance, official/latest update or acceptance is claimed.
"""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'scripts'), str(ROOT/'services/control-center-api'),
    str(ROOT/'services/control-center-api/tests'), str(Path(__file__).resolve().parent)]
import test_axiom_runtime_native_report_jobs as fixture
from lib import native_manual_measured_result as core
from lib.axiom_runtime import native_result_intake as intake, native_reports, native_report_jobs
from lib.axiom_runtime.contracts import RuntimeFault, canonical_json, digest, principal_key
from lib.axiom_measurements.diagnostics import NATIVE_CONTEXT_PREFIX, native_intake_context


class MeasuredIntakeFixture(unittest.TestCase):
    """Composition only: never inherit the existing fixture's test suite."""
    def setUp(self):
        self.fixture = fixture.NativeReportFixture(methodName='runTest')
        self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        for name in ('app', 'repo', 'actor', 'folder', 'config', 'repository'):
            setattr(self, name, getattr(self.fixture, name))
        self.counter = 0

    def report(self, kind='assess_measured', *, full=False):
        started = time.monotonic()
        self.parent = self.fixture.create_parent(kind, full=full)
        parent_seconds = time.monotonic() - started
        started = time.monotonic()
        report = self.fixture.prepare_report(self.parent)
        # PG has its own setUp. Bind lazily to this report, never a later parent.
        if not hasattr(self, '_intake_contexts'): self._intake_contexts = {}
        self._intake_contexts[report['id']] = {
            'parent_job_id': self.parent['id'], 'source_kind': self.parent['kind'],
            'phase_seconds': {'parent': parent_seconds, 'prepare_report': time.monotonic() - started}}
        return report

    def _intake_failure(self, report, queued, result, expected, timings, elapsed, last_step, exception=False):
        """Best-effort test observation after the worker; never a handler hook."""
        try:
            report = report if type(report) is dict else {}
            queued = queued if type(queued) is dict else {}
            result = result if type(result) is dict else {}
            payload = report.get('payload') if type(report.get('payload')) is dict else {}
            context = getattr(self, '_intake_contexts', {}).get(report.get('id'), {})
            bound = payload.get('evaluation_job_id') == context.get('parent_job_id') and context.get('parent_job_id') is not None
            data = {'profile': 'axiom-native-intake-test/1', 'test_id': self.id(),
                'source_kind': context.get('source_kind') if bound else None,
                'parent_job_id': context.get('parent_job_id') if bound else None,
                'report_parent_job_id': payload.get('evaluation_job_id'), 'report_job_id': report.get('id'),
                'queued_job_id': queued.get('id'), 'intake_job_id': result.get('id'),
                'attempt': result.get('attempt'), 'state': result.get('state'), 'expected_state': expected,
                'job_error': result.get('error'), 'error_present': result.get('error') is not None,
                'exception_present': exception, 'phase_seconds': {**(context.get('phase_seconds', {}) if bound else {}), **timings},
                'elapsed_seconds': elapsed, 'last_completed_step': last_step}
            safe = native_intake_context(data)
            identifier = safe['intake_job_id'] or safe['queued_job_id']
            if identifier is not None and (safe['intake_job_id'] is None or safe['intake_job_id'] == safe['queued_job_id']):
                try: data['events'] = self.app.jobs.events(identifier)[-8:]
                except Exception: data['events'] = None
                # Three targeted metadata reads, only after an unexpected outcome.
                # An expected address is not proof of a published receipt/phase.
                if safe['attempt'] is not None and safe['attempt'] > 0 and safe['report_job_id'] is not None:
                    from lib.axiom_runtime.evidence import EvidenceError
                    processing = core.identity(self.repo, safe['report_job_id'])['processing_key']
                    slots = []
                    for slot in ('started', 'record', 'finished'):
                        purpose = intake.RECORD_PURPOSE if slot == 'record' else intake.ATTEMPT_PURPOSE
                        key = processing if slot == 'record' else core.key([identifier, safe['attempt'], slot])
                        expected_id = intake._slot_id(self.repo, purpose, key, profile=core.PROFILE)
                        row = {'slot': slot, 'expected_id': expected_id, 'read_status': 'unavailable'}
                        try:
                            receipt = self.app.evidence._record(self.repo, expected_id)
                            meta = receipt['metadata']
                            reserved = {'version': 1, 'purpose': purpose, 'key': key,
                                        'repository_id': self.repo, 'profile': core.PROFILE}
                            binding = (receipt.get('id') == expected_id and receipt.get('repository_id') == self.repo
                                and meta.get('profile') == core.PROFILE and meta.get('processing_key') == processing
                                and meta.get('classification') == ('recorded_manual_result' if slot == 'record' else 'local_native_intake_attempt')
                                and meta.get('_deterministic_receipt') == reserved
                                and meta.get('phase') == (None if slot == 'record' else slot))
                            row.update(observed_id=receipt.get('id'), present=True, metadata_binding_ok=binding,
                                       phase=meta.get('phase') if binding else None, read_status='observed')
                        except EvidenceError as error:
                            if str(error) == 'evidence_not_found': row.update(present=False, read_status='absent')
                        except Exception: pass
                        slots.append(row)
                    data['receipt_slots'] = slots
            safe = native_intake_context(data)
            if safe is not None:
                print(NATIVE_CONTEXT_PREFIX + json.dumps(safe, separators=(',', ':'), allow_nan=False), file=sys.stderr, flush=True)
        except Exception:
            # A broken observer/output must not replace the real assertion/error.
            pass

    def enqueue(self, report, *, actor=None):
        self.counter += 1; actor = actor or self.actor; key = 'SYNTHETIC-measured-intake-'+str(self.counter)
        prepared = self.app.prepare_submission(intake.KIND, self.repo,
            {'profile': core.PROFILE, 'report_job_id': report['id']}, actor=actor, idempotency_key=key)
        return self.app.jobs.submit(intake.KIND, self.repo, prepared, actor=actor, idempotency_key=key)

    def run_intake(self, report, *, actor=None, expected='succeeded'):
        started = time.monotonic(); step = None; timings = {}; queued = result = None
        try:
            begin = time.monotonic()
            try: queued = self.enqueue(report, actor=actor)
            finally: timings['enqueue'] = time.monotonic() - begin
            step = 'enqueue'
            begin = time.monotonic()
            try: result = self.app.jobs.run_one(self.app.handlers, worker_id='SYNTHETIC-measured-intake')
            finally: timings['run_one'] = time.monotonic() - begin
            step = 'run_one'
        except Exception:
            self._intake_failure(report, queued, result, expected, timings, time.monotonic() - started, step, exception=True)
            raise
        if (type(result) is not dict or type(queued) is not dict
                or result.get('id') != queued.get('id') or result.get('state') != expected):
            self._intake_failure(report, queued, result, expected, timings, time.monotonic() - started, step)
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


class IntakeDiagnosticTests(unittest.TestCase):
    """Diagnostic-only doubles plus one real SQLite failed job; no PG qualification."""
    def diagnostic_fixture(self, result, *, events=None):
        from types import SimpleNamespace
        case = MeasuredIntakeFixture(methodName='runTest')
        queued = {'id': 'job_'+'1'*32}
        case.repo = 'repo_'+'a'*128  # Valid grammar, explicitly synthetic identity.
        case.enqueue = lambda *a, **k: queued
        def unavailable(*a, **k): raise RuntimeError('SYNTHETIC-PRIVATE-READBACK')
        case.app = SimpleNamespace(handlers={}, jobs=SimpleNamespace(
            run_one=lambda *a, **k: result, events=events or unavailable),
            evidence=SimpleNamespace(_record=unavailable))
        return case

    def capture_failure(self, case, report):
        from contextlib import redirect_stderr
        from io import StringIO
        stream = StringIO()
        with redirect_stderr(stream), self.assertRaises(AssertionError): case.run_intake(report)
        lines = stream.getvalue().splitlines(); self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith(NATIVE_CONTEXT_PREFIX))
        return json.loads(lines[0][len(NATIVE_CONTEXT_PREFIX):])

    def test_real_failed_sqlite_job_keeps_assertion_and_observes_actual_events_and_absence(self):
        import base64
        import tempfile
        from lib.axiom_runtime.bootstrap import create_runtime
        with tempfile.TemporaryDirectory(prefix='axiom-SYN-intake-diagnostic-') as name:
            issuer = 'https://SYNTHETIC.invalid'
            repository = {'provider': 'github', 'instance': 'https://github.com', 'native_id': '1', 'path': 'SYN/diagnostic'}
            config = {'state_root': str(Path(name)/'state'), 'database': {'driver': 'sqlite'},
                'evidence_key_base64': base64.b64encode(bytes(range(32))).decode(), 'repositories': [repository],
                'oidc': {'issuer': issuer, 'audience': 'SYN', 'jwks_url': issuer+'/jwks', 'grants': {}}}
            with create_runtime(config) as application:
                repo = application.jobs.repositories()[0]['id']
                config['oidc']['grants'] = {'SYN-diagnostic': {repo: ['operator']}}
                case = self.diagnostic_fixture(None); case.app = application; case.repo = repo
                report = {'id': 'job_'+'f'*32}
                # Direct trusted test submission intentionally lacks the required
                # retained report binding. This is a genuine failed handler.
                queued = application.jobs.submit(intake.KIND, repo,
                    {'profile': core.PROFILE, 'report_job_id': report['id']},
                    actor=principal_key(issuer, 'SYN-diagnostic'), idempotency_key='SYN-diagnostic')
                case.enqueue = lambda *a, **k: queued
                value = self.capture_failure(case, report)
                actual = application.jobs.events(queued['id'])
                self.assertEqual(value['events'], [{'sequence': e['sequence'], 'kind': e['kind']} for e in actual])
                self.assertEqual(value['state'], 'failed'); self.assertEqual(value['intake_job_id'], queued['id'])
                self.assertIsNone(value['handler_checkpoint']); self.assertIsNone(value['handler_seconds'])
                self.assertGreaterEqual(value['phase_seconds']['run_one'], 0)
                self.assertEqual(application.evidence.list(repo), [])
                self.assertTrue(all(r['present'] is False and r['phase'] is None for r in value['receipt_slots']))

    def test_stale_or_missing_parent_binding_and_unknown_error_stay_unknown(self):
        result = {'id': 'job_'+'1'*32, 'state': 'failed', 'attempt': 0, 'error': 'SYNTHETIC-PRIVATE'}
        case = self.diagnostic_fixture(result)
        report = {'id': 'job_'+'2'*32, 'payload': {'evaluation_job_id': 'job_'+'4'*32, 'private': 'SYNTHETIC-PRIVATE'}}
        case._intake_contexts = {report['id']: {'parent_job_id': 'job_'+'3'*32,
            'source_kind': 'assess_measured', 'phase_seconds': {'parent': 99}}}
        value = self.capture_failure(case, report)
        self.assertIsNone(value['source_kind']); self.assertIsNone(value['parent_job_id'])
        self.assertIsNone(value['phase_seconds']['parent']); self.assertIsNone(value['job_error'])
        self.assertTrue(value['error_present']); self.assertIsNone(value['events'])
        self.assertNotIn('SYNTHETIC-PRIVATE', json.dumps(value))

    def test_normal_success_and_expected_failure_add_no_reads_or_output(self):
        from contextlib import redirect_stderr
        from io import StringIO
        for state in ('succeeded', 'failed'):
            result = {'id': 'job_'+'1'*32, 'state': state}
            def no_read(*a): raise AssertionError('normal path diagnostic read')
            case = self.diagnostic_fixture(result, events=no_read); out = StringIO()
            with redirect_stderr(out): returned = case.run_intake({'id': 'job_'+'2'*32}, expected=state)
            self.assertIs(returned, result); self.assertEqual(out.getvalue(), '')

    def test_enqueue_exception_and_broken_emitter_preserve_original_exception(self):
        from contextlib import redirect_stderr
        class BrokenStream:
            def write(self, text): raise OSError('SYNTHETIC broken stderr')
            def flush(self): pass
        case = self.diagnostic_fixture(None); error = RuntimeError('SYNTHETIC-original')
        def fail(*a, **k): raise error
        case.enqueue = fail
        with redirect_stderr(BrokenStream()), self.assertRaises(RuntimeError) as caught:
            case.run_intake({'id': 'job_'+'2'*32})
        self.assertIs(caught.exception, error)

    def test_lazy_report_context_uses_report_parent_not_last_parent(self):
        from types import SimpleNamespace
        case = self.diagnostic_fixture({'id': 'job_'+'1'*32, 'state': 'failed'})
        parents = [{'id': 'job_'+'3'*32, 'kind': 'assess_measured'},
                   {'id': 'job_'+'4'*32, 'kind': 'assess_consolidated'}]
        case.fixture = SimpleNamespace(create_parent=lambda *a, **k: parents.pop(0),
            prepare_report=lambda parent: {'id': 'job_'+('5' if parent['kind']=='assess_measured' else '6')*32,
                'payload': {'evaluation_job_id': parent['id']}})
        first = case.report(); case.report('assess_consolidated')
        value = self.capture_failure(case, first)
        self.assertEqual(value['source_kind'], 'assess_measured')
        self.assertEqual(value['parent_job_id'], first['payload']['evaluation_job_id'])

    def test_receipt_address_without_matching_metadata_does_not_invent_phase(self):
        from lib.axiom_runtime.evidence import EvidenceError
        result = {'id': 'job_'+'1'*32, 'state': 'failed', 'attempt': 1,
                  'error': 'native_manual_deadline_exceeded'}
        case = self.diagnostic_fixture(result)
        report = {'id': 'job_'+'2'*32}
        processing = core.identity(case.repo, report['id'])['processing_key']
        started = intake._slot_id(case.repo, intake.ATTEMPT_PURPOSE,
                                  core.key([result['id'], 1, 'started']), profile=core.PROFILE)
        def metadata_only(repo, identifier):
            if identifier != started: raise EvidenceError('evidence_not_found')
            return {'id': identifier, 'repository_id': repo, 'metadata': {
                'profile': core.PROFILE, 'classification': 'local_native_intake_attempt',
                'processing_key': processing, 'phase': 'started',
                '_deterministic_receipt': {'version': 1, 'purpose': 'SYNTHETIC-wrong-purpose'}}}
        case.app.evidence._record = metadata_only
        value = self.capture_failure(case, report)
        row = value['receipt_slots'][0]
        self.assertTrue(row['present']); self.assertFalse(row['metadata_binding_ok'])
        self.assertIsNone(row['phase'])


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



class NativeMeasuredCurrentParentTests(MeasuredIntakeFixture):
    """SYNTHETIC actual SQLite graphs; no PG/VM or timing qualification."""

    def test_single_current_parent_prefix_retains94_and105_semantics_and_three_graphs(self):
        import base64
        import inspect
        for kind, full in (('assess_measured', False), ('assess_consolidated', True)):
            with self.subTest(kind=kind):
                report = self.report(kind, full=full); modes = []; graphs = []; owned = []; records = []
                original_get = self.app.jobs.get; original_put = self.app.evidence.put_deterministic
                def observe_get(identifier):
                    # Observe only direct semantic job reads, then forward to the
                    # authenticated store. No global/profile hook or helper patch.
                    frame = inspect.currentframe().f_back
                    try:
                        if identifier == report['id'] and frame.f_code is intake._graph.__code__:
                            graphs.append(frame.f_locals['verify_originals'])
                        if identifier == self.parent['id'] and frame.f_code is native_report_jobs._parent.__code__:
                            modes.append(frame.f_locals['verify_originals'])
                            if frame.f_back.f_code is native_report_jobs._validate_completed_with_parent.__code__:
                                owned.append(frame.f_locals['verify_originals'])
                    finally: del frame
                    return original_get(identifier)
                def observe_put(*args, **kwargs):
                    if kwargs['purpose'] == intake.RECORD_PURPOSE: records.append(kwargs['content'])
                    return original_put(*args, **kwargs)
                with patch.object(self.app.jobs, 'get', new=observe_get), \
                        patch.object(self.app.evidence, 'put_deterministic', new=observe_put):
                    completed = self.run_intake(report)
                counts = {'graph': len(graphs), 'parent': len(modes), 'owned_full_parent': len(owned)}
                self.assertEqual(graphs, [False, True, False])
                self.assertEqual(counts, {'graph': 3, 'parent': 3, 'owned_full_parent': 1})
                self.assertEqual(modes, [False, True, False])
                self.assertEqual(owned, [True])
                self.assertEqual(len(records), 1); record = json.loads(records[0])
                prepared = completed['payload']['intake_binding']['graph']
                self.assertEqual(digest(record), prepared['record_digest'])
                self.assertEqual(record['source']['semantic_digest'], prepared['semantic_digest'])
                self.assertEqual(prepared['parent']['result_digest'], digest(self.parent['result']))
                projection = next(row for row in report['result']['plan']['files'] if row['path'].endswith('/assessment.json'))
                self.assertEqual(record['assessment'], json.loads(base64.b64decode(projection['content_base64'])))
                self.assertEqual(len(record['assessment']['technical']), 16)
                self.assertEqual(len(record['assessment']['assurance']), 16)
                self.assertEqual(record['assessment']['coverage']['measured_original_count'], 105 if full else 94)
                print('SYNTHETIC_CURRENT_PARENT_PREFIX ' + json.dumps({'source_kind': kind, 'counts': counts,
                    'parent_modes': modes, 'scope': 'one SYN SQLite prepare-worker-final prefix; direct instance-port observation, no profiler'}), flush=True)

    def test_full_parent_rejects_backing_archive_and_consolidated_staging_ciphertext(self):
        for kind in ('assess_measured', 'assess_consolidated'):
            with self.subTest(kind=kind):
                report = self.report(kind, full=kind == 'assess_consolidated')
                if kind == 'assess_measured':
                    originals = self.parent['result']['assessment']['measured_result']['originals']
                    target = next(row['custody']['archive_reference'] for row in originals.values()
                        if row['custody'].get('archive_reference') is not None)
                else:
                    target = next(iter(self.parent['payload']['staging_originals'].values()))
                receipt = self.app.originals.get_receipt(self.repo, target['id'])
                path = self.app.originals.root / 'objects' / (receipt['object_id'] + '.blob')
                before = path.read_bytes(); reached = []; verify = self.app.originals.verify_closure
                queued = self.enqueue(report); retained = {row['id'] for row in self.app.evidence.list(self.repo)}
                def corrupt(repo, identifier, *, check=lambda: None):
                    if identifier == target['id']:
                        reached.append(identifier); path.write_bytes(before[:-1] + bytes([before[-1] ^ 1]))
                    return verify(repo, identifier, check=check)
                try:
                    with patch.object(self.app.originals, 'verify_closure', new=corrupt):
                        result = self.app.jobs.run_one(self.app.handlers)
                    self.assertEqual(result['id'], queued['id']); self.assertEqual(result['state'], 'failed')
                    self.assertIsNone(result['result']); self.assertTrue(reached)
                    self.assertEqual({row['id'] for row in self.app.evidence.list(self.repo)}, retained)
                finally: path.write_bytes(before)
                self.app.originals.assert_quiescent()

    def test_full_graph_rebinds_both_private_bodies_and_returned_verified_receipts(self):
        report = self.report(); original = self.app.originals.read_verified
        for name in ('assessment.json', 'report.md'):
            identifier = report['result']['native_export']['artifacts'][name]['reference']['id']
            for change in ('body', 'receipt'):
                with self.subTest(artifact=name, change=change):
                    queued = self.enqueue(report); retained = {row['id'] for row in self.app.evidence.list(self.repo)}; reached = []
                    def changed(repo, evidence_id, **kwargs):
                        raw, receipt = original(repo, evidence_id, **kwargs)
                        if evidence_id == identifier:
                            reached.append(evidence_id)
                            if change == 'body': raw = bytes([raw[0] ^ 1]) + raw[1:]
                            else:
                                receipt = deepcopy(receipt); receipt['metadata']['artifact_name'] = 'SYNTHETIC-wrong-slot'
                        return raw, receipt
                    with patch.object(self.app.originals, 'read_verified', new=changed):
                        result = self.app.jobs.run_one(self.app.handlers)
                    self.assertEqual(result['id'], queued['id']); self.assertEqual(result['state'], 'failed')
                    self.assertEqual(result['error'], 'native_report_artifact_' + ('bytes_changed' if change == 'body' else 'receipt_changed'))
                    self.assertIsNone(result['result']); self.assertEqual(reached, [identifier])
                    self.assertEqual({row['id'] for row in self.app.evidence.list(self.repo)}, retained)

    def test_cancel_and_operating_lease_failure_during_full_original_read_publish_nothing(self):
        report = self.report(); verify = self.app.originals.verify_closure; lease = self.app.assert_operating_lease
        for failure in ('cancel', 'lease'):
            with self.subTest(failure=failure):
                queued = self.enqueue(report); retained = {row['id'] for row in self.app.evidence.list(self.repo)}; reached = []
                def operating_lease():
                    if failure == 'lease' and reached: raise RuntimeFault('SYNTHETIC_operating_lease_lost', 503)
                    return lease()
                def abort(repo, identifier, *, check=lambda: None):
                    if not reached:
                        reached.append(identifier)
                        if failure == 'cancel': self.app.jobs.cancel(queued['id'], actor=self.actor)
                    return verify(repo, identifier, check=check)
                with patch.object(self.app, 'assert_operating_lease', new=operating_lease), \
                        patch.object(self.app.originals, 'verify_closure', new=abort):
                    result = self.app.jobs.run_one(self.app.handlers)
                self.assertEqual(result['id'], queued['id']); self.assertTrue(reached); self.assertIsNone(result['result'])
                self.assertEqual(result['state'], 'cancelled' if failure == 'cancel' else 'failed')
                self.assertEqual(result['error'], None if failure == 'cancel' else 'SYNTHETIC_operating_lease_lost')
                self.assertEqual({row['id'] for row in self.app.evidence.list(self.repo)}, retained)
                self.app.originals.assert_quiescent()

    def test_parent_drift_after_finished_publication_is_seen_by_real_final_graph(self):
        report = self.report(); queued = self.enqueue(report); finished = []; observed = []
        get = self.app.jobs.get; publish = self.app.evidence.put_deterministic
        def changed_get(identifier):
            value = get(identifier)
            if finished and identifier == self.parent['id']:
                observed.append(identifier); value = deepcopy(value)
                value['result']['assessment_content_digest']['value'] = '0' * 128
            return value
        def after_finished(*args, **kwargs):
            value = publish(*args, **kwargs)
            if kwargs['metadata'].get('phase') == 'finished': finished.append(value['receipt']['id'])
            return value
        with patch.object(self.app.jobs, 'get', new=changed_get), \
                patch.object(self.app.evidence, 'put_deterministic', new=after_finished):
            result = self.app.jobs.run_one(self.app.handlers)
        self.assertEqual(result['id'], queued['id']); self.assertTrue(finished); self.assertTrue(observed)
        self.assertEqual(result['state'], 'failed'); self.assertIsNone(result['result'])
        self.assertEqual(result['error'], 'measured_job_historical_result_binding_mismatch')
        self.assertEqual(intake.history(self.app, self.repo, profile=core.PROFILE)['entries'], [])
        intake.validate_snapshot(self.app, result)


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
