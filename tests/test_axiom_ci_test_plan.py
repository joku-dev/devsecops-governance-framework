"""Synthetic CI selection, real Git resolution, and fail-closed gate regressions."""
import ast
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock
import zipfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ci/axiom_test_plan.py"
spec = importlib.util.spec_from_file_location("ci_plan", SCRIPT)
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


class TestSelection(unittest.TestCase):
    def test_runtime_changes_have_one_full_reference_and_critical_backend_gates(self):
        for path in ("scripts/lib/axiom_runtime/store.py", "scripts/lib/axiom_runtime/jobs.py",
                     "scripts/lib/axiom_runtime/recovery.py", "services/control-center-api/axiom_control_center/runtime_api.py",
                     "tests/axiom_runtime/test_axiom_runtime_package_updates.py", "schemas/axiom-runtime-package-update.schema.json"):
            with self.subTest(path=path):
                plan = ci.selection([("M", path)])
                self.assertTrue(plan["postgres"] and plan["update"])
                full = [row for row in plan["matrix"]["include"] if row["full"]]
                self.assertEqual([(r["runner"], r["python"]) for r in full], [("ubuntu-24.04", "3.13")])

    def test_installer_credentials_and_deployment_keep_long_vm(self):
        for path in ("infra/ansible/runtime.yml", "scripts/deploy_vm.py", "scripts/lib/private_credentials.py",
                     "tests/integration/run_package_update.py", "tests/test_vm_deployment.py"):
            with self.subTest(path=path):
                plan = ci.selection([("M", path)])
                self.assertTrue(all(plan[k] for k in ("runtime", "postgres", "update", "long_vm")))

    def test_shared_dependencies_workflows_and_unknowns_keep_all_safety_gates_and_one_full(self):
        for path in ("requirements-deployment.lock", "services/control-center-api/requirements-runtime.lock",
                     ".github/workflows/axiom-runtime.yml", "scripts/lib/new_shared_helper.py"):
            with self.subTest(path=path):
                plan = ci.selection([("M", path)])
                self.assertTrue(all(plan[k] for k in ("runtime", "postgres", "update", "long_vm")))
                self.assertFalse(plan["full_matrix"])
                self.assertEqual(sum(row["full"] for row in plan["matrix"]["include"]), 1)

    def test_only_explicit_explanatory_docs_are_light(self):
        plan = ci.selection([("M", "docs/operations/guides/how-to-use.md")])
        self.assertTrue(plan["runtime"])
        self.assertFalse(any(plan[key] for key in ("postgres", "update", "long_vm")))
        for path in ("docs/governance/source-documents/source.md", "docs/governance/change-requests/GCR.md",
                     "docs/governance/review-packets/review.md", "requirements/native-sources/a.md"):
            with self.subTest(path=path):
                self.assertTrue(ci.selection([("M", path)])["postgres"])

    def test_deleted_renamed_unavailable_diff_cannot_suppress_gates(self):
        for changes in ([], [("D", "docs/operations/guides/a.md")], [("R100", "apps/control-center/a.ts")]):
            plan = ci.selection(changes)
            self.assertTrue(all(plan[k] for k in ("runtime", "postgres", "update", "long_vm")))
            self.assertEqual(sum(row["full"] for row in plan["matrix"]["include"]), 1)

    def test_ui_keeps_real_packaged_update(self):
        plan = ci.selection([("M", "apps/control-center/src/RuntimeView.tsx")])
        self.assertTrue(plan["runtime"] and plan["update"])
        self.assertFalse(plan["postgres"] or plan["long_vm"])

    def test_full_mode_ignores_light_change_classification(self):
        plan = ci.selection([("M", "docs/operations/guides/a.md")], full=True)
        self.assertTrue(all(plan[k] for k in ("runtime", "postgres", "update", "long_vm", "full_matrix")))
        self.assertTrue(all(r["full"] for r in plan["matrix"]["include"]))

    def test_api_runtime_lock_is_common_dependency(self):
        # A lock change is broader than an ordinary API implementation change.
        plan = ci.selection([("M", "services/control-center-api/requirements-runtime.lock")])
        self.assertTrue(plan["long_vm"])
        self.assertFalse(plan["full_matrix"])

    def test_long_lived_pr_old_shared_changes_never_force_four_full_suites(self):
        old = [("M", ".github/workflows/axiom-runtime.yml"),
               ("M", ".github/workflows/control-center.yml"),
               ("M", ".github/workflows/requirement-lifecycle.yml"),
               ("M", ".github/workflows/vm-installation.yml"),
               ("M", "services/control-center-api/requirements-runtime.lock")]
        for later in ([("M", "scripts/lib/axiom_runtime/jobs.py")],
                      [("M", "services/control-center-api/requirements-runtime.lock")],
                      [("D", "requirements-old.lock"), ("A", "requirements-new.lock")]):
            with self.subTest(later=later):
                plan = ci.selection(old + later)
                self.assertTrue(all(plan[k] for k in ("postgres", "update", "long_vm")))
                self.assertEqual(sum(row["full"] for row in plan["matrix"]["include"]), 1)
                self.assertEqual(plan["safety_scope"], "cumulative_pr_diff")

    def test_previously_filtered_roots_reach_conservative_safety_selection(self):
        for path in ("releases/package/manifest.json", "status/results/run.json", "generated/report.md",
                     ".agents/roles/repo-steward.yaml", ".github/actions/setup/action.yml"):
            with self.subTest(path=path):
                plan = ci.selection([("M", path)])
                self.assertTrue(all(plan[k] for k in ("runtime", "postgres", "update", "long_vm")))
                self.assertFalse(plan["full_matrix"])

    def test_cli_uses_complete_base_to_current_source_not_latest_push(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=CI regression",
                    "-c", "user.email=ci-regression@example.invalid", *args], cwd=root, text=True).strip()
            git("init", "--quiet")
            (root / "README.md").write_text("synthetic CI selection fixture\n")
            git("add", "."); git("commit", "--quiet", "-m", "base")
            base = git("rev-parse", "HEAD")
            lock = root / "requirements-test.lock"; lock.write_text("old cumulative risk\n")
            git("add", "."); git("commit", "--quiet", "-m", "shared input")
            guide = root / "docs/operations/guides/a.md"; guide.parent.mkdir(parents=True)
            guide.write_text("later explanatory edit\n")
            git("add", "."); git("commit", "--quiet", "-m", "later normal commit")
            source = git("rev-parse", "HEAD")
            env = {**os.environ, "GITHUB_OUTPUT": str(root / "outputs"), "GITHUB_EVENT_NAME": "pull_request",
                   "PR_BASE_SHA": base, "REQUESTED_SOURCE_SHA": source, "QUALIFICATION_MODE": "full"}
            result = subprocess.run([os.sys.executable, str(SCRIPT), "plan"], cwd=root, env=env,
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads(result.stdout)
            self.assertTrue(all(plan[k] for k in ("postgres", "update", "long_vm")))
            self.assertEqual(sum(row["full"] for row in plan["matrix"]["include"]), 1)
            self.assertEqual(plan["source_sha"], source)
            self.assertEqual(plan["source_tree"], git("rev-parse", "HEAD^{tree}"))


class ResultGates(unittest.TestCase):
    def needs(self, family):
        names = ["test-plan", "native", "postgres", "native-installation", "github-artifact-qualification"] if family == "runtime" else ["test-plan", "consumer-service-smoke", "disposable-ubuntu", "native-package-update"]
        return {name: {"result": "success"} for name in names}

    def test_every_required_job_failure_skip_or_cancellation_blocks(self):
        plan = ci.selection([], full=True)
        for family in ("runtime", "vm"):
            ci.check_results(plan, self.needs(family), family)
            for name in self.needs(family):
                for status in ("failure", "cancelled", "skipped", "pending", ""):
                    with self.subTest(family=family, name=name, status=status):
                        needs = self.needs(family); needs[name]["result"] = status
                        with self.assertRaises(ValueError):
                            ci.check_results(plan, needs, family)

    def test_missing_and_unexpected_jobs_never_produce_green(self):
        for family in ("runtime", "vm"):
            for name in self.needs(family):
                needs = self.needs(family); del needs[name]
                with self.assertRaises(ValueError):
                    ci.check_results(ci.selection([], full=True), needs, family)
            needs = self.needs(family); needs["unplanned-job"] = {"result": "success"}
            with self.assertRaises(ValueError):
                ci.check_results(ci.selection([], full=True), needs, family)

    def test_only_planned_optional_skip_is_allowed(self):
        plan = ci.selection([("M", "apps/control-center/src/a.ts")])
        needs = self.needs("runtime"); needs["postgres"]["result"] = "skipped"
        ci.check_results(plan, needs, "runtime")
        needs["postgres"]["result"] = "failure"
        with self.assertRaises(ValueError): ci.check_results(plan, needs, "runtime")

    def candidate(self):
        return {'source_sha': 'a' * 40, 'archive_sha256': 'b' * 64, 'archive_sha512': 'c' * 128,
                'release_id': 'd' * 128, 'artifact_id': 17, 'signature_verified': True,
                'trust_profile_sha256': 'e' * 64, 'workflow_run_id': '1234',
                'installation_qualified': True, 'update_qualified': True, 'release_authorized': False}

    def test_release_family_cannot_pass_digest_only_or_foreign_candidate_results(self):
        plan = {**ci.selection([], full=True), 'qualification_mode': 'release',
                'source_sha': 'a' * 40, 'candidate_artifact_sha256': 'b' * 64}
        for family, job in [('runtime', 'native-installation'), ('vm', 'native-package-update')]:
            needs = self.needs(family)
            needs[job]['outputs'] = {'candidate_binding': json.dumps(self.candidate())}
            ci.check_results(plan, needs, family)
            for field, value in [('signature_verified', False), ('source_sha', 'e' * 40),
                ('archive_sha256', 'e' * 64), ('installation_qualified' if family == 'runtime' else 'update_qualified', False)]:
                with self.subTest(family=family, field=field):
                    bad = self.candidate(); bad[field] = value
                    needs[job]['outputs']['candidate_binding'] = json.dumps(bad)
                    with self.assertRaises(ValueError): ci.check_results(plan, needs, family)

    def test_full_entry_joins_actual_same_candidate_and_requires_both_families(self):
        rows = {'resolve': {'result': 'success', 'outputs': {'mode': 'release', 'source_sha': 'a' * 40,
                                                          'digest': 'b' * 64, 'artifact_id': '17'}},
                'runtime': {'result': 'success', 'outputs': {'candidate_binding': json.dumps(self.candidate())}},
                'vm': {'result': 'skipped'},
                'vm-release': {'result': 'success', 'outputs': {'candidate_binding': json.dumps(self.candidate())}}}
        ci.qualification_results(rows)
        for name in ('resolve', 'runtime', 'vm-release'):
            for status in ('failure', 'cancelled', 'skipped'):
                bad = deepcopy(rows); bad[name]['result'] = status
                with self.assertRaises(ValueError): ci.qualification_results(bad)
        for field in ('archive_sha512', 'release_id', 'artifact_id'):
            bad = deepcopy(rows); value = self.candidate(); value[field] = 'e' * 128
            bad['vm-release']['outputs']['candidate_binding'] = json.dumps(value)
            with self.assertRaises(ValueError): ci.qualification_results(bad)
        bad = deepcopy(rows); del bad['runtime']
        with self.assertRaises(ValueError): ci.qualification_results(bad)

    def test_source_full_mode_needs_source_identity_but_no_fabricated_rc_receipt(self):
        rows = {'resolve': {'result': 'success', 'outputs': {'mode': 'full', 'source_sha': 'a' * 40}},
                'runtime': {'result': 'success'}, 'vm': {'result': 'success'}, 'vm-release': {'result': 'skipped'}}
        ci.qualification_results(rows)
        for source in ('', 'main'):
            bad = deepcopy(rows); bad['resolve']['outputs']['source_sha'] = source
            with self.assertRaises(ValueError): ci.qualification_results(bad)


class ArtifactBinding(unittest.TestCase):
    def test_real_bytes_and_provider_source_required_without_inventing_signature_qualification(self):
        raw = b"SYNTHETIC CI unit fixture; no real release artifact"
        metadata = {"id": 123, "expired": False, "workflow_run": {"head_sha": "a" * 40}}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.zip"
            with zipfile.ZipFile(path, "w") as archive: archive.writestr("candidate.tar.gz", raw)
            digest = hashlib.sha256(raw).hexdigest()
            result = ci.artifact_binding(path, digest, "a" * 40, metadata)
            self.assertTrue(result["digest_verified"])
            self.assertFalse(result["signature_verified"] or result["installed_artifact_qualified"] or result["release_authorized"])
            with self.assertRaises(ValueError): ci.artifact_binding(path, "0" * 64, "a" * 40, metadata)
            foreign = deepcopy(metadata); foreign["workflow_run"]["head_sha"] = "b" * 40
            with self.assertRaises(ValueError): ci.artifact_binding(path, digest, "a" * 40, foreign)
            with zipfile.ZipFile(path, "w") as archive: archive.writestr("../candidate.tar.gz", raw)
            with self.assertRaises(ValueError): ci.artifact_binding(path, digest, "a" * 40, metadata)


class SmokeCompleteness(unittest.TestCase):
    def test_selected_genuine_classes_are_nonempty_and_include_crypto_and_bootstrap(self):
        suite = ci.load_smoke_suite(ROOT)
        ids = [case.id() for case in ci.smoke_cases(suite)]
        self.assertGreaterEqual(len(ids), 21)
        for name in ("test_axiom_runtime_crypto.RuntimeCryptoTests.test_real_mldsa65_round_trip_and_key_rotation",
                     "test_axiom_runtime_bootstrap.NativeRuntimeTests.test_native_application_intake_survives_reopen"):
            self.assertIn(name, ids)

    def test_empty_or_partial_discovery_and_wrong_module_fail(self):
        for suite in (unittest.TestSuite(), unittest.TestSuite([unittest.FunctionTestCase(lambda: None)])):
            with self.subTest(count=suite.countTestCases()):
                with mock.patch.object(unittest.defaultTestLoader, "loadTestsFromName", return_value=suite):
                    with self.assertRaisesRegex(ValueError, "mandatory_smoke_cases_missing"):
                        ci.load_smoke_suite(ROOT)

    def test_skipped_expected_failure_failed_or_incomplete_smoke_cannot_pass(self):
        class Cases(unittest.TestCase):
            def test_pass(self): pass
            @unittest.skip("synthetic skip regression")
            def test_skip(self): pass
            @unittest.expectedFailure
            def test_expected_failure(self): self.fail("synthetic failure")
            def test_fail(self): self.fail("synthetic failure")
        runner = unittest.TextTestRunner(stream=io.StringIO())
        for name in ("test_skip", "test_expected_failure", "test_fail"):
            result = runner.run(unittest.TestSuite([Cases(name)]))
            with self.assertRaisesRegex(ValueError, "mandatory_smoke_execution_incomplete"):
                ci.check_smoke_result(result, 1)
        result = runner.run(unittest.TestSuite([Cases("test_pass")]))
        ci.check_smoke_result(result, 1)
        for expected in (0, 2):
            with self.assertRaises(ValueError): ci.check_smoke_result(result, expected)


class MeasuredPostgresSelection(unittest.TestCase):
    module = "test_axiom_runtime_native_measured_result_intake"
    required = {
        "test_concurrent_postgresql_delivery_and_explicit_redelivery_keep_one_business_record",
        "test_signed_fresh_postgresql_restore_keeps_measured_and_consolidated_history",
    }

    def cases(self):
        # The lightweight validation environment does not install runtime dependencies.
        source = (ROOT / "tests/axiom_runtime" / (self.module + ".py")).read_text()
        return [f"{self.module}.{cls.name}.{method.name}"
                for cls in ast.parse(source).body if isinstance(cls, ast.ClassDef)
                for method in cls.body if isinstance(method, ast.FunctionDef) and method.name.startswith("test_")]

    def test_reference_covers_sqlite_and_full_keeps_every_case(self):
        ids = self.cases()
        pg = {self.module + ".NativeMeasuredPostgreSQLTests." + name for name in self.required}
        self.assertEqual(len(ids), 26)
        self.assertEqual(ci.measured_postgres_ids(ids, routine=True), pg)
        self.assertEqual(ci.measured_postgres_ids(ids, routine=False), set(ids))
        self.assertEqual({name.split(".")[1] for name in set(ids) - pg},
                         {"IntakeDiagnosticTests", "NativeMeasuredIntakeTests", "NativeMeasuredCurrentParentTests"})

    def test_unclassified_inventory_runs_in_full_and_missing_guards_fail(self):
        ids = self.cases()
        for extra in ("NewBackend", "NativeMeasuredPostgreSQLTests", "NativeMeasuredIntakeTests"):
            expanded = ids + [self.module + "." + extra + ".test_added"]
            self.assertEqual(ci.measured_postgres_ids(expanded, routine=True), set(expanded))
        for bad in ([], ids + [ids[0]], ["unittest.loader._FailedTest.missing"] + ids,
                    *[[n for n in ids if not n.endswith(required)] for required in self.required]):
            for routine in (False, True):
                with self.assertRaisesRegex(ValueError, "measured_postgres_inventory_invalid"):
                    ci.measured_postgres_ids(bad, routine=routine)

    def test_no_database_skip_or_incomplete_execution_can_pass(self):
        good = unittest.TestResult()
        good.testsRun = 2
        ci.check_measured_postgres_result(good, 2)
        for field in ("skipped", "expectedFailures", "unexpectedSuccesses", "failures", "errors"):
            result = unittest.TestResult()
            result.testsRun = 2
            getattr(result, field).append("synthetic")
            with self.assertRaisesRegex(ValueError, "measured_postgres_execution_incomplete"):
                ci.check_measured_postgres_result(result, 2)
        for expected in (0, 3):
            with self.assertRaisesRegex(ValueError, "measured_postgres_execution_incomplete"):
                ci.check_measured_postgres_result(good, expected)


class WorkflowContract(unittest.TestCase):
    def test_requirement_migration_tracks_each_workflow_digest(self):
        report = ROOT / "generated/reports/implemented-requirement-migration.json"
        inventory = json.loads(report.read_text(encoding="utf-8"))["artifact_inventory"]
        recorded = [(row["path"], row["sha256"]) for row in inventory if row["type"] == "workflows"]
        expected = [(path.relative_to(ROOT).as_posix(), hashlib.sha256(path.read_bytes()).hexdigest())
                    for path in (ROOT / ".github/workflows").rglob("*.yml") if path.is_file()]
        self.assertCountEqual(recorded, expected, "Run python3 scripts/generate_implemented_requirement_migration.py")

    def test_full_entry_refuses_control_character_output_injection_before_checkout(self):
        step = self.load('axiom-full-qualification.yml')['jobs']['resolve']['steps'][0]
        code = '\n'.join(step['run'].splitlines()[1:-1])
        valid = {'REQUEST': 'a'*40, 'MODE': 'release', 'DIGEST': 'b'*64,
                 'ARTIFACT_ID': '17', 'TRUST_PROFILE': 'config/reviewed.json'}
        result = subprocess.run([os.sys.executable, '-c', code], env={**os.environ, **valid}, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        for field in valid:
            for suffix in ('\nmode=full', '\rsource_sha='+'c'*40, '\x7f'):
                result = subprocess.run([os.sys.executable, '-c', code],
                    env={**os.environ, **valid, field: valid[field]+suffix}, capture_output=True)
                self.assertNotEqual(result.returncode, 0, (field, suffix))
        for field, value in [('TRUST_PROFILE','config//bad.json'), ('TRUST_PROFILE','model/../bad.json'),
                             ('TRUST_PROFILE','config/./bad.json'), ('ARTIFACT_ID','17=value')]:
            result = subprocess.run([os.sys.executable, '-c', code],
                env={**os.environ, **valid, 'MODE':'full', field:value}, capture_output=True)
            self.assertNotEqual(result.returncode, 0, (field, value))

    def test_full_entry_uses_trigger_commit_only_for_omitted_full_source(self):
        workflow = self.load('axiom-full-qualification.yml')
        source = workflow['on']['workflow_dispatch']['inputs']['source_ref']
        self.assertEqual(source['default'], '')
        self.assertEqual(source['required'], 'false')
        validation, checkout = workflow['jobs']['resolve']['steps'][:2]
        self.assertEqual(validation['env']['REQUEST'], "${{ inputs.source_ref || '' }}")
        self.assertEqual(validation['env']['TRIGGER_SHA'], "${{ github.sha }}")
        self.assertEqual(checkout['with']['ref'], "${{ inputs.source_ref || github.sha }}")
        code = '\n'.join(validation['run'].splitlines()[1:-1])
        valid = {'REQUEST': '', 'TRIGGER_SHA': 'a'*40, 'MODE': 'full',
                 'DIGEST': '', 'ARTIFACT_ID': '', 'TRUST_PROFILE': ''}
        cases = [
            ({}, True),  # scheduled and manual full without an explicit source
            ({'REQUEST': 'main'}, True),
            ({'REQUEST': 'b'*40}, True),
            ({'TRIGGER_SHA': 'main'}, False),
            ({'TRIGGER_SHA': ''}, False),
            ({'MODE': 'release', 'DIGEST': 'c'*64, 'ARTIFACT_ID': '17',
              'TRUST_PROFILE': 'config/reviewed.json'}, False),  # no fallback in release
            ({'MODE': 'release', 'REQUEST': 'main', 'DIGEST': 'c'*64, 'ARTIFACT_ID': '17',
              'TRUST_PROFILE': 'config/reviewed.json'}, False),
            ({'MODE': 'release', 'REQUEST': 'b'*40, 'DIGEST': 'c'*64, 'ARTIFACT_ID': '17',
              'TRUST_PROFILE': 'config/reviewed.json'}, True),
        ]
        for overrides, succeeds in cases:
            with self.subTest(overrides=overrides):
                result = subprocess.run([os.sys.executable, '-c', code],
                    env={**os.environ, **valid, **overrides}, capture_output=True)
                self.assertEqual(result.returncode == 0, succeeds, result.stderr)

    def load(self, name):
        return yaml.load((ROOT / ".github/workflows" / name).read_text(), Loader=yaml.BaseLoader)

    def test_schema4_maintenance_is_isolated_and_the_original_gate_remains_required(self):
        job = self.load('axiom-runtime.yml')['jobs']['postgres']
        main = job['services']['postgres']
        isolated = job['services']['schema4']
        self.assertEqual(main['ports'], ['5432:5432'])
        self.assertNotIn('POSTGRES_INITDB_ARGS', main['env'])
        self.assertEqual(isolated['image'], main['image'])
        self.assertRegex(isolated['image'], r'^postgres:17-alpine@sha256:[0-9a-f]{64}$')
        self.assertEqual(isolated['ports'], ['127.0.0.1:5433:5432'])
        self.assertEqual(isolated['env']['POSTGRES_INITDB_ARGS'],
                         '--set=cluster_name=axiom_schema4_syn --set=autovacuum=off')
        self.assertNotEqual(main['env']['POSTGRES_PASSWORD'], isolated['env']['POSTGRES_PASSWORD'])
        self.assertNotIn('AXIOM_SCHEMA4_CI_DSN', job['env'])
        self.assertIn('@127.0.0.1:5432/', job['env']['AXIOM_RUNTIME_TEST_POSTGRES_DSN'])
        step, = [v for v in job['steps'] if 'AXIOM_SCHEMA4_CI_DSN' in v.get('env', {})]
        self.assertEqual(step['env']['AXIOM_SCHEMA4_CI_DSN'],
                         'postgresql://postgres:' + isolated['env']['POSTGRES_PASSWORD'] + '@127.0.0.1:5433/axiom_test')
        self.assertNotIn('continue-on-error', step)
        self.assertNotIn('if', step)
        script = step['run']
        self.assertNotIn('AXIOM_RUNTIME_TEST_POSTGRES_DSN', script)
        self.assertIn('expected_port=5433', script)
        self.assertEqual(script.count('load(empty=True)'), 2)
        success = 'result.testsRun == 12 and result.wasSuccessful() and not result.skipped'
        self.assertIn(success, script)
        self.assertIn('and not result.expectedFailures', script)
        self.assertLess(script.index(success), script.index('    run_mapping_guards()'))
        self.assertLess(script.index('    run_mapping_guards()'), script.index('status = 0'))
        self.assertLess(script.index('status = 0'), script.rindex('load(empty=True)'))
        self.assertIn('raise SystemExit(status if postflight_ok else 1)', script)

    def test_schema4_mapping_guards_require_all_three_successes(self):
        job = self.load('axiom-runtime.yml')['jobs']['postgres']
        step, = [v for v in job['steps'] if 'AXIOM_SCHEMA4_CI_DSN' in v.get('env', {})]
        code = '\n'.join(step['run'].splitlines()[1:-1])
        fn, = [node for node in ast.parse(code).body
               if isinstance(node, ast.FunctionDef) and node.name == 'run_mapping_guards']
        namespace = {'unittest': unittest}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), '<schema4-guards>', 'exec'), namespace)
        run_mapping_guards = namespace['run_mapping_guards']

        class Guards(unittest.TestCase):
            def test_pass(self): pass
            @unittest.skip('synthetic skip')
            def test_skip(self): pass
            @unittest.expectedFailure
            def test_expected_failure(self): self.fail()
            def test_fail(self): self.fail()

        name = 'test_axiom_runtime_schema4_postgres_fixture.ActualNativePostgresMappingGuards'
        for case, count in [('pass', 3), ('pass', 2), ('pass', 4), ('skip', 3),
                            ('expected_failure', 3), ('fail', 3)]:
            suite = unittest.TestSuite(Guards('test_' + case) for _ in range(count))
            runner = unittest.TextTestRunner(stream=io.StringIO())
            with self.subTest(case=case, count=count), \
                    mock.patch.object(unittest.defaultTestLoader, 'loadTestsFromName', return_value=suite) as load, \
                    mock.patch.object(unittest, 'TextTestRunner', return_value=runner):
                if case == 'pass' and count == 3:
                    run_mapping_guards()
                else:
                    with self.assertRaisesRegex(RuntimeError, 'schema4_ci_'):
                        run_mapping_guards()
                load.assert_called_once_with(name)

    def test_schema4_rejects_an_unqualified_service_before_creating_resources(self):
        job = self.load('axiom-runtime.yml')['jobs']['postgres']
        step, = [v for v in job['steps'] if 'AXIOM_SCHEMA4_CI_DSN' in v.get('env', {})]
        code = '\n'.join(step['run'].splitlines()[1:-1])
        compile(code, '<schema4-step>', 'exec')
        self.assertIn('from schema4_ci_service import require_isolated_service', code)
        self.assertLess(code.index('require_isolated_service(db)'), code.index('db.execute('))
        path = ROOT / 'tests/axiom_runtime/schema4_ci_service.py'
        spec = importlib.util.spec_from_file_location('schema4_ci_service', path)
        service = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(service)
        db = mock.Mock()
        db.info.host, db.info.port, db.info.server_version = '127.0.0.1', 5433, 170012
        identity = ('axiom_test', 'postgres', True)
        profile = ('axiom_schema4_syn', 'off', 'on', 'on')
        db.execute.return_value.fetchone.side_effect = [identity, profile]
        service.require_isolated_service(db)
        for key, value in [('port', 5432), ('host', 'other'), ('server_version', 160012),
                           ('server_version', 180000)]:
            with self.subTest(key=key, value=value), mock.patch.object(db.info, key, value):
                with self.assertRaisesRegex(RuntimeError, 'schema4_ci_setup_endpoint_refused'):
                    service.require_isolated_service(db)
        for row in [('other', 'postgres', True), ('axiom_test', 'other', True),
                    ('axiom_test', 'postgres', False), None]:
            db.execute.return_value.fetchone.side_effect = [row]
            with self.assertRaisesRegex(RuntimeError, 'schema4_ci_setup_endpoint_refused'):
                service.require_isolated_service(db)
        for index, wrong in enumerate(['', 'on', 'off', 'off']):
            bad = list(profile)
            bad[index] = wrong
            db.execute.return_value.fetchone.side_effect = [identity, tuple(bad)]
            with self.subTest(index=index), self.assertRaisesRegex(RuntimeError, 'schema4_ci_service_profile_refused'):
                service.require_isolated_service(db)
        self.assertTrue(all(call.args[0].startswith('SELECT ') for call in db.execute.call_args_list))

    def test_existing_job_ids_and_four_installation_profiles_survive(self):
        runtime = self.load("axiom-runtime.yml"); vm = self.load("vm-installation.yml")
        self.assertTrue({"native", "postgres", "native-installation", "github-artifact-qualification"} <= set(runtime["jobs"]))
        self.assertTrue({"consumer-service-smoke", "disposable-ubuntu", "native-package-update"} <= set(vm["jobs"]))
        self.assertEqual(len(runtime["jobs"]["native-installation"]["strategy"]["matrix"]["include"]), 4)
        self.assertNotIn("pull_request_target", runtime["on"])
        self.assertNotIn("pull_request_target", vm["on"])

    def test_full_entry_uses_static_callees_same_resolved_source_and_fail_closed_final_gate(self):
        workflow = self.load("axiom-full-qualification.yml")
        self.assertIn("schedule", workflow["on"])
        for name in ("runtime", "vm"):
            self.assertEqual(workflow["jobs"][name]["with"]["source_sha"], "${{ needs.resolve.outputs.source_sha }}")
            self.assertTrue(workflow["jobs"][name]["uses"].startswith("./.github/workflows/"))
        self.assertEqual(workflow["jobs"]["qualification-execution"]["if"], "${{ always() }}")
        for name, gate in (("axiom-runtime.yml", "runtime-checks"), ("vm-installation.yml", "vm-checks")):
            workflow = self.load(name)
            self.assertIn("workflow_call", workflow["on"])
            self.assertEqual(workflow["jobs"][gate]["if"], "${{ always() }}")
            for job in workflow["jobs"].values(): self.assertNotIn("continue-on-error", job)

    def test_release_uses_same_run_packet_in_installation_update_and_final_join(self):
        full = self.load('axiom-full-qualification.yml')
        self.assertEqual(full['jobs']['vm-release']['needs'], ['resolve', 'runtime'])
        self.assertEqual(full['jobs']['vm-release']['with']['candidate_packet_id'],
                         '${{ needs.runtime.outputs.candidate_packet_id }}')
        self.assertEqual(full['jobs']['qualification-execution']['steps'][-1]['run'],
                         'python3 scripts/ci/axiom_test_plan.py check-qualification')
        runtime = self.load('axiom-runtime.yml')
        self.assertEqual(runtime['jobs']['native-installation']['needs'],
                         ['test-plan', 'github-artifact-qualification'])
        steps = runtime['jobs']['native-installation']['steps']
        self.assertTrue(any('test*candidate*.py' in step.get('run', '') for step in steps))
        install = next(step for step in steps if 'tests/native_linux/qualify.py' in step.get('run', ''))
        for flag in ('--candidate-archive', '--candidate-archive-sha512', '--candidate-trust-registry'):
            self.assertIn(flag, install['run'])
        vm_steps = self.load('vm-installation.yml')['jobs']['native-package-update']['steps']
        update = next(step for step in vm_steps if 'tests/integration/run_package_update.py' in step.get('run', ''))
        self.assertIn('--target-archive "$target_archive"', update['run'])
        self.assertIn('target_archive="$CANDIDATE_ARCHIVE"', update['run'])
        for workflow in (runtime, self.load('vm-installation.yml')):
            downloads = [step for job in workflow['jobs'].values() for step in job['steps']
                         if step.get('uses', '').startswith('actions/download-artifact@')]
            self.assertEqual(len(downloads), 1)
            self.assertEqual(downloads[0]['with']['merge-multiple'], 'true')

    def test_planner_always_runs_for_every_pull_request_root(self):
        for name in ("axiom-runtime.yml", "vm-installation.yml"):
            workflow = self.load(name)
            self.assertEqual(workflow["on"]["pull_request"], "")
            self.assertNotIn("if", workflow["jobs"]["test-plan"])

    def test_all_current_source_checkouts_are_pinned_and_record_observed_source(self):
        for name in ("axiom-runtime.yml", "vm-installation.yml"):
            workflow = self.load(name)
            for job_id, job in workflow["jobs"].items():
                for index, step in enumerate(job["steps"]):
                    if not step.get("uses", "").startswith("actions/checkout@"):
                        continue
                    with self.subTest(workflow=name, job=job_id, checkout=index):
                        settings = step["with"]
                        self.assertEqual(settings["persist-credentials"], "false")
                        if settings.get("path") == ".package-update-a":
                            self.assertEqual(settings["ref"], "59c51c8baad0baf3416e5e0a275ee7e415970cc2")
                            continue
                        if job_id == "test-plan":
                            self.assertEqual(settings["ref"], "${{ inputs.source_sha || github.sha }}")
                            continue
                        expected = ("${{ needs.test-plan.outputs.source_sha || github.sha }}"
                                    if job_id in ("runtime-checks", "vm-checks")
                                    else "${{ needs.test-plan.outputs.source_sha }}")
                        self.assertEqual(settings["ref"], expected)
                        receipt = job["steps"][index + 1]
                        self.assertEqual(receipt["env"]["REQUESTED_SOURCE_SHA"], expected)
                        self.assertEqual(receipt["env"]["WORKFLOW_SHA"], "${{ github.workflow_sha }}")
                        self.assertEqual(receipt["run"], "python3 scripts/ci/axiom_test_plan.py record-source")

    def test_full_qualifications_have_isolated_noncancelling_concurrency(self):
        runtime = self.load("axiom-runtime.yml")["jobs"]["native"]["concurrency"]
        self.assertIn("needs.test-plan.outputs.full_matrix == 'true' && 'qualification' || 'development'", runtime["group"])
        self.assertIn("needs.test-plan.outputs.full_matrix == 'true' && github.run_id", runtime["group"])
        self.assertEqual(runtime["cancel-in-progress"], "${{ github.event_name == 'pull_request' && needs.test-plan.outputs.full_matrix != 'true' }}")
        vm = self.load("vm-installation.yml")["concurrency"]
        self.assertIn("'development' || 'qualification'", vm["group"])
        self.assertIn("github.event.pull_request.number || github.run_id", vm["group"])
        self.assertEqual(vm["cancel-in-progress"], "false")
        full = self.load("axiom-full-qualification.yml")["concurrency"]
        self.assertEqual(full["group"], "axiom-full-qualification-${{ github.run_id }}")
        self.assertEqual(full["cancel-in-progress"], "false")

    def test_smoke_step_uses_checked_runner_and_full_suite_steps_are_retained(self):
        steps = self.load("axiom-runtime.yml")["jobs"]["native"]["steps"]
        smoke = [step for step in steps if step.get("if") == "${{ !matrix.full }}"]
        self.assertEqual([step["run"] for step in smoke], ["python scripts/ci/axiom_test_plan.py smoke"])
        full = [step["run"] for step in steps if step.get("if") == "${{ matrix.full }}"]
        self.assertEqual(full, ["python -m unittest discover -s tests/axiom_runtime",
                                "python -m unittest discover -s services/control-center-api/tests"])

    def test_measured_postgres_only_narrows_on_direct_routine_pr(self):
        steps = self.load("axiom-runtime.yml")["jobs"]["postgres"]["steps"]
        step, = [s for s in steps if "measured-postgres" in s.get("run", "")]
        self.assertIn("python scripts/ci/axiom_test_plan.py measured-postgres", step["run"].splitlines())
        self.assertIn("AXIOM_STREAM_SNAPSHOT_TEST_CONFIG", step["env"])
        self.assertEqual(step["env"]["AXIOM_MEASURED_PR"],
                         "${{ github.event_name == 'pull_request' && !inputs.source_sha && "
                         "!inputs.qualification_mode && needs.test-plan.outputs.full_matrix == 'false' }}")
        self.assertNotIn("continue-on-error", step)
        self.assertNotIn("if", step)

    def test_fork_prs_keep_read_only_permissions_without_secrets_or_privileged_trigger(self):
        for name in ("axiom-runtime.yml", "vm-installation.yml", "axiom-full-qualification.yml"):
            workflow = self.load(name)
            self.assertEqual(workflow["permissions"], {"contents": "read"})
            self.assertNotIn("pull_request_target", workflow["on"])
            for job in workflow["jobs"].values():
                self.assertNotIn("secrets", job)
                for level in job.get("permissions", {}).values(): self.assertEqual(level, "read")

    def test_source_receipt_checks_actual_head_and_distinguishes_workflow_identity(self):
        source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "REQUESTED_SOURCE_SHA": source, "WORKFLOW_SHA": "b" * 40,
                   "GITHUB_STEP_SUMMARY": str(Path(folder) / "summary")}
            command = [os.sys.executable, str(SCRIPT), "record-source"]
            result = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            identity = json.loads(result.stdout)
            self.assertEqual(identity["source_sha"], source)
            self.assertEqual(identity["workflow_sha"], "b" * 40)
            self.assertIn(identity["source_tree"], Path(env["GITHUB_STEP_SUMMARY"]).read_text())
            for wrong in ("", "a" * 40, "refs/heads/main"):
                env["REQUESTED_SOURCE_SHA"] = wrong
                result = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)

    def test_actual_cli_resolves_git_source_and_rejects_bad_release_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "GITHUB_OUTPUT": str(Path(folder) / "output"), "GITHUB_EVENT_NAME": "workflow_dispatch",
                   "QUALIFICATION_MODE": "full", "REQUESTED_SOURCE_SHA": ""}
            result = subprocess.run([os.sys.executable, str(SCRIPT), "plan"], cwd=ROOT, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads(result.stdout)
            self.assertEqual(plan["source_sha"], subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip())
            self.assertTrue(plan["full_matrix"])
            env["QUALIFICATION_MODE"] = "release"
            result = subprocess.run([os.sys.executable, str(SCRIPT), "plan"], cwd=ROOT, env=env, text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
