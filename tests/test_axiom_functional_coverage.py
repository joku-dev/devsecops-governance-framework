"""Frozen inventory identity and honest, reproducible current coverage binding."""
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location('axiom_functional_coverage',ROOT/'scripts/generate_axiom_functional_coverage.py')
coverage=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(coverage)


class FunctionalCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original=json.loads((ROOT/coverage.REFERENCE).read_text())
        cls.current=json.loads((ROOT/coverage.COVERAGE).read_text())
        cls.fixture=tempfile.TemporaryDirectory(prefix='axiom-coverage-fixture-')
        cls.addClassCleanup(cls.fixture.cleanup)
        folder=Path(cls.fixture.name)
        names={coverage.REFERENCE,coverage.COVERAGE,coverage.SCHEMA}
        names.update(row['original_path'] for row in cls.original['subjects'] if 'original_path'in row)
        names.update(row['path'] for row in cls.current['evidence'])
        for service in cls.current['services']:
            for route in service['routes']:
                if route['kind']=='shared_package':(folder/route['path']).mkdir(parents=True,exist_ok=True)
                else:names.add(route['path'])
        for name in sorted(names):
            target=folder/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,target)

    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='axiom-coverage-test-')
        self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name)/'repo'
        shutil.copytree(self.fixture.name,self.root)

    def document(self,name):return json.loads((self.root/name).read_text())
    def save(self,name,value):(self.root/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    def changed(self,edit):
        data=self.document(coverage.COVERAGE);edit(data);self.save(coverage.COVERAGE,data)

    def test_receipt_and_attestation_links_distinguish_success_and_refusal(self):
        services = {s["service_id"]: s["routes"] for s in self.current["services"]}
        definitions = {d["evidence_id"]: (d["path"], d["symbol"]) for d in self.current["evidence"]}
        for subject, service, path, symbol, required in (
            ("EP-083", "SVC-lifecycle", "scripts/lib/governance_lifecycle/review.py", "advance", (
                ("positive", "tests/test_axiom_lifecycle_review.py",
                 "ReviewTests.test_stored_observations_reconstruct_each_original_receipt"),
                ("negative", "tests/test_axiom_lifecycle_review.py",
                 "ReviewTests.test_observation_rejects_stale_initial_capture_and_missing_history"),
                ("negative", "tests/test_axiom_lifecycle_review.py",
                 "ReviewTests.test_observation_replay_is_idempotent_and_conflict_is_quarantined"),
            )),
            ("EP-135", "SVC-trust-replay", "scripts/lib/evidence_attestation.py", "assess_attestation", (
                ("positive", "tests/test_evidence_attestation.py",
                 "EvidenceAttestationTests.test_pilot_cli_verifies_registered_example_without_promotion"),
                ("negative", "tests/test_evidence_attestation.py",
                 "EvidenceAttestationTests.test_pilot_cli_reports_unknown_issuer_without_candidate"),
                ("negative", "tests/test_evidence_attestation.py",
                 "EvidenceAttestationTests.test_valid_signature_does_not_authorize_another_collection"),
                ("negative", "tests/test_evidence_attestation.py",
                 "EvidenceAttestationTests.test_collected_subject_mismatch_is_reported"),
                ("positive", "tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py",
                 "AssuranceJoinMappingTests.test_real_signature_exact_context_and_current_resource_all_actual_v1_prerequisites"),
                ("negative", "tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py",
                 "AssuranceJoinMappingTests.test_pilot_root_and_document_byte_signature_never_transfer_execution_or_production_issuer"),
            )),
        ):
            with self.subTest(subject=subject):
                row = next(m for m in self.current["mappings"] if m["subject_id"] == subject)
                self.assertIn(service, row["service_ids"])
                self.assertIn((path, symbol), {(r["path"], r.get("symbol")) for r in services[service]})
                self.assertTrue(set(row["positive_evidence_ids"]).isdisjoint(row["negative_evidence_ids"]))
                for role, filename, method in required:
                    self.assertIn((filename, method), {definitions[k] for k in row[role + "_evidence_ids"]})

    def test_workbench_launcher_server_and_client_have_distinct_direct_evidence(self):
        entries = {item['evidence_id']: item for item in self.current['evidence']}
        service = next(s for s in self.current['services'] if s['service_id'] == 'SVC-source')
        routes = {route['path'] for route in service['routes']}
        self.assertIn('scripts/workbench/app.js', routes)
        for key, path, positive, negative in (
            ('EP-121', 'scripts/serve_governance_workbench.py', 'http_login_csrf_host_and_private_data',
             'expired_session_refuses_private_operations_and_relogin_preserves_saved_draft'),
            ('EP-123', 'scripts/start_governance_workbench.sh', 'launcher_resolves_workbench_from_another_directory',
             'launcher_refuses_short_key_before_starting'),
            ('CI-037', '.github/workflows/workbench-ui.yml', 'workspace_navigation_client',
             'js_escapes_untrusted_source_text'),
        ):
            with self.subTest(key=key):
                row = next(m for m in self.current['mappings'] if m['subject_id'] == key)
                self.assertIn(service['service_id'], row['service_ids'])
                self.assertIn(path, routes)
                for side, expected in [('positive', positive), ('negative', negative)]:
                    tests = [entries[eid] for eid in row[side + '_evidence_ids']]
                    self.assertEqual({t['path'] for t in tests}, {'tests/test_governance_workbench.py'})
                    self.assertIn('WorkbenchTests.test_' + expected, {t['symbol'] for t in tests})

    def test_readiness_commands_bind_their_own_decisions_and_failure_cases(self):
        service = next(s for s in self.current['services'] if s['service_id'] == 'SVC-readiness-capacity')
        routes = {route['path']: route for route in service['routes']}
        entries = {item['evidence_id']: item for item in self.current['evidence']}
        for key, command, symbol, positive, negative in (
            ('EP-007', 'check_repo_governance_integration', 'main',
             'azure_pipeline_is_recognized_by_both_commands', 'scanner_reports_missing_pipeline_and_references'),
            ('EP-008', 'check_repository_onboarding_readiness', 'assess_repository',
             'azure_pipeline_is_recognized_by_both_commands', 'nonzero_exit_cannot_turn_a_pass_payload_into_readiness'),
            ('EP-026', 'generate_blocking_mode_alignment', 'assess',
             'current_projection_and_model_validate', 'new_blocking_without_readiness_or_record_requires_review'),
            ('EP-122', 'simulate_consumer_scale', 'run_simulation',
             'simulation_is_isolated_and_counts_consumers', 'cli_rejects_official_status_output'),
        ):
            with self.subTest(key=key):
                row = next(m for m in self.current['mappings'] if m['subject_id'] == key)
                self.assertIn(service['service_id'], row['service_ids'])
                self.assertEqual(routes['scripts/' + command + '.py']['symbol'], symbol)
                self.assertEqual(row['status'], 'partial')
                for side, expected in [('positive', positive), ('negative', negative)]:
                    tests = [entries[eid]['symbol'] for eid in row[side + '_evidence_ids']]
                    self.assertIn('test_' + expected, {test.split('.')[-1] for test in tests})

    def test_repository_security_routes_bind_each_workflow_to_direct_checks(self):
        entries = {item['evidence_id']: item for item in self.current['evidence']}
        service = next(s for s in self.current['services'] if s['service_id'] == 'SVC-security')
        routes = {route['path']: route for route in service['routes']}
        self.assertEqual(routes['scripts/assess_governance_repository_security.py']['symbol'], 'main')
        self.assertEqual(routes['scripts/publish_self_security_refresh.py']['symbol'], 'publish')
        for key, path, positive, negative in (
            ('EP-002', 'scripts/assess_governance_repository_security.py',
             'assessment_cli_writes_both_reports_for_secure_input',
             'missing_codeql_reports_a_finding_and_only_explicit_strict_mode_fails'),
            ('CI-003', '.github/workflows/codeql.yml',
             'codeql_analyzes_both_languages_under_the_required_check',
             'mutable_codeql_action_fails_pinning_even_with_scanning_present'),
            ('CI-021', '.github/workflows/governance-repository-security.yml',
             'read_only_assessment_uploads_the_json_and_summary_report',
             'missing_codeql_reports_a_finding_and_only_explicit_strict_mode_fails'),
            ('CI-029', '.github/workflows/refresh-governance-repository-security.yml',
             'material_change_opens_bounded_pr_and_dispatches_every_required_check',
             'normative_change_is_rejected'),
        ):
            with self.subTest(key=key):
                row = next(m for m in self.current['mappings'] if m['subject_id'] == key)
                self.assertIn(service['service_id'], row['service_ids'])
                self.assertEqual(row['status'], 'partial')
                if key.startswith('CI-'):
                    self.assertEqual(routes[path]['kind'], 'retained_ci_adapter')
                for side, expected in [('positive', positive), ('negative', negative)]:
                    tests = [entries[eid] for eid in row[side + '_evidence_ids']]
                    self.assertIn('test_' + expected, {t['symbol'].split('.')[-1] for t in tests})
                    self.assertTrue(all(t['execution'] == 'not_claimed' for t in tests))

    def test_lifecycle_workflows_bind_the_guard_and_each_publication_path(self):
        import yaml

        service = next(s for s in self.current['services'] if s['service_id'] == 'SVC-lifecycle')
        paths = {route['path'] for route in service['routes']}
        evidence = {item['evidence_id']: item['symbol'] for item in self.current['evidence']}
        mappings = {row['subject_id']: row for row in self.current['mappings']}
        for key, workflow, role, runner, publisher in (
            ('CI-004', 'consumer-lifecycle-guard', 'ConsumerGuardHistoryTests',
             'run_consumer_lifecycle', None),
            ('CI-005', 'consumer-lifecycle-update', 'ConsumerAcceptanceTests',
             'run_consumer_lifecycle', 'publish_consumer_lifecycle'),
            ('CI-025', 'lifecycle-pilot-update', 'OperatingAcceptanceTests',
             'run_lifecycle_pilot_update', 'publish_operational_update'),
        ):
            with self.subTest(key=key):
                row = mappings[key]
                self.assertIn(service['service_id'], row['service_ids'])
                adapter = '.github/workflows/' + workflow + '.yml'
                self.assertIn(adapter, paths)
                definition = yaml.load((self.root / adapter).read_text(), Loader=yaml.BaseLoader)
                job = definition['jobs']['propose' if publisher else 'verify-consumer']
                commands = [s.get('run', '') for s in job['steps']]
                runner_path = 'scripts/' + runner + '.py'
                self.assertIn(runner_path, paths)
                step = next(i for i, command in enumerate(commands) if runner_path in command)
                if publisher:
                    target = 'scripts/' + publisher + '.py'
                    self.assertIn(target, paths)
                    validation = commands.index('./scripts/validate_all.sh')
                    self.assertLess(step, validation)
                    self.assertLess(validation, next(i for i, cmd in enumerate(commands) if target in cmd))
                else:
                    for arg in ('--operation validate', '--base-ref', '--verify-provider'):
                        self.assertIn(arg, commands[step])
                for side in ('positive_evidence_ids', 'negative_evidence_ids'):
                    classes = {evidence[eid].split('.')[0] for eid in row[side]}
                    self.assertIn(role, classes)
                    if publisher:
                        self.assertIn('OperationalPublicationTests', classes)

    def test_capacity_portfolio_and_runtime_package_use_their_own_workflows_and_tests(self):
        evidence = {e['evidence_id']: e['path'] for e in self.current['evidence']}
        routes = {s['service_id']: {r['path'] for r in s['routes']} for s in self.current['services']}
        mappings = {m['subject_id']: m for m in self.current['mappings']}
        for key, workflow, implementation, tests in (
            ('CI-026', 'portable-capacity', 'tests/capacity/summarize_portable_intake.py',
             {'tests/test_portable_capacity.py'}),
            ('CI-027', 'portfolio-status', 'scripts/generate_portfolio_onboarding_status.py',
             {'tests/test_portfolio_onboarding_status.py', 'tests/test_operational_review_publication.py'}),
            ('CI-033', 'runtime-package', 'tests/integration/run_runtime_package.py',
             {'tests/test_runtime_package.py'}),
        ):
            with self.subTest(key=key):
                row = mappings[key]
                paths = set().union(*(routes[sid] for sid in row['service_ids']))
                adapter = '.github/workflows/' + workflow + '.yml'
                self.assertIn(adapter, paths)
                self.assertIn(implementation, paths)
                self.assertIn(implementation, (self.root / adapter).read_text())
                for side in ('positive_evidence_ids', 'negative_evidence_ids'):
                    self.assertEqual({evidence[eid] for eid in row[side]}, tests)

    def test_overview_and_viewer_keep_installed_and_checkout_proofs_separate(self):
        rows = {x["subject_id"]: x for x in self.current["mappings"]}
        evidence = {x["evidence_id"]: x for x in self.current["evidence"]}
        routes = next(x["routes"] for x in self.current["services"] if x["service_id"] == "SVC-lifecycle")
        for sid, name, positive, negative in (
            ("EP-041", "overview", "test_isolated_overview", "test_changed_projection"),
            ("EP-043", "viewer", "test_viewer_is_rendered", "test_stale_report"),
        ):
            row = rows[sid]
            self.assertEqual(row["status"], "partial")
            self.assertFalse(row["accepted"])
            self.assertIn({"kind": "retained_operator_route", "symbol": "main",
                           "path": f"scripts/generate_governance_lifecycle_{name}.py"}, routes)
            for kind, prefix in (("positive", positive), ("negative", negative)):
                tests = [evidence[k] for k in row[kind + "_evidence_ids"]]
                self.assertEqual({t["path"] for t in tests}, {"tests/test_installed_lifecycle_overview.py",
                                                             f"tests/test_governance_lifecycle_{name}.py"})
                self.assertTrue(any(t["symbol"].startswith("InstalledOverviewTests." + prefix) for t in tests))
                self.assertTrue(all(t["execution"] == "not_claimed" for t in tests))

    def test_candidate_evidence_capacity_is_bounded_and_definitions_remain_unique(self):
        schema = self.document(coverage.SCHEMA)
        rule = schema["$defs"]["coverage"]["properties"]["evidence"]
        validator = coverage.Draft202012Validator(schema).evolve(schema=rule)
        example = self.current["evidence"][0]
        rows = [dict(example, evidence_id=f"TEST-{i:016x}", symbol=f"Example.test_{i}") for i in range(2049)]
        self.assertTrue(validator.is_valid(rows[:-1]))
        self.assertEqual(next(validator.iter_errors(rows)).validator, "maxItems")
        self.assertEqual(next(validator.iter_errors([example, example])).validator, "uniqueItems")

    def test_public_artifact_scan_binds_its_direct_cli_checks(self):
        row = next(r for r in self.current["mappings"] if r["subject_id"] == "EP-006")
        service = next(s for s in self.current["services"] if s["service_id"] == "SVC-security")
        self.assertIn(service["service_id"], row["service_ids"])
        self.assertIn({"kind": "retained_operator_route", "path": "scripts/check_public_artifact_hygiene.py",
                       "symbol": "main"}, service["routes"])
        tests = {t["evidence_id"]: t for t in self.current["evidence"]}
        for role, expected in (("positive", {"scans"}), ("negative", {"detects", "refuses"})):
            linked = [tests[k] for k in row[role + "_evidence_ids"]]
            self.assertEqual({t["path"] for t in linked}, {"tests/test_harmonized_requirements.py"})
            self.assertEqual({t["symbol"].removeprefix("PublicArtifactHygieneTests.test_").split("_")[0]
                              for t in linked}, expected)
        self.assertFalse(row["accepted"])

    def test_sbom_exporter_and_workflow_bind_distinct_positive_and_negative_tests(self):
        rows = {x["subject_id"]: x for x in self.current["mappings"]}
        evidence = {x["evidence_id"]: x for x in self.current["evidence"]}
        routes = next(x["routes"] for x in self.current["services"] if x["service_id"] == "SVC-security")
        self.assertIn({"kind": "retained_operator_route", "path": "scripts/export_repository_sbom.py",
                       "symbol": "generate"}, routes)
        self.assertIn({"kind": "retained_ci_adapter", "path": ".github/workflows/repository-sbom.yml"}, routes)
        for sid, positive, negative in (
            ("EP-019", "RepositorySbomTests.test_generation_writes_", "RepositorySbomTests.test_generation_fails_"),
            ("CI-030", "RepositorySbomWorkflowTests.test_workflow_stages_", "RepositorySbomWorkflowTests.test_workflow_stops_"),
        ):
            row = rows[sid]
            self.assertIn("SVC-security", row["service_ids"])
            self.assertFalse(row["accepted"])
            self.assertTrue(set(row["positive_evidence_ids"]).isdisjoint(row["negative_evidence_ids"]))
            for role, prefix in (("positive", positive), ("negative", negative)):
                tests = [evidence[k] for k in row[role + "_evidence_ids"]]
                self.assertEqual({t["path"] for t in tests}, {"tests/test_repository_sbom.py"})
                self.assertTrue(any(t["symbol"].startswith(prefix) for t in tests))
                self.assertTrue(all(t["execution"] == "not_claimed" for t in tests))

    def test_document_workflows_have_distinct_handoff_tests_and_routes(self):
        rows = {x["subject_id"]: x for x in self.current["mappings"]}
        evidence = {x["evidence_id"]: x for x in self.current["evidence"]}
        routes = next(x["routes"] for x in self.current["services"] if x["service_id"] == "SVC-documentation")
        for sid, name, positive, negative in (
            ("CI-016", "doc-as-code-preview", "test_preview_keeps", "test_dirty_source"),
            ("CI-028", "publish-docs", "test_site_contains", "test_invalid_page"),
        ):
            row = rows[sid]
            self.assertEqual(row["status"], "partial")
            self.assertIn({"kind": "retained_ci_adapter", "path": f".github/workflows/{name}.yml"}, routes)
            for kind, prefix in (("positive", positive), ("negative", negative)):
                tests = [evidence[k] for k in row[kind + "_evidence_ids"]]
                self.assertEqual({t["path"] for t in tests}, {"tests/test_publication_handoff.py"})
                self.assertTrue(any(t["symbol"].split(".")[-1].startswith(prefix) for t in tests))
        self.assertEqual({r.get("symbol") for r in routes if r["path"].startswith("doc-as-code/")},
                         {"verify_exports", "stage_site"})

    def test_doc_as_code_route_remains_limited_to_scripts(self):
        def replace(data):
            svc = next(x for x in data["services"] if x["service_id"] == "SVC-documentation")
            svc["routes"][0] = {"kind": "retained_operator_route", "path": "doc-as-code/toolchain.env"}
        self.changed(replace)
        shutil.copy2(ROOT / "doc-as-code/toolchain.env", self.root / "doc-as-code/toolchain.env")
        with self.assertRaises(coverage.CoverageError):
            coverage.build_report(self.root)

    def test_installed_examples_and_checkout_history_have_distinct_evidence(self):
        rows = {x['subject_id']: x for x in self.current['mappings']}
        evidence = {x['evidence_id']: x['symbol'] for x in self.current['evidence']}
        for sid in ('EP-039', 'EP-042', 'EP-116', 'EP-117', 'EP-118', 'EP-119', 'EP-130', 'EP-131'):
            row = rows[sid]
            self.assertEqual('partial', row['status'])
            positive = [evidence[k] for k in row['positive_evidence_ids']]
            negative = [evidence[k] for k in row['negative_evidence_ids']]
            if sid in ('EP-039', 'EP-042', 'EP-131'):
                self.assertTrue(any('rejects_modified_views' in k for k in negative))
                self.assertFalse(any('installed_lifecycle' in k for k in positive))
            else:
                self.assertTrue(any('installed_lifecycle' in k for k in positive))

    def test_candidate_operators_bind_their_own_adapters_and_output_checks(self):
        descriptions = {x['evidence_id']: x for x in self.current['evidence']}
        rows = {x['subject_id']: x for x in self.current['mappings']}
        routes = next(x['routes'] for x in self.current['services'] if x['service_id'] == 'SVC-lifecycle')
        for subject, domain in [('EP-095', 'architecture'), ('EP-096', 'devsecops')]:
            with self.subTest(subject=subject):
                row = rows[subject]
                self.assertIn('adapt_' + domain, {r.get('symbol') for r in routes})
                self.assertIn('scripts/prepare_lifecycle_' + domain + '_candidates.py',
                              {r['path'] for r in routes if r.get('symbol') == 'main'})
                self.assertFalse(row['accepted'])
                self.assertIn('GAP-lifecycle', row['gap_ids'])
                for field in ('positive_evidence_ids', 'negative_evidence_ids'):
                    paths = {descriptions[k]['path'] for k in row[field]}
                    self.assertIn('tests/test_lifecycle_' + domain + '_candidates.py', paths)
                    self.assertIn('tests/test_lifecycle_candidate_output.py', paths)

    def test_projection_and_requirement_workflow_use_their_own_evidence(self):
        mappings = {row['subject_id']: row for row in self.current['mappings']}
        evidence = {row['evidence_id']: row for row in self.current['evidence']}
        routes = {row['service_id']: row['routes'] for row in self.current['services']}
        workflow = '.github/workflows/requirement-lifecycle.yml'
        self.assertIn(workflow, {r['path'] for r in routes['SVC-requirements-dcr']})
        for service, symbol in (('SVC-requirements-dcr', 'validate_decisions'),
                                ('SVC-viewer', 'build_redacted_snapshot')):
            self.assertIn(symbol, {r.get('symbol') for r in routes[service]})

        for subject, services, modules in (
            ('EP-099', {'SVC-requirements-dcr', 'SVC-viewer'},
             {'tests.test_document_consistency_projection', 'tests.test_document_consistency_view',
              'tests.axiom_runtime.test_axiom_runtime_document_review'}),
            ('CI-031', {'SVC-requirements-dcr', 'SVC-source'},
             {'tests.test_requirement_lifecycle_operator', 'tests.test_requirement_owner',
              'tests.test_requirement_derivation'}),
        ):
            row = mappings[subject]
            with self.subTest(subject=subject):
                self.assertEqual(set(row['service_ids']), services)
                self.assertEqual(set(row['gap_ids']), {s.replace('SVC-', 'GAP-') for s in services})
                for field in ('positive_evidence_ids', 'negative_evidence_ids'):
                    selected = {evidence[key]['path'][:-3].replace('/', '.') for key in row[field]}
                    self.assertTrue(modules <= selected)
                    if subject == 'CI-031':
                        command = next(line for line in (self.root/workflow).read_text().splitlines()
                                       if 'python -m unittest ' in line)
                        self.assertTrue(selected <= set(command.split()))
                    else:
                        self.assertEqual(selected, modules)


    def test_exact210_original_subjects_and172_current_sources_are_retained_without_acceptance(self):
        report=coverage.build_report(self.root);summary=report['summary']
        self.assertEqual(summary['subjects'],210)
        self.assertEqual({key:value['subjects'] for key,value in summary['by_kind'].items()},coverage.EXPECTED_COUNTS)
        self.assertEqual(summary['current_source_bindings_checked'],172)
        self.assertEqual(summary['historical_byte_and_mode_equal'] +
                         summary['intentional_source_changes_qualification_pending'], 172)
        self.assertGreaterEqual(summary['historical_byte_and_mode_equal'], 0)
        self.assertGreaterEqual(summary['intentional_source_changes_qualification_pending'], 0)
        self.assertEqual(summary['accepted'],0)
        self.assertFalse(report['functional_acceptance'])
        self.assertTrue(all(row['accepted'] is False for row in report['subjects']))
        self.assertEqual(summary['test_execution_claims'],0)
        self.assertFalse(report['reference']['inventory_git_membership_verified'])
        self.assertEqual(report['reference']['original_inventory_sha256'],'0cdbce2d88f6756b57a9e8d04eac0918478b7ad2f1746e40d80075eeaf5d7128')

    def test_every_registered_test_has_a_subject_and_a_distinct_definition(self):
        report = coverage.build_report(self.root)
        definitions = {test['evidence_id']: test for test in report['evidence']}
        used = {key for row in report['subjects']
                for field in ('positive_evidence_ids', 'negative_evidence_ids') for key in row[field]}
        self.assertEqual(used, set(definitions))
        self.assertEqual(report['summary']['test_definitions_referenced'], len(used))
        self.assertEqual(len({(test['path'], test['symbol']) for test in definitions.values()}), len(used))

    def test_removing_last_subject_link_or_aliasing_a_test_is_refused(self):
        value = deepcopy(self.current)
        target = next(item for item in value['evidence']
                      if item['symbol'].endswith('.test_exact_released16_preserves_all_statuses_and_no_authority'))
        for row in value['mappings']:
            for field in ('positive_evidence_ids', 'negative_evidence_ids'):
                row[field] = [key for key in row[field] if key != target['evidence_id']]
        self.save(coverage.COVERAGE, value)
        with self.assertRaisesRegex(coverage.CoverageError, 'unreferenced_test_definition'):
            coverage.build_report(self.root)

        value = deepcopy(self.current)
        value['evidence'][0].update(path=target['path'], symbol=target['symbol'])
        self.save(coverage.COVERAGE, value)
        with self.assertRaisesRegex(coverage.CoverageError, 'duplicate_test_definition'):
            coverage.build_report(self.root)

    def test_operating_workflows_retain_direct_positive_and_negative_evidence(self):
        definitions = {test['evidence_id']: test['symbol'] for test in self.current['evidence']}
        workflows = {row['subject_id']: row for row in self.current['mappings']}
        # Match the behavior being exercised. Backup alone cannot show recovery
        # after a failed activation, and a signed build cannot show RC handoff.
        cases = {
            'repeat-install': (
                'test_signed_build_verify_extract_modes_and_idempotence',
                'test_installed_extra_missing_modified_and_mode_changes_rejected'),
            'start-stop-restart': (
                'test_application_close_releases_only_after_evidence_and_store_close',
                'test_replaced_lease_prevents_actual_store_transaction'),
            'paused-shadow-collect': (
                'test_shadow_requires_full_window_new_mainline_and_exact_committed_content',
                'test_feature_push_or_unknown_native_default_branch_cannot_fulfil_mainline_shadow'),
            'publication-reconcile': (
                'test_lost_reply_reconciles_existing_open_change_without_writing',
                'test_terminal_native_changes_are_not_reopened'),
            'failed-activation-recover': (
                'test_process_exit_after_fresh_restore_before_r_transition_adopts_actual_s1',
                'test_wrong_preview_and_stale_file_refuse_before_owned_alias_reconciliation'),
            'compatible-state-cutover': (
                'test_actual_signed_pair_fresh_restore_admit_reprepare_and_real_handler',
                'test_repeat_wrong_source_release_refused_without_new_gate'),
            'credential-isolation-rotation': (
                'test_real_mldsa65_round_trip_and_key_rotation',
                'test_worker_cannot_receive_api_private_key'),
            'rollback': (
                'test_legacy_restore_keeps_original_database_and_later_evidence_separate',
                'test_abort_retains_blocked_unknown_profile_and_never_promises_a_rollback'),
            'release-candidate-publish': (
                'test_actual_signed_bytes_independent_git_roots_and_same_run_survive_transfer',
                'test_received_packet_cannot_supply_trust_or_borrow_another_run'),
        }
        for operation, pair in cases.items():
            row = workflows['OP-' + operation]
            for side, expected in zip(('positive', 'negative'), pair):
                with self.subTest(operation=operation, side=side):
                    actual = {definitions[key].split('.')[-1] for key in row[side + '_evidence_ids']}
                    self.assertIn(expected, actual)

    def test_manual_intake_distinguishes_capture_refusal_from_restore_refusal(self):
        evidence = {item['evidence_id']: item['symbol'] for item in self.current['evidence']}
        subjects = {row['subject_id']: row for row in self.current['mappings']}
        def cases(subject, role):
            return {evidence[key].split('.')[-1] for key in subjects[subject][role + '_evidence_ids']}

        self.assertIn('test_exact_released16_preserves_all_statuses_and_no_authority', cases('FP-11', 'positive'))
        self.assertIn('test_real_crash_final_receipt_alias_is_reconciled_only_after_full_authentication',
                      cases('FP-12', 'positive'))
        self.assertIn('test_missing_owned_record_fails_http_history_without_legacy_or_empty_success',
                      cases('FP-17', 'negative'))
        self.assertIn('test_changed_semantics_same_processing_identity_is_conflict_not_second_record',
                      cases('OP-accepted-result-intake', 'negative'))
        capture = 'test_missing_owned_record_started_finished_and_conflict_refs_block_capture'
        self.assertIn(capture, cases('OP-backup-verify', 'negative'))
        self.assertNotIn(capture, cases('OP-restore-inactive', 'negative'))
        for op in ('OP-backup-verify', 'OP-restore-inactive'):
            self.assertIn('test_correctly_signed_semantic_tamper_cannot_bypass_custom_callback_or_mutate_target',
                          cases(op, 'negative'))
            self.assertIn('test_real_postgres_ci_parent_native_record_redelivery_signed_fresh_restore',
                          cases(op, 'positive'))

    def test_removal_duplicate_or_replaced_subject_cannot_hide_behind_total_counts(self):
        original=self.document(coverage.COVERAGE)
        variants=[]
        removed=deepcopy(original);removed['mappings'].pop();variants.append(removed)
        duplicate=deepcopy(original);duplicate['mappings'][-1]=deepcopy(duplicate['mappings'][0]);variants.append(duplicate)
        replaced=deepcopy(original);replaced['mappings'][-1]['subject_id']='OP-invented-operation';variants.append(replaced)
        for value in variants:
            with self.subTest(subject=value['mappings'][-1]['subject_id']):
                self.save(coverage.COVERAGE,value)
                with self.assertRaises(coverage.CoverageError):coverage.build_report(self.root)

    def test_historical_subject_hash_pointer_and_provenance_tampering_are_refused(self):
        original=self.document(coverage.REFERENCE)
        edits=[lambda value:value['subjects'][22].update(original_sha256='0'*64),
               lambda value:value['subjects'][22].update(original_json_pointer='/entrypoints/1'),
               lambda value:value['provenance'].update(inventory_git_membership_verified=True)]
        for edit in edits:
            value=deepcopy(original);edit(value);self.save(coverage.REFERENCE,value)
            with self.subTest(edit=edit),self.assertRaises(coverage.CoverageError):coverage.build_report(self.root)

    def test_test_reference_or_file_presence_cannot_promote_accepted_or_claim_execution(self):
        edits=[lambda value:value['mappings'][0].update(status='accepted'),
               lambda value:value['mappings'][0].update(accepted=True),
               lambda value:value['authority'].update(source_approval=True),
               lambda value:value['authority'].update(trust_promotion=True),
               lambda value:value['authority'].update(official_latest_update=True),
               lambda value:value['evidence'][0].update(execution='passed')]
        for edit in edits:
            value=deepcopy(self.current);edit(value);self.save(coverage.COVERAGE,value)
            with self.subTest(edit=edit),self.assertRaises(coverage.CoverageError):coverage.build_report(self.root)

    def test_unknown_service_test_gap_or_missing_symbol_is_rejected(self):
        edits=[lambda value:value['mappings'][0].update(service_ids=['SVC-nonexistent']),
               lambda value:value['mappings'][0].update(positive_evidence_ids=['TEST-missing']),
               lambda value:value['mappings'][0].update(gap_ids=['GAP-missing']),
               lambda value:value['evidence'][0].update(symbol='MissingClass.test_absent'),
               lambda value:value['services'][0]['routes'][0].update(path='scripts/missing-service.py')]
        for edit in edits:
            value=deepcopy(self.current);edit(value);self.save(coverage.COVERAGE,value)
            with self.subTest(edit=edit),self.assertRaises(coverage.CoverageError):coverage.build_report(self.root)

    def test_unexpected_current_source_content_mode_or_removal_fails_closed(self):
        subject=next(row for row in self.original['subjects'] if row['kind']=='entrypoints')
        path=self.root/subject['original_path'];raw=path.read_bytes();mode=path.stat().st_mode
        path.write_bytes(raw+b'\n# Unexpected fixture drift\n')
        with self.assertRaisesRegex(coverage.CoverageError,'current_source_binding_drift'):coverage.build_report(self.root)
        path.write_bytes(raw)
        # Git uses the owner's execute bit. In a private checkout the XOR
        # deliberately changes 0700 to 0611: group/other bits must not hide
        # the owner's executable-mode drift.
        executable = bool(mode & 0o100)
        valid_modes = (0o700, 0o755) if executable else (0o600, 0o644)
        for valid_mode in valid_modes:
            path.chmod(valid_mode)
            coverage.build_report(self.root)
            path.chmod(valid_mode ^ 0o111)
            with self.subTest(mode=oct(valid_mode)), self.assertRaisesRegex(
                    coverage.CoverageError,'current_source_binding_drift'):
                coverage.build_report(self.root)
        path.unlink()
        with self.assertRaisesRegex(coverage.CoverageError,'source_file_missing'):coverage.build_report(self.root)

    def test_current_source_executable_mode_matches_actual_git_under_private_umask(self):
        subject=next(row for row in self.original['subjects'] if row['kind']=='entrypoints')
        self.assertEqual(subject['original_git_mode'],'100755')
        path=self.root/subject['original_path'];path.chmod(0o700)
        environment={**os.environ,'GIT_CONFIG_GLOBAL':os.devnull,'GIT_CONFIG_NOSYSTEM':'1'}
        def git(*args):
            return subprocess.run(['git','-c','core.filemode=true',*args],cwd=self.root,
                env=environment,capture_output=True,text=True)
        self.assertEqual(git('init','-q').returncode,0)
        self.assertEqual(git('add','--',subject['original_path']).returncode,0)
        for mode in (0o700,0o611,0o755,0o644):
            with self.subTest(physical_mode=oct(mode)):
                path.chmod(mode)
                observed=git('diff','--quiet','--',subject['original_path'])
                self.assertIn(observed.returncode,(0,1),observed.stderr)
                if observed.returncode==0:
                    coverage.build_report(self.root)
                else:
                    with self.assertRaisesRegex(coverage.CoverageError,'current_source_binding_drift'):
                        coverage.build_report(self.root)

    def test_intentional_versioned_helper_change_keeps_reference_and_qualification_open(self):
        subject=next(row for row in self.original['subjects'] if row['kind']=='entrypoints')
        before=coverage.build_report(self.root)['summary']
        selected=next(row for row in self.document(coverage.COVERAGE)['mappings'] if row['subject_id']==subject['subject_id'])
        was_historical=selected['current_source_binding']['historical_relation']=='unchanged'
        path=self.root/subject['original_path'];path.write_bytes(path.read_bytes()+b'\n# Intentional fixture-only helper correction\n')
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        def edit(value):
            row=next(row for row in value['mappings'] if row['subject_id']==subject['subject_id'])
            row['current_source_binding'].update(binding_revision=row['current_source_binding']['binding_revision']+1,sha256=digest,historical_relation='intentional_change',
                change_note='Intentional fixture-only helper correction; semantic qualification remains pending.')
        self.changed(edit)
        report=coverage.build_report(self.root)
        self.assertEqual(report['summary']['historical_byte_and_mode_equal'],before['historical_byte_and_mode_equal']-int(was_historical))
        self.assertEqual(report['summary']['intentional_source_changes_qualification_pending'],before['intentional_source_changes_qualification_pending']+int(was_historical))
        row=next(row for row in report['subjects'] if row['subject_id']==subject['subject_id'])
        self.assertEqual(row['original_sha256'],subject['original_sha256'])
        self.assertEqual(row['current_source_binding']['semantic_qualification'],'pending')
        self.assertFalse(row['accepted']);self.assertEqual(report['summary']['accepted'],0)

    def test_disposable_activation_fixture_rebinds_only_current_source_and_reports(self):
        spec=importlib.util.spec_from_file_location('vm_disposable_fixture',ROOT/'tests/integration/run_vm_deployment.py')
        fixture=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture)
        original=self.document(coverage.REFERENCE)
        before=coverage.build_report(self.root)['summary']
        subject=next(row for row in original['subjects'] if row.get('original_path')=='scripts/serve_governance_workbench.py')
        selected=next(row for row in self.document(coverage.COVERAGE)['mappings'] if row['subject_id']==subject['subject_id'])
        was_historical=selected['current_source_binding']['historical_relation']=='unchanged'
        path=self.root/'scripts/serve_governance_workbench.py'
        path.write_text(path.read_text().replace('def main():\n',
            'def main():\n    if str(ROOT) == "/srv/axiom/repository":\n        raise SystemExit("Synthetic activation failure")\n',1))
        with self.assertRaisesRegex(coverage.CoverageError,'current_source_binding_drift'):
            coverage.build_report(self.root)
        fixture.rebind_fixture_coverage(self.root,['scripts/serve_governance_workbench.py'],sys.executable)
        report=coverage.generate(self.root,check=True)
        self.assertEqual(report['summary']['historical_byte_and_mode_equal'],before['historical_byte_and_mode_equal']-int(was_historical))
        self.assertEqual(report['summary']['intentional_source_changes_qualification_pending'],before['intentional_source_changes_qualification_pending']+int(was_historical))
        self.assertEqual(report['summary']['accepted'],0)
        self.assertEqual(self.document(coverage.REFERENCE),original)
        before=self.document(coverage.COVERAGE)
        fixture.rebind_fixture_coverage(self.root,['scripts/serve_governance_workbench.py'],sys.executable)
        self.assertEqual(self.document(coverage.COVERAGE),before)

    def test_changed_hash_without_intent_revision_and_note_is_not_an_authorized_rebinding(self):
        subject=next(row for row in self.original['subjects'] if row['kind']=='entrypoints')
        path=self.root/subject['original_path'];path.write_bytes(path.read_bytes()+b'\n# drift\n')
        self.changed(lambda value:next(row for row in value['mappings'] if row['subject_id']==subject['subject_id'])['current_source_binding'].update(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),binding_revision=1,historical_relation='unchanged'))
        with self.assertRaisesRegex(coverage.CoverageError,'intentional_source_change_requires_versioned_pending_binding'):coverage.build_report(self.root)

    def test_native_private_paths_traversal_and_symlinks_are_refused(self):
        original=self.document(coverage.COVERAGE)
        for native in ['/Users/operator/private-key','See /private/tmp/private-review','C:\\Users\\operator\\secret','file:///private/secret']:
            value=deepcopy(original);value['gaps'][0]['description']=native;self.save(coverage.COVERAGE,value)
            with self.subTest(native=native),self.assertRaisesRegex(coverage.CoverageError,'private_or_native_path_forbidden'):coverage.build_report(self.root)
        value=deepcopy(original);value['services'][0]['routes'][0]['path']='scripts/../../secrets';self.save(coverage.COVERAGE,value)
        with self.assertRaises(coverage.CoverageError):coverage.build_report(self.root)
        self.save(coverage.COVERAGE,original)
        subject=next(row for row in self.original['subjects'] if row['kind']=='entrypoints')
        path=self.root/subject['original_path'];path.unlink();path.symlink_to(ROOT/subject['original_path'])
        with self.assertRaisesRegex(coverage.CoverageError,'source_symlink_forbidden'):coverage.build_report(self.root)

    def test_duplicate_json_and_external_schema_references_do_not_get_processed(self):
        path=self.root/coverage.COVERAGE;path.write_text('{"schema_version":1,"schema_version":1}')
        with self.assertRaisesRegex(coverage.CoverageError,'duplicate_json_key'):coverage.build_report(self.root)
        self.save(coverage.COVERAGE,self.current)
        schema=self.document(coverage.SCHEMA);schema['oneOf'][0]['$ref']='https://untrusted.invalid/schema'
        self.save(coverage.SCHEMA,schema)
        with self.assertRaisesRegex(coverage.CoverageError,'external_schema_reference_forbidden'):coverage.build_report(self.root)

    def test_reports_are_deterministic_and_check_mode_detects_stale_output_without_writing(self):
        report=coverage.generate(self.root);first=[(self.root/name).read_bytes() for name in (coverage.JSON_REPORT,coverage.MD_REPORT)]
        coverage.generate(self.root);self.assertEqual(first,[(self.root/name).read_bytes() for name in (coverage.JSON_REPORT,coverage.MD_REPORT)])
        self.assertEqual(coverage.generate(self.root,check=True),report)
        path=self.root/coverage.MD_REPORT;path.write_text('stale fixture report\n')
        with self.assertRaisesRegex(coverage.CoverageError,'generated_report_stale'):coverage.generate(self.root,check=True)
        self.assertEqual(path.read_text(),'stale fixture report\n')

    def test_checked_in_reports_match_the_versioned_inputs_without_native_paths(self):
        report=coverage.generate(ROOT,check=True)
        public=(ROOT/coverage.JSON_REPORT).read_text()+(ROOT/coverage.MD_REPORT).read_text()
        for forbidden in ('/Users/','/private/','Goal_id','installed_evidence','v2_implementation'):
            self.assertNotIn(forbidden,public)
        self.assertEqual(report['summary']['accepted'],0)


# Only disposable deployment qualification opts into independent processes.
if __name__ != "__main__":
    from tests.disposable_cases import load_tests


if __name__=='__main__':unittest.main()
