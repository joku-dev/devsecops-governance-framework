# Technische Funktionsliste des Repositories

## AXIOM V2.1 · Inventar der Integration

Vergleich `4f6f5bbc` → `86cd3d95` vom 31. Dezember 2026. Zu den 275 bisherigen Pfaden kamen 117 Python-Dateien, ein Shell-Skript sowie die Workflows `axiom-runtime.yml`, `axiom-full-qualification.yml` und `control-center.yml` hinzu. Kein Pfad entfiel. Der folgende, mit `--update-inventory` erzeugte Bestand erfasst die im Abschnitt zur Zählung definierten Pfade. [Wöchentliche Prüfung](documentation-after-merge.md#inventar-prufen) und [fachliche Zuordnung](repository-function-catalog.md) ergänzen die Dateiliste.

<!-- TRACKED_INVENTORY:start -->
**396 Dateien**

<details><summary>Python · 326</summary>
<pre>scripts/adapt_document_consistency_provider_response.py
scripts/assess_governance_repository_security.py
scripts/axiom_lifecycle_review.py
scripts/axiom_measurements.py
scripts/axiom_runtime.py
scripts/check_lifecycle_personal_channel.py
scripts/check_public_artifact_hygiene.py
scripts/check_repo_governance_integration.py
scripts/check_repository_onboarding_readiness.py
scripts/ci/axiom_preview.py
scripts/ci/axiom_test_plan.py
scripts/collect_architecture_release_input.py
scripts/collect_devsecops_release_input.py
scripts/collect_vulnerability_scan_evidence.py
scripts/consumer_intake.py
scripts/control_evaluation.py
scripts/deploy_vm.py
scripts/dispatch_governance_agents.py
scripts/evaluate_agent_reviews.py
scripts/evaluate_document_consistency_semantic_report.py
scripts/export_repository_sbom.py
scripts/generate_agent_usage_snapshot.py
scripts/generate_architecture_governance_report.py
scripts/generate_architecture_results_index.py
scripts/generate_architecture_source_replacement_assessment.py
scripts/generate_architecture_traceability_csv.py
scripts/generate_automation_report.py
scripts/generate_axiom_functional_coverage.py
scripts/generate_blocking_mode_alignment.py
scripts/generate_blocking_readiness.py
scripts/generate_control_coverage_report.py
scripts/generate_control_evaluation_report.py
scripts/generate_devsecops_governance_report.py
scripts/generate_document_consistency_review_manifest.py
scripts/generate_document_consistency_review_model.py
scripts/generate_document_control_matrix.py
scripts/generate_end_to_end_governance_report.py
scripts/generate_evidence_agent_provenance_index.py
scripts/generate_governance_change_impact_report.py
scripts/generate_governance_compliance_result.py
scripts/generate_governance_graph.py
scripts/generate_governance_lifecycle_exceptions.py
scripts/generate_governance_lifecycle_index.py
scripts/generate_governance_lifecycle_overview.py
scripts/generate_governance_lifecycle_pilot.py
scripts/generate_governance_lifecycle_viewer.py
scripts/generate_governance_traceability_csv.py
scripts/generate_harmonized_requirements_maturity_report.py
scripts/generate_implemented_requirement_migration.py
scripts/generate_intake_health.py
scripts/generate_lifecycle_pilot_actions.py
scripts/generate_lifecycle_pilot_validation.py
scripts/generate_multi_consumer_readiness.py
scripts/generate_open_gap_report.py
scripts/generate_operations_report.py
scripts/generate_personal_channel_evidence.py
scripts/generate_personal_channel_probe.py
scripts/generate_pipeline_baseline_report.py
scripts/generate_pipeline_evidence.py
scripts/generate_platform_context.py
scripts/generate_portable_candidate_index.py
scripts/generate_portfolio_onboarding_status.py
scripts/generate_pra_requirement_platform_review.py
scripts/generate_replay_triage_report.py
scripts/generate_repository_results_index.py
scripts/generate_source_document_intake_review_briefs.py
scripts/generate_source_document_intake_status.py
scripts/generate_source_document_process_status.py
scripts/generate_source_document_requirement_delta.py
scripts/generate_source_lineage_report.py
scripts/generate_status_viewer.py
scripts/generate_traceability_csv.py
scripts/generate_typed_evidence_results_index.py
scripts/governance_runtime.py
scripts/import_harmonized_requirements_workbook.py
scripts/install_validation_opa.py
scripts/intake_architecture_github_actions_run.py
scripts/intake_ci_artifact_bundle.py
scripts/intake_evidence_trust_github_actions_run.py
scripts/intake_github_actions_run.py
scripts/intake_governance_lifecycle_action.py
scripts/intake_governance_lifecycle_observation.py
scripts/intake_governance_result.py
scripts/intake_ha_container_trust.py
scripts/intake_lifecycle_pilot_action.py
scripts/intake_lifecycle_pilot_run.py
scripts/intake_measured_l1.py
scripts/intake_measured_security.py
scripts/intake_portable_evidence.py
scripts/intake_staging_deployment_evidence.py
scripts/lib/__init__.py
scripts/lib/agent_codex.py
scripts/lib/agent_evaluation.py
scripts/lib/agent_execution.py
scripts/lib/agent_receipts.py
scripts/lib/agent_review.py
scripts/lib/agent_review_status.py
scripts/lib/agent_routing.py
scripts/lib/architecture_evidence.py
scripts/lib/axiom_measurements/__init__.py
scripts/lib/axiom_measurements/capture.py
scripts/lib/axiom_measurements/core.py
scripts/lib/axiom_measurements/core_scope.py
scripts/lib/axiom_measurements/diagnostics.py
scripts/lib/axiom_measurements/usage.py
scripts/lib/axiom_runtime/__init__.py
scripts/lib/axiom_runtime/application.py
scripts/lib/axiom_runtime/archive_streaming.py
scripts/lib/axiom_runtime/assessments.py
scripts/lib/axiom_runtime/assurance_archive_support.py
scripts/lib/axiom_runtime/assurance_history.py
scripts/lib/axiom_runtime/assurance_history_jobs.py
scripts/lib/axiom_runtime/assurance_history_sources.py
scripts/lib/axiom_runtime/assurance_join_jobs.py
scripts/lib/axiom_runtime/assurance_join_mapping.py
scripts/lib/axiom_runtime/assurance_links.py
scripts/lib/axiom_runtime/assurance_native_history.py
scripts/lib/axiom_runtime/assurance_proofs.py
scripts/lib/axiom_runtime/assurance_replay_groups.py
scripts/lib/axiom_runtime/assurance_replay_index.py
scripts/lib/axiom_runtime/backups.py
scripts/lib/axiom_runtime/bootstrap.py
scripts/lib/axiom_runtime/ci.py
scripts/lib/axiom_runtime/ci_artifacts.py
scripts/lib/axiom_runtime/ci_original_jobs.py
scripts/lib/axiom_runtime/ci_profile_facts.py
scripts/lib/axiom_runtime/ci_providers.py
scripts/lib/axiom_runtime/consolidated_assurance.py
scripts/lib/axiom_runtime/consolidated_jobs.py
scripts/lib/axiom_runtime/contracts.py
scripts/lib/axiom_runtime/crypto.py
scripts/lib/axiom_runtime/document_review.py
scripts/lib/axiom_runtime/domain_report_parents.py
scripts/lib/axiom_runtime/domain_reports.py
scripts/lib/axiom_runtime/evidence.py
scripts/lib/axiom_runtime/evidence_assurance.py
scripts/lib/axiom_runtime/evidence_assurance_jobs.py
scripts/lib/axiom_runtime/evidence_context.py
scripts/lib/axiom_runtime/github_producer.py
scripts/lib/axiom_runtime/github_review_reader.py
scripts/lib/axiom_runtime/http_deadlines.py
scripts/lib/axiom_runtime/jobs.py
scripts/lib/axiom_runtime/lifecycle_view.py
scripts/lib/axiom_runtime/measured_action.py
scripts/lib/axiom_runtime/measured_assurance.py
scripts/lib/axiom_runtime/measured_case.py
scripts/lib/axiom_runtime/measured_jobs.py
scripts/lib/axiom_runtime/native_joined_reports.py
scripts/lib/axiom_runtime/native_report_jobs.py
scripts/lib/axiom_runtime/native_reports.py
scripts/lib/axiom_runtime/native_result_intake.py
scripts/lib/axiom_runtime/native_result_reads.py
scripts/lib/axiom_runtime/native_tls.py
scripts/lib/axiom_runtime/operator_backups.py
scripts/lib/axiom_runtime/original_custody.py
scripts/lib/axiom_runtime/original_intake.py
scripts/lib/axiom_runtime/original_jobs.py
scripts/lib/axiom_runtime/original_operator.py
scripts/lib/axiom_runtime/originals.py
scripts/lib/axiom_runtime/package_source_identity.py
scripts/lib/axiom_runtime/package_update_requests.py
scripts/lib/axiom_runtime/package_updates.py
scripts/lib/axiom_runtime/packaging.py
scripts/lib/axiom_runtime/permissions.py
scripts/lib/axiom_runtime/producer_context.py
scripts/lib/axiom_runtime/proposal_references.py
scripts/lib/axiom_runtime/provider_fact_jobs.py
scripts/lib/axiom_runtime/providers.py
scripts/lib/axiom_runtime/recovery.py
scripts/lib/axiom_runtime/review_snapshots.py
scripts/lib/axiom_runtime/scm_reviews.py
scripts/lib/axiom_runtime/scm_sources.py
scripts/lib/axiom_runtime/snapshot_closure.py
scripts/lib/axiom_runtime/snapshots.py
scripts/lib/axiom_runtime/source_case_context.py
scripts/lib/axiom_runtime/source_case_reads.py
scripts/lib/axiom_runtime/source_jobs.py
scripts/lib/axiom_runtime/source_lifecycle.py
scripts/lib/axiom_runtime/source_lineage.py
scripts/lib/axiom_runtime/sources.py
scripts/lib/axiom_runtime/store.py
scripts/lib/axiom_runtime/streaming_snapshots.py
scripts/lib/collection_attempts.py
scripts/lib/consolidated_l1.py
scripts/lib/consumer_github.py
scripts/lib/consumer_intake.py
scripts/lib/consumer_intake_store.py
scripts/lib/consumer_lifecycle_next_step.py
scripts/lib/consumer_publisher.py
scripts/lib/consumer_view.py
scripts/lib/container_typed_evidence.py
scripts/lib/control_evidence_assurance.py
scripts/lib/demo_scenarios.py
scripts/lib/document_consistency_view.py
scripts/lib/documentation_reconciliation.py
scripts/lib/evidence_attestation.py
scripts/lib/evidence_trust.py
scripts/lib/explicit_requirement_blocks_v2.py
scripts/lib/explicit_requirements.py
scripts/lib/governance_lifecycle/__init__.py
scripts/lib/governance_lifecycle/adapter.py
scripts/lib/governance_lifecycle/architecture_archive.py
scripts/lib/governance_lifecycle/architecture_candidates.py
scripts/lib/governance_lifecycle/candidate_output.py
scripts/lib/governance_lifecycle/candidates.py
scripts/lib/governance_lifecycle/closure.py
scripts/lib/governance_lifecycle/consumer_acceptance.py
scripts/lib/governance_lifecycle/consumer_actions.py
scripts/lib/governance_lifecycle/consumer_admission.py
scripts/lib/governance_lifecycle/consumer_contracts.py
scripts/lib/governance_lifecycle/consumer_evidence.py
scripts/lib/governance_lifecycle/contracts.py
scripts/lib/governance_lifecycle/decisions.py
scripts/lib/governance_lifecycle/demo_paths.py
scripts/lib/governance_lifecycle/devsecops_candidates.py
scripts/lib/governance_lifecycle/exceptions.py
scripts/lib/governance_lifecycle/ha_github.py
scripts/lib/governance_lifecycle/kernel.py
scripts/lib/governance_lifecycle/live_admission.py
scripts/lib/governance_lifecycle/live_evidence.py
scripts/lib/governance_lifecycle/live_preparation.py
scripts/lib/governance_lifecycle/measured_action.py
scripts/lib/governance_lifecycle/measured_case.py
scripts/lib/governance_lifecycle/operating_acceptance.py
scripts/lib/governance_lifecycle/personal_probe.py
scripts/lib/governance_lifecycle/pilot_actions.py
scripts/lib/governance_lifecycle/review.py
scripts/lib/governance_lifecycle/store.py
scripts/lib/governance_lifecycle/synthetic.py
scripts/lib/governance_lifecycle/synthetic_actions.py
scripts/lib/governance_lifecycle/synthetic_exceptions.py
scripts/lib/governance_requirement_lifecycle_view.py
scripts/lib/identifiers.py
scripts/lib/json_io.py
scripts/lib/measured_l1.py
scripts/lib/measured_security.py
scripts/lib/measured_security_view.py
scripts/lib/native_manual_domain_result.py
scripts/lib/native_manual_joined_result.py
scripts/lib/native_manual_measured_result.py
scripts/lib/native_manual_result.py
scripts/lib/native_result_view.py
scripts/lib/package_update_work.py
scripts/lib/portable/__init__.py
scripts/lib/portable/adapters.py
scripts/lib/portable/contracts.py
scripts/lib/portable/runtime.py
scripts/lib/portable_intake/__init__.py
scripts/lib/portable_intake/assurance.py
scripts/lib/portable_intake/bundle.py
scripts/lib/portable_intake/candidate_index.py
scripts/lib/portable_intake/controller.py
scripts/lib/portable_intake/operations.py
scripts/lib/portable_intake/publisher.py
scripts/lib/portable_intake/store.py
scripts/lib/portable_intake/transport.py
scripts/lib/private_credentials.py
scripts/lib/readiness_projection.py
scripts/lib/release_integrity.py
scripts/lib/replay_projection.py
scripts/lib/requirement_artifacts.py
scripts/lib/requirement_derivation.py
scripts/lib/requirement_journey_view.py
scripts/lib/requirement_lifecycle.py
scripts/lib/requirement_owner.py
scripts/lib/requirement_publication.py
scripts/lib/result_ledger.py
scripts/lib/runtime_package.py
scripts/lib/safe_archive.py
scripts/lib/secure_http.py
scripts/lib/source_case_support.py
scripts/lib/source_document_text.py
scripts/lib/staging_deployment.py
scripts/lib/viewer_app.py
scripts/lib/viewer_experience.py
scripts/lib/viewer_technical.py
scripts/lib/vm_deployment.py
scripts/lib/workbench_impact.py
scripts/manage_requirement_lifecycle.py
scripts/migrate_axiom_assurance_state.py
scripts/observe_provider_assurance.py
scripts/package_axiom_runtime.py
scripts/package_governance_runtime.py
scripts/portable_consumer_intake.py
scripts/preflight_lifecycle_live_evidence.py
scripts/prepare_collection_attempt_retry.py
scripts/prepare_document_consistency_semantic_catalog_run.py
scripts/prepare_lifecycle_architecture_candidates.py
scripts/prepare_lifecycle_devsecops_candidates.py
scripts/prepare_lifecycle_pilot_action.py
scripts/publish_consumer_lifecycle.py
scripts/publish_document_consistency_projection.py
scripts/publish_documentation_refresh.py
scripts/publish_operational_update.py
scripts/publish_self_security_refresh.py
scripts/publish_typed_evidence_assurance_update.py
scripts/publishing/build_executive_whitepaper.py
scripts/qualify_axiom_measurements.py
scripts/reconcile_documentation_after_merge.py
scripts/record_agent_review.py
scripts/record_collection_attempt.py
scripts/record_evidence_agent_provenance.py
scripts/record_intake_event.py
scripts/render_governance_documents.py
scripts/report_agent_review_status.py
scripts/run_agent_reviews.py
scripts/run_consumer_lifecycle.py
scripts/run_demo.py
scripts/run_governance_lifecycle_action_demo.py
scripts/run_governance_lifecycle_closure_demo.py
scripts/run_governance_lifecycle_exception_demo.py
scripts/run_governance_lifecycle_synthetic_demo.py
scripts/run_lifecycle_pilot_update.py
scripts/serve_governance_workbench.py
scripts/simulate_consumer_scale.py
scripts/validate_ci_artifact_bundle.py
scripts/validate_document_consistency_review.py
scripts/validate_document_consistency_review_operations.py
scripts/validate_document_consistency_semantic_review.py
scripts/validate_evidence_agent_provenance.py
scripts/validate_governance_lifecycle_contracts.py
scripts/validate_governance_lifecycle_ledger.py
scripts/validate_governance_repo.py
scripts/validate_requirement_lifecycle.py
scripts/validate_runtime_governance.py
scripts/verify_evidence_attestation.py</pre>
</details>

<details><summary>Shell · 6</summary>
<pre>scripts/bootstrap_source_document_intake_env.sh
scripts/bootstrap_validation_env.sh
scripts/deploy_vm.sh
scripts/start_governance_workbench.sh
scripts/validate_all.sh
scripts/validate_axiom_runtime.sh</pre>
</details>

<details><summary>Web · 9</summary>
<pre>scripts/publishing/build_executive_presentation.mjs
scripts/publishing/build_repository_presentation.mjs
scripts/templates/governance-lifecycle-viewer.html
scripts/workbench/app.js
scripts/workbench/consumer-view.js
scripts/workbench/index.html
scripts/workbench/requirement-review.js
scripts/workbench/style.css
scripts/workbench/workspace-navigation.js</pre>
</details>

<details><summary>Workflows · 40</summary>
<pre>.github/workflows/agent-review-status.yml
.github/workflows/architecture-baseline-l1-v0.1.0.yml
.github/workflows/axiom-full-qualification.yml
.github/workflows/axiom-runtime.yml
.github/workflows/codeql.yml
.github/workflows/consumer-lifecycle-guard.yml
.github/workflows/consumer-lifecycle-update.yml
.github/workflows/control-center.yml
.github/workflows/dependency-review.yml
.github/workflows/devsecops-baseline-l1-v1.0.0.yml
.github/workflows/devsecops-baseline-l1-v1.1.0.yml
.github/workflows/devsecops-baseline-l1-v1.1.1.yml
.github/workflows/devsecops-baseline-l1-v1.1.2.yml
.github/workflows/devsecops-baseline-l1-v1.1.3.yml
.github/workflows/devsecops-baseline-l1-v1.2.0.yml
.github/workflows/devsecops-baseline-l1-v1.2.1.yml
.github/workflows/devsecops-baseline-reusable.yml
.github/workflows/devsecops-portable-v1.yml
.github/workflows/doc-as-code-preview.yml
.github/workflows/documentation-refresh.yml
.github/workflows/governance-ci-v2.yml
.github/workflows/governance-ci.yml
.github/workflows/governance-operations.yml
.github/workflows/governance-repository-security.yml
.github/workflows/intake-architecture-result.yml
.github/workflows/intake-evidence-trust.yml
.github/workflows/intake-governance-result.yml
.github/workflows/lifecycle-pilot-update.yml
.github/workflows/portable-capacity.yml
.github/workflows/portfolio-status.yml
.github/workflows/publish-docs.yml
.github/workflows/refresh-governance-repository-security.yml
.github/workflows/repository-sbom.yml
.github/workflows/requirement-lifecycle.yml
.github/workflows/retry-collection-attempt.yml
.github/workflows/runtime-package.yml
.github/workflows/source-document-intake.yml
.github/workflows/viewer-ui.yml
.github/workflows/vm-installation.yml
.github/workflows/workbench-ui.yml</pre>
</details>

<details><summary>OPA · 15</summary>
<pre>policies/opa/access_control.rego
policies/opa/architecture_integration_readiness.rego
policies/opa/architecture_operation_readiness.rego
policies/opa/architecture_readiness.rego
policies/opa/architecture_release_readiness.rego
policies/opa/artifact_integrity.rego
policies/opa/artifact_signing.rego
policies/opa/branch_protection.rego
policies/opa/dependency_source_control.rego
policies/opa/devsecops_release_readiness.rego
policies/opa/iac_required.rego
policies/opa/pipeline_security_gates.rego
policies/opa/sbom_required.rego
policies/opa/vulnerability_gate.rego
policies/opa/waiver_validity.rego</pre>
</details>
<!-- TRACKED_INVENTORY:end -->

### Weitere Implementierungsbereiche

| Bereich außerhalb dieser Zählung | Aufgabe |
| --- | --- |
| `apps/control-center/src/` | Browseransichten für gespeicherte Ergebnisse, Quellenvergleich, Maßnahmen und Paketwechsel |
| `services/control-center-api/axiom_control_center/` | Getrennte Zugriffsprüfung für öffentliche Projektion und Runtime, Sitzung und API |
| `infra/ansible/runtime.yml` | Prüfung des Archivs, native Dienstinstallation, kontrollierter Wechsel und Zustandsprüfung |
| `tests/native_linux/` | Qualifikation auf entbehrlichen Testsystemen |

Die folgende PR-Pfadliste enthält auch Änderungen an vorhandenen Dateien außerhalb der Zählung.

## Abgleich nach der Integration

<!-- DOCS_REFRESH_INVENTORY:start -->
### PR #450: feat: AXIOM V2.1 runtime and controlled package updates (`86cd3d95df3a`)

- `.agents/routing/governance-agent-routing.yaml`
- `.github/workflows/axiom-full-qualification.yml`
- `.github/workflows/axiom-runtime.yml`
- `.github/workflows/control-center.yml`
- `.github/workflows/dependency-review.yml`
- `.github/workflows/doc-as-code-preview.yml`
- `.github/workflows/documentation-refresh.yml`
- `.github/workflows/publish-docs.yml`
- `.github/workflows/requirement-lifecycle.yml`
- `.github/workflows/source-document-intake.yml`
- `.github/workflows/vm-installation.yml`
- `apps/control-center/.gitignore`
- `apps/control-center/README.md`
- `apps/control-center/index.html`
- `apps/control-center/package-lock.json`
- `apps/control-center/package.json`
- `apps/control-center/playwright.config.ts`
- `apps/control-center/src/App.tsx`
- `apps/control-center/src/ArchitectureFindings.tsx`
- `apps/control-center/src/AssessmentLineage.tsx`
- `apps/control-center/src/AssuranceRun.tsx`
- `apps/control-center/src/ControlView.tsx`
- `apps/control-center/src/GitHubReviews.tsx`
- `apps/control-center/src/LifecycleView.tsx`
- `apps/control-center/src/MeasuredCaseView.tsx`
- `apps/control-center/src/MeasuredEvidenceDetails.tsx`
- `apps/control-center/src/NativeManualMeasuredResultView.tsx`
- `apps/control-center/src/NativeManualResultView.tsx`
- `apps/control-center/src/NativeResultView.tsx`
- `apps/control-center/src/PackageUpdateView.tsx`
- `apps/control-center/src/ProposalReferencesView.tsx`
- `apps/control-center/src/RuntimeView.tsx`
- `apps/control-center/src/SourceCaseView.tsx`
- `apps/control-center/src/api.ts`
- `apps/control-center/src/architecture-findings.ts`
- `apps/control-center/src/assessment-lineage.ts`
- `apps/control-center/src/assurance-run.ts`
- `apps/control-center/src/github-review-types.ts`
- `apps/control-center/src/lifecycle.ts`
- `apps/control-center/src/measured-case.ts`
- `apps/control-center/src/native-manual-domain-result-types.ts`
- `apps/control-center/src/native-manual-measured-result-types.ts`
- `apps/control-center/src/native-manual-result-types.ts`
- `apps/control-center/src/native-report-bytes.ts`
- `apps/control-center/src/package-update-types.ts`
- `apps/control-center/src/proposal-reference-types.ts`
- `apps/control-center/src/runtime-api.ts`
- `apps/control-center/src/runtime-types.ts`
- `apps/control-center/src/runtime.scss`
- `apps/control-center/src/session.ts`
- `apps/control-center/src/source-case-types.ts`
- `apps/control-center/src/styles.scss`
- `apps/control-center/src/types.ts`
- `apps/control-center/src/useSession.ts`
- `apps/control-center/tests/architecture-findings.test.ts`
- `apps/control-center/tests/architecture-fixture.ts`
- `apps/control-center/tests/assurance-joins.test.ts`
- `apps/control-center/tests/browser-server.mjs`
- `apps/control-center/tests/browser/architecture-findings.spec.ts`
- `apps/control-center/tests/browser/github-reviews.spec.ts`
- `apps/control-center/tests/browser/identity.spec.ts`
- `apps/control-center/tests/browser/lifecycle.spec.ts`
- `apps/control-center/tests/browser/lineage.spec.ts`
- `apps/control-center/tests/browser/measured-case.spec.ts`
- `apps/control-center/tests/browser/shared-runtime.spec.ts`
- `apps/control-center/tests/github-reviews.test.ts`
- `apps/control-center/tests/integration.mjs`
- `apps/control-center/tests/lifecycle.test.ts`
- `apps/control-center/tests/lineage-fixture.ts`
- `apps/control-center/tests/lineage.test.ts`
- `apps/control-center/tests/measured-case.test.ts`
- `apps/control-center/tests/measured-run-fixture.ts`
- `apps/control-center/tests/native-manual-domain-result.test.ts`
- `apps/control-center/tests/native-manual-measured-result.test.ts`
- `apps/control-center/tests/native-manual-result.test.ts`
- `apps/control-center/tests/native-report.test.ts`
- `apps/control-center/tests/native-result-fixture.ts`
- `apps/control-center/tests/native-result.test.ts`
- `apps/control-center/tests/package-update.test.ts`
- `apps/control-center/tests/proposal-references.test.ts`
- `apps/control-center/tests/runtime.test.ts`
- `apps/control-center/tests/session-integration.mjs`
- `apps/control-center/tests/session.test.ts`
- `apps/control-center/tests/source-case.test.ts`
- `config/axiom-artifact-signing-pair.json`
- `config/axiom-v2.1-functional-coverage.json`
- `config/axiom-v2.1-functional-inventory.reference.json`
- `config/requirement-owner-authority.json`
- `infra/ansible/prepare.yml`
- `infra/ansible/runtime.yml`
- `infra/ansible/templates/runtime.service.j2`
- `model/requirements/derivation-approvals/15c4e21aa3a3f970dcff19a9c0811616e41b8051b4f6843ac66e9378d59a53f1.json`
- `model/requirements/owner-authorities/00000001.json`
- `model/requirements/requirement-to-artifact-register.yaml`
- `pipeline-baseline/templates/bamboo/README.md`
- `policies/opa/artifact_signing.rego`
- `schemas/axiom-consolidated-l1-assurance.schema.json`
- `schemas/axiom-domain-report-projection.schema.json`
- `schemas/axiom-measured-l1-assurance.schema.json`
- `schemas/axiom-native-assurance-proof.schema.json`
- `schemas/axiom-native-manual-domain-result.schema.json`
- `schemas/axiom-native-manual-joined-result.schema.json`
- `schemas/axiom-native-manual-measured-result.schema.json`
- `schemas/axiom-native-manual-result.schema.json`
- `schemas/axiom-native-report-projection.schema.json`
- `schemas/axiom-native-result-view.schema.json`
- `schemas/axiom-producer-context-statement.schema.json`
- `schemas/axiom-proposal-reference-page.schema.json`
- `schemas/axiom-runtime-package-update.schema.json`
- `schemas/axiom-source-case-support.schema.json`
- `schemas/axiom-v2.1-functional-coverage.schema.json`
- `schemas/governance-compliance-result.schema.json`
- `schemas/requirement-artifact-register.schema.json`
- `schemas/requirement-derivation-approval.schema.json`
- `schemas/requirement-lifecycle-case.schema.json`
- `schemas/requirement-owner-approval.schema.json`
- `schemas/requirement-owner-authority.schema.json`
- `schemas/requirement-owner-config.schema.json`
- `schemas/requirement-policy-derivation.schema.json`
- `schemas/requirement-policy-equivalence-review.schema.json`
- `scripts/assess_governance_repository_security.py`
- `scripts/axiom_lifecycle_review.py`
- `scripts/axiom_measurements.py`
- `scripts/axiom_runtime.py`
- `scripts/check_public_artifact_hygiene.py`
- `scripts/check_repository_onboarding_readiness.py`
- `scripts/ci/axiom_preview.py`
- `scripts/ci/axiom_test_plan.py`
- `scripts/control_evaluation.py`
- `scripts/generate_architecture_results_index.py`
- `scripts/generate_automation_report.py`
- `scripts/generate_axiom_functional_coverage.py`
- `scripts/generate_blocking_readiness.py`
- `scripts/generate_control_coverage_report.py`
- `scripts/generate_control_evaluation_report.py`
- `scripts/generate_document_consistency_review_model.py`
- `scripts/generate_end_to_end_governance_report.py`
- `scripts/generate_governance_compliance_result.py`
- `scripts/generate_governance_lifecycle_overview.py`
- `scripts/generate_governance_lifecycle_viewer.py`
- `scripts/generate_implemented_requirement_migration.py`
- `scripts/generate_intake_health.py`
- `scripts/generate_multi_consumer_readiness.py`
- `scripts/generate_open_gap_report.py`
- `scripts/generate_portfolio_onboarding_status.py`
- `scripts/generate_pra_requirement_platform_review.py`
- `scripts/generate_replay_triage_report.py`
- `scripts/generate_repository_results_index.py`
- `scripts/generate_source_document_process_status.py`
- `scripts/generate_status_viewer.py`
- `scripts/import_harmonized_requirements_workbook.py`
- `scripts/intake_architecture_github_actions_run.py`
- `scripts/intake_ci_artifact_bundle.py`
- `scripts/lib/agent_codex.py`
- `scripts/lib/agent_execution.py`
- `scripts/lib/architecture_evidence.py`
- `scripts/lib/axiom_measurements/__init__.py`
- `scripts/lib/axiom_measurements/capture.py`
- `scripts/lib/axiom_measurements/core.py`
- `scripts/lib/axiom_measurements/core_scope.py`
- `scripts/lib/axiom_measurements/diagnostics.py`
- `scripts/lib/axiom_measurements/usage.py`
- `scripts/lib/axiom_runtime/__init__.py`
- `scripts/lib/axiom_runtime/application.py`
- `scripts/lib/axiom_runtime/archive_streaming.py`
- `scripts/lib/axiom_runtime/assessments.py`
- `scripts/lib/axiom_runtime/assurance_archive_support.py`
- `scripts/lib/axiom_runtime/assurance_history.py`
- `scripts/lib/axiom_runtime/assurance_history_jobs.py`
- `scripts/lib/axiom_runtime/assurance_history_sources.py`
- `scripts/lib/axiom_runtime/assurance_join_jobs.py`
- `scripts/lib/axiom_runtime/assurance_join_mapping.py`
- `scripts/lib/axiom_runtime/assurance_links.py`
- `scripts/lib/axiom_runtime/assurance_native_history.py`
- `scripts/lib/axiom_runtime/assurance_proofs.py`
- `scripts/lib/axiom_runtime/assurance_replay_groups.py`
- `scripts/lib/axiom_runtime/assurance_replay_index.py`
- `scripts/lib/axiom_runtime/backups.py`
- `scripts/lib/axiom_runtime/bootstrap.py`
- `scripts/lib/axiom_runtime/ci.py`
- `scripts/lib/axiom_runtime/ci_artifacts.py`
- `scripts/lib/axiom_runtime/ci_original_jobs.py`
- `scripts/lib/axiom_runtime/ci_profile_facts.py`
- `scripts/lib/axiom_runtime/ci_providers.py`
- `scripts/lib/axiom_runtime/consolidated_assurance.py`
- `scripts/lib/axiom_runtime/consolidated_jobs.py`
- `scripts/lib/axiom_runtime/contracts.py`
- `scripts/lib/axiom_runtime/crypto.py`
- `scripts/lib/axiom_runtime/document_review.py`
- `scripts/lib/axiom_runtime/domain_report_parents.py`
- `scripts/lib/axiom_runtime/domain_reports.py`
- `scripts/lib/axiom_runtime/evidence.py`
- `scripts/lib/axiom_runtime/evidence_assurance.py`
- `scripts/lib/axiom_runtime/evidence_assurance_jobs.py`
- `scripts/lib/axiom_runtime/evidence_context.py`
- `scripts/lib/axiom_runtime/github_producer.py`
- `scripts/lib/axiom_runtime/github_review_reader.py`
- `scripts/lib/axiom_runtime/http_deadlines.py`
- `scripts/lib/axiom_runtime/jobs.py`
- `scripts/lib/axiom_runtime/lifecycle_view.py`
- `scripts/lib/axiom_runtime/measured_action.py`
- `scripts/lib/axiom_runtime/measured_assurance.py`
- `scripts/lib/axiom_runtime/measured_case.py`
- `scripts/lib/axiom_runtime/measured_jobs.py`
- `scripts/lib/axiom_runtime/native_joined_reports.py`
- `scripts/lib/axiom_runtime/native_report_jobs.py`
- `scripts/lib/axiom_runtime/native_reports.py`
- `scripts/lib/axiom_runtime/native_result_intake.py`
- `scripts/lib/axiom_runtime/native_result_reads.py`
- `scripts/lib/axiom_runtime/native_tls.py`
- `scripts/lib/axiom_runtime/operator_backups.py`
- `scripts/lib/axiom_runtime/original_custody.py`
- `scripts/lib/axiom_runtime/original_intake.py`
- `scripts/lib/axiom_runtime/original_jobs.py`
- `scripts/lib/axiom_runtime/original_operator.py`
- `scripts/lib/axiom_runtime/originals.py`
- `scripts/lib/axiom_runtime/package_source_identity.py`
- `scripts/lib/axiom_runtime/package_update_requests.py`
- `scripts/lib/axiom_runtime/package_updates.py`
- `scripts/lib/axiom_runtime/packaging.py`
- `scripts/lib/axiom_runtime/permissions.py`
- `scripts/lib/axiom_runtime/producer_context.py`
- `scripts/lib/axiom_runtime/proposal_references.py`
- `scripts/lib/axiom_runtime/provider_fact_jobs.py`
- `scripts/lib/axiom_runtime/providers.py`
- `scripts/lib/axiom_runtime/recovery.py`
- `scripts/lib/axiom_runtime/review_snapshots.py`
- `scripts/lib/axiom_runtime/scm_reviews.py`
- `scripts/lib/axiom_runtime/scm_sources.py`
- `scripts/lib/axiom_runtime/snapshot_closure.py`
- `scripts/lib/axiom_runtime/snapshots.py`
- `scripts/lib/axiom_runtime/source_case_context.py`
- `scripts/lib/axiom_runtime/source_case_reads.py`
- `scripts/lib/axiom_runtime/source_jobs.py`
- `scripts/lib/axiom_runtime/source_lifecycle.py`
- `scripts/lib/axiom_runtime/source_lineage.py`
- `scripts/lib/axiom_runtime/sources.py`
- `scripts/lib/axiom_runtime/store.py`
- `scripts/lib/axiom_runtime/streaming_snapshots.py`
- `scripts/lib/collection_attempts.py`
- `scripts/lib/consolidated_l1.py`
- `scripts/lib/consumer_publisher.py`
- `scripts/lib/container_typed_evidence.py`
- `scripts/lib/control_evidence_assurance.py`
- `scripts/lib/demo_scenarios.py`
- `scripts/lib/document_consistency_view.py`
- `scripts/lib/documentation_reconciliation.py`
- `scripts/lib/evidence_attestation.py`
- `scripts/lib/evidence_trust.py`
- `scripts/lib/explicit_requirement_blocks_v2.py`
- `scripts/lib/governance_lifecycle/architecture_archive.py`
- `scripts/lib/governance_lifecycle/candidate_output.py`
- `scripts/lib/governance_lifecycle/demo_paths.py`
- `scripts/lib/governance_lifecycle/ha_github.py`
- `scripts/lib/governance_lifecycle/measured_action.py`
- `scripts/lib/governance_lifecycle/measured_case.py`
- `scripts/lib/governance_lifecycle/review.py`
- `scripts/lib/governance_requirement_lifecycle_view.py`
- `scripts/lib/measured_l1.py`
- `scripts/lib/native_manual_domain_result.py`
- `scripts/lib/native_manual_joined_result.py`
- `scripts/lib/native_manual_measured_result.py`
- `scripts/lib/native_manual_result.py`
- `scripts/lib/native_result_view.py`
- `scripts/lib/package_update_work.py`
- `scripts/lib/portable_intake/candidate_index.py`
- `scripts/lib/portable_intake/operations.py`
- `scripts/lib/portable_intake/publisher.py`
- `scripts/lib/readiness_projection.py`
- `scripts/lib/replay_projection.py`
- `scripts/lib/requirement_artifacts.py`
- `scripts/lib/requirement_derivation.py`
- `scripts/lib/requirement_journey_view.py`
- `scripts/lib/requirement_lifecycle.py`
- `scripts/lib/requirement_owner.py`
- `scripts/lib/requirement_publication.py`
- `scripts/lib/source_case_support.py`
- `scripts/lib/source_document_text.py`
- `scripts/lib/staging_deployment.py`
- `scripts/lib/viewer_app.py`
- `scripts/lib/workbench_impact.py`
- `scripts/manage_requirement_lifecycle.py`
- `scripts/migrate_axiom_assurance_state.py`
- `scripts/package_axiom_runtime.py`
- `scripts/portable_consumer_intake.py`
- `scripts/prepare_lifecycle_architecture_candidates.py`
- `scripts/prepare_lifecycle_devsecops_candidates.py`
- `scripts/publish_document_consistency_projection.py`
- `scripts/publish_documentation_refresh.py`
- `scripts/publishing/build_executive_whitepaper.py`
- `scripts/qualify_axiom_measurements.py`
- `scripts/reconcile_documentation_after_merge.py`
- `scripts/render_governance_documents.py`
- `scripts/run_demo.py`
- `scripts/run_governance_lifecycle_action_demo.py`
- `scripts/run_governance_lifecycle_closure_demo.py`
- `scripts/run_governance_lifecycle_exception_demo.py`
- `scripts/run_governance_lifecycle_synthetic_demo.py`
- `scripts/validate_axiom_runtime.sh`
- `scripts/validate_ci_artifact_bundle.py`
- `scripts/validate_governance_lifecycle_contracts.py`
- `scripts/validate_governance_repo.py`
- `scripts/validate_requirement_lifecycle.py`
- `scripts/workbench/app.js`
- `services/control-center-api/axiom_control_center/__init__.py`
- `services/control-center-api/axiom_control_center/app.py`
- `services/control-center-api/axiom_control_center/auth.py`
- `services/control-center-api/axiom_control_center/auth_config.py`
- `services/control-center-api/axiom_control_center/identity.py`
- `services/control-center-api/axiom_control_center/measured_case_view.py`
- `services/control-center-api/axiom_control_center/runtime_api.py`
- `services/control-center-api/axiom_control_center/runtime_auth.py`
- `services/control-center-api/axiom_control_center/shared_identity.py`
- `services/control-center-api/axiom_control_center/source.py`
- `services/control-center-api/requirements-dev.lock`
- `services/control-center-api/requirements-runtime.lock`
- `services/control-center-api/requirements-runtime.txt`
- `services/control-center-api/requirements.lock`
- `services/control-center-api/requirements.txt`
<!-- DOCS_REFRESH_INVENTORY:end -->

## Historisches Inventar — 15. November 2026

Quellstand `4f6f5bbc2614760a35fe9d79602bcf5b19bc6e74`: **209 Python-Dateien**,
**5 Shell-Dateien**, **9 weitere Skript-/Workbench-Dateien**, **37 Workflows**
und **15 OPA-Module**, zusammen **275 Dateien** in den unten definierten
Produktionspfaden. Die historischen Tabellen mit 220 Dateien bleiben an
`ae423f3` gebunden. Die folgende vollständige Ergänzung enthält alle 55 seitdem
hinzugekommenen Dateien; keine Datei dieser Ausgangsmenge wurde entfernt.
Die OPA-Dateimenge ist gleich geblieben. Tests, Schemas, IaC und andere
Verzeichnisse sind separate Implementierungsbereiche, keine fehlenden Einträge.

| Neue Datei seit dem Ausgangskatalog | Aufgabe und Grenze |
|---|---|
| `.github/workflows/agent-review-status.yml` | Report-only-Prüfung explizit veröffentlichter Review-Metadaten. |
| `.github/workflows/devsecops-portable-v1.yml` | Separat gepinnter portabler Pipeline-L1-Wrapper. |
| `.github/workflows/governance-ci-v2.yml` | Additive CI mit der gepinnten Validierungsumgebung. |
| `.github/workflows/portable-capacity.yml` | Versionierte Kapazitäts-Fixtures und Audit. |
| `.github/workflows/runtime-package.yml` | Vorbereitetes Laufzeitpaket und Offline-Prüfung. |
| `.github/workflows/viewer-ui.yml` | DOM-Regressionen des öffentlichen Viewers. |
| `.github/workflows/vm-installation.yml` | Isolierter Ubuntu-IaC-/Recovery-Test. |
| `.github/workflows/workbench-ui.yml` | Private Workbench-DOM-Regressionen. |
| `scripts/consumer_intake.py` | Private VM operator entrypoint; default shadow mode cannot publish. |
| `scripts/deploy_vm.py` | One-host Ansible entrypoint. Private configuration and backups stay outside Git. |
| `scripts/deploy_vm.sh` | Gepinnte Controller-Umgebung und Aufruf der Ansible-CLI. |
| `scripts/evaluate_agent_reviews.py` | Prepare synthetic review packets or grade supplied answers offline; never call models. |
| `scripts/generate_portable_candidate_index.py` | Generate the separate portable candidate read model without accepting any result. |
| `scripts/governance_runtime.py` | Portable AXIOM pipeline-l1 candidate. Existing released CLIs stay unchanged. |
| `scripts/install_validation_opa.py` | Install only a checksum-pinned OPA, with a verified cache and bounded retries. |
| `scripts/intake_portable_evidence.py` | Versioned local/native evidence intake. No accepted index or remote publication. |
| `scripts/lib/agent_codex.py` | Thin Codex CLI projection of neutral role/execution contracts. |
| `scripts/lib/agent_evaluation.py` | Offline structured review rubric; no provider SDK, model calls or network access. |
| `scripts/lib/agent_execution.py` | Bounded optional provider execution; preparation is the default and never calls a model. |
| `scripts/lib/agent_receipts.py` | Explicitly publishable review metadata, never private review text or authority. |
| `scripts/lib/agent_review.py` | Prepare revision-bound role reviews and check declared completion evidence. |
| `scripts/lib/agent_review_status.py` | Inspect PR review metadata with trusted code; never execute code from a PR. |
| `scripts/lib/agent_routing.py` | Production routing from model-neutral role, skill and path contracts. |
| `scripts/lib/consumer_github.py` | Least-privilege GitHub App transport with persisted conditional requests. |
| `scripts/lib/consumer_intake.py` | VM consumer pilot: discover, verify, propose, and project accepted Git state. |
| `scripts/lib/consumer_intake_store.py` | Private VM operations state. This is not the GitHub Actions evidence ledger. |
| `scripts/lib/consumer_publisher.py` | Serialized VM batches, truthful provenance and recovery after partial API success. |
| `scripts/lib/consumer_view.py` | Read only the public projection; never follow paths into private collector state. |
| `scripts/lib/governance_requirement_lifecycle_view.py` | Read-only lifecycle projection from registered governance artifacts. |
| `scripts/lib/portable/__init__.py` | Versioned, provider-independent governance execution contracts. |
| `scripts/lib/portable/adapters.py` | CI/SCM adapters. Native facts stop at the portable context boundary. |
| `scripts/lib/portable/contracts.py` | Portable v1 contracts. No provider environment or network access. |
| `scripts/lib/portable/runtime.py` | One evaluation and gate implementation for CI and service callers. |
| `scripts/lib/portable_intake/__init__.py` | Versioned evidence intake successors; legacy accepted paths do not import this package. |
| `scripts/lib/portable_intake/assurance.py` | Additive provider observations; none assign a role or accept an operation. |
| `scripts/lib/portable_intake/bundle.py` | One bounded bundle contract for local, CI and VM intake. |
| `scripts/lib/portable_intake/candidate_index.py` | Bounded read model of declared candidates, never an official latest-result index. |
| `scripts/lib/portable_intake/controller.py` | Persistent native execution queue on the existing private v2 SQLite store. |
| `scripts/lib/portable_intake/operations.py` | SCM proposals, CI dispatch and local Git are separate provider boundaries. |
| `scripts/lib/portable_intake/publisher.py` | Frozen, serialized candidate proposals. No merge, accepted index or CI dispatch. |
| `scripts/lib/portable_intake/store.py` | SQLite v2 namespace, opaque queue identities and atomic replay receipts. |
| `scripts/lib/portable_intake/transport.py` | Read-only native acquisition. Provider responses never enter the common evaluator. |
| `scripts/lib/private_credentials.py` | Private ordinary files and narrowly validated systemd credential ACLs. |
| `scripts/lib/requirement_journey_view.py` | Allowlisted, read-only pilot projection; no extraction or inferred relationships. |
| `scripts/lib/runtime_package.py` | Exact tracked source plus optional prepared tools; admission never downloads dependencies. |
| `scripts/lib/vm_deployment.py` | Private VM deployment utilities. No governance decisions or remote shell input. |
| `scripts/lib/workbench_impact.py` | Private, read-only requirement impact hints from exact recorded bindings. |
| `scripts/observe_provider_assurance.py` | Capture candidate provider review/security observations with a GET-only credential. |
| `scripts/package_governance_runtime.py` | Build/admit exact-source packages or prepare their runtime without dependency downloads. |
| `scripts/portable_consumer_intake.py` | Bounded portable collector service; private SQLite/raw state and public counts only. |
| `scripts/record_agent_review.py` | Export an allowlisted review receipt and separate declared usage statistics. |
| `scripts/report_agent_review_status.py` | Report missing/stale/incomplete PR review metadata without enforcing a gate. |
| `scripts/run_agent_reviews.py` | Prepare bounded private role tasks; --execute explicitly starts provider sessions. |
| `scripts/workbench/consumer-view.js` | Private lesende Consumer-Projektion. |
| `scripts/workbench/workspace-navigation.js` | Workbench-Navigation mit Erhalt des Sitzungszustands. |

Die CodeQL-Action verwendet in Main `33d7b85`; Viewer-/Workbench-UI verwenden
setup-node `949feb2` (v7.1.0). Die drei veröffentlichten Baseline-Wrapperpins
wurden dabei nicht geändert; PR #348 ist im datierten Abgleich zurückgestellt.
Für Schema2, Provider- und Live-Grenzen siehe
[Engineering-Matrix](../planning/platform-portability-acceptance.md).

## Ergänzung: private VM-Ergebnissammlung (GCR-2026-171)

| Einstieg oder Modul | Aufgabe und Grenze |
|---|---|
| `scripts/consumer_intake.py` | Private Operator-CLI; Schattenbetrieb, Wiederaufnahme und separate verifizierte Operations-Backups. |
| `scripts/lib/consumer_intake_store.py` | SQLite-Queue, Sperren, Cachebudget und konsistente Backup-/Restore-Prüfung. |
| `scripts/lib/consumer_github.py` | Getrennte App-Token, persistierte bedingte Requests und redigierte Fehlerklassen. |
| `scripts/lib/private_credentials.py` | Private Dateirechte und eng begrenzte Unterstützung root-eigener systemd-ACL-Credentials auf schreibgeschütztem Speicher. |
| `scripts/lib/consumer_intake.py` | Discovery, Wiederholungsversuche, Abhängigkeitsschutz, bestehender Normalizer und akzeptierte Projektion. |
| `scripts/lib/consumer_publisher.py` | Eingefrorene Batches und ein serialisierter Review-PR mit echter VM-/Producer-Herkunft. |
| `scripts/lib/consumer_view.py`, `scripts/workbench/consumer-view.js` | Sitzungsgebundene lesende Projektion ohne Zugriff auf Credentials, Queue oder Rohartefakte. |
| `infra/ansible/consumers*.yml`, `axiom-consumer.*.j2` | Eigener Dienstbenutzer, systemd-Credentials, getrennte Timer und separate Controller-Sicherung. |
| `config/consumer-intake-routing.json` | Geprüfter Eigentümer je Consumer/Domäne; Vorgabe bleibt GitHub Actions. |

Der [Betriebsleitfaden](vm-consumer-intake.md) beschreibt Voraussetzungen und
Umschaltung. Die unten datierten Bestandszählungen werden durch diese Ergänzung
nicht rückwirkend geändert.

## Ergänzung: vereinfachte Workbench und Auswirkungsanzeige (GCR-2026-169)

`scripts/lib/workbench_impact.py` ergänzt eine private lesende Projektion exakter
Quellen-, Lifecycle-, Katalog- und Artefaktbindungen. Der Workbench-Server liefert
sie ausschließlich in Antworten; Draft- und Paketverträge bleiben unverändert.
Die bestehenden Frontend-Dateien bündeln Navigation und Übergabe in drei Schritte.
Neue Python- und erweiterte DOM-Regressionen prüfen Bindungslücken, Hashabweichungen,
Kandidaten, Mehrfachzuordnungen, Speichern/Fortsetzen und den Anzeigeumfang.
Gegenüber GCR-2026-163–167 kommt eine produktive Python-Datei hinzu; historische
Inventare und ihre Quellstandsangaben bleiben erhalten.
[Bedienung und Grenzen](governance-review-workbench.md#implementation-and-impact-hints).


## Ergänzung: Agentenreview-Werkzeuge (GCR-2026-163–167)

PRs #351–#355 erweitern das Routing und ergänzen neun Python-Dateien sowie
einen separaten Workflow. Am gemergten Quellstand `50c684e` zählen die unten
definierten Produktionspfade **179 Python-Dateien und 33 Workflows**;
Shell-, sonstige Skript-/Workbench- und OPA-Dateimengen bleiben gegenüber
GCR-2026-162 unverändert. Datierte Ausgangsinventare werden nicht überschrieben.

| Einstieg oder Modul | Aufgabe und Grenze |
|---|---|
| `scripts/lib/agent_routing.py` | Erweitertes, additives Bereichsrouting mit sichtbarem Fallback; Auswahl startet keinen Review. |
| `scripts/record_agent_review.py`, `scripts/lib/agent_receipts.py` | Expliziter Allowlist-Export privater Ergebnisse und idempotente separate Nutzungszählung; keine Authentifizierung. |
| `scripts/report_agent_review_status.py`, `scripts/lib/agent_review_status.py` | Konsistenzprüfung angehängter PR-Metadaten gegen Head, Scope und Ziel-/Vorschlagsverträge; keine Freigabe. |
| `.github/workflows/agent-review-status.yml` | Separater Report-only-Job mit vertrauenswürdigem Zielbranch-Code, lesenden Berechtigungen und Summary/Artifact-Ausgabe. |
| `scripts/run_agent_reviews.py`, `scripts/lib/agent_execution.py` | Standardmäßig private Vorbereitung; explizit beauftragte Live-Ausführung mit begrenzter Parallelität, Timeout und abschließendem Steward. |
| `scripts/lib/agent_codex.py` | Dünne Codex-CLI-Projektion mit Read-only-Sandbox und getrennten angeforderten/beobachteten Modellangaben. |
| `scripts/evaluate_agent_reviews.py`, `scripts/lib/agent_evaluation.py` | Offlinepakete und strukturierte Bewertung synthetischer Antworten; keine automatischen Provideraufrufe. |

Zusätzliche Verträge sind `.agents/execution-contract.yaml`,
`schemas/agent-review-receipt.schema.json` und die versionierte Rubrik unter
`.agents/evaluations/`. Die bestehende Review-Prozedur bleibt maßgeblich.
Neue Harness-Regressionen prüfen Receipts, PR-Status, gemockte Ausführung und
synthetische Bewertung ohne Live-Modelle.
[Ablauf](../agents/how-to-run-agent-review.md) und
[CLI-, Format- und Fehlerreferenz](../agents/agent-review-tooling-reference.md)
erläutern Betrieb und Aussagegrenzen.

## Ergänzung: Anforderungsweg-Pilot (GCR-2026-162)

`scripts/lib/requirement_journey_view.py` ergänzt eine reine, allowlistbasierte
Projektion von sechs Fällen. `scripts/lib/viewer_app.py` bindet sie additiv als
`requirement_journeys` in Datenversion 1 ein. Die bestehenden Viewer-Assets
rendern Hash-Detailrouten, fünf Phasenkarten und eine vollständige Textdarstellung.
`tests/test_requirement_journey_view.py` prüft exakte Bindungen und Datenlücken;
`tests/viewer-requirement-journey.test.cjs` prüft DOM und Navigation mit dem
bestehenden gepinnten jsdom. `.github/workflows/viewer-ui.yml` führt diese Tests
als separaten Job aus; gebundene Governance-Workflows bleiben unverändert.
Gegenüber dem Nachtrag GCR-2026-157 und dem zusätzlichen Lifecycle-Modul aus
GCR-2026-159 ergeben sich **170 Python-Dateien und 32 Workflows** in den dort
definierten Produktionspfaden; die datierten Ausgangsinventare bleiben erhalten.
[Bedienung und Nachweisgrenzen](governance-viewer-app.md#einzelne-anforderungswege-pilot-mit-sechs-fallen).


## Nachtrag: robuster OPA-Transport (GCR-2026-157)

`scripts/install_validation_opa.py`, `scripts/opa-download-sources.json` und die
Composite-Action `.github/actions/setup-opa-verified/action.yml` ergänzen einen
prüfsummengebundenen Installer mit Cache, Wiederholungen und alternativen offiziellen
Transporten. `.github/workflows/governance-ci-v2.yml` ist ein separater Nachfolger;
`publish-docs.yml` nutzt die gemeinsame Action. Die akzeptierte Legacy-CI und alle
fingerprintgebundenen Dateien bleiben erhalten. Siehe [Betrieb und Migration](reliable-opa-download.md).

Damit zählen die inventarisierten Produktionspfade **168 Python-Dateien,
4 Shell-Dateien, 8 weitere Skript-/Workbench-Dateien, 31 Workflows und 15 OPA-Module**.
Die neue Composite-Action und JSON-Transportmetadaten werden zusätzlich benannt,
aber nicht als Workflow/Python-Datei gezählt. Die datierten Ausgangsstände bleiben
als Historie erhalten.

## Nachtrag: Dokument-Arbeitsplatz (GCR-2026-156)

Der [Dokument-Arbeitsplatz](governance-review-workbench.md) ergänzt
`scripts/workbench/workspace-navigation.js` für Hash-Routen, Fortsetzungsaktionen
und Stale-Hinweise sowie `.github/workflows/workbench-ui.yml` für isolierte
DOM-Regressionen. Damit umfassen die hier inventarisierten Produktionspfade
**167 Python-Dateien, 4 Shell-Dateien, 8 weitere Skript-/Workbench-Dateien,
30 Workflows und 15 OPA-Module**. Die datierten Ausgangstabellen und ihre
Commit-Links bleiben erhalten.

Der bestehende Workbench-Server liefert additive lesende Diagnosen und getrennte
historische Entscheidungszähler. HTML/CSS/Frontend führen vollständige Review-Seiten
mit Browsernavigation und Sitzungseingaben ein. `package.json`, `package-lock.json`
und `.node-version` pinnen ausschließlich die Entwicklungs-/CI-Tests;
`tests/workbench-*.test.cjs` und die Python-HTTP-Regressionen prüfen das Verhalten.
Öffentlicher Viewer, fachliche Quellen, Baselines und Enforcement erhalten keine
neue Funktion. Siehe [GCR-2026-156](../../governance/change-requests/GCR-2026-156-document-workspace.md).

## Nachtrag: nachvollziehbare Agentenreviews (GCR-2026-155)

Die Agentenreview-Erweiterung ergänzt zwei Produktionsmodule. Damit wächst die
Python-Dateimenge gegenüber dem unten gebundenen Stand von 165 auf **167**;
Shell-, Workflow-, OPA- und sonstige Skript-Dateimengen bleiben gleich. Der
folgende vollständige Ausgangskatalog mit seinen Commit-Links bleibt als
Quellstand erhalten. Die neuen Module und der geänderte Einstieg sind:

| Datei | Aufgabe |
|---|---|
| `scripts/lib/agent_routing.py` | Produktives Routing, Vertragsprüfung, Auswahlgründe und Validierungen aus neutralen Rollen; vom Harness importiert. |
| `scripts/lib/agent_review.py` | Vollständige Git-Scope-Ermittlung, private Review-Pläne und Abschlussprüfung gegen Revision, Index, Bytes, Verträge und deklarierte Ergebnisse. |
| `scripts/dispatch_governance_agents.py` | Bestehender Einstieg mit zusätzlicher Plan-/Ergebnisbedienung; startet keine Modelle oder Subagenten. |

Gemeinsames Protokoll: `.agents/review-protocol.yaml`.
[Bedienung und Aussagegrenzen](../agents/how-to-run-agent-review.md).

## Nachtrag: Requirement-Lifecycle-Viewer (GCR-2026-159)

`scripts/lib/governance_requirement_lifecycle_view.py` projiziert Quellenstatus,
Lifecycle-Entscheidungen, wirksame Artefaktzuordnungen und das OPA-Inventar lesend.
Die Projektion belegt keine Implementierung, Freigabe oder Laufzeitdurchsetzung.

## Gebundener Ausgangskatalog

Inventarabgleich: **7. November 2026**, Quellstand `ae423f34f75451b70b1ebffc71ea3683e4763c52`.
Die Tabellen erfassen exakt die versionierten Python-, Shell-, JavaScript-,
HTML- und CSS-Dateien unter `scripts/`, Workflow-YAML unter
`.github/workflows/` sowie Rego unter `policies/opa/` an diesem Stand.
Nicht jede Datei ist eine öffentliche API. Der [fachliche Katalog](repository-function-catalog.md)
erklärt die weiterhin 22 Aufgabenbereiche. Die [Workbench-Anleitung](governance-review-workbench.md)
beschreibt den lokalen Einstieg.

Umfang: **165 Python-Dateien**, **4 Shell-Dateien**, **7 weitere Skript-/Workbench-Dateien**,
**29 Workflows** und **15 OPA-Module**. `apps/governance-viewer/` enthält
zusätzlich die öffentlichen Viewer-Assets; Modelle, Schemas, Vorlagen und Tests
werden als Verzeichnisse unten eingeordnet.


Der [konsolidierte Abgleich](../status/repository-documentation-reconciliation-2026-11-07.md) deckt die
14 offenen Dokumentationsentwürfe ab. Frühere Inventare und Implementierungsnotizen
bleiben im [Quellstand vor diesem Abgleich](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/docs/operations/guides/repository-technical-function-inventory.md)
nachlesbar. Deren P2-Fließtextableitung beschreibt nicht das heutige Verhalten.


## Python-Skripte und Bibliotheksmodule

| Datei | Aufgabe |
|---|---|
| [scripts/adapt_document_consistency_provider_response.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/adapt_document_consistency_provider_response.py) | Überführt neutrale Provider-Ausgaben in den autoritativen semantischen Review-Vertrag. |
| [scripts/assess_governance_repository_security.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/assess_governance_repository_security.py) | Collect and assess the security posture of the governance repository. |
| [scripts/check_lifecycle_personal_channel.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/check_lifecycle_personal_channel.py) | Check or replay a personal-channel probe; this command never posts a statement. |
| [scripts/check_public_artifact_hygiene.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/check_public_artifact_hygiene.py) | Reject configured private terms in public text and Office metadata. |
| [scripts/check_repo_governance_integration.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/check_repo_governance_integration.py) | Check whether a target repository appears to integrate governance CI. |
| [scripts/check_repository_onboarding_readiness.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/check_repository_onboarding_readiness.py) | Assess a repository before central governance baseline onboarding. |
| [scripts/collect_architecture_release_input.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/collect_architecture_release_input.py) | Collect a demo architecture release-readiness input from a target repo. |
| [scripts/collect_devsecops_release_input.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/collect_devsecops_release_input.py) | Collect DevSecOps release-readiness input from an application repository. |
| [scripts/collect_vulnerability_scan_evidence.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/collect_vulnerability_scan_evidence.py) | Collect normalized vulnerability evidence and derive report-only Trust. |
| [scripts/control_evaluation.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/control_evaluation.py) | Shared helpers for control-level governance evaluation reports. |
| [scripts/dispatch_governance_agents.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/dispatch_governance_agents.py) | Ermittelt Rollen und Skills aus geänderten Pfaden und protokolliert bei Auswahl deren Nutzung; führt selbst keinen fachlichen LLM-Review aus. |
| [scripts/evaluate_document_consistency_semantic_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/evaluate_document_consistency_semantic_report.py) | Bewertet einen validierten semantischen Bericht gegen einen begrenzten kuratierten Katalog. |
| [scripts/export_repository_sbom.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/export_repository_sbom.py) | Exportiert das GitHub-Dependency-Graph als commitgebundenes SPDX-SBOM-Artefakt; nur lesend und ohne Merge-Gate. |
| [scripts/generate_agent_usage_snapshot.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_agent_usage_snapshot.py) | Erzeugt JSON-/Markdown-Nutzungsübersichten aus dem Dispatch-Protokoll. |
| [scripts/generate_architecture_governance_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_architecture_governance_report.py) | Generate an architecture runtime governance report from OPA gate results. |
| [scripts/generate_architecture_results_index.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_architecture_results_index.py) | Aggregate Architecture Runtime Governance results into a central index. |
| [scripts/generate_architecture_source_replacement_assessment.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_architecture_source_replacement_assessment.py) | Assess architecture source document replacement candidates. |
| [scripts/generate_architecture_traceability_csv.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_architecture_traceability_csv.py) | Generate architecture runtime governance traceability CSV. |
| [scripts/generate_automation_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_automation_report.py) | Generate a Markdown report for automation coverage. |
| [scripts/generate_blocking_mode_alignment.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_blocking_mode_alignment.py) | Assess current enforcement modes against Blocking Readiness without changing them. |
| [scripts/generate_blocking_readiness.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_blocking_readiness.py) | Generate a report-only blocking-readiness decision aid. |
| [scripts/generate_control_coverage_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_control_coverage_report.py) | Generate a control automation coverage report. |
| [scripts/generate_control_evaluation_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_control_evaluation_report.py) | Generate a control-by-control evaluation report for a governance run input. |
| [scripts/generate_devsecops_governance_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_devsecops_governance_report.py) | Generate a DevSecOps governance report from OPA release-readiness results. |
| [scripts/generate_document_consistency_review_manifest.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_document_consistency_review_manifest.py) | Erstellt ein textfreies, commit- und hashgebundenes Manifest ausgewählter registrierter Quellen. |
| [scripts/generate_document_consistency_review_model.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_document_consistency_review_model.py) | Erstellt aus einem Quellenmanifest eine deterministische, textfreie Strukturaufnahme. |
| [scripts/generate_document_control_matrix.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_document_control_matrix.py) | Generate document-to-control authority reports from governance YAML. |
| [scripts/generate_end_to_end_governance_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_end_to_end_governance_report.py) | Generate a combined architecture and DevSecOps governance report. |
| [scripts/generate_evidence_agent_provenance_index.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_evidence_agent_provenance_index.py) | Generate a deterministic index for explicit evidence-agent provenance. |
| [scripts/generate_governance_change_impact_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_governance_change_impact_report.py) | Generate a lightweight governance change impact report. |
| [scripts/generate_governance_compliance_result.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_governance_compliance_result.py) | Generate an extended governance compliance result artifact. |
| [scripts/generate_governance_graph.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_governance_graph.py) | Generate a deterministic read-only graph from governed repository artifacts. |
| [scripts/generate_governance_lifecycle_exceptions.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_governance_lifecycle_exceptions.py) | Generate a synthetic exception projection/report at an explicit evaluation instant. |
| [scripts/generate_governance_lifecycle_index.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_governance_lifecycle_index.py) | Generate a synthetic-only index from the complete immutable lifecycle ledger. |
| [scripts/generate_governance_lifecycle_overview.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_governance_lifecycle_overview.py) | Replay three separate synthetic histories into an explicit-time overview. |
| [scripts/generate_governance_lifecycle_pilot.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_governance_lifecycle_pilot.py) | Generate explicit-time synthetic CLG-04 projection and pilot report. |
| [scripts/generate_governance_lifecycle_viewer.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_governance_lifecycle_viewer.py) | Generate a standalone read-only viewer from the verified synthetic overview. |
| [scripts/generate_governance_traceability_csv.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_governance_traceability_csv.py) | Generate a flat governance traceability CSV for Policy and Directive requirements. |
| [scripts/generate_harmonized_requirements_maturity_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_harmonized_requirements_maturity_report.py) | Generate non-normative maturity decision support for harmonized requirements. |
| [scripts/generate_implemented_requirement_migration.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_implemented_requirement_migration.py) | Inventory active artifacts and propose requirement mappings for human review. |
| [scripts/generate_intake_health.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_intake_health.py) | Generate a report-only operational health projection from intake telemetry. |
| [scripts/generate_lifecycle_pilot_actions.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_lifecycle_pilot_actions.py) | Generate the separate action-validation projection; never publish official state. |
| [scripts/generate_lifecycle_pilot_validation.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_lifecycle_pilot_validation.py) | Generate the separate durable pilot validation projection from complete receipts. |
| [scripts/generate_multi_consumer_readiness.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_multi_consumer_readiness.py) | Generate a report-only proof that central intake isolates multiple consumers. |
| [scripts/generate_open_gap_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_open_gap_report.py) | Generate an open gap report for governance model follow-up. |
| [scripts/generate_operations_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_operations_report.py) | Read-only daily operational report; findings never authorize enforcement. |
| [scripts/generate_personal_channel_evidence.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_personal_channel_evidence.py) | Retained diagnostic channel captures and independent checks; never action consent. |
| [scripts/generate_personal_channel_probe.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_personal_channel_probe.py) | Render the bound personal statement for the appointed person to issue themselves. |
| [scripts/generate_pipeline_baseline_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_pipeline_baseline_report.py) | Generate a Markdown report for the CI/CD Pipeline Control Baseline. |
| [scripts/generate_pipeline_evidence.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_pipeline_evidence.py) | Generate normalized DevSecOps pipeline evidence for CI/CD adapters. |
| [scripts/generate_platform_context.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_platform_context.py) | Generate normalized CI/CD platform context from native environment variables. |
| [scripts/generate_portfolio_onboarding_status.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_portfolio_onboarding_status.py) | Generate a portfolio onboarding status report from the integration registry. |
| [scripts/generate_pra_requirement_platform_review.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_pra_requirement_platform_review.py) | Build the advisory PRA requirement-to-platform review packet. |
| [scripts/generate_replay_triage_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_replay_triage_report.py) | Explain stored replay checks without rewriting evidence or Trust records. |
| [scripts/generate_repository_results_index.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_repository_results_index.py) | Aggregate repository governance results into a central index. |
| [scripts/generate_source_document_intake_review_briefs.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_source_document_intake_review_briefs.py) | Generate source-document intake review briefs. |
| [scripts/generate_source_document_intake_status.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_source_document_intake_status.py) | Generate a source-document intake status report. |
| [scripts/generate_source_document_process_status.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_source_document_process_status.py) | Project the full source-intake process and authorized-source baseline gate. |
| [scripts/generate_source_document_requirement_delta.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_source_document_requirement_delta.py) | Generate requirement-level deltas for source-document replacement candidates. |
| [scripts/generate_source_lineage_report.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_source_lineage_report.py) | Generate source-document lineage report for governance artifacts. |
| [scripts/generate_status_viewer.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_status_viewer.py) | Generate a static governance status viewer. |
| [scripts/generate_traceability_csv.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_traceability_csv.py) | Generate a flat control traceability CSV from the YAML control library. |
| [scripts/generate_typed_evidence_results_index.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/generate_typed_evidence_results_index.py) | Aggregate typed Evidence Trust results without changing governance outcomes. |
| [scripts/import_harmonized_requirements_workbook.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/import_harmonized_requirements_workbook.py) | Create a public-neutral candidate mapping without publishing source text. |
| [scripts/intake_architecture_github_actions_run.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_architecture_github_actions_run.py) | Intake a downstream Architecture Runtime Governance GitHub Actions run. |
| [scripts/intake_ci_artifact_bundle.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_ci_artifact_bundle.py) | Intake platform-neutral CI artifact bundles into central status snapshots. |
| [scripts/intake_evidence_trust_github_actions_run.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_evidence_trust_github_actions_run.py) | Intake and centrally reverify typed Evidence Trust from a GitHub Actions run. |
| [scripts/intake_github_actions_run.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_github_actions_run.py) | Intake a downstream GitHub Actions governance run into central status. |
| [scripts/intake_governance_lifecycle_action.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_governance_lifecycle_action.py) | Intake an explicit synthetic decision/remediation/closure/exception packet; never approve a real decision. |
| [scripts/intake_governance_lifecycle_observation.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_governance_lifecycle_observation.py) | Append one explicitly synthetic GRS-002 packet to a local lifecycle ledger. |
| [scripts/intake_governance_result.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_governance_result.py) | Create a normalized governance result snapshot from pipeline metadata. |
| [scripts/intake_ha_container_trust.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_ha_container_trust.py) | Intake five complete ha-CPsWMS images and write separate vulnerability-scan and SBOM Trust snapshots from one successful mainline run. |
| [scripts/intake_lifecycle_pilot_action.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_lifecycle_pilot_action.py) | Capture an action-bound personal statement into pilot validation; never post or execute it. |
| [scripts/intake_lifecycle_pilot_run.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_lifecycle_pilot_run.py) | Collect fresh provider evidence into durable pilot validation; no live activation. |
| [scripts/intake_measured_l1.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_measured_l1.py) | Aufnahme ausgewählter Rohartefakte eines erfolgreichen ha-CPsWMS-Messlaufs und der Anforderungszuordnung am exakten Commit |
| [scripts/intake_measured_security.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_measured_security.py) | Nimmt echte Container-Scans mit Run-, Rohdatei- und Image-Prüfung auf. |
| [scripts/intake_staging_deployment_evidence.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/intake_staging_deployment_evidence.py) | Nimmt ein bereits autorisiertes Report-only-Staging-Bundle auf und gleicht es mit passenden gemessenen L1-Nachweisen ab; führt kein Deployment aus. |
| [scripts/lib/__init__.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/__init__.py) | Shared helpers for governance repository scripts. |
| [scripts/lib/collection_attempts.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/collection_attempts.py) | Shared lifecycle projection for append-only evidence collection attempts. |
| [scripts/lib/consolidated_l1.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/consolidated_l1.py) | Verbindet eine gemessene L1-Bewertung ausschließlich mit dem exakt passenden Staging-Snapshot und speichert die abgeleitete 16-Kontroll-Sicht append-only. |
| [scripts/lib/consumer_lifecycle_next_step.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/consumer_lifecycle_next_step.py) | Erzeugt aus der validierten Consumer-Lifecycle-Projektion eine lesende nächste-Schritte-Ansicht; ungültige Projektionen bleiben unverfügbar. |
| [scripts/lib/container_typed_evidence.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/container_typed_evidence.py) | Bind raw Trivy scans and CycloneDX SBOMs to Docker config/layers, source revision, image IDs and archive hashes for the fixed ha-CPsWMS profile. |
| [scripts/lib/control_evidence_assurance.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/control_evidence_assurance.py) | Kontrollweise Trust-/Freshness-Bewertung; fehlender Pflichtumfang bleibt `unverified` |
| [scripts/lib/document_consistency_view.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/document_consistency_view.py) | Validiert und redigiert Document-Consistency-Daten für die lesende Viewer-Projektion. |
| [scripts/lib/evidence_attestation.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/evidence_attestation.py) | Report-only public-key verification for the evidence attestation pilot. |
| [scripts/lib/evidence_trust.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/evidence_trust.py) | Shared helpers for additive, report-only evidence trust capture. |
| [scripts/lib/explicit_requirements.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/explicit_requirements.py) | Gemeinsamer Parser für explizite Requirement-Deklarationen; schließt Fließtext, ID-Verweise und synthetische Zeilen-IDs aus. |
| [scripts/lib/governance_lifecycle/__init__.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/__init__.py) | Paketmarker des Lifecycle-Moduls; konkrete synthetische und Live-Funktionen liegen in den nachfolgenden Untermodulen. |
| [scripts/lib/governance_lifecycle/adapter.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/adapter.py) | GRS-002 adapter for explicitly synthetic report/trust packets only. |
| [scripts/lib/governance_lifecycle/architecture_candidates.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/architecture_candidates.py) | Candidate gate outcomes from the current unversioned architecture report shape. |
| [scripts/lib/governance_lifecycle/candidates.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/candidates.py) | Diagnostic normalization, deliberately outside accepted lifecycle contracts. |
| [scripts/lib/governance_lifecycle/closure.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/closure.py) | Synthetic evidence-bound closure acceptance. No live authentication or waiver closure. |
| [scripts/lib/governance_lifecycle/consumer_acceptance.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/consumer_acceptance.py) | Separate personal operating acceptance for demo operation-readiness. |
| [scripts/lib/governance_lifecycle/consumer_actions.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/consumer_actions.py) | Personally bound actions for the single operation-readiness consumer pilot. |
| [scripts/lib/governance_lifecycle/consumer_admission.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/consumer_admission.py) | Durable operation-readiness receipts; operating acceptance remains separate. |
| [scripts/lib/governance_lifecycle/consumer_contracts.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/consumer_contracts.py) | Versioned contracts for the single confirmed demo-consumer architecture scope. |
| [scripts/lib/governance_lifecycle/consumer_evidence.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/consumer_evidence.py) | GitHub GET capture and offline verification for operation_readiness only. |
| [scripts/lib/governance_lifecycle/contracts.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/contracts.py) | CLG-01 record contracts and bounded synthetic example checks. |
| [scripts/lib/governance_lifecycle/decisions.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/decisions.py) | Synthetic consent/withdrawal and remediation acceptance; no live authorization. |
| [scripts/lib/governance_lifecycle/devsecops_candidates.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/devsecops_candidates.py) | Preserve explicit control outcomes; never infer them from gate summaries. |
| [scripts/lib/governance_lifecycle/exceptions.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/exceptions.py) | Synthetic observation-bound risk acceptance. Never a waiver-based finding closure. |
| [scripts/lib/governance_lifecycle/kernel.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/kernel.py) | Deterministic synthetic lifecycle reduction; live authority is unavailable. |
| [scripts/lib/governance_lifecycle/live_admission.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/live_admission.py) | Durable, reproducible pilot eligibility receipts; operational activation is separate. |
| [scripts/lib/governance_lifecycle/live_evidence.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/live_evidence.py) | Read-only Self-Security preflight: verify captured bindings, never accept lifecycle state. |
| [scripts/lib/governance_lifecycle/live_preparation.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/live_preparation.py) | Validate versioned pilot appointments and disabled preparation; never authorize intake. |
| [scripts/lib/governance_lifecycle/operating_acceptance.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/operating_acceptance.py) | Explicit personal LD-07 acceptance and bounded operational pilot projection. |
| [scripts/lib/governance_lifecycle/personal_probe.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/personal_probe.py) | Read-only verification of an explicit personal-channel probe, never lifecycle consent. |
| [scripts/lib/governance_lifecycle/pilot_actions.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/pilot_actions.py) | Action-bound GitHub proof and reproducible pilot validation; no operational activation. |
| [scripts/lib/governance_lifecycle/store.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/store.py) | Atomic append-only file transactions on a local POSIX filesystem. |
| [scripts/lib/governance_lifecycle/synthetic.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/synthetic.py) | Explicitly fabricated packets for tests/demo; not a source of real trust. |
| [scripts/lib/governance_lifecycle/synthetic_actions.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/synthetic_actions.py) | Explicit synthetic consent/progress fixtures. Not a human-authentication adapter. |
| [scripts/lib/governance_lifecycle/synthetic_exceptions.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/governance_lifecycle/synthetic_exceptions.py) | Fabricate labelled waiver and consent fixtures; never authenticate live authority. |
| [scripts/lib/identifiers.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/identifiers.py) | Identifier and timestamp helpers used by governance intake scripts. |
| [scripts/lib/json_io.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/json_io.py) | JSON file helpers used by governance repository scripts. |
| [scripts/lib/measured_l1.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/measured_l1.py) | Kontext-/Hash-Prüfung, Bindung von Build-/Scan-Digest an Archiv-Tag und importierte Runtime-Image-ID, zentrale konservative Bewertung aller 16 L1-Kontrollen, Schema- und Append-only-Prüfung |
| [scripts/lib/measured_security.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/measured_security.py) | Validiert und speichert separate unveränderliche Container-Sicherheitsnachweise. |
| [scripts/lib/measured_security_view.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/measured_security_view.py) | Erzeugt den Sicherheitsbereich im technischen Viewer. |
| [scripts/lib/release_integrity.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/release_integrity.py) | Verifies trusted direct release-tag signatures and the closed signed integrity manifest for historical tags. |
| [scripts/lib/requirement_lifecycle.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/requirement_lifecycle.py) | Parses requirement extracts and implements deterministic classification and immutable revisions. |
| [scripts/lib/result_ledger.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/result_ledger.py) | Append-only storage and report-only replay assessment for result snapshots. |
| [scripts/lib/safe_archive.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/safe_archive.py) | Validiert und entpackt externe ZIP-Evidenz mit Pfad-, Typ-, Anzahl-, Größen- und Kompressionsgrenzen. |
| [scripts/lib/secure_http.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/secure_http.py) | Erzwingt HTTPS, begrenzt Antworten und entfernt Autorisierung bei Redirects auf einen anderen Ursprung. |
| [scripts/lib/source_document_text.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/source_document_text.py) | Read supported governance source formats without changing source bytes. |
| [scripts/lib/staging_deployment.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/staging_deployment.py) | Validiert Subjektbindung, Rohdaten und autorisierte Staging-Nachweise und speichert unveränderliche Snapshots. |
| [scripts/lib/viewer_app.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/viewer_app.py) | Getrennte L1-Projektion, Kontrollsuche, Statusfilter, Quelldateien und Laufvergleich zur offiziellen Baseline |
| [scripts/lib/viewer_experience.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/viewer_experience.py) | Validiert den Lifecycle-Fall für die verständliche Viewer-Übersicht und verlinkt die erhaltenen Nachweise. |
| [scripts/lib/viewer_technical.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/lib/viewer_technical.py) | Integriert alle technischen Abschnitte mit sicherer HTML-Projektion und Linkauflösung in die Anwendung. |
| [scripts/manage_requirement_lifecycle.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/manage_requirement_lifecycle.py) | Imports, analyzes, decides, activates, reports, and completes requirement migrations. |
| [scripts/preflight_lifecycle_live_evidence.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/preflight_lifecycle_live_evidence.py) | Capture or replay diagnostic live evidence; never submit lifecycle observations. |
| [scripts/prepare_collection_attempt_retry.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/prepare_collection_attempt_retry.py) | Validate a collection-attempt record and prepare a controlled intake retry. |
| [scripts/prepare_document_consistency_semantic_catalog_run.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/prepare_document_consistency_semantic_catalog_run.py) | Bereitet ein isoliertes, provider-ungebundenes Paket für einen semantischen Kataloglauf vor. |
| [scripts/prepare_lifecycle_architecture_candidates.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/prepare_lifecycle_architecture_candidates.py) | Prepare diagnostic architecture gate candidates without inferring marker findings. |
| [scripts/prepare_lifecycle_devsecops_candidates.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/prepare_lifecycle_devsecops_candidates.py) | Prepare diagnostic control candidates, never accepted lifecycle observations. |
| [scripts/prepare_lifecycle_pilot_action.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/prepare_lifecycle_pilot_action.py) | Prepare a complete action request and printable statement; never issue personal consent. |
| [scripts/publish_consumer_lifecycle.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/publish_consumer_lifecycle.py) | Publish allowlisted operational changes as a reviewed PR, never to main. |
| [scripts/publish_document_consistency_projection.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/publish_document_consistency_projection.py) | Create a one-time, redacted public projection from private DCR inputs. |
| [scripts/publish_operational_update.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/publish_operational_update.py) | Publish allowlisted operational changes as a reviewed PR, never to main. |
| [scripts/publish_self_security_refresh.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/publish_self_security_refresh.py) | Vergleicht Self-Security-Berichte ohne flüchtige Beobachtungszeit, begrenzt versionierte Änderungen auf JSON-/Markdown-Bericht und erstellt oder aktualisiert genau einen Review-PR ohne Force-Push oder Main-Schreibzugriff. Die ignorierte Viewer-Projektion wird nach dem Merge neu gebaut. |
| [scripts/publish_typed_evidence_assurance_update.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/publish_typed_evidence_assurance_update.py) | Erweitert ausschließlich diesen Intake um die beiden append-only L1-Speicher, ohne die persönlich abgenommene Lifecycle-Publikationslogik zu verändern. |
| [scripts/publishing/build_executive_whitepaper.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/publishing/build_executive_whitepaper.py) | Build editable executive whitepaper and readable Markdown from shared content. |
| [scripts/reconcile_documentation_after_merge.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/reconcile_documentation_after_merge.py) | Erstellt aus PR-Zusammenfassung, Diff-Pfaden, lokaler Markdown-Linkprüfung und Build-Ergebnis den nachvollziehbaren Dokumentationsentwurf und Auditbericht. |
| [scripts/record_collection_attempt.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/record_collection_attempt.py) | Persist a report-only failed or partial GitHub Actions collection attempt. |
| [scripts/record_evidence_agent_provenance.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/record_evidence_agent_provenance.py) | Record an explicit report-only agent-to-evidence provenance association. |
| [scripts/record_intake_event.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/record_intake_event.py) | Persist one report-only central intake operation event. |
| [scripts/render_governance_documents.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/render_governance_documents.py) | Render governance documents from repository-managed sources. |
| [scripts/run_consumer_lifecycle.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/run_consumer_lifecycle.py) | Prepare, verify or operate the bounded consumer lifecycle through reviewed PRs. |
| [scripts/run_demo.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/run_demo.py) | Run an end-to-end governance demo using local sample inputs. |
| [scripts/run_governance_lifecycle_action_demo.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/run_governance_lifecycle_action_demo.py) | Reproduce CLG-02 then append synthetic CLG-03 consent, progress and withdrawal. |
| [scripts/run_governance_lifecycle_closure_demo.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/run_governance_lifecycle_closure_demo.py) | Run an isolated synthetic FAIL/consent/remediation/PASS/closure/reopening pilot. |
| [scripts/run_governance_lifecycle_exception_demo.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/run_governance_lifecycle_exception_demo.py) | Exercise partial/overlapping coverage, recurrence, withdrawal, expiry and fresh consent. |
| [scripts/run_governance_lifecycle_synthetic_demo.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/run_governance_lifecycle_synthetic_demo.py) | Reproduce a bounded synthetic CLG-02 history; no live repository settings change. |
| [scripts/run_lifecycle_pilot_update.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/run_lifecycle_pilot_update.py) | Prepare a bounded pilot update from protected main; publication remains a separate PR step. |
| [scripts/serve_governance_workbench.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/serve_governance_workbench.py) | Authentifizierter lokaler Workbench-Server für private Kandidaten, registrierte Quellenprüfungen, Prüfnotizen und ZIP-Weitergabe. |
| [scripts/simulate_consumer_scale.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/simulate_consumer_scale.py) | Erzeugt ausschließlich in temporären Verzeichnissen 300-/1.500-Consumer-Szenarien und misst Index-, Portfolio- und Viewer-Projektionen, ohne offizielle Statusdaten zu verändern. |
| [scripts/validate_ci_artifact_bundle.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/validate_ci_artifact_bundle.py) | Validate platform-neutral CI artifact bundles before central intake. |
| [scripts/validate_document_consistency_review.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/validate_document_consistency_review.py) | Führt deterministische Strukturprüfungen ohne semantische Interpretation durch. |
| [scripts/validate_document_consistency_review_operations.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/validate_document_consistency_review_operations.py) | Validiert provider-neutrale Betriebsartefakte des Document Consistency Review. |
| [scripts/validate_document_consistency_semantic_review.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/validate_document_consistency_semantic_review.py) | Prüft nicht vertrauenswürdige semantische Review-Ausgaben gegen ein exaktes Quellenmanifest. |
| [scripts/validate_evidence_agent_provenance.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/validate_evidence_agent_provenance.py) | Validate explicit evidence-agent provenance records and subject digests. |
| [scripts/validate_governance_lifecycle_contracts.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/validate_governance_lifecycle_contracts.py) | Validate checked-in CLG-01 synthetic contracts only; never perform live intake. |
| [scripts/validate_governance_lifecycle_ledger.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/validate_governance_lifecycle_ledger.py) | Prüft synthetische und reale Pilotverläufe, unveränderte akzeptierte Historie sowie optional neue GitHub-Evidenz und persönliche Freigaben. |
| [scripts/validate_governance_repo.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/validate_governance_repo.py) | Validiert Modelle, Schemas, Herkunft, Beispiele, veröffentlichte Baselines, erzeugte Berichte und Repository-Konsistenz. |
| [scripts/validate_requirement_lifecycle.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/validate_requirement_lifecycle.py) | Validates the Authority Ledger, catalog, cases, fingerprints, coverage, and enforcement boundary. |
| [scripts/validate_runtime_governance.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/validate_runtime_governance.py) | Validate the SDD runtime governance addendum. |
| [scripts/verify_evidence_attestation.py](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/verify_evidence_attestation.py) | Verify one evidence attestation against the report-only pilot registry. |

## Shell-Einstiegspunkte

| Datei | Aufgabe |
|---|---|
| [scripts/bootstrap_source_document_intake_env.sh](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/bootstrap_source_document_intake_env.sh) | Installiert die hashgepinnten optionalen PDF-Abhängigkeiten in einer eigenen Intake-Umgebung. |
| [scripts/bootstrap_validation_env.sh](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/bootstrap_validation_env.sh) | Installiert die versionierte Python-/OPA-Prüfumgebung idempotent. |
| [scripts/start_governance_workbench.sh](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/start_governance_workbench.sh) | Startet die lokale Workbench und bereitet bei Bedarf die gesperrte Validierungsumgebung vor. |
| [scripts/validate_all.sh](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/validate_all.sh) | Führt die vollständige gepinnte Repository-Validierung einschließlich Regressionstests und Generatoren aus. |

## Weitere Skript- und Workbench-Dateien

| Datei | Aufgabe |
|---|---|
| [scripts/publishing/build_executive_presentation.mjs](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/publishing/build_executive_presentation.mjs) | Erzeugt die editierbare Executive-PowerPoint aus content.json in der Artefaktumgebung. |
| [scripts/publishing/build_repository_presentation.mjs](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/publishing/build_repository_presentation.mjs) | Erzeugt die editierbare Repository-Walkthrough-PowerPoint aus content.json in der Artefaktumgebung. |
| [scripts/templates/governance-lifecycle-viewer.html](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/templates/governance-lifecycle-viewer.html) | HTML-Vorlage für den generierten statischen Governance-Lifecycle-Szenarienviewer. |
| [scripts/workbench/app.js](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/workbench/app.js) | Geführte Dokumentaufnahme, Navigation und private Review-Entwürfe. |
| [scripts/workbench/index.html](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/workbench/index.html) | Lokale Workbench-Oberfläche; wird nicht als öffentlicher Viewer veröffentlicht. |
| [scripts/workbench/requirement-review.js](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/workbench/requirement-review.js) | Anforderungsauswahl mit Originalkontext, Prüfnotizen, Fortschritt und getrennter Historie. |
| [scripts/workbench/style.css](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/scripts/workbench/style.css) | Darstellung der lokalen Workbench und ihrer Review-Ansichten. |

## GitHub-Workflows

| Datei | Aufgabe |
|---|---|
| [.github/workflows/architecture-baseline-l1-v0.1.0.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/architecture-baseline-l1-v0.1.0.yml) | `workflow_call` |
| [.github/workflows/codeql.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/codeql.yml) | `workflow_dispatch`, `push`, `pull_request`, `schedule` |
| [.github/workflows/consumer-lifecycle-guard.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/consumer-lifecycle-guard.yml) | Erforderliche unabhängige Consumer-Prüfung von Historie, GitHub-Evidenz und persönlichen Freigaben. |
| [.github/workflows/consumer-lifecycle-update.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/consumer-lifecycle-update.yml) | Manueller Betrieb für den benannten Consumer nach eigener Betriebsabnahme; ausschließlich PR-Vorschläge. |
| [.github/workflows/dependency-review.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/dependency-review.yml) | `pull_request`, `workflow_dispatch` |
| [.github/workflows/devsecops-baseline-l1-v1.0.0.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/devsecops-baseline-l1-v1.0.0.yml) | `workflow_call` |
| [.github/workflows/devsecops-baseline-l1-v1.1.0.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/devsecops-baseline-l1-v1.1.0.yml) | `workflow_call` |
| [.github/workflows/devsecops-baseline-l1-v1.1.1.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/devsecops-baseline-l1-v1.1.1.yml) | `workflow_call` |
| [.github/workflows/devsecops-baseline-l1-v1.1.2.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/devsecops-baseline-l1-v1.1.2.yml) | `workflow_call` |
| [.github/workflows/devsecops-baseline-l1-v1.1.3.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/devsecops-baseline-l1-v1.1.3.yml) | `workflow_call` |
| [.github/workflows/devsecops-baseline-l1-v1.2.0.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/devsecops-baseline-l1-v1.2.0.yml) | Wiederverwendbares Workflow-Gate für den veröffentlichten DevSecOps-L1-Baseline-Stand v1.2.0. |
| [.github/workflows/devsecops-baseline-l1-v1.2.1.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/devsecops-baseline-l1-v1.2.1.yml) | Wiederverwendbares Workflow-Gate für den versionierten DevSecOps-L1-Baseline-Stand v1.2.1. |
| [.github/workflows/devsecops-baseline-reusable.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/devsecops-baseline-reusable.yml) | `workflow_call` |
| [.github/workflows/doc-as-code-preview.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/doc-as-code-preview.yml) | Workflow: Doc-as-Code Publication Preview |
| [.github/workflows/documentation-refresh.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/documentation-refresh.yml) | Reagiert auf gemergte Implementierungs-PRs, baut einen Dokumentationsvorschlag, prüft MkDocs und öffnet einen Draft-PR; schreibt nicht direkt nach `main`. |
| [.github/workflows/governance-ci.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/governance-ci.yml) | `workflow_dispatch`, `push`, `pull_request` |
| [.github/workflows/governance-operations.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/governance-operations.yml) | `schedule`, `workflow_dispatch`, `pull_request` |
| [.github/workflows/governance-repository-security.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/governance-repository-security.yml) | `pull_request`, `push`, `workflow_dispatch` |
| [.github/workflows/intake-architecture-result.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/intake-architecture-result.yml) | `workflow_dispatch`, `repository_dispatch` |
| [.github/workflows/intake-evidence-trust.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/intake-evidence-trust.yml) | `workflow_dispatch`, `repository_dispatch` |
| [.github/workflows/intake-governance-result.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/intake-governance-result.yml) | `workflow_dispatch`, `repository_dispatch` |
| [.github/workflows/lifecycle-pilot-update.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/lifecycle-pilot-update.yml) | `workflow_dispatch` |
| [.github/workflows/portfolio-status.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/portfolio-status.yml) | `schedule`, `workflow_dispatch` |
| [.github/workflows/publish-docs.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/publish-docs.yml) | `push`, `workflow_dispatch` |
| [.github/workflows/refresh-governance-repository-security.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/refresh-governance-repository-security.yml) | `schedule`, `workflow_dispatch` |
| [.github/workflows/repository-sbom.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/repository-sbom.yml) | Erzeugt das Repository-SBOM bei Main-Push, Wochenplan oder manuellem Start. |
| [.github/workflows/requirement-lifecycle.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/requirement-lifecycle.yml) | Workflow: Requirement Lifecycle |
| [.github/workflows/retry-collection-attempt.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/retry-collection-attempt.yml) | `workflow_dispatch` |
| [.github/workflows/source-document-intake.yml](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/.github/workflows/source-document-intake.yml) | Workflow: Source Document Intake |

## OPA-Module

| Datei | Aufgabe |
|---|---|
| [policies/opa/access_control.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/access_control.rego) | `devsecops.access_control` |
| [policies/opa/architecture_integration_readiness.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/architecture_integration_readiness.rego) | `architecture.integration_readiness` |
| [policies/opa/architecture_operation_readiness.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/architecture_operation_readiness.rego) | `architecture.operation_readiness` |
| [policies/opa/architecture_readiness.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/architecture_readiness.rego) | `architecture.readiness` |
| [policies/opa/architecture_release_readiness.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/architecture_release_readiness.rego) | `architecture.release_readiness` |
| [policies/opa/artifact_integrity.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/artifact_integrity.rego) | `devsecops.artifact_integrity` |
| [policies/opa/artifact_signing.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/artifact_signing.rego) | `devsecops.artifact_signing` |
| [policies/opa/branch_protection.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/branch_protection.rego) | `devsecops.branch_protection` |
| [policies/opa/dependency_source_control.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/dependency_source_control.rego) | `devsecops.dependency_source_control` |
| [policies/opa/devsecops_release_readiness.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/devsecops_release_readiness.rego) | `devsecops.release_readiness` |
| [policies/opa/iac_required.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/iac_required.rego) | `devsecops.iac` |
| [policies/opa/pipeline_security_gates.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/pipeline_security_gates.rego) | `devsecops.pipeline_security_gates` |
| [policies/opa/sbom_required.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/sbom_required.rego) | `devsecops.sbom` |
| [policies/opa/vulnerability_gate.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/vulnerability_gate.rego) | `devsecops.vulnerability_gate` |
| [policies/opa/waiver_validity.rego](https://github.com/joku-dev/devsecops-governance-framework/blob/ae423f34f75451b70b1ebffc71ea3683e4763c52/policies/opa/waiver_validity.rego) | `devsecops.waiver_validity` |

## Weitere Implementierungsbereiche

| Bereich | Rolle |
|---|---|
| `apps/governance-viewer/` | Öffentlicher, lesender Viewer; kein privater Intake-Speicher |
| `model/documents/` | Quellenregister und Herkunftsmetadaten |
| `model/requirements/` | Authority Ledger, Lifecycle Cases, kanonischer Katalog und Artifact Register |
| `model/controls/`, `model/platform/`, `model/traceability/` | Kontroll- und Plattformmodelle mit Zuordnungen |
| `architecture/` | Marker, Guardrails, Gates und Runtime-Level |
| `schemas/` | Validierungsverträge für Modelle, Evidenz und lokale Review-Entwürfe |
| `tests/` | Unit-, CLI-, HTTP- und Client-Regressionen einschließlich Agent Harness |
| `.agents/`, `.codex/` | Modellneutrale Rollen, Routing und Skills sowie Codex-Adapter |
| `adoption-package/`, `pipeline-baseline/` | Consumer-Vorlagen und Plattformadapter |
| `status/` | Übernommene Ergebnisse und append-only Historie |
| `generated/` | Generierte Berichte, Graphen und Viewer-Projektionen |
| `releases/` | Unveränderte versionierte Baseline-Pakete |

## Vollständigkeit bei der Pflege prüfen

```bash
git ls-files 'scripts/*.py' 'scripts/*.sh' 'scripts/*.mjs' 'scripts/*.js' 'scripts/*.html' 'scripts/*.css' '.github/workflows/*.yml' '.github/workflows/*.yaml' 'policies/opa/*.rego'
```

Zählungen und Links gelten für den angegebenen Commit. Neue Dateien erfordern
einen erneuten Dateimengenabgleich und eine Prüfung ihrer Aufgaben am Code.
