# AXIOM V2.1 functional coverage — candidate

**Candidate and unaccepted.** Mapping, retained files and test definitions are not functional acceptance, executed tests, Trust, source approval or official latest state.

The archived inventory SHA identifies its source capture. The observed archive HEAD is context only; inventory Git-file membership is explicitly unverified. Public V1 file identities remain independently anchored to the frozen V1 reference.

Historical hashes are reference facts, not a blanket change prohibition. Intentional current source bindings may be versioned while semantic qualification remains pending. Existing pilot and released-baseline protections still apply.

| Inventory | Subjects | Partial mapping | Pending mapping | Accepted |
| --- | ---: | ---: | ---: | ---: |
| areas | 22 | 22 | 0 | 0 |
| entrypoints | 135 | 127 | 8 | 0 |
| ci_workflows | 37 | 37 | 0 | 0 |
| operating_workflows | 16 | 16 | 0 | 0 |

Current source bindings checked: **172**. Historical byte/mode equality: **121**. Intentional changes with qualification pending: **51**.
The mappings reference **1220 distinct test definitions**. Execution and results require separate evidence.

A subject does not require a separate new CLI/API/pipeline. Retained operator/CI routes may already satisfy an effect; a missing new API route alone is not a missing capability.

## Source lineage

- V1 reference: `6b557fefe295b58272d2271326576ca3a3687197`
- Original inventory SHA-256: `0cdbce2d88f6756b57a9e8d04eac0918478b7ad2f1746e40d80075eeaf5d7128`
- Frozen public reference digest: `9c074f1474a6203bf45939c08e65099fd657bb6e143b1beea0003cba5517c102`

## Service and route mappings

- **SVC-source** — Format-neutral source import and candidate authority: `scripts/lib/axiom_runtime/sources.py:import_source`, `scripts/lib/axiom_runtime/application.py:RuntimeApplication.execute`, `scripts/lib/axiom_runtime/source_lifecycle.py:import_version`, `scripts/lib/axiom_runtime/source_jobs.py:execute`, `scripts/lib/axiom_runtime/sources.py:DocumentSourceAdapterV2.parse`, `scripts/lib/axiom_runtime/sources.py:document_source_adapter`, `scripts/lib/requirement_lifecycle.py:build_native_case`, `.github/workflows/workbench-ui.yml`, `scripts/serve_governance_workbench.py:main`, `scripts/start_governance_workbench.sh`, `scripts/workbench/app.js`
- **SVC-source-reports** — Source lineage/impact/intake and model report service (retained helpers; native orchestration open): `scripts/generate_source_lineage_report.py`, `scripts/generate_governance_change_impact_report.py`, `scripts/generate_source_document_requirement_delta.py`, `scripts/generate_source_document_process_status.py:build_report`, `scripts/lib/document_consistency_view.py:project_public`, `.github/workflows/source-document-intake.yml`
- **SVC-controls** — Shared source-bound DevSecOps assessment: `scripts/lib/axiom_runtime/assessments.py:assess`, `scripts/control_evaluation.py:evaluate_single_control`, `scripts/lib/axiom_runtime/domain_reports.py:render`, `scripts/lib/native_manual_domain_result.py:build_record`, `scripts/control_evaluation.py:evaluate_policies`, `scripts/control_evaluation.py:generate_control_evaluation_report`
- **SVC-architecture** — Shared source-bound architecture gate assessment: `scripts/lib/axiom_runtime/assessments.py:assess`, `scripts/generate_architecture_governance_report.py`, `scripts/lib/axiom_runtime/domain_reports.py:render`, `scripts/lib/native_manual_domain_result.py:build_record`
- **SVC-opa-validation** — Pinned OPA and governed repository validation: `scripts/install_validation_opa.py`, `scripts/bootstrap_validation_env.sh`, `scripts/validate_all.sh`, `scripts/lib/axiom_runtime/assessments.py:_opa_identity`
- **SVC-ci-evidence** — Independent CI adapters, bounded acquisition and common encrypted evidence: `scripts/lib/axiom_runtime/ci.py:CIRegistry`, `scripts/lib/axiom_runtime/ci_artifacts.py:verified_members`, `scripts/lib/axiom_runtime/evidence.py:EvidenceStore`, `scripts/lib/axiom_runtime/evidence_context.py`, `scripts/lib/axiom_runtime/archive_streaming.py:verify_archive`, `scripts/lib/axiom_runtime/ci_original_jobs.py:execute`, `scripts/lib/axiom_runtime/provider_fact_jobs.py:execute`
- **SVC-measured-typed** — Typed/measured evidence normalization into common acquisition/assessment: `scripts/lib/measured_l1.py`, `scripts/intake_measured_l1.py`, `scripts/intake_ha_container_trust.py`, `scripts/lib/axiom_runtime/evidence.py`, `scripts/lib/axiom_runtime/evidence_assurance.py:prepare_verification`, `scripts/lib/axiom_runtime/evidence_assurance.py:verify`, `scripts/lib/axiom_runtime/evidence_assurance_jobs.py:execute`, `scripts/lib/axiom_runtime/measured_assurance.py:prepare_measured`, `scripts/lib/axiom_runtime/measured_assurance.py:assess_measured`, `scripts/lib/axiom_runtime/measured_jobs.py:execute`, `scripts/lib/axiom_runtime/consolidated_assurance.py:prepare_consolidation`, `scripts/lib/axiom_runtime/consolidated_assurance.py:assess_consolidation`, `scripts/lib/axiom_runtime/consolidated_jobs.py:execute`, `scripts/lib/axiom_runtime/assurance_join_jobs.py:prepare`, `scripts/lib/axiom_runtime/assurance_join_jobs.py:execute`
- **SVC-history** — Encrypted durable runtime jobs/evidence, separate immutable receipts: `scripts/lib/axiom_runtime/jobs.py:RuntimeJobs`, `scripts/lib/axiom_runtime/evidence.py:EvidenceStore`, `scripts/lib/axiom_runtime/originals.py:OriginalStore`, `scripts/lib/axiom_runtime/original_jobs.py:execute`, `scripts/lib/axiom_runtime/original_custody.py:retain_stream`, `scripts/lib/axiom_runtime/jobs.py:RuntimeJobs.proposal_references`, `scripts/lib/axiom_runtime/native_result_intake.py:history`, `scripts/lib/portable_intake/candidate_index.py:project_native_manual_domain`, `scripts/lib/native_manual_domain_result.py:validate_record`, `scripts/lib/axiom_runtime/native_result_intake.py:read`, `scripts/lib/axiom_runtime/assurance_history_jobs.py:execute`, `scripts/lib/axiom_runtime/assurance_history.py:publish`, `scripts/lib/axiom_runtime/assurance_native_history.py:validate_captured_inventory`, `scripts/lib/native_manual_joined_result.py:build_record`
- **SVC-trust-replay** — Cryptographic evidence identity plus retained Trust/replay programs: `scripts/lib/axiom_runtime/crypto.py:CryptographySigner`, `scripts/lib/axiom_runtime/evidence.py:EvidenceStore`, `scripts/verify_evidence_attestation.py:main`, `scripts/generate_replay_triage_report.py`, `scripts/lib/axiom_runtime/producer_context.py:verify`, `scripts/lib/axiom_runtime/assurance_proofs.py:execute`, `scripts/lib/axiom_runtime/assurance_history.py:assess_replay`, `scripts/lib/axiom_runtime/assurance_join_jobs.py:execute`, `scripts/lib/evidence_attestation.py:assess_attestation`
- **SVC-results** — Native full reports, protected recorded candidate reader and retained scoped intake: `scripts/lib/axiom_runtime/application.py`, `scripts/intake_governance_result.py`, `scripts/generate_repository_results_index.py`, `scripts/generate_architecture_results_index.py`, `scripts/generate_typed_evidence_results_index.py`, `scripts/lib/axiom_runtime/native_reports.py:render`, `scripts/lib/axiom_runtime/native_report_jobs.py:prepare`, `scripts/lib/axiom_runtime/native_report_jobs.py:artifact`, `scripts/lib/axiom_runtime/domain_report_parents.py:load`, `scripts/lib/axiom_runtime/domain_reports.py:viewmodel`, `scripts/lib/axiom_runtime/native_result_reads.py:read`, `scripts/lib/native_result_view.py:validate`, `scripts/lib/axiom_runtime/proposal_references.py:project`, `scripts/lib/native_manual_result.py:build_record`, `scripts/lib/axiom_runtime/native_result_intake.py:execute`, `scripts/lib/axiom_runtime/native_result_intake.py:history`, `scripts/lib/portable_intake/candidate_index.py:project_native_manual`, `scripts/lib/native_manual_domain_result.py:build_record`, `scripts/lib/portable_intake/candidate_index.py:project_native_manual_domain`, `scripts/lib/axiom_runtime/native_joined_reports.py:render`, `scripts/lib/native_manual_joined_result.py:build_record`, `scripts/lib/architecture_evidence.py:architecture_summary`
- **SVC-collector** — Durable job failures plus retained collector/retry/health state: `scripts/lib/axiom_runtime/jobs.py`, `scripts/lib/portable_intake/controller.py`, `scripts/portable_consumer_intake.py`, `scripts/record_collection_attempt.py`, `scripts/lib/axiom_runtime/package_source_identity.py:VerifiedInstalledSourceContext.require_compatible`, `scripts/lib/collection_attempts.py:project_collection_attempt_lifecycle`, `scripts/lib/portable_intake/publisher.py:shadow_match`, `scripts/lib/portable_intake/controller.py:work`
- **SVC-scm-publication** — SCM proposal/approval adapter and controlled candidate publication: `scripts/lib/axiom_runtime/providers.py:ProviderRegistry`, `scripts/lib/axiom_runtime/application.py:RuntimeApplication.prepare_submission`, `scripts/lib/axiom_runtime/scm_sources.py:read_source`, `scripts/lib/axiom_runtime/native_report_jobs.py:execute`, `scripts/lib/axiom_runtime/native_report_jobs.py:validate_apply`, `scripts/lib/portable_intake/publisher.py:reconcile`
- **SVC-packaging** — Immutable signed native package and baseline consumption: `scripts/lib/axiom_runtime/packaging.py:build_package`, `scripts/package_axiom_runtime.py`, `infra/ansible/runtime.yml`, `scripts/lib/axiom_runtime/package_source_identity.py:VerifiedInstalledSourceContext.from_installed`, `infra/ansible/prepare.yml`, `scripts/lib/axiom_runtime/permissions.py:read_private_configuration`, `.github/workflows/axiom-full-qualification.yml`, `.github/workflows/axiom-runtime.yml`, `.github/workflows/vm-installation.yml`, `scripts/ci/axiom_test_plan.py`, `tests/native_linux/qualify.py`, `scripts/lib/axiom_runtime/packaging.py:verified_installed_members`, `.github/workflows/runtime-package.yml`, `scripts/package_governance_runtime.py:main`, `scripts/lib/runtime_package.py:admit`, `tests/integration/run_runtime_package.py:main`
- **SVC-operations** — Application lifetime lease, signed snapshots, gated queue recovery and explicit work-preserving package update admission: `scripts/lib/axiom_runtime/snapshots.py`, `scripts/lib/axiom_runtime/operator_backups.py`, `scripts/axiom_runtime.py`, `infra/ansible/runtime.yml`, `scripts/lib/axiom_runtime/streaming_snapshots.py:backup_runtime`, `scripts/lib/axiom_runtime/streaming_snapshots.py:restore_runtime`, `scripts/lib/axiom_runtime/original_operator.py:discard_stage`, `scripts/lib/axiom_runtime/snapshot_closure.py:validate_closure`, `scripts/lib/axiom_runtime/streaming_snapshots.py:backup_checkpoint`, `scripts/lib/axiom_runtime/streaming_snapshots.py:restore_checkpoint`, `scripts/lib/axiom_runtime/recovery.py:inventory`, `scripts/lib/axiom_runtime/recovery.py:resume`, `scripts/lib/axiom_runtime/recovery.py:discard_attempt`, `scripts/lib/axiom_runtime/originals.py:OriginalStore.read_verified`, `scripts/lib/axiom_runtime/native_report_jobs.py:validate_snapshot`, `scripts/lib/axiom_runtime/domain_report_parents.py:load`, `scripts/lib/axiom_runtime/native_result_intake.py:validate_snapshot`, `scripts/lib/package_update_work.py:project_request`, `scripts/lib/axiom_runtime/package_updates.py:operate`, `scripts/lib/axiom_runtime/package_updates.py:application_status`, `scripts/lib/axiom_runtime/package_updates.py:application_reprepare`, `scripts/lib/axiom_runtime/original_intake.py:restage_retained`, `scripts/lib/axiom_runtime/permissions.py:read_private_configuration`, `scripts/lib/axiom_runtime/assurance_proofs.py:migrate_history_state`, `.github/workflows/axiom-full-qualification.yml`, `.github/workflows/axiom-runtime.yml`, `.github/workflows/vm-installation.yml`, `scripts/ci/axiom_test_plan.py`, `scripts/lib/portable_intake/store.py:restore_legacy`, `scripts/lib/axiom_runtime/snapshots.py:RuntimeLease`, `scripts/lib/axiom_runtime/crypto.py:KeyRegistry`, `scripts/lib/portable_intake/controller.py:ReaderPool`
- **SVC-models-reports** — Retained model/report generation and source-bound model consumption: `model/controls/dscb-l1.yaml`, `architecture/arch-l1.yaml`, `scripts/generate_control_coverage_report.py`, `scripts/generate_document_control_matrix.py`, `scripts/generate_governance_graph.py`
- **SVC-security** — Retained self-security/SBOM/operations analysis and native access controls: `scripts/assess_governance_repository_security.py:main`, `scripts/export_repository_sbom.py:generate`, `.github/workflows/repository-sbom.yml`, `scripts/generate_operations_report.py`, `scripts/lib/axiom_runtime/permissions.py`, `scripts/check_public_artifact_hygiene.py:main`, `.github/workflows/dependency-review.yml`, `.github/workflows/governance-operations.yml`, `.github/workflows/codeql.yml`, `.github/workflows/governance-repository-security.yml`, `.github/workflows/refresh-governance-repository-security.yml`, `scripts/publish_self_security_refresh.py:publish`
- **SVC-review** — Model-neutral revision-bound review/routing/receipt services: `scripts/lib/agent_review.py`, `scripts/lib/agent_routing.py`, `scripts/lib/agent_receipts.py`, `scripts/run_agent_reviews.py`, `.agents/review-protocol.yaml`
- **SVC-requirements-dcr** — Retained requirement/DCR lifecycle and native current source-case decision support: `scripts/manage_requirement_lifecycle.py`, `scripts/validate_requirement_lifecycle.py`, `scripts/generate_document_consistency_review_manifest.py`, `scripts/lib/axiom_runtime/sources.py`, `scripts/lib/axiom_runtime/source_lifecycle.py:compare_sources`, `scripts/lib/axiom_runtime/source_lifecycle.py:record_source_review`, `scripts/lib/source_case_support.py:build`, `scripts/lib/axiom_runtime/source_case_context.py:GovernanceContextPort.load`, `scripts/lib/axiom_runtime/source_case_reads.py:read`, `services/control-center-api/axiom_control_center/runtime_api.py:create_runtime_api`, `apps/control-center/src/SourceCaseView.tsx`, `scripts/import_harmonized_requirements_workbook.py:main`, `scripts/lib/requirement_lifecycle.py:record_decision`, `scripts/lib/requirement_lifecycle.py:activate_case`, `scripts/manage_requirement_lifecycle.py:validate_case_source`, `scripts/lib/requirement_publication.py:Publication.commit`, `scripts/lib/requirement_publication.py:Publication.recover`, `scripts/manage_requirement_lifecycle.py:reanalyze_all`, `scripts/lib/requirement_owner.py:authority`, `scripts/lib/requirement_owner.py:payload`, `scripts/lib/requirement_owner.py:verify`, `scripts/lib/requirement_owner.py:verify_receipt`, `scripts/manage_requirement_lifecycle.py:prepare_decision`, `scripts/manage_requirement_lifecycle.py:prepare_activation`, `scripts/manage_requirement_lifecycle.py:prepare_completion`, `scripts/lib/requirement_artifacts.py:superseded_entries`, `scripts/lib/requirement_derivation.py:Derivation.prepare`, `scripts/lib/requirement_derivation.py:Derivation.apply`, `scripts/lib/requirement_derivation.py:authorization_errors`, `scripts/lib/requirement_derivation.py:verify_receipt`, `scripts/manage_requirement_lifecycle.py:policy_derivation`, `scripts/lib/requirement_lifecycle.py:structural_source_requirements`, `scripts/lib/requirement_lifecycle.py:validate_case_extraction`, `scripts/publish_document_consistency_projection.py:validate_decisions`, `.github/workflows/requirement-lifecycle.yml`, `scripts/package_axiom_runtime.py:main`, `scripts/manage_requirement_lifecycle.py:review_queue`
- **SVC-lifecycle** — Retained governed finding/decision/action/closure lifecycle: `scripts/lib/governance_lifecycle`, `scripts/run_consumer_lifecycle.py`, `scripts/intake_governance_lifecycle_action.py`, `scripts/run_lifecycle_pilot_update.py`, `scripts/intake_governance_lifecycle_observation.py:main`, `scripts/generate_governance_lifecycle_index.py:main`, `scripts/lib/governance_lifecycle/store.py:append_observation`, `scripts/lib/governance_lifecycle/store.py:append_action`, `scripts/lib/governance_lifecycle/store.py:append_closure`, `scripts/lib/governance_lifecycle/kernel.py:project`, `scripts/lib/governance_lifecycle/kernel.py:replay`, `scripts/validate_governance_lifecycle_ledger.py:validate_current`, `scripts/prepare_lifecycle_architecture_candidates.py:prepare_ha`, `scripts/prepare_lifecycle_architecture_candidates.py:main`, `scripts/prepare_lifecycle_devsecops_candidates.py:main`, `scripts/lib/governance_lifecycle/candidate_output.py:publish`, `scripts/lib/governance_lifecycle/architecture_candidates.py:adapt_architecture`, `scripts/lib/governance_lifecycle/devsecops_candidates.py:adapt_devsecops`, `scripts/generate_governance_lifecycle_exceptions.py:main`, `scripts/generate_governance_lifecycle_exceptions.py:generate`, `scripts/generate_governance_lifecycle_pilot.py:main`, `scripts/generate_governance_lifecycle_pilot.py:generate`, `scripts/run_governance_lifecycle_action_demo.py:main`, `scripts/run_governance_lifecycle_closure_demo.py:main`, `scripts/run_governance_lifecycle_exception_demo.py:main`, `scripts/run_governance_lifecycle_synthetic_demo.py:main`, `scripts/validate_governance_lifecycle_contracts.py:main`, `scripts/validate_governance_lifecycle_ledger.py:main`, `scripts/generate_governance_lifecycle_overview.py:projection_for_output`, `scripts/lib/governance_lifecycle/demo_paths.py:check_projection_paths`, `scripts/generate_governance_lifecycle_viewer.py:render_viewer`, `scripts/generate_governance_lifecycle_overview.py:main`, `scripts/generate_governance_lifecycle_viewer.py:main`, `scripts/axiom_lifecycle_review.py:main`, `scripts/lib/governance_lifecycle/review.py:preflight`, `scripts/lib/governance_lifecycle/review.py:advance`, `scripts/lib/governance_lifecycle/review.py:prepare`, `scripts/lib/governance_lifecycle/review.py:review`, `.github/workflows/consumer-lifecycle-guard.yml`, `.github/workflows/consumer-lifecycle-update.yml`, `.github/workflows/lifecycle-pilot-update.yml`, `scripts/publish_consumer_lifecycle.py:publish`, `scripts/publish_operational_update.py:publish`, `scripts/lib/governance_lifecycle/consumer_acceptance.py:verify_provider`, `scripts/lib/governance_lifecycle/consumer_acceptance.py:validate_publication`, `scripts/lib/governance_lifecycle/operating_acceptance.py:verify_provider`, `scripts/lib/governance_lifecycle/operating_acceptance.py:validate_publication`
- **SVC-viewer** — Retained viewer projection and installed protected Control Center consumer: `apps/control-center/src/RuntimeView.tsx`, `services/control-center-api/axiom_control_center/runtime_api.py`, `scripts/generate_status_viewer.py`, `services/control-center-api/axiom_control_center/runtime_api.py:create_runtime_api.report_artifact`, `scripts/lib/native_result_view.py:project_candidates`, `scripts/lib/viewer_app.py:project`, `apps/control-center/src/NativeResultView.tsx`, `apps/control-center/src/ProposalReferencesView.tsx`, `apps/control-center/src/NativeManualResultView.tsx`, `scripts/lib/portable_intake/candidate_index.py:project_native_manual_domain`, `services/control-center-api/axiom_control_center/runtime_api.py:create_runtime_api.native_manual_results`, `apps/control-center/src/native-manual-domain-result-types.ts`, `scripts/lib/document_consistency_view.py:build_redacted_snapshot`, `scripts/lib/axiom_runtime/document_review.py:project_installed`, `scripts/lib/collection_attempts.py:project_collection_attempt_lifecycle`, `scripts/lib/viewer_app.py:official_result`
- **SVC-readiness-capacity** — Retained readiness/onboarding/capacity decision aids: `scripts/generate_blocking_readiness.py`, `scripts/generate_portfolio_onboarding_status.py`, `scripts/simulate_consumer_scale.py:run_simulation`, `scripts/generate_multi_consumer_readiness.py`, `scripts/lib/readiness_projection.py:recorded_mode`, `scripts/lib/release_integrity.py:verify_release_integrity`, `.github/workflows/portable-capacity.yml`, `.github/workflows/portfolio-status.yml`, `tests/capacity/run_portable_intake.py:main`, `tests/capacity/summarize_portable_intake.py:audit`, `scripts/publish_operational_update.py:main`, `scripts/check_repo_governance_integration.py:main`, `scripts/check_repository_onboarding_readiness.py:assess_repository`, `scripts/generate_blocking_mode_alignment.py:assess`
- **SVC-documentation** — Documentation proposals, retained review and verified publication handoff: `scripts/lib/documentation_reconciliation.py:prepare_proposal`, `scripts/reconcile_documentation_after_merge.py`, `docs/operations/planning/axiom-v2.1-goal-and-status.md`, `doc-as-code/scripts/stage_publication.py:verify_exports`, `doc-as-code/scripts/stage_publication.py:stage_site`, `.github/workflows/doc-as-code-preview.yml`, `.github/workflows/publish-docs.yml`, `scripts/publish_documentation_refresh.py:publish`
- **SVC-authoring-communication** — Local demo scenarios and retained development authoring tools: `scripts/render_governance_documents.py`, `scripts/publishing/build_executive_whitepaper.py`, `scripts/publishing/build_executive_presentation.mjs`, `scripts/lib/demo_scenarios.py:scenario_summary`, `scripts/run_demo.py`

## Areas

| Subject | Original item | Service mapping | State | Test definitions (+/−) | Open questions |
| --- | --- | --- | --- | --- | --- |
| `FP-01` | `Governance-Quellen verwalten` | SVC-source, SVC-requirements-dcr | partial | 24/31 | GAP-source, GAP-requirements-dcr |
| `FP-02` | `Änderungen an Vorgaben vorbereiten` | SVC-requirements-dcr, SVC-source-reports | partial | 32/67 | GAP-requirements-dcr, GAP-source-reports |
| `FP-03` | `Herkunft und Zusammenhänge nachweisen` | SVC-source-reports, SVC-models-reports | partial | 4/3 | GAP-source-reports, GAP-models-reports |
| `FP-04` | `DevSecOps-Kontrollen modellieren` | SVC-models-reports, SVC-controls | partial | 16/28 | GAP-models-reports, GAP-controls |
| `FP-05` | `DevSecOps-Kontrollen auswerten` | SVC-controls, SVC-measured-typed | partial | 27/30 | GAP-controls, GAP-measured-typed |
| `FP-06` | `OPA-Prüfregeln ausführen` | SVC-opa-validation | partial | 3/3 | GAP-opa-validation |
| `FP-07` | `Architektur-Governance modellieren` | SVC-models-reports, SVC-architecture | partial | 9/13 | GAP-models-reports, GAP-architecture |
| `FP-08` | `Architektur-Bereitschaft bewerten` | SVC-architecture | partial | 4/2 | GAP-architecture |
| `FP-09` | `Nachweise sammeln und vereinheitlichen` | SVC-ci-evidence, SVC-measured-typed | partial | 29/43 | GAP-ci-evidence, GAP-measured-typed |
| `FP-10` | `Baselines veröffentlichen und konsumieren` | SVC-packaging | partial | 2/3 | GAP-packaging |
| `FP-11` | `Ergebnisse zentral aufnehmen` | SVC-results, SVC-measured-typed | partial | 79/106 | GAP-results, GAP-measured-typed |
| `FP-12` | `Ergebnisgeschichte schützen` | SVC-history, SVC-trust-replay | partial | 75/117 | GAP-history, GAP-trust-replay |
| `FP-13` | `Vertrauen in Nachweise bewerten` | SVC-trust-replay, SVC-ci-evidence | partial | 50/58 | GAP-trust-replay, GAP-ci-evidence |
| `FP-14` | `Replay und Attestierungen untersuchen` | SVC-trust-replay | partial | 73/84 | GAP-trust-replay |
| `FP-15` | `Sammlungsfehler behandeln` | SVC-collector | partial | 2/3 | GAP-collector |
| `FP-16` | `Operative Änderungen über PRs veröffentlichen` | SVC-scm-publication | partial | 6/14 | GAP-scm-publication |
| `FP-17` | `Status anzeigen und untersuchen` | SVC-viewer, SVC-results | partial | 35/71 | GAP-viewer, GAP-results |
| `FP-18` | `Einführung und Betriebsreife bewerten` | SVC-readiness-capacity | partial | 4/4 | GAP-readiness-capacity |
| `FP-19` | `Betrieb und eigene Sicherheit überwachen` | SVC-operations, SVC-security | partial | 26/35 | GAP-operations, GAP-security |
| `FP-20` | `Reviews, Validierung und Kommunikation unterstützen` | SVC-review, SVC-opa-validation, SVC-authoring-communication | partial | 5/9 | GAP-review, GAP-opa-validation, GAP-authoring-communication |
| `FP-21` | `Findings, Entscheidungen und Maßnahmen im Lifecycle verfolgen` | SVC-lifecycle | partial | 6/6 | GAP-lifecycle |
| `FP-22` | `Dokumentation nach Implementierungs-Merges abgleichen` | SVC-documentation | partial | 4/3 | GAP-documentation |

## Entrypoints

| Subject | Original item | Service mapping | State | Test definitions (+/−) | Open questions |
| --- | --- | --- | --- | --- | --- |
| `EP-001` | `scripts/adapt_document_consistency_provider_response.py` | SVC-requirements-dcr | partial | 3/3 | GAP-requirements-dcr |
| `EP-002` | `scripts/assess_governance_repository_security.py` | SVC-security | partial | 3/4 | GAP-security |
| `EP-003` | `scripts/bootstrap_source_document_intake_env.sh` | SVC-source-reports | partial | 1/1 | GAP-source-reports |
| `EP-004` | `scripts/bootstrap_validation_env.sh` | SVC-opa-validation | partial | 1/1 | GAP-opa-validation |
| `EP-005` | `scripts/check_lifecycle_personal_channel.py` | SVC-lifecycle | pending | 1/1 | GAP-lifecycle |
| `EP-006` | `scripts/check_public_artifact_hygiene.py` | SVC-security | partial | 1/2 | GAP-security |
| `EP-007` | `scripts/check_repo_governance_integration.py` | SVC-readiness-capacity | partial | 1/2 | GAP-readiness-capacity |
| `EP-008` | `scripts/check_repository_onboarding_readiness.py` | SVC-readiness-capacity | partial | 1/5 | GAP-readiness-capacity |
| `EP-009` | `scripts/collect_architecture_release_input.py` | SVC-ci-evidence | partial | 6/19 | GAP-ci-evidence |
| `EP-010` | `scripts/collect_devsecops_release_input.py` | SVC-ci-evidence | partial | 6/19 | GAP-ci-evidence |
| `EP-011` | `scripts/collect_vulnerability_scan_evidence.py` | SVC-ci-evidence | partial | 6/19 | GAP-ci-evidence |
| `EP-012` | `scripts/consumer_intake.py` | SVC-collector | partial | 2/3 | GAP-collector |
| `EP-013` | `scripts/control_evaluation.py` | SVC-controls | partial | 10/21 | GAP-controls |
| `EP-014` | `scripts/deploy_vm.py` | SVC-operations | partial | 4/21 | GAP-operations |
| `EP-015` | `scripts/deploy_vm.sh` | SVC-operations | partial | 4/21 | GAP-operations |
| `EP-016` | `scripts/dispatch_governance_agents.py` | SVC-review | partial | 1/1 | GAP-review |
| `EP-017` | `scripts/evaluate_agent_reviews.py` | SVC-review | partial | 1/1 | GAP-review |
| `EP-018` | `scripts/evaluate_document_consistency_semantic_report.py` | SVC-requirements-dcr | partial | 3/3 | GAP-requirements-dcr |
| `EP-019` | `scripts/export_repository_sbom.py` | SVC-security | partial | 1/2 | GAP-security |
| `EP-020` | `scripts/generate_agent_usage_snapshot.py` | SVC-review | partial | 1/1 | GAP-review |
| `EP-021` | `scripts/generate_architecture_governance_report.py` | SVC-architecture | partial | 5/10 | GAP-architecture |
| `EP-022` | `scripts/generate_architecture_results_index.py` | SVC-results | partial | 3/23 | GAP-results |
| `EP-023` | `scripts/generate_architecture_source_replacement_assessment.py` | SVC-source-reports | partial | 1/1 | GAP-source-reports |
| `EP-024` | `scripts/generate_architecture_traceability_csv.py` | SVC-models-reports | partial | 1/1 | GAP-models-reports |
| `EP-025` | `scripts/generate_automation_report.py` | SVC-models-reports | partial | 4/5 | GAP-models-reports |
| `EP-026` | `scripts/generate_blocking_mode_alignment.py` | SVC-readiness-capacity | partial | 2/5 | GAP-readiness-capacity |
| `EP-027` | `scripts/generate_blocking_readiness.py` | SVC-readiness-capacity | partial | 4/9 | GAP-readiness-capacity |
| `EP-028` | `scripts/generate_control_coverage_report.py` | SVC-models-reports | partial | 2/2 | GAP-models-reports |
| `EP-029` | `scripts/generate_control_evaluation_report.py` | SVC-controls | partial | 3/3 | GAP-controls |
| `EP-030` | `scripts/generate_devsecops_governance_report.py` | SVC-controls | partial | 2/2 | GAP-controls |
| `EP-031` | `scripts/generate_document_consistency_review_manifest.py` | SVC-requirements-dcr | partial | 3/3 | GAP-requirements-dcr |
| `EP-032` | `scripts/generate_document_consistency_review_model.py` | SVC-requirements-dcr | partial | 5/5 | GAP-requirements-dcr |
| `EP-033` | `scripts/generate_document_control_matrix.py` | SVC-models-reports | partial | 1/1 | GAP-models-reports |
| `EP-034` | `scripts/generate_end_to_end_governance_report.py` | SVC-controls | partial | 5/8 | GAP-controls |
| `EP-035` | `scripts/generate_evidence_agent_provenance_index.py` | SVC-review | partial | 1/1 | GAP-review |
| `EP-036` | `scripts/generate_governance_change_impact_report.py` | SVC-source-reports | partial | 1/1 | GAP-source-reports |
| `EP-037` | `scripts/generate_governance_compliance_result.py` | SVC-controls | partial | 6/11 | GAP-controls |
| `EP-038` | `scripts/generate_governance_graph.py` | SVC-models-reports | partial | 1/1 | GAP-models-reports |
| `EP-039` | `scripts/generate_governance_lifecycle_exceptions.py` | SVC-lifecycle | partial | 1/1 | GAP-lifecycle |
| `EP-040` | `scripts/generate_governance_lifecycle_index.py` | SVC-lifecycle | partial | 2/1 | GAP-lifecycle |
| `EP-041` | `scripts/generate_governance_lifecycle_overview.py` | SVC-lifecycle | partial | 6/9 | GAP-lifecycle |
| `EP-042` | `scripts/generate_governance_lifecycle_pilot.py` | SVC-lifecycle | partial | 1/1 | GAP-lifecycle |
| `EP-043` | `scripts/generate_governance_lifecycle_viewer.py` | SVC-lifecycle | partial | 3/8 | GAP-lifecycle |
| `EP-044` | `scripts/generate_governance_traceability_csv.py` | SVC-models-reports | partial | 1/1 | GAP-models-reports |
| `EP-045` | `scripts/generate_harmonized_requirements_maturity_report.py` | SVC-models-reports | partial | 1/1 | GAP-models-reports |
| `EP-046` | `scripts/generate_implemented_requirement_migration.py` | SVC-requirements-dcr | partial | 4/4 | GAP-requirements-dcr |
| `EP-047` | `scripts/generate_intake_health.py` | SVC-collector | partial | 3/4 | GAP-collector |
| `EP-048` | `scripts/generate_lifecycle_pilot_actions.py` | SVC-lifecycle | pending | 1/1 | GAP-lifecycle |
| `EP-049` | `scripts/generate_lifecycle_pilot_validation.py` | SVC-lifecycle | pending | 1/1 | GAP-lifecycle |
| `EP-050` | `scripts/generate_multi_consumer_readiness.py` | SVC-readiness-capacity | partial | 3/5 | GAP-readiness-capacity |
| `EP-051` | `scripts/generate_open_gap_report.py` | SVC-models-reports | partial | 2/2 | GAP-models-reports |
| `EP-052` | `scripts/generate_operations_report.py` | SVC-security | partial | 2/3 | GAP-security |
| `EP-053` | `scripts/generate_personal_channel_evidence.py` | SVC-lifecycle | pending | 1/1 | GAP-lifecycle |
| `EP-054` | `scripts/generate_personal_channel_probe.py` | SVC-lifecycle | pending | 1/1 | GAP-lifecycle |
| `EP-055` | `scripts/generate_pipeline_baseline_report.py` | SVC-models-reports | partial | 1/1 | GAP-models-reports |
| `EP-056` | `scripts/generate_pipeline_evidence.py` | SVC-ci-evidence | partial | 6/19 | GAP-ci-evidence |
| `EP-057` | `scripts/generate_platform_context.py` | SVC-ci-evidence | partial | 6/19 | GAP-ci-evidence |
| `EP-058` | `scripts/generate_portable_candidate_index.py` | SVC-results | partial | 3/23 | GAP-results |
| `EP-059` | `scripts/generate_portfolio_onboarding_status.py` | SVC-readiness-capacity | partial | 2/4 | GAP-readiness-capacity |
| `EP-060` | `scripts/generate_pra_requirement_platform_review.py` | SVC-requirements-dcr | partial | 5/5 | GAP-requirements-dcr |
| `EP-061` | `scripts/generate_replay_triage_report.py` | SVC-trust-replay | partial | 1/2 | GAP-trust-replay |
| `EP-062` | `scripts/generate_repository_results_index.py` | SVC-results | partial | 3/23 | GAP-results |
| `EP-063` | `scripts/generate_source_document_intake_review_briefs.py` | SVC-source-reports | partial | 1/1 | GAP-source-reports |
| `EP-064` | `scripts/generate_source_document_intake_status.py` | SVC-source-reports | partial | 1/1 | GAP-source-reports |
| `EP-065` | `scripts/generate_source_document_process_status.py` | SVC-source-reports | partial | 3/7 | GAP-source-reports |
| `EP-066` | `scripts/generate_source_document_requirement_delta.py` | SVC-source-reports | partial | 1/1 | GAP-source-reports |
| `EP-067` | `scripts/generate_source_lineage_report.py` | SVC-source-reports | partial | 1/1 | GAP-source-reports |
| `EP-068` | `scripts/generate_status_viewer.py` | SVC-viewer | partial | 12/19 | GAP-viewer |
| `EP-069` | `scripts/generate_traceability_csv.py` | SVC-models-reports | partial | 1/1 | GAP-models-reports |
| `EP-070` | `scripts/generate_typed_evidence_results_index.py` | SVC-results | partial | 2/22 | GAP-results |
| `EP-071` | `scripts/governance_runtime.py` | SVC-ci-evidence | partial | 6/19 | GAP-ci-evidence |
| `EP-072` | `scripts/import_harmonized_requirements_workbook.py` | SVC-requirements-dcr | partial | 4/4 | GAP-requirements-dcr |
| `EP-073` | `scripts/install_validation_opa.py` | SVC-opa-validation | partial | 1/1 | GAP-opa-validation |
| `EP-074` | `scripts/intake_architecture_github_actions_run.py` | SVC-results | partial | 4/26 | GAP-results |
| `EP-075` | `scripts/intake_ci_artifact_bundle.py` | SVC-results | partial | 4/25 | GAP-results |
| `EP-076` | `scripts/intake_evidence_trust_github_actions_run.py` | SVC-measured-typed | partial | 17/23 | GAP-measured-typed |
| `EP-077` | `scripts/intake_github_actions_run.py` | SVC-results | partial | 2/22 | GAP-results |
| `EP-078` | `scripts/intake_governance_lifecycle_action.py` | SVC-lifecycle | partial | 2/2 | GAP-lifecycle |
| `EP-079` | `scripts/intake_governance_lifecycle_observation.py` | SVC-lifecycle | partial | 2/2 | GAP-lifecycle |
| `EP-080` | `scripts/intake_governance_result.py` | SVC-results | partial | 2/22 | GAP-results |
| `EP-081` | `scripts/intake_ha_container_trust.py` | SVC-measured-typed | partial | 18/25 | GAP-measured-typed |
| `EP-082` | `scripts/intake_lifecycle_pilot_action.py` | SVC-lifecycle | partial | 1/2 | GAP-lifecycle |
| `EP-083` | `scripts/intake_lifecycle_pilot_run.py` | SVC-lifecycle | partial | 2/2 | GAP-lifecycle |
| `EP-084` | `scripts/intake_measured_l1.py` | SVC-measured-typed | partial | 18/25 | GAP-measured-typed |
| `EP-085` | `scripts/intake_measured_security.py` | SVC-measured-typed | partial | 17/23 | GAP-measured-typed |
| `EP-086` | `scripts/intake_portable_evidence.py` | SVC-ci-evidence | partial | 6/19 | GAP-ci-evidence |
| `EP-087` | `scripts/intake_staging_deployment_evidence.py` | SVC-measured-typed | partial | 17/23 | GAP-measured-typed |
| `EP-088` | `scripts/manage_requirement_lifecycle.py` | SVC-requirements-dcr | partial | 34/62 | GAP-requirements-dcr |
| `EP-089` | `scripts/observe_provider_assurance.py` | SVC-trust-replay | partial | 1/2 | GAP-trust-replay |
| `EP-090` | `scripts/package_governance_runtime.py` | SVC-packaging | partial | 2/3 | GAP-packaging |
| `EP-091` | `scripts/portable_consumer_intake.py` | SVC-collector | partial | 2/3 | GAP-collector |
| `EP-092` | `scripts/preflight_lifecycle_live_evidence.py` | SVC-lifecycle | partial | 1/2 | GAP-lifecycle |
| `EP-093` | `scripts/prepare_collection_attempt_retry.py` | SVC-collector | partial | 2/3 | GAP-collector |
| `EP-094` | `scripts/prepare_document_consistency_semantic_catalog_run.py` | SVC-requirements-dcr | partial | 5/4 | GAP-requirements-dcr |
| `EP-095` | `scripts/prepare_lifecycle_architecture_candidates.py` | SVC-lifecycle | partial | 5/14 | GAP-lifecycle |
| `EP-096` | `scripts/prepare_lifecycle_devsecops_candidates.py` | SVC-lifecycle | partial | 3/5 | GAP-lifecycle |
| `EP-097` | `scripts/prepare_lifecycle_pilot_action.py` | SVC-lifecycle | partial | 6/8 | GAP-lifecycle |
| `EP-098` | `scripts/publish_consumer_lifecycle.py` | SVC-scm-publication | partial | 4/5 | GAP-scm-publication |
| `EP-099` | `scripts/publish_document_consistency_projection.py` | SVC-requirements-dcr, SVC-viewer | partial | 5/8 | GAP-requirements-dcr, GAP-viewer |
| `EP-100` | `scripts/publish_operational_update.py` | SVC-scm-publication | partial | 4/5 | GAP-scm-publication |
| `EP-101` | `scripts/publish_self_security_refresh.py` | SVC-scm-publication | partial | 4/5 | GAP-scm-publication |
| `EP-102` | `scripts/publish_typed_evidence_assurance_update.py` | SVC-scm-publication | partial | 4/5 | GAP-scm-publication |
| `EP-103` | `scripts/publishing/build_executive_presentation.mjs` | SVC-authoring-communication | pending | 0/0 | GAP-authoring-communication |
| `EP-104` | `scripts/publishing/build_executive_whitepaper.py` | SVC-authoring-communication | pending | 0/0 | GAP-authoring-communication |
| `EP-105` | `scripts/publishing/build_repository_presentation.mjs` | SVC-authoring-communication | pending | 0/0 | GAP-authoring-communication |
| `EP-106` | `scripts/reconcile_documentation_after_merge.py` | SVC-documentation | partial | 4/3 | GAP-documentation |
| `EP-107` | `scripts/record_agent_review.py` | SVC-review | partial | 1/1 | GAP-review |
| `EP-108` | `scripts/record_collection_attempt.py` | SVC-collector | partial | 2/3 | GAP-collector |
| `EP-109` | `scripts/record_evidence_agent_provenance.py` | SVC-review | partial | 1/1 | GAP-review |
| `EP-110` | `scripts/record_intake_event.py` | SVC-collector | partial | 2/3 | GAP-collector |
| `EP-111` | `scripts/render_governance_documents.py` | SVC-authoring-communication | partial | 3/7 | GAP-authoring-communication |
| `EP-112` | `scripts/report_agent_review_status.py` | SVC-review | partial | 1/1 | GAP-review |
| `EP-113` | `scripts/run_agent_reviews.py` | SVC-review | partial | 1/1 | GAP-review |
| `EP-114` | `scripts/run_consumer_lifecycle.py` | SVC-lifecycle | partial | 2/1 | GAP-lifecycle |
| `EP-115` | `scripts/run_demo.py` | SVC-authoring-communication, SVC-controls | partial | 1/4 | GAP-authoring-communication |
| `EP-116` | `scripts/run_governance_lifecycle_action_demo.py` | SVC-lifecycle | partial | 3/3 | GAP-lifecycle |
| `EP-117` | `scripts/run_governance_lifecycle_closure_demo.py` | SVC-lifecycle | partial | 2/3 | GAP-lifecycle |
| `EP-118` | `scripts/run_governance_lifecycle_exception_demo.py` | SVC-lifecycle | partial | 2/2 | GAP-lifecycle |
| `EP-119` | `scripts/run_governance_lifecycle_synthetic_demo.py` | SVC-lifecycle | partial | 3/3 | GAP-lifecycle |
| `EP-120` | `scripts/run_lifecycle_pilot_update.py` | SVC-lifecycle | partial | 1/2 | GAP-lifecycle |
| `EP-121` | `scripts/serve_governance_workbench.py` | SVC-source | partial | 4/4 | GAP-source |
| `EP-122` | `scripts/simulate_consumer_scale.py` | SVC-readiness-capacity | partial | 3/1 | GAP-readiness-capacity |
| `EP-123` | `scripts/start_governance_workbench.sh` | SVC-source | partial | 1/1 | GAP-source |
| `EP-124` | `scripts/validate_all.sh` | SVC-opa-validation | partial | 1/1 | GAP-opa-validation |
| `EP-125` | `scripts/validate_ci_artifact_bundle.py` | SVC-results | partial | 3/25 | GAP-results |
| `EP-126` | `scripts/validate_document_consistency_review.py` | SVC-requirements-dcr | partial | 5/5 | GAP-requirements-dcr |
| `EP-127` | `scripts/validate_document_consistency_review_operations.py` | SVC-requirements-dcr | partial | 5/4 | GAP-requirements-dcr |
| `EP-128` | `scripts/validate_document_consistency_semantic_review.py` | SVC-requirements-dcr | partial | 3/3 | GAP-requirements-dcr |
| `EP-129` | `scripts/validate_evidence_agent_provenance.py` | SVC-review | partial | 1/1 | GAP-review |
| `EP-130` | `scripts/validate_governance_lifecycle_contracts.py` | SVC-lifecycle | partial | 2/2 | GAP-lifecycle |
| `EP-131` | `scripts/validate_governance_lifecycle_ledger.py` | SVC-lifecycle | partial | 3/5 | GAP-lifecycle |
| `EP-132` | `scripts/validate_governance_repo.py` | SVC-opa-validation | partial | 2/3 | GAP-opa-validation |
| `EP-133` | `scripts/validate_requirement_lifecycle.py` | SVC-requirements-dcr | partial | 24/42 | GAP-requirements-dcr |
| `EP-134` | `scripts/validate_runtime_governance.py` | SVC-opa-validation | partial | 1/1 | GAP-opa-validation |
| `EP-135` | `scripts/verify_evidence_attestation.py` | SVC-trust-replay | partial | 3/8 | GAP-trust-replay |

## Ci Workflows

| Subject | Original item | Service mapping | State | Test definitions (+/−) | Open questions |
| --- | --- | --- | --- | --- | --- |
| `CI-001` | `.github/workflows/agent-review-status.yml` | SVC-review | partial | 1/1 | GAP-review |
| `CI-002` | `.github/workflows/architecture-baseline-l1-v0.1.0.yml` | SVC-architecture | partial | 1/1 | GAP-architecture |
| `CI-003` | `.github/workflows/codeql.yml` | SVC-security | partial | 2/1 | GAP-security |
| `CI-004` | `.github/workflows/consumer-lifecycle-guard.yml` | SVC-lifecycle | partial | 3/3 | GAP-lifecycle |
| `CI-005` | `.github/workflows/consumer-lifecycle-update.yml` | SVC-lifecycle | partial | 5/5 | GAP-lifecycle |
| `CI-006` | `.github/workflows/dependency-review.yml` | SVC-security | partial | 3/1 | GAP-security |
| `CI-007` | `.github/workflows/devsecops-baseline-l1-v1.0.0.yml` | SVC-controls | partial | 2/2 | GAP-controls |
| `CI-008` | `.github/workflows/devsecops-baseline-l1-v1.1.0.yml` | SVC-controls | partial | 2/2 | GAP-controls |
| `CI-009` | `.github/workflows/devsecops-baseline-l1-v1.1.1.yml` | SVC-controls | partial | 2/2 | GAP-controls |
| `CI-010` | `.github/workflows/devsecops-baseline-l1-v1.1.2.yml` | SVC-controls | partial | 2/2 | GAP-controls |
| `CI-011` | `.github/workflows/devsecops-baseline-l1-v1.1.3.yml` | SVC-controls | partial | 2/2 | GAP-controls |
| `CI-012` | `.github/workflows/devsecops-baseline-l1-v1.2.0.yml` | SVC-controls | partial | 2/2 | GAP-controls |
| `CI-013` | `.github/workflows/devsecops-baseline-l1-v1.2.1.yml` | SVC-controls | partial | 2/2 | GAP-controls |
| `CI-014` | `.github/workflows/devsecops-baseline-reusable.yml` | SVC-controls | partial | 2/2 | GAP-controls |
| `CI-015` | `.github/workflows/devsecops-portable-v1.yml` | SVC-controls | partial | 2/2 | GAP-controls |
| `CI-016` | `.github/workflows/doc-as-code-preview.yml` | SVC-documentation | partial | 2/4 | GAP-documentation |
| `CI-017` | `.github/workflows/documentation-refresh.yml` | SVC-documentation | partial | 6/9 | GAP-documentation |
| `CI-018` | `.github/workflows/governance-ci-v2.yml` | SVC-opa-validation | partial | 1/1 | GAP-opa-validation |
| `CI-019` | `.github/workflows/governance-ci.yml` | SVC-opa-validation | partial | 1/1 | GAP-opa-validation |
| `CI-020` | `.github/workflows/governance-operations.yml` | SVC-security | partial | 2/2 | GAP-security |
| `CI-021` | `.github/workflows/governance-repository-security.yml` | SVC-security | partial | 2/2 | GAP-security |
| `CI-022` | `.github/workflows/intake-architecture-result.yml` | SVC-results | partial | 2/22 | GAP-results |
| `CI-023` | `.github/workflows/intake-evidence-trust.yml` | SVC-measured-typed | partial | 17/23 | GAP-measured-typed |
| `CI-024` | `.github/workflows/intake-governance-result.yml` | SVC-results | partial | 2/22 | GAP-results |
| `CI-025` | `.github/workflows/lifecycle-pilot-update.yml` | SVC-lifecycle | partial | 4/5 | GAP-lifecycle |
| `CI-026` | `.github/workflows/portable-capacity.yml` | SVC-readiness-capacity | partial | 1/16 | GAP-readiness-capacity |
| `CI-027` | `.github/workflows/portfolio-status.yml` | SVC-readiness-capacity | partial | 5/7 | GAP-readiness-capacity |
| `CI-028` | `.github/workflows/publish-docs.yml` | SVC-documentation | partial | 2/4 | GAP-documentation |
| `CI-029` | `.github/workflows/refresh-governance-repository-security.yml` | SVC-security | partial | 8/4 | GAP-security |
| `CI-030` | `.github/workflows/repository-sbom.yml` | SVC-security | partial | 1/1 | GAP-security |
| `CI-031` | `.github/workflows/requirement-lifecycle.yml` | SVC-requirements-dcr, SVC-source | partial | 4/5 | GAP-requirements-dcr, GAP-source |
| `CI-032` | `.github/workflows/retry-collection-attempt.yml` | SVC-collector | partial | 2/3 | GAP-collector |
| `CI-033` | `.github/workflows/runtime-package.yml` | SVC-packaging | partial | 2/9 | GAP-packaging |
| `CI-034` | `.github/workflows/source-document-intake.yml` | SVC-source, SVC-source-reports | partial | 4/8 | GAP-source |
| `CI-035` | `.github/workflows/viewer-ui.yml` | SVC-viewer | partial | 2/2 | GAP-viewer |
| `CI-036` | `.github/workflows/vm-installation.yml` | SVC-packaging | partial | 32/33 | GAP-packaging |
| `CI-037` | `.github/workflows/workbench-ui.yml` | SVC-source | partial | 3/2 | GAP-source |

## Operating Workflows

| Subject | Original item | Service mapping | State | Test definitions (+/−) | Open questions |
| --- | --- | --- | --- | --- | --- |
| `OP-install` | `install` | SVC-packaging | partial | 15/19 | GAP-packaging |
| `OP-repeat-install` | `repeat-install` | SVC-packaging | partial | 1/1 | GAP-packaging |
| `OP-start-stop-restart` | `start-stop-restart` | SVC-operations | partial | 17/31 | GAP-operations |
| `OP-paused-shadow-collect` | `paused-shadow-collect` | SVC-collector | partial | 5/4 | GAP-collector |
| `OP-publication-reconcile` | `publication-reconcile` | SVC-scm-publication | partial | 8/13 | GAP-scm-publication |
| `OP-update` | `update` | SVC-operations | partial | 46/96 | GAP-operations |
| `OP-failed-activation-recover` | `failed-activation-recover` | SVC-operations | partial | 4/3 | GAP-operations |
| `OP-backup-verify` | `backup-verify` | SVC-operations | partial | 41/61 | GAP-operations |
| `OP-restore-inactive` | `restore-inactive` | SVC-operations | partial | 41/53 | GAP-operations |
| `OP-compatible-state-cutover` | `compatible-state-cutover` | SVC-operations | partial | 29/45 | GAP-operations |
| `OP-credential-isolation-rotation` | `credential-isolation-rotation` | SVC-operations | partial | 16/35 | GAP-operations |
| `OP-rollback` | `rollback` | SVC-operations | partial | 2/4 | GAP-operations |
| `OP-source-authoring-review` | `source-authoring-review` | SVC-requirements-dcr | partial | 33/67 | GAP-requirements-dcr |
| `OP-release-candidate-publish` | `release-candidate-publish` | SVC-packaging | partial | 3/5 | GAP-packaging |
| `OP-accepted-result-intake` | `accepted-result-intake` | SVC-results | partial | 7/30 | GAP-results |
| `OP-lifecycle-consent-action-close-reopen` | `lifecycle-consent-action-close-reopen` | SVC-lifecycle | partial | 3/3 | GAP-lifecycle |

## Test-definition references

- `TEST-0715b6934e35fa95`: `tests/axiom_runtime/test_axiom_runtime_providers.py:ProviderRegistryTests.test_both_providers_deliver_verified_draft_and_reconcile_idempotently` — execution not claimed.
- `TEST-098d4c6d2f64dec0`: `tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py:SourceLifecycleTests.test_altered_comparison_or_stale_expected_digest_prevents_review` — execution not claimed.
- `TEST-0f5ad826f422c330`: `tests/axiom_runtime/test_axiom_runtime_evidence.py:RuntimeEvidenceTests.test_receipt_cannot_be_copied_between_repositories` — execution not claimed.
- `TEST-0fd8bb06595cf176`: `tests/axiom_runtime/test_axiom_runtime_ci.py:RuntimeCITests.test_selector_validation_rejects_urls_types_traversal_and_extra_authority` — execution not claimed.
- `TEST-1058905faedac9db`: `tests/test_typed_evidence_intake.py:TypedEvidenceIntakeTests.test_central_intake_reverifies_subjects_and_replaces_verifier` — execution not claimed.
- `TEST-13a3f8094ac0bb6c`: `tests/axiom_runtime/test_axiom_runtime_assessments.py:DomainAssessmentTests.test_both_architecture_profiles_execute_all_four_gates_without_individual_requirement_claim` — execution not claimed.
- `TEST-18ba14c8b96c47b6`: `tests/agent_harness/test_agent_scenarios.py:AgentScenarioTests.test_scenarios_match_expected_agent_contracts` — execution not claimed.
- `TEST-19c62c8a26547f38`: `tests/test_portfolio_onboarding_status.py:PortfolioOnboardingStatusTests.test_unchanged_semantic_status_preserves_generated_timestamp` — execution not claimed.
- `TEST-1d2b74f66c840031`: `tests/axiom_runtime/test_axiom_runtime_operator_cli.py:OperatorBackupCLITests.test_wrong_context_signature_and_backup_key_fail_before_destination_creation` — execution not claimed.
- `TEST-295747b97eadd1ee`: `tests/axiom_runtime/test_axiom_runtime_sources.py:RuntimeSourcesTests.test_approved_source_context_is_not_derivation_authority` — execution not claimed.
- `TEST-33395ef85bf67ea2`: `tests/axiom_runtime/test_axiom_runtime_evidence_context.py:EvidenceContextTests.test_nested_v1_payload_claims_cannot_contradict_the_capture_or_envelope` — execution not claimed.
- `TEST-38a84ec1b80e3db0`: `tests/axiom_runtime/test_axiom_runtime_assessments.py:DomainAssessmentTests.test_profile_model_and_opa_binding_drift_are_refused` — execution not claimed.
- `TEST-3b8424e9ac0a008c`: `tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py:SourceLifecycleTests.test_exact_original_bytes_metadata_and_frozen_projection_are_retained` — execution not claimed.
- `TEST-3dc47a23be6638fb`: `tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py:SourceLifecycleTests.test_added_changed_removed_and_equivalent_use_explicit_declarations` — execution not claimed.
- `TEST-3f34b188b54683a1`: `services/control-center-api/tests/test_domain_assessment_api.py:DomainAssessmentAPITests.test_assessment_can_prepare_a_reviewable_scm_candidate_without_remote_writes` — execution not claimed.
- `TEST-40bdaef62cfcbce7`: `tests/test_document_consistency_review_operations.py:DocumentConsistencyOperationsTests.test_checked_in_operations_package_is_valid_and_pending` — execution not claimed.
- `TEST-450ec7898de56e15`: `tests/axiom_runtime/test_axiom_runtime_operator_cli.py:OperatorBackupCLITests.test_real_cli_roundtrip_retains_jobs_evidence_and_requires_session_reauthentication` — execution not claimed.
- `TEST-4a51c4a532dfd841`: `tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py:RuntimeCIArtifactTests.test_malformed_archive_fails_durable_job_without_receipts` — execution not claimed.
- `TEST-4c21e5d686e13249`: `tests/axiom_runtime/test_axiom_runtime_evidence.py:RuntimeEvidenceTests.test_round_trip_content_and_metadata_are_encrypted` — execution not claimed.
- `TEST-6834c2f3f516e0c8`: `tests/test_reconcile_documentation_after_merge.py:DocumentationRefreshTests.test_summary_extracts_and_sanitizes_bullets` — execution not claimed.
- `TEST-76567d29d2ab902c`: `tests/test_source_document_requirement_delta.py:SourceDocumentRequirementDeltaTests.test_source_document_requirement_delta_is_generated` — execution not claimed.
- `TEST-78226162d90d4067`: `tests/axiom_runtime/test_axiom_runtime_jobs.py:RuntimeJobsTests.test_persistent_idempotency_is_actor_repository_and_payload_bound` — execution not claimed.
- `TEST-7de133a65ba3faef`: `tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py:RuntimeCIArtifactTests.test_wrong_job_revision_or_artifact_and_expiry_prevent_download` — execution not claimed.
- `TEST-86050194f17426e9`: `tests/axiom_runtime/test_axiom_runtime_packaging.py:RuntimePackagingTests.test_signed_build_verify_extract_modes_and_idempotence` — execution not claimed.
- `TEST-8bad727a57267d4e`: `tests/axiom_runtime/test_axiom_runtime_crypto.py:RuntimeCryptoTests.test_real_mldsa65_round_trip_and_key_rotation` — execution not claimed.
- `TEST-8f7261ada377eec3`: `tests/axiom_runtime/test_axiom_runtime_source_lifecycle.py:SourceLifecycleTests.test_caller_author_and_approved_claims_do_not_grant_priority_or_authority` — execution not claimed.
- `TEST-93d83e23206532ce`: `tests/axiom_runtime/test_axiom_runtime_crypto.py:RuntimeCryptoTests.test_key_revocation_and_expiry_rechecked` — execution not claimed.
- `TEST-9680d570a33390ca`: `tests/axiom_runtime/test_axiom_runtime_ci_artifacts.py:RuntimeCIArtifactTests.test_both_providers_acquire_bytes_and_keep_distinct_binding_limits` — execution not claimed.
- `TEST-9c7ff9052f31d6c8`: `tests/axiom_runtime/test_axiom_runtime_evidence.py:RuntimeEvidenceTests.test_same_content_dedup_never_shares_context_or_trust` — execution not claimed.
- `TEST-a466c7491be2bf8b`: `tests/axiom_runtime/test_axiom_runtime_assessments.py:DomainAssessmentTests.test_real_missing_traceability_operations_and_critical_scan_fail_correct_controls` — execution not claimed.
- `TEST-a46fd7eae0392eec`: `tests/axiom_runtime/test_axiom_runtime_packaging.py:RuntimePackagingTests.test_links_in_source_and_built_web_are_rejected` — execution not claimed.
- `TEST-a77b1aebd7702d50`: `tests/axiom_runtime/test_axiom_runtime_sources.py:RuntimeSourcesTests.test_document_contract_preserves_identifiers_locators_and_hierarchy` — execution not claimed.
- `TEST-a9c619bd3e487479`: `tests/axiom_runtime/test_axiom_runtime_permissions.py:PrivateConfigurationTests.test_other_users_groups_owner_and_mode_mismatch_are_rejected` — execution not claimed.
- `TEST-aaa54e49f5b318bf`: `tests/axiom_runtime/test_axiom_runtime_evidence_context.py:EvidenceContextTests.test_reusing_capture_metadata_does_not_import_another_receipts_custody` — execution not claimed.
- `TEST-abac99b0d8347f8f`: `tests/axiom_runtime/test_axiom_runtime_jobs.py:RuntimeJobsTests.test_closed_job_kinds_and_report_only_boundary` — execution not claimed.
- `TEST-abbcc5ab0d3072de`: `tests/test_governance_repository_security.py:GovernanceRepositorySecurityTests.test_api_error_identifies_the_failed_endpoint` — execution not claimed.
- `TEST-ae8335e103c31687`: `tests/axiom_runtime/test_axiom_runtime_assessments.py:DomainAssessmentTests.test_unpinned_opa_is_never_executed_and_cancellation_prevents_work` — execution not claimed.
- `TEST-b6264f6e04439af5`: `tests/axiom_runtime/test_axiom_runtime_operator_cli.py:OperatorBackupCLITests.test_active_application_blocks_cli_capture_until_application_close` — execution not claimed.
- `TEST-b88dac6288307793`: `tests/axiom_runtime/test_axiom_runtime_evidence.py:RuntimeEvidenceTests.test_ciphertext_tamper_and_wrong_key_rejected` — execution not claimed.
- `TEST-b88f066e2856e2da`: `tests/axiom_runtime/test_axiom_runtime_assessments.py:DomainAssessmentTests.test_current_full_model_preserves_v1_controls_and_summary_exactly` — execution not claimed.
- `TEST-b9785be6516c5844`: `tests/axiom_runtime/test_axiom_runtime_assessments.py:DomainAssessmentTests.test_architecture_findings_remediations_and_advice_equal_actual_v1_report` — execution not claimed.
- `TEST-ca01836b22a41f4c`: `tests/test_requirement_lifecycle.py:RequirementLifecycleTests.test_native_requirement_uses_versioned_markdown_body` — execution not claimed.
- `TEST-d0d64e236122d45b`: `tests/agent_harness/test_agent_execution.py:AgentExecutionTests.test_preparation_never_invokes_provider_and_keeps_private_artifacts` — execution not claimed.
- `TEST-d73fab4999b40af6`: `services/control-center-api/tests/test_domain_assessment_api.py:DomainAssessmentAPITests.test_both_domains_flow_through_signed_http_and_separate_durable_worker` — execution not claimed.
- `TEST-e064ea55be3f84da`: `tests/test_lifecycle_durable_intake.py:DurableIntakeTests.test_real_operating_values_are_confirmed_but_activation_is_separate` — execution not claimed.
- `TEST-e41cc35e18c4dcde`: `tests/test_source_lineage_report.py:SourceLineageReportTests.test_inventory_comes_from_register_and_all_registered_files_exist` — execution not claimed.
- `TEST-ecc7820cc4ded09b`: `tests/axiom_runtime/test_axiom_runtime_providers.py:ProviderRegistryTests.test_wrong_repository_is_rejected_before_first_write` — execution not claimed.
- `TEST-ef07d49a86992e45`: `services/control-center-api/tests/test_domain_assessment_api.py:DomainAssessmentAPITests.test_worker_refuses_model_binding_drift_after_http_submission` — execution not claimed.
- `TEST-ef7e1762b1e3855a`: `services/control-center-api/tests/test_domain_assessment_api.py:DomainAssessmentAPITests.test_reader_foreign_repository_and_anonymous_cannot_submit_or_read_foreign_work` — execution not claimed.
- `TEST-f9c68524eeb8f78c`: `tests/axiom_runtime/test_axiom_runtime_providers.py:ProviderRegistryTests.test_stale_base_is_rejected_before_first_write` — execution not claimed.
- `TEST-cc008d51d21d244b`: `tests/axiom_runtime/test_axiom_runtime_evidence_assurance.py:EvidenceAssuranceTests.test_real_v1_observations_original_hashes_and_declared_integrity_only` — execution not claimed.
- `TEST-a064054a854a84f6`: `tests/axiom_runtime/test_axiom_runtime_evidence_assurance.py:EvidenceAssuranceTests.test_optimistic_scan_and_valid_receipt_signature_never_grant_authority` — execution not claimed.
- `TEST-b9273e4364f11bb9`: `tests/axiom_runtime/test_axiom_runtime_evidence_assurance_jobs.py:EvidenceAssuranceJobsTests.test_both_builtin_provider_collectors_join_original_archive_members` — execution not claimed.
- `TEST-c2f95ccbf5f74370`: `tests/axiom_runtime/test_axiom_runtime_evidence_assurance_jobs.py:EvidenceAssuranceJobsTests.test_same_bytes_and_copied_acquisition_metadata_do_not_transfer_custody` — execution not claimed.
- `TEST-977654f39ff3c49e`: `services/control-center-api/tests/test_evidence_assurance_api.py:EvidenceAssuranceAPITests.test_signed_http_worker_recomputes_originals_and_keeps_scope_after_restart` — execution not claimed.
- `TEST-6fac507d940fa81e`: `services/control-center-api/tests/test_evidence_assurance_api.py:EvidenceAssuranceAPITests.test_worker_rechecks_revoked_operator_before_any_derived_receipt` — execution not claimed.
- `TEST-3d3a338938feb852`: `tests/axiom_runtime/test_axiom_runtime_ci_original_jobs.py:CIOriginalJobsTests.test_both_builtin_ports_keep_exact_archive_and_member_custody` — execution not claimed.
- `TEST-beabf8dd57c4f7b1`: `tests/axiom_runtime/test_axiom_runtime_ci_original_jobs.py:CIOriginalJobsTests.test_postpublication_crash_reuses_job_slot_receipts` — execution not claimed.
- `TEST-f7ffc1f3dacba456`: `tests/axiom_runtime/test_axiom_runtime_ci_original_jobs.py:CIOriginalJobsTests.test_bad_crc_and_changed_catalog_publish_no_originals` — execution not claimed.
- `TEST-06b1542dc8114996`: `tests/axiom_runtime/test_axiom_runtime_archive_streaming.py:ArchiveStreamingTests.test_forged_smaller_eocd_count_cannot_bypass_object_precount` — execution not claimed.
- `TEST-51ee26b4e110479c`: `tests/axiom_runtime/test_axiom_runtime_measured_assurance.py:MeasuredAssuranceTests.test_full105_verifies_all_five_config_and_layers_and_joins_real_typed_rows` — execution not claimed.
- `TEST-d2b38ae9fc9d0d52`: `tests/axiom_runtime/test_axiom_runtime_measured_jobs.py:MeasuredJobsTests.test_actual_capture_jobs_originals_and_durable_worker_reach94_and105` — execution not claimed.
- `TEST-67695aa53d47da93`: `services/control-center-api/tests/test_measured_pipeline_api.py:MeasuredPipelineAPITests.test_signed_http_real_tls_capture105_separate_workers_and_fresh_signed_restore` — execution not claimed.
- `TEST-1099373b1a5627c7`: `tests/axiom_runtime/test_axiom_runtime_measured_assurance.py:MeasuredAssuranceTests.test_unresolved_checks_cannot_mint_provenance_replay_or_attestation` — execution not claimed.
- `TEST-611bc5538c19ab97`: `tests/axiom_runtime/test_axiom_runtime_measured_jobs.py:MeasuredJobsTests.test_declared_same_bytes_and_cross_repository_do_not_inherit_capture_authority` — execution not claimed.
- `TEST-4356ddf9dbe91526`: `tests/axiom_runtime/test_axiom_runtime_original_jobs.py:OriginalJobsTests.test_completed_stage_process_reopen_reaches_real_job_and_immutable_original` — execution not claimed.
- `TEST-fcfbee1be312c7e5`: `services/control-center-api/tests/test_original_streaming_api.py:OriginalStreamingAPITests.test_lost_upload_response_can_be_recovered_and_resumed_without_second_upload` — execution not claimed.
- `TEST-c0e2669a36966fc2`: `tests/axiom_runtime/test_axiom_runtime_original_jobs.py:OriginalJobsTests.test_grant_is_rechecked_inside_the_locked_publication_guard` — execution not claimed.
- `TEST-55a73fc4c81ba8da`: `services/control-center-api/tests/test_original_streaming_api.py:OriginalStreamingAPITests.test_wrong_actor_key_and_revoked_worker_do_not_publish_receipt` — execution not claimed.
- `TEST-6bded1febd0f1707`: `tests/axiom_runtime/test_axiom_runtime_streaming_snapshots.py:StreamingSnapshotTests.test_complete_real_jobs_events_small_evidence_and_original_restore` — execution not claimed.
- `TEST-c558f82651a8f144`: `services/control-center-api/tests/test_original_streaming_api.py:OriginalStreamingAPITests.test_quiescent_cli_discard_is_audited_and_refuses_live_services` — execution not claimed.
- `TEST-ce96fdd427316052`: `tests/axiom_runtime/test_axiom_runtime_streaming_snapshots.py:StreamingSnapshotTests.test_foreign_signer_even_trusted_is_rejected_before_target_creation` — execution not claimed.
- `TEST-b0d921ccb6c6bd8b`: `services/control-center-api/tests/test_original_streaming_api.py:OriginalStreamingAPITests.test_discard_refuses_queued_jobs_until_controlled_cancellation` — execution not claimed.
- `TEST-fde8302677014e10`: `tests/axiom_runtime/test_axiom_runtime_scm_sources.py:SCMSourcesTests.test_exact_commit_tree_blob_original_on_both_ports` — execution not claimed.
- `TEST-839dafde3b528cd1`: `tests/axiom_runtime/test_axiom_runtime_scm_sources.py:SCMSourcesTests.test_wrong_bytes_commit_mode_and_repository_are_rejected` — execution not claimed.
- `TEST-b715270081e08880`: `tests/axiom_runtime/test_axiom_runtime_archive_streaming.py:ArchiveStreamingTests.test_standard_zip64_eocd_uses_physical_locator_not_private_cpython_location` — execution not claimed.
- `TEST-116ab8f8d03197dc`: `services/control-center-api/tests/test_original_streaming_api.py:OriginalStreamingAPITests.test_process_exit_before_finish_is_discoverable_and_explicitly_audited_via_cli` — execution not claimed.
- `TEST-eba8b98a771d7931`: `tests/axiom_runtime/test_axiom_runtime_consolidated_jobs.py:ConsolidatedJobsTests.test_native_full105_parent_actual14_original_capture_and16_plus16_preserve_parent` — execution not claimed.
- `TEST-301130d81b40b791`: `tests/axiom_runtime/test_axiom_runtime_consolidated_jobs.py:ConsolidatedJobsTests.test_native_ci_archive_producer_is_distinct_from_the_measured_subject_run` — execution not claimed.
- `TEST-f22e08e4b4b6a26f`: `tests/axiom_runtime/test_axiom_runtime_consolidated_jobs.py:ConsolidatedJobsTests.test_signed_snapshot_fresh_restore_retains_the_complete27_job_join` — execution not claimed.
- `TEST-fb966b9683aeac87`: `services/control-center-api/tests/test_consolidated_pipeline_api.py:ConsolidatedPipelineAPITests.test_signed_http_full105_parent_actual14_scm_originals_consolidated_and_fresh_signed_restore` — execution not claimed.
- `TEST-6aa90f3ac5effee3`: `tests/axiom_runtime/test_axiom_runtime_consolidated_assurance.py:ConsolidatedAssuranceTests.test_hash_bound_compose_types_and_known_elevation_cannot_claim_static_pass` — execution not claimed.
- `TEST-0dd06a86ba973a94`: `tests/axiom_runtime/test_axiom_runtime_consolidated_assurance.py:ConsolidatedAssuranceTests.test_checksum_consistent_wrong_attempt_target_same_kind_id_counts_or_boundary_fails` — execution not claimed.
- `TEST-aa7c73139269aa24`: `tests/axiom_runtime/test_axiom_runtime_consolidated_jobs.py:ConsolidatedJobsTests.test_ci_stage_archive_physical_closure_and_chunk_abort_precede_child_publication` — execution not claimed.
- `TEST-9a6f7682c1f372c0`: `tests/axiom_runtime/test_axiom_runtime_consolidated_jobs.py:ConsolidatedJobsTests.test_prepare_metadata_only_and_worker_parent_chunk_cancellation_or_lease_loss` — execution not claimed.
- `TEST-09520b61e0ed6143`: `services/control-center-api/tests/test_consolidated_pipeline_api.py:ConsolidatedPipelineAPITests.test_signed_http_rejects_caller_authority_and_reader_then_worker_rejects_budget_drift` — execution not claimed.
- `TEST-589f1c1ec3d3c179`: `tests/axiom_runtime/test_axiom_runtime_recovery.py:QueueRecoveryTests.test_actual_queue_roundtrip_boot_gate_resume_and_real_handler` — execution not claimed.
- `TEST-a52d0b7578776c1d`: `tests/axiom_runtime/test_axiom_runtime_recovery.py:QueueRecoveryTests.test_large_finished_input_checkpoint_resume_actual_worker_capacity` — execution not claimed.
- `TEST-ed058e4caeb5faab`: `services/control-center-api/tests/test_recovery_pipeline_api.py:RecoveryPipelineAPITests.test_actual_cli_inventory_resume_and_worker_with_private_source_configuration` — execution not claimed.
- `TEST-3fd5fa88063aa779`: `tests/axiom_runtime/test_axiom_runtime_recovery.py:QueueRecoveryTests.test_terminal_marker_and_untrusted_sql_classifiers_never_allow_legacy_fallback` — execution not claimed.
- `TEST-79786ffcf03c61bd`: `tests/axiom_runtime/test_axiom_runtime_recovery.py:QueueRecoveryTests.test_source_change_after_checkpoint_blocks_resume_without_retirement` — execution not claimed.
- `TEST-7a47d0aa79e271fb`: `tests/axiom_runtime/test_axiom_runtime_recovery.py:QueueRecoveryTests.test_old_approval_is_really_revoked_then_new_independent_review_claims_once` — execution not claimed.
- `TEST-62d7a17961370a06`: `services/control-center-api/tests/test_recovery_pipeline_api.py:RecoveryPipelineAPITests.test_signed_restore_http_preserves_gate_and_requires_fresh_independent_exact_plan` — execution not claimed.
- `TEST-b0c8bf591396e563`: `services/control-center-api/tests/test_recovery_pipeline_api.py:RecoveryPipelineAPITests.test_actual_cli_discard_is_bound_to_current_inventory_and_exact_input_actor` — execution not claimed.
- `TEST-855f9c1f8f81db6f`: `services/control-center-api/tests/test_recovery_pipeline_api.py:RecoveryPipelineAPITests.test_actual_queue_backup_restore_cli_requires_source_context_then_resumes_real_worker` — execution not claimed.
- `TEST-1e6656066b1a43a4`: `tests/axiom_runtime/test_axiom_runtime_consolidated_postgresql.py:ConsolidatedPostgreSQLTests.test_full105_staging16_assurance_signed_fresh_postgresql_restore` — execution not claimed.
- `TEST-fdbe83f00e78b1f7`: `tests/axiom_runtime/test_axiom_runtime_jobs.py:PostgreSQLRuntimeJobsTests.test_transactional_backend_and_fenced_parallel_claims` — execution not claimed.
- `TEST-80613b890f619539`: `tests/axiom_runtime/test_axiom_runtime_recovery.py:PostgreSQLQueueRecoveryTests.test_global_closure_keeps_one_statement_snapshot_across_legitimate_cancel` — execution not claimed.
- `TEST-6972cc9cb4e567f0`: `tests/axiom_runtime/test_axiom_runtime_recovery.py:PostgreSQLQueueRecoveryTests.test_read_ports_keep_job_events_and_approval_in_one_snapshot` — execution not claimed.
- `TEST-0e08e2825ba6b71a`: `tests/axiom_runtime/test_axiom_runtime_recovery.py:PostgreSQLQueueRecoveryTests.test_gated_heartbeat_takes_anchor_before_own_job_and_real_cancel_does_not_deadlock` — execution not claimed.
- `TEST-3a55e5c6b6caae49`: `tests/axiom_runtime/test_axiom_runtime_native_reports.py:NativeReportsTests.test_selected_full_and_consolidated_all16_technical_and_assurance_rows_preserve_exact_results` — execution not claimed.
- `TEST-bb003ce45f0b63cc`: `tests/axiom_runtime/test_axiom_runtime_native_reports.py:NativeReportsTests.test_public_noninterference_canaries_and_private_free_text_are_inert` — execution not claimed.
- `TEST-e005370885e2cd35`: `tests/axiom_runtime/test_axiom_runtime_native_reports.py:NativeReportsTests.test_bad_shape_duplicate_controls_ratings_selfdigest_and_authority_are_refused` — execution not claimed.
- `TEST-d4cb87a972280967`: `tests/axiom_runtime/test_axiom_runtime_native_reports.py:NativeReportsTests.test_private_and_public_limits_are_bytes_and_never_truncate` — execution not claimed.
- `TEST-bbac5797f5f54d77`: `tests/axiom_runtime/test_axiom_runtime_native_reports.py:NativeReportsTests.test_unknown_projection_fields_bad_enums_ids_counts_and_context_rejected` — execution not claimed.
- `TEST-111c77d0dd6d150b`: `tests/axiom_runtime/test_axiom_runtime_native_report_jobs.py:NativeReportJobsTests.test_actual94_parent_private_exact_bytes_redacted_plan_and_metadata_prepare` — execution not claimed.
- `TEST-cd321b72fb3148a2`: `tests/axiom_runtime/test_axiom_runtime_native_report_jobs.py:NativeReportJobsTests.test_actual105_consolidated_parent_export_preserves16_plus16_and_historical_time` — execution not claimed.
- `TEST-d7fa19b6e19a4d07`: `tests/axiom_runtime/test_axiom_runtime_native_report_jobs.py:NativeReportJobsTests.test_profile_parent_markers_and_current_policy_drift_fail_without_legacy_fallback` — execution not claimed.
- `TEST-7da4127cc99aefc8`: `tests/axiom_runtime/test_axiom_runtime_native_report_jobs.py:NativeReportJobsTests.test_private_artifact_cipher_missing_and_cancellation_rejected` — execution not claimed.
- `TEST-81a3e8305823ea4d`: `tests/axiom_runtime/test_axiom_runtime_native_report_jobs.py:NativeReportJobsTests.test_historical_reports_ignore_current_renderer_defaults_and_model_but_live_apply_holds` — execution not claimed.
- `TEST-47e822e663dcce1d`: `tests/axiom_runtime/test_axiom_runtime_native_report_jobs.py:NativeReportJobsTests.test_mid_provider_read_policy_change_cannot_publish_stale_export_binding` — execution not claimed.
- `TEST-ca23b13243595701`: `tests/axiom_runtime/test_axiom_runtime_native_report_jobs.py:NativeReportJobsTests.test_same_operator_cross_repo_and_pre_worker_helper_drift_stop_before_retention_or_provider` — execution not claimed.
- `TEST-cf309ce09a1ea100`: `tests/axiom_runtime/test_axiom_runtime_native_report_jobs.py:NativeReportJobsTests.test_returned_verified_receipt_is_rebound_after_metadata_lookup` — execution not claimed.
- `TEST-7dd34773e6f05643`: `tests/axiom_runtime/test_axiom_runtime_native_report_snapshots.py:NativeReportSnapshotTests.test_native_report_proposal_actual_review_apply_and_full_fresh_restore` — execution not claimed.
- `TEST-cbbae9a3e9402673`: `tests/axiom_runtime/test_axiom_runtime_native_report_snapshots.py:NativeReportSnapshotTests.test_public_plan_tamper_cannot_hide_behind_custom_callback_or_signed_restore` — execution not claimed.
- `TEST-fc7376ee0ad484f6`: `tests/axiom_runtime/test_axiom_runtime_native_report_snapshots.py:NativeReportSnapshotTests.test_authenticated_apply_result_must_match_the_recorded_native_plan` — execution not claimed.
- `TEST-ed14bd69e76d55ec`: `tests/axiom_runtime/test_axiom_runtime_native_report_snapshots.py:NativeReportSnapshotTests.test_missing_private_report_blob_blocks_capture` — execution not claimed.
- `TEST-d510dcb044cce124`: `tests/axiom_runtime/test_axiom_runtime_native_report_snapshots.py:NativeReportSnapshotTests.test_historical_snapshot_never_rechecks_live_grants_renderer_or_source_policy` — execution not claimed.
- `TEST-6d40a852888896fc`: `tests/axiom_runtime/test_axiom_runtime_native_report_snapshots.py:NativeReportSnapshotTests.test_queue_profile_preserves_native_report_and_pending_apply_without_execution` — execution not claimed.
- `TEST-5ad2d08b4426983c`: `tests/axiom_runtime/test_axiom_runtime_native_report_snapshots.py:NativeReportSnapshotTests.test_signed_legacy_v2_cannot_omit_originals_of_native_report_graph` — execution not claimed.
- `TEST-f1273ec6aac94266`: `tests/axiom_runtime/test_axiom_runtime_native_report_snapshots.py:LegacyProposalSnapshotRegressionTests.test_existing_small_evidence_legacy_proposal_still_restores` — execution not claimed.
- `TEST-3ee50a6a618f5f6e`: `tests/axiom_runtime/test_axiom_runtime_native_report_postgresql.py:NativeReportPostgreSQLTests.test_actual105_parent_private_reports_reviewed_apply_and_signed_fresh_pg_restore` — execution not claimed.
- `TEST-1e3a5d7618073930`: `services/control-center-api/tests/test_native_report_api.py:NativeReportAPITests.test_signed_full105_consolidated_reports_review_and_independent_draft_delivery` — execution not claimed.
- `TEST-3f1fc4f53a6207bb`: `services/control-center-api/tests/test_native_report_api.py:NativeReportAPITests.test_metadata_only_submission_and_named_private_artifact_repository_boundaries` — execution not claimed.
- `TEST-e4b50c2b91de172b`: `services/control-center-api/tests/test_native_report_api.py:NativeReportAPITests.test_changed_publication_policy_after_approval_fails_before_any_remote_write` — execution not claimed.
- `TEST-27ee59955c13c16c`: `tests/axiom_runtime/test_axiom_runtime_originals.py:OriginalStoreTests.test_readonly_bounded_bytes_exact32mib_without_reservation_or_store_mutation` — execution not claimed.
- `TEST-b0f45ae6f881c083`: `tests/axiom_runtime/test_axiom_runtime_originals.py:OriginalStoreTests.test_readonly_bounded_limit_and_repository_reject_before_decryption` — execution not claimed.
- `TEST-dbdd3c8afaa38ae6`: `tests/axiom_runtime/test_axiom_runtime_originals.py:OriginalStoreTests.test_readonly_bounded_cipher_truncation_and_wrong_key_never_return_plaintext` — execution not claimed.
- `TEST-d640d00fbe1f7c17`: `tests/axiom_runtime/test_axiom_runtime_originals.py:OriginalStoreTests.test_readonly_bounded_resealed_tag_and_digest_never_return_plaintext` — execution not claimed.
- `TEST-72f4ad2df216c764`: `tests/axiom_runtime/test_axiom_runtime_originals.py:OriginalStoreTests.test_readonly_bounded_cancel_and_midread_inode_replacement_never_return_plaintext` — execution not claimed.
- `TEST-e0d7bd842de2d48c`: `tests/axiom_runtime/test_axiom_runtime_consolidated_jobs.py:ConsolidatedJobsTests.test_metadata_snapshot_option_avoids_bodies_and_historical_default_preserves_cancel` — execution not claimed.
- `TEST-7eee3f3a5506fd10`: `tests/axiom_runtime/test_axiom_runtime_domain_reports.py:DomainReportsTests.test_all16_46_controls_and4_gates_are_complete_with_full_private_prose` — execution not claimed.
- `TEST-49e39ea2f0d4904e`: `tests/axiom_runtime/test_axiom_runtime_domain_reports.py:DomainReportsTests.test_complete_private_messages_are_inert_and_never_leak_into_public_plan` — execution not claimed.
- `TEST-53d617207ae0c588`: `tests/axiom_runtime/test_axiom_runtime_domain_reports.py:DomainReportsTests.test_duplicate_missing_unknown_controls_gates_scope_summary_and_authority_refused` — execution not claimed.
- `TEST-0bc9712b438b605d`: `tests/axiom_runtime/test_axiom_runtime_domain_reports.py:DomainReportsTests.test_untrusted_remediation_or_advice_cannot_become_public_vocabulary` — execution not claimed.
- `TEST-e0334d3d5b49f249`: `tests/axiom_runtime/test_axiom_runtime_domain_reports.py:DomainReportsTests.test_byte_caps_fail_explicitly_without_truncating_outputs` — execution not claimed.
- `TEST-b0640ec56329419d`: `tests/axiom_runtime/test_axiom_runtime_domain_reports.py:DomainReportsTests.test_public_schema_rejects_unknown_fields_context_and_projection_scope` — execution not claimed.
- `TEST-46e638c256180b86`: `tests/axiom_runtime/test_axiom_runtime_domain_report_jobs.py:DomainReportJobsTests.test_all_domain_profiles_actual_worker_exact_private_complete_public_and_metadata_prepare` — execution not claimed.
- `TEST-71865f22ba006489`: `tests/axiom_runtime/test_axiom_runtime_domain_report_jobs.py:DomainReportJobsTests.test_actual_ci_capture_archive_corruption_fails_worker_before_retention_or_provider` — execution not claimed.
- `TEST-208e93deffdc8cbd`: `tests/axiom_runtime/test_axiom_runtime_domain_report_jobs.py:DomainReportJobsTests.test_ci_metadata_prepare_avoids_bodies_and_history_uses_actual_archive` — execution not claimed.
- `TEST-9bf6582963b217ef`: `tests/axiom_runtime/test_axiom_runtime_domain_report_jobs.py:DomainReportJobsTests.test_legacy_general_remains_legacy_and_damaged_native_markers_use_genuine_receipts` — execution not claimed.
- `TEST-38567b407e5591ca`: `tests/axiom_runtime/test_axiom_runtime_domain_report_jobs.py:DomainReportJobsTests.test_model_source_drift_and_cross_repo_are_rejected_before_outputs` — execution not claimed.
- `TEST-6f37af29f60ce6fb`: `tests/axiom_runtime/test_axiom_runtime_domain_report_jobs.py:DomainReportJobsTests.test_parent_body_cancellation_prevents_derived_publication` — execution not claimed.
- `TEST-976c58360f00ec18`: `tests/axiom_runtime/test_axiom_runtime_domain_report_snapshots.py:DomainReportSnapshotTests.test_all_four_general_domain_profiles_reviewed_apply_and_signed_fresh_sqlite_restore` — execution not claimed.
- `TEST-4c99d568e1c2d4a4`: `tests/axiom_runtime/test_axiom_runtime_domain_report_snapshots.py:DomainReportSnapshotTests.test_historical_general_restore_never_reassesses_or_rerenders_with_current_policy` — execution not claimed.
- `TEST-9a239ba77836cd84`: `tests/axiom_runtime/test_axiom_runtime_domain_report_snapshots.py:DomainReportSnapshotTests.test_missing_retained_assessment_input_blocks_general_report_capture` — execution not claimed.
- `TEST-911bb8c96389beb9`: `tests/axiom_runtime/test_axiom_runtime_domain_report_snapshots.py:DomainReportSnapshotTests.test_missing_private_general_artifact_blocks_capture` — execution not claimed.
- `TEST-394692f94d3d0ae6`: `tests/axiom_runtime/test_axiom_runtime_domain_report_snapshots.py:DomainReportSnapshotTests.test_ci_archive_missing_with_original_member_present_blocks_general_capture` — execution not claimed.
- `TEST-350aa49b998128fa`: `tests/axiom_runtime/test_axiom_runtime_domain_report_snapshots.py:DomainReportSnapshotTests.test_authentic_public_plan_tamper_fails_capture_and_correctly_signed_restore` — execution not claimed.
- `TEST-0d55c4d93aac8ed1`: `tests/axiom_runtime/test_axiom_runtime_domain_report_snapshots.py:DomainReportSnapshotTests.test_queue_profile_preserves_general_report_pending_apply_without_replay` — execution not claimed.
- `TEST-d757f2f0aa53de46`: `tests/axiom_runtime/test_axiom_runtime_domain_report_snapshots.py:DomainReportSnapshotTests.test_legacy_v2_cannot_drop_general_report_originals` — execution not claimed.
- `TEST-9ab84da35d81c028`: `tests/axiom_runtime/test_axiom_runtime_domain_report_snapshots.py:DomainReportSnapshotTests.test_actual_general_parent_legacy_proposal_still_restores_without_native_profile` — execution not claimed.
- `TEST-80e6a793b647ad73`: `tests/axiom_runtime/test_axiom_runtime_domain_report_postgresql.py:DomainReportPostgreSQLTests.test_all_general_profiles_ci_input_private_reports_reviewed_apply_signed_fresh_pg_restore` — execution not claimed.
- `TEST-20214d45149a7e5b`: `services/control-center-api/tests/test_domain_report_api.py:DomainReportAPITests.test_signed_general_domains_and_both_model_profiles_download_complete_private_reports` — execution not claimed.
- `TEST-5ab81aab29740996`: `services/control-center-api/tests/test_domain_report_api.py:DomainReportAPITests.test_general_report_independent_review_applies_exact_two_public_candidate_files` — execution not claimed.
- `TEST-8444d56ffdd35391`: `services/control-center-api/tests/test_domain_report_api.py:DomainReportAPITests.test_private_general_report_acl_and_postreview_policy_changes_preserve_historical_download` — execution not claimed.
- `TEST-dfbe466d304504f3`: `tests/axiom_runtime/test_axiom_runtime_domain_report_jobs.py:DomainReportJobsTests.test_historical_declared_and_ci_reports_survive_rename_but_live_policy_and_foreign_identity_do_not` — execution not claimed.
- `TEST-c182da95bdad79d0`: `tests/test_native_result_view.py:NativeResultViewTests.test_valid_record_uses_exact_v1_byte_contract_and_has_no_new_authority` — execution not claimed.
- `TEST-99702eb3fc70b0d3`: `tests/test_native_result_view.py:NativeResultViewTests.test_unknown_private_fields_flags_schema_and_repository_identity_refused` — execution not claimed.
- `TEST-2b3683d5746b8f1e`: `tests/test_native_result_view.py:NativeResultViewTests.test_path_rename_does_not_change_native_identity` — execution not claimed.
- `TEST-86887f03a50e754a`: `tests/test_native_result_view.py:NativeResultViewTests.test_deduplicate_first_identical_and_reject_conflicting_record_without_latest_selection` — execution not claimed.
- `TEST-b8b2adc8a9a37f93`: `tests/test_native_result_view.py:NativeResultViewTests.test_count_bytes_aggregate_preflight_and_invalid_json_fail_before_unsafe_work` — execution not claimed.
- `TEST-a189f19f2e8cdb61`: `tests/test_native_result_view.py:NativeResultViewTests.test_structural_schema_registry_never_loads_catalog_or_renderer` — execution not claimed.
- `TEST-5bfd25242510e1d3`: `tests/axiom_runtime/test_axiom_runtime_native_result_reads.py:NativeResultReadTests.test_actual_four_general_profiles_retain_all_decisions_gates_and_private_boundary` — execution not claimed.
- `TEST-3fbbd3342aa537fd`: `tests/axiom_runtime/test_axiom_runtime_native_result_reads.py:NativeResultReadTests.test_actual_measured94_and_consolidated105_keep_full16_plus16_without_image_rehash` — execution not claimed.
- `TEST-f9ba578b90d9d3c8`: `tests/axiom_runtime/test_axiom_runtime_native_result_reads.py:NativeResultReadTests.test_historical_read_survives_revoked_mutation_policy_model_renderer_drift_and_same_id_rename` — execution not claimed.
- `TEST-c363dd68dd7d84b8`: `tests/axiom_runtime/test_axiom_runtime_native_result_reads.py:NativeResultReadTests.test_nonreport_legacy_pending_and_changed_callers_never_fallback_or_supply_metadata` — execution not claimed.
- `TEST-c48f78b6c8801fbf`: `tests/axiom_runtime/test_axiom_runtime_native_result_reads.py:NativeResultReadTests.test_actual_private_cipher_missing_receipt_and_parent_mutation_fail` — execution not claimed.
- `TEST-5d3acdd58765bfbe`: `tests/axiom_runtime/test_axiom_runtime_native_result_reads.py:NativeResultReadTests.test_public_manifest_corruption_and_wrong_instance_refused_after_real_report` — execution not claimed.
- `TEST-d773d569277e85b8`: `services/control-center-api/tests/test_native_result_api.py:NativeResultAPITests.test_four_general_profiles_are_consumed_without_official_selection_or_private_prose` — execution not claimed.
- `TEST-374f1417cd611a45`: `services/control-center-api/tests/test_native_result_api.py:NativeResultAPITests.test_measured_and_consolidated_retain_their_actual_recorded_context_and16plus16` — execution not claimed.
- `TEST-ff5e026e9cc049a6`: `services/control-center-api/tests/test_native_result_api.py:NativeResultAPITests.test_acl_historical_policy_drift_and_non_report_refusal_with_no_mutation` — execution not claimed.
- `TEST-ed9d341a69d51805`: `tests/test_viewer_app.py:ViewerAppTests.test_default_and_empty_native_candidate_projection_are_byte_equivalent` — execution not claimed.
- `TEST-392ba9f9133dae53`: `tests/test_viewer_app.py:ViewerAppTests.test_recorded_native_candidates_are_additive_without_official_selection_or_input_mutation` — execution not claimed.
- `TEST-205cf979aac8d1a5`: `tests/axiom_runtime/test_axiom_runtime_source_case_reads.py:SourceCaseReadTests.test_real_two_originals_comparison_and_independent_review_bind_all_receipts` — execution not claimed.
- `TEST-25d53f79d718f658`: `tests/axiom_runtime/test_axiom_runtime_source_case_reads.py:SourceCaseReadTests.test_nonreview_cross_repository_and_changed_supplied_review_are_rejected` — execution not claimed.
- `TEST-5321524a5c71149a`: `tests/axiom_runtime/test_axiom_runtime_source_case_reads.py:SourceCaseReadTests.test_actual_missing_original_comparison_and_review_receipts_fail_closed` — execution not claimed.
- `TEST-5c03fa1a7810f6de`: `tests/axiom_runtime/test_axiom_runtime_source_case_reads.py:SourceCaseReadTests.test_real_original_comparison_and_review_ciphertext_changes_are_rejected` — execution not claimed.
- `TEST-1d10a102a07a1494`: `tests/axiom_runtime/test_axiom_runtime_source_case_reads.py:SourceCaseReadTests.test_current_adapter_revalidation_is_real_and_operating_lease_checked_between_phases` — execution not claimed.
- `TEST-d70912cf8f374f2e`: `services/control-center-api/tests/test_source_case_api.py:SourceCaseAPITests.test_real_review_runs_current_catalog_and_retains_unregistered_and_owner_boundaries` — execution not claimed.
- `TEST-a771be674efe8219`: `services/control-center-api/tests/test_source_case_api.py:SourceCaseAPITests.test_anonymous_and_foreign_viewer_are_denied_before_reader_and_context` — execution not claimed.
- `TEST-24d8797ceb73ff31`: `services/control-center-api/tests/test_source_case_api.py:SourceCaseAPITests.test_missing_physical_review_receipt_and_tampered_graph_have_no_fallback_or_disclosure` — execution not claimed.
- `TEST-929b3fcd7eaf9bac`: `tests/test_source_case_support.py:SourceCaseSupportTests.test_real_catalog_analysis_for_each_explicit_delta_side_preserves_v1_results` — execution not claimed.
- `TEST-3403568eaf50d471`: `tests/test_source_case_support.py:SourceCaseSupportTests.test_reject_recommend_and_changes_all_remain_nonadopting_decision_support` — execution not claimed.
- `TEST-bba85a95220779fb`: `tests/test_source_case_support.py:SourceCaseSupportTests.test_graph_review_original_and_context_mismatch_refused` — execution not claimed.
- `TEST-277669678258b17d`: `tests/test_source_case_support.py:SourceCaseSupportTests.test_actual_rows_times_catalog_budget_refuses_before_sequence_matcher` — execution not claimed.
- `TEST-3a178bf800583c6f`: `tests/test_source_case_support.py:SourceCaseSupportTests.test_actual_normalized_text_work_budget_refuses_before_sequence_matcher` — execution not claimed.
- `TEST-73e8bc1f486f1d23`: `tests/test_source_case_support.py:SourceCaseSupportTests.test_strict_schema_flags_unknown_fields_and_preflight_dto_cap` — execution not claimed.
- `TEST-235ca2dcd91d80e3`: `tests/axiom_runtime/test_axiom_runtime_source_case_context.py:SourceCaseContextTests.test_real_no_git_dcr_all10_rules_and_byte_id_mapping_keep_candidate_separate` — execution not claimed.
- `TEST-cf63c34ff342b6cc`: `tests/axiom_runtime/test_axiom_runtime_source_case_context.py:SourceCaseContextTests.test_actual_clean_authoring_git_then_dirty_context_never_uses_package_revision` — execution not claimed.
- `TEST-4d3ad0121666ae14`: `tests/axiom_runtime/test_axiom_runtime_source_case_context.py:SourceCaseContextTests.test_approved_bytes_null_version_and_explicit_version_mismatch_do_not_borrow_claims` — execution not claimed.
- `TEST-e4003bc14aae30c2`: `tests/axiom_runtime/test_axiom_runtime_source_case_context.py:SourceCaseContextTests.test_same_declared_id_two_versions_and_ambiguous_register_bytes_are_not_renamed` — execution not claimed.
- `TEST-6ced0783b7be0aef`: `tests/axiom_runtime/test_axiom_runtime_source_case_context.py:SourceCaseContextTests.test_context_drift_alias_duplicate_yaml_and_model_symlink_fail_closed` — execution not claimed.
- `TEST-be9e5f45f7f1f840`: `tests/axiom_runtime/test_axiom_runtime_source_case_context.py:SourceCaseContextTests.test_register_and_source_file_caps_fail_before_v1_reads` — execution not claimed.
- `TEST-40027bc320a3a787`: `tests/axiom_runtime/test_axiom_runtime_source_case_context.py:SourceCaseContextTests.test_missing_git_tool_is_not_an_invented_dcr_report_and_lease_failure_is_preserved` — execution not claimed.
- `TEST-9e19ac09efa4bcd1`: `tests/axiom_runtime/test_axiom_runtime_source_case_context.py:SourceCaseContextTests.test_same_registered_path_repeated_read_cannot_replace_first_observation` — execution not claimed.
- `TEST-797bd4d3adb6cfc7`: `tests/axiom_runtime/test_axiom_runtime_source_case_context.py:SourceCaseContextTests.test_child_closed_pipes_timeout_kills_its_process_group` — execution not claimed.
- `TEST-1aed2786bd983d07`: `tests/axiom_runtime/test_axiom_runtime_source_case_context.py:SourceCaseContextTests.test_model_root_python_shadows_never_replace_installed_dcr_or_startup_code` — execution not claimed.
- `TEST-32b99ea65fab5daf`: `tests/axiom_runtime/test_axiom_runtime_proposal_references.py:ProposalReferenceTests.test_actual_native_report_older_than101_real_jobs_is_discovered_and_strongly_read` — execution not claimed.
- `TEST-90a6b63fcac96a3b`: `tests/axiom_runtime/test_axiom_runtime_proposal_references.py:ProposalReferenceTests.test_created_timestamp_ties_page20_21_and_last_returned_cursor_never_skip` — execution not claimed.
- `TEST-55f9fe6ba3d9a5e1`: `tests/axiom_runtime/test_axiom_runtime_proposal_references.py:ProposalReferenceTests.test_lookahead_and_every_returned_candidate_authenticates_event_headers` — execution not claimed.
- `TEST-f15e7c2f4234837a`: `tests/axiom_runtime/test_axiom_runtime_proposal_references.py:ProposalReferenceTests.test_limit_cursor_scope_tamper_and_unencrypted_store_fail_before_queries` — execution not claimed.
- `TEST-300720316fff0cbd`: `tests/axiom_runtime/test_axiom_runtime_proposal_references.py:ProposalReferenceTests.test_repository_isolation_rename_and_legacy_metadata_are_not_native_outcomes` — execution not claimed.
- `TEST-c8cc3ae7956a8363`: `tests/axiom_runtime/test_axiom_runtime_proposal_references.py:ProposalReferenceTests.test_actual_header_state_and_event_sql_changes_fail_closed` — execution not claimed.
- `TEST-96406c5a6acdcab4`: `tests/axiom_runtime/test_axiom_runtime_proposal_references.py:ProposalReferenceTests.test_no_payload_result_or_receipt_graph_read_and_corrupt_body_fails_only_on_selection` — execution not claimed.
- `TEST-13302de717fa9569`: `tests/axiom_runtime/test_axiom_runtime_proposal_references.py:ProposalReferenceTests.test_strict_page_schema_repository_flags_and_protocol_cap` — execution not claimed.
- `TEST-b6e872de77c897ea`: `tests/axiom_runtime/test_axiom_runtime_proposal_references_postgres.py:ProposalReferencesPostgreSQLTests.test_real_native_report_older_than101_jobs_metadata_only_browse_and_strong_selection` — execution not claimed.
- `TEST-175f9f989893de69`: `tests/axiom_runtime/test_axiom_runtime_proposal_references_postgres.py:ProposalReferencesPostgreSQLTests.test_page20_ties_submicrosecond_positions_and21lookahead_never_lose_rows` — execution not claimed.
- `TEST-27981662bc4c83e0`: `tests/axiom_runtime/test_axiom_runtime_proposal_references_postgres.py:ProposalReferencesPostgreSQLTests.test_page_uses_same_actual_pg_snapshot_during_concurrent_identity_state_event_changes` — execution not claimed.
- `TEST-5956a4bc8bfed96b`: `tests/axiom_runtime/test_axiom_runtime_proposal_references_postgres.py:ProposalReferencesPostgreSQLTests.test_actual21st_lookahead_event_corruption_after_global_scan_fails_closed` — execution not claimed.
- `TEST-069bcb8ffcd990bc`: `tests/axiom_runtime/test_axiom_runtime_proposal_references_postgres.py:ProposalReferencesPostgreSQLTests.test_authentic_exclusive_operator_blocked_and_retired_guards_keep_read_scope` — execution not claimed.
- `TEST-8bda87f10d5b07ef`: `services/control-center-api/tests/test_proposal_references_api.py:ProposalReferenceAPITests.test_real_older_report_is_discovered_then_unchanged_selected_reader_returns_exact_saved_projection` — execution not claimed.
- `TEST-a3ac7526f1ae9ac8`: `services/control-center-api/tests/test_proposal_references_api.py:ProposalReferenceAPITests.test_anonymous_foreign_and_revoked_viewer_fail_before_page_query_or_cursor_decode` — execution not claimed.
- `TEST-dbba376fe96206e0`: `services/control-center-api/tests/test_proposal_references_api.py:ProposalReferenceAPITests.test_page_boundary_cursor_failures_and_safe_errors_have_no_native_fallback` — execution not claimed.
- `TEST-8322c2321fd8a6a4`: `services/control-center-api/tests/test_proposal_references_api.py:ProposalReferenceAPITests.test_actual_corrupt_stored_result_is_unread_by_page_and_rejected_on_selection` — execution not claimed.
- `TEST-fe99bf49c8ae1488`: `tests/test_native_manual_result.py:NativeManualResultTests.test_exact_released16_preserves_all_statuses_and_no_authority` — execution not claimed.
- `TEST-bac6dc1cbb6f72ea`: `tests/test_native_manual_result.py:NativeManualResultTests.test_identity_excludes_actor_but_full_result_changes_conflict` — execution not claimed.
- `TEST-110b079912485fe1`: `tests/test_native_manual_result.py:NativeManualResultTests.test_private_prose_cannot_enter_record_or_public_index` — execution not claimed.
- `TEST-97f95d845a029172`: `tests/test_native_manual_result.py:NativeManualResultTests.test_duplicate_controls_baseline_authority_and_summary_must_be_exact` — execution not claimed.
- `TEST-99c08f7541bcfc9c`: `tests/test_native_manual_result.py:NativeManualResultTests.test_local_attempts_bind_phase_actor_claimtime_without_fake_ci` — execution not claimed.
- `TEST-d45689e1b925e85f`: `tests/test_native_manual_result.py:NativeManualResultTests.test_aggregate_budget_refuses_before_serialization_and_history_bound` — execution not claimed.
- `TEST-cd0361128158d7ba`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_real_fail_report_record_attempts_and16row_history_without_private_body_reads` — execution not claimed.
- `TEST-391deb3203fee8c6`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_same_and_different_authorized_actor_redelivery_retains_exact_record` — execution not claimed.
- `TEST-bf774d9266001820`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_wrong_profile_cross_repo_and_extra_authority_are_refused` — execution not claimed.
- `TEST-b9d7c8c0992c3a1b`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_actual_input_cipher_corruption_after_prepare_prevents_any_local_attempt` — execution not claimed.
- `TEST-7c9fe9cb5a07b9a5`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_source_drift_and_cancel_before_commit_do_not_retain_or_publish` — execution not claimed.
- `TEST-89d5f8e86dee4044`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_missing_owned_record_fails_history_and_finished_attempt_is_mandatory` — execution not claimed.
- `TEST-1c4d7ff068671bd5`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_intermediate_receipts_without_successful_job_are_not_candidates` — execution not claimed.
- `TEST-5735ddd588a69d07`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_changed_semantics_same_processing_identity_is_conflict_not_second_record` — execution not claimed.
- `TEST-e826363901d62b21`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_retry_success_does_not_hide_corrupt_earlier_started_receipt` — execution not claimed.
- `TEST-af2dcdbdef1c7b06`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_duplicate_between_pages_is_not_reintroduced_after_cursor` — execution not claimed.
- `TEST-88d65958234a377a`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_created_duplicate_reopen_and_conflict_retain_original_bytes_and_time` — execution not claimed.
- `TEST-ecf75718a7d8732f`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_exact_metadata_bool_and_number_difference_is_not_duplicate` — execution not claimed.
- `TEST-7579ae7bc56d4c3a`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_ordinary_put_and_other_receipt_do_not_transfer_authority` — execution not claimed.
- `TEST-c4b27e1a23384a64`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_corrupt_receipt_blob_missing_body_and_wrong_key_never_become_conflict` — execution not claimed.
- `TEST-dcc4e3aaa7ed72ba`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_foreign_namespace_and_authenticated_wrong_full_key_are_integrity_errors` — execution not claimed.
- `TEST-118f319445a62037`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_current_cancel_grant_and_claim_checks_happen_outside_filesystem_locks` — execution not claimed.
- `TEST-648eb77f3183a4fe`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_inventory_drift_before_fence_is_typed_no_hidden_retry_or_write` — execution not claimed.
- `TEST-bb2080b945c47b54`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_real_parallel_first_write_has_one_created_slot_and_verified_duplicates` — execution not claimed.
- `TEST-80330d7f945d5770`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_common_name_budget_counts_ordinary_names_and_transient_final_plus_temp` — execution not claimed.
- `TEST-bae5c9f4f19ce92e`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_metadata_and_native_content_quotas_include_previous_purposes` — execution not claimed.
- `TEST-9f98bc6eb1ef5787`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_native_object_caps_fail_before_creating_receipts` — execution not claimed.
- `TEST-1768e282fa0c23d0`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_real_crash_blob_before_receipt_reuses_authenticated_unauthoritative_body` — execution not claimed.
- `TEST-ff8d608e5b128915`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_real_crash_final_receipt_alias_is_reconciled_only_after_full_authentication` — execution not claimed.
- `TEST-c490cff0f07db876`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_real_crash_expected_blob_alias_is_reconciled_with_its_blob_lock` — execution not claimed.
- `TEST-1232ab6250eda06d`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_unknown_partial_extra_alias_and_corrupt_alias_are_preserved_not_cleaned` — execution not claimed.
- `TEST-cb05ea4abbfc00cf`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_shared_wellformed_v1_orphan_is_not_misclassified_as_native_or_deleted` — execution not claimed.
- `TEST-2d3e421caa88c2d9`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_selected_receipt_symlink_is_rejected_without_target_writes` — execution not claimed.
- `TEST-920428d6247f7bff`: `tests/axiom_runtime/test_axiom_runtime_native_result_restore.py:NativeResultSQLiteRestoreTests.test_signed_sqlite_ci_report_record_redelivery_and_exact_historical_fresh_restore` — execution not claimed.
- `TEST-aa8314c02e781d0b`: `tests/axiom_runtime/test_axiom_runtime_native_result_restore.py:NativeResultSQLiteRestoreTests.test_signed_sqlite_conflict_receipt_attempts_and_original_variant_survive_restore` — execution not claimed.
- `TEST-1b6350268adecf62`: `tests/axiom_runtime/test_axiom_runtime_native_result_restore.py:NativeResultSQLiteRestoreTests.test_missing_owned_record_started_finished_and_conflict_refs_block_capture` — execution not claimed.
- `TEST-021d1d5a2723123b`: `tests/axiom_runtime/test_axiom_runtime_native_result_restore.py:NativeResultSQLiteRestoreTests.test_actual_raw_ci_archive_or_private_report_body_missing_blocks_historical_capture` — execution not claimed.
- `TEST-1a4dd30ef0151784`: `tests/axiom_runtime/test_axiom_runtime_native_result_restore.py:NativeResultSQLiteRestoreTests.test_correctly_signed_semantic_tamper_cannot_bypass_custom_callback_or_mutate_target` — execution not claimed.
- `TEST-e48a1e0d06b89e77`: `tests/axiom_runtime/test_axiom_runtime_native_result_restore.py:NativeResultSQLiteRestoreTests.test_legacy_v2_refuses_real_queued_cancelled_and_succeeded_native_jobs` — execution not claimed.
- `TEST-1573da39c459ec1d`: `tests/axiom_runtime/test_axiom_runtime_native_result_restore.py:NativeResultSQLiteRestoreTests.test_queue_v1_pending_native_work_explicitly_refused_without_status_or_input_loss` — execution not claimed.
- `TEST-055035d341bfe4d4`: `tests/axiom_runtime/test_axiom_runtime_native_result_restore.py:NativeResultPostgreSQLRestoreTests.test_real_postgres_ci_parent_native_record_redelivery_signed_fresh_restore` — execution not claimed.
- `TEST-15dd04d13f93452e`: `tests/axiom_runtime/test_axiom_runtime_package_source_identity.py:InstalledSourceIdentityTests.test_arbitrary_checkout_and_relative_trust_cannot_establish_installed_context` — execution not claimed.
- `TEST-d6242b927b9fb074`: `tests/axiom_runtime/test_axiom_runtime_package_source_identity.py:InstalledSourceIdentityTests.test_signed_no_git_installation_full_git_join_and_real_tamper_negatives` — execution not claimed.
- `TEST-02b90aed89632dd0`: `services/control-center-api/tests/test_native_manual_result_api.py:NativeManualResultAPITests.test_authentication_and_repository_grant_precede_history_or_cursor_work` — execution not claimed.
- `TEST-b206a53800b5628e`: `services/control-center-api/tests/test_native_manual_result_api.py:NativeManualResultAPITests.test_empty_history_shape_bounds_and_safe_failures` — execution not claimed.
- `TEST-3f116d259ea5854d`: `services/control-center-api/tests/test_native_manual_result_api.py:NativeManualResultAPITests.test_real_native_report_is_submitted_through_http_then_recorded_and_read_with16_decisions` — execution not claimed.
- `TEST-12a3177eca564c19`: `services/control-center-api/tests/test_native_manual_result_api.py:NativeManualResultAPITests.test_missing_owned_record_fails_http_history_without_legacy_or_empty_success` — execution not claimed.
- `TEST-f557e9a0105aae91`: `tests/axiom_runtime/test_axiom_runtime_package_source_identity.py:InstalledSourceIdentityTests.test_exited_git_launcher_does_not_leave_its_pipe_holding_child_alive` — execution not claimed.
- `TEST-8b83e232311af9c4`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_sealed_owned_core_loss_is_refused_before_any_new_slot` — execution not claimed.
- `TEST-9f586616365ea980`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_owned_core_delete_between_store_preflight_and_guard_is_refused` — execution not claimed.
- `TEST-9748b6e75d383a83`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_concurrent_new_succeeded_admission_after_preflight_refuses_missing_core_recreation` — execution not claimed.
- `TEST-df28d1a189d704c6`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_failed_after_finished_owns_core_without_becoming_candidate` — execution not claimed.
- `TEST-154241651d454e93`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_cancelled_and_unknown_finished_markers_keep_historical_core_dependency` — execution not claimed.
- `TEST-499d85b0bbb5bc86`: `tests/axiom_runtime/test_axiom_runtime_native_result_intake.py:NativeManualIntakeTests.test_authenticated_foreign_finished_owned_core_is_refused_by_historical_reader` — execution not claimed.
- `TEST-d44d731a9fde15f1`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_finished_dependency_is_authenticated_once_per_core_outside_publication_guard` — execution not claimed.
- `TEST-278843fffc48c24b`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_incoming_finished_missing_core_is_refused_without_publishing_attempt` — execution not claimed.
- `TEST-f7ee3217d4d64c63`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_retained_finished_prevents_core_recreation_and_unrelated_native_write` — execution not claimed.
- `TEST-78e46e236c44547c`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_finished_dependency_missing_or_corrupt_blob_is_never_repaired` — execution not claimed.
- `TEST-a5fbfe5f111952c9`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_incoming_owned_core_rejects_malformed_foreign_and_mismatched_full_refs` — execution not claimed.
- `TEST-11e78f1e4f58c720`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_finished_marker_rejects_wrong_core_semantic_metadata_even_with_valid_ref` — execution not claimed.
- `TEST-97822d67dcdf36b5`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_marker_is_mandatory_only_for_native_finished_not_ordinary_metadata_authority` — execution not claimed.
- `TEST-d23e39021f041d0c`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_conflict_finished_marker_points_to_original_committed_core` — execution not claimed.
- `TEST-e8c3087baea82739`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_dependency_deletion_after_preflight_refuses_even_selected_existing_duplicate` — execution not claimed.
- `TEST-6ea9aa1979c8403b`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_finished_arrival_and_core_loss_cannot_use_existing_current_inventory_bypass` — execution not claimed.
- `TEST-a05f021573164143`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_exact_concurrent_first_publication_exception_rejects_unrelated_addition` — execution not claimed.
- `TEST-e184a5152eb2a0ee`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_concurrent_different_first_variant_is_not_a_blanket_existing_current_exception` — execution not claimed.
- `TEST-948ee1e7432a8c43`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_dependency_change_during_preflight_cannot_be_captured_as_new_valid_baseline` — execution not claimed.
- `TEST-c1d26fffe6a85ce0`: `tests/axiom_runtime/test_axiom_runtime_native_result_receipts.py:NativeResultReceiptTests.test_dependency_dedup_never_transfers_core_binding_to_different_business_profile` — execution not claimed.
- `TEST-824b479bfdf42b09`: `tests/test_native_manual_domain_result.py:NativeManualDomainResultTests.test_three_variants_keep46_controls_or4gates_and4or11_markers` — execution not claimed.
- `TEST-8fdf211703558814`: `tests/test_native_manual_domain_result.py:NativeManualDomainResultTests.test_policy_only_findings_are_not_reduced_to_control_fail_count` — execution not claimed.
- `TEST-b133344a04d3a83b`: `tests/test_native_manual_domain_result.py:NativeManualDomainResultTests.test_retained_catalog_validation_does_not_consult_current_models` — execution not claimed.
- `TEST-1ae20efa5ccfa7bf`: `tests/test_native_manual_domain_result.py:NativeManualDomainResultTests.test_duplicate_ids_bad_counts_bool_catalog_baseline_and_authority_refused` — execution not claimed.
- `TEST-490e641d2e0f24f3`: `tests/test_native_manual_domain_result.py:NativeManualDomainResultTests.test_full_semantics_conflict_but_actor_is_not_record_identity` — execution not claimed.
- `TEST-168a4ca7e794625c`: `tests/test_native_manual_domain_result.py:NativeManualDomainResultTests.test_private_prose_cannot_enter_record_or_separate_history` — execution not claimed.
- `TEST-3dac8112f93878ad`: `tests/test_native_manual_domain_result.py:NativeManualDomainResultTests.test_local_attempts_bind_phase_claimtime_and_new_profile_without_ci` — execution not claimed.
- `TEST-269a1b6364b451f9`: `tests/test_native_manual_domain_result.py:NativeManualDomainResultTests.test_bounds_and_wrong_domain_downcast_fail_closed` — execution not claimed.
- `TEST-6cba13051c26f1bd`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_actual_three_profiles_preserve_all_decisions_catalog_and_markers` — execution not claimed.
- `TEST-3e1ff579e3b6825d`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_old16_and_new_domain_histories_coexist_without_old_dto_change` — execution not claimed.
- `TEST-93076857b7b29b57`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_policy_only_findings_survive_zero_failed_controls` — execution not claimed.
- `TEST-a3cd9fe536d4af88`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_exact_redelivery_actor_change_keeps_original_core_and_new_local_attempt` — execution not claimed.
- `TEST-dcfa7bd38ebd3c45`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_changed_semantics_conflicts_with_original_profile_bound_core` — execution not claimed.
- `TEST-b48ec5016fc26035`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_wrong_profile_release16_cross_repo_and_extra_authority_are_refused` — execution not claimed.
- `TEST-7aee6e57318102af`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_actual_ci_archive_corruption_after_metadata_prepare_prevents_retention` — execution not claimed.
- `TEST-6a6264135613e1da`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_historical_read_uses_retained_catalog_and_no_current_rerender_or_grants` — execution not claimed.
- `TEST-1016e76e9fa6d782`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_failed_after_finished_ownership_remains_required_and_missing_core_is_not_recreated` — execution not claimed.
- `TEST-077c3a85e6f917b3`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_source_drift_and_cancel_before_commit_do_not_retain` — execution not claimed.
- `TEST-08285554aad63eed`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_duplicate_across_pages_and_cross_profile_cursor_authority` — execution not claimed.
- `TEST-dae12ce572cb3cec`: `tests/axiom_runtime/test_axiom_runtime_native_domain_intake.py:NativeManualDomainIntakeTests.test_missing_earlier_attempt_receipt_blocks_snapshot_even_after_redelivery` — execution not claimed.
- `TEST-08f9a164c60929b4`: `tests/axiom_runtime/test_axiom_runtime_native_domain_restore.py:NativeDomainSQLiteRestoreTests.test_all_three_domain_profiles_and_old16_exact_signed_sqlite_historical_restore` — execution not claimed.
- `TEST-f6bcde4e0de807cc`: `tests/axiom_runtime/test_axiom_runtime_native_domain_restore.py:NativeDomainSQLiteRestoreTests.test_conflict_attempts_and_failed_finished_owner_preserve_exact_terminal_history` — execution not claimed.
- `TEST-8dd473d4601850ef`: `tests/axiom_runtime/test_axiom_runtime_native_domain_restore.py:NativeDomainSQLiteRestoreTests.test_missing_domain_record_started_finished_or_conflict_ref_blocks_capture` — execution not claimed.
- `TEST-10d745f461fa05a8`: `tests/axiom_runtime/test_axiom_runtime_native_domain_restore.py:NativeDomainSQLiteRestoreTests.test_domain_ci_archive_and_private_report_body_missing_block_capture` — execution not claimed.
- `TEST-ea07056a572eb49e`: `tests/axiom_runtime/test_axiom_runtime_native_domain_restore.py:NativeDomainSQLiteRestoreTests.test_signed_domain_semantic_tamper_refused_before_fresh_target_creation` — execution not claimed.
- `TEST-70b98ebaa598bab3`: `tests/axiom_runtime/test_axiom_runtime_native_domain_restore.py:NativeDomainSQLiteRestoreTests.test_legacy_v2_still_refuses_queued_cancelled_and_succeeded_domain_jobs` — execution not claimed.
- `TEST-eba9790dccdc168f`: `tests/axiom_runtime/test_axiom_runtime_native_domain_restore.py:NativeDomainSQLiteRestoreTests.test_queue_v1_pending_domain_work_refused_without_job_event_or_receipt_loss` — execution not claimed.
- `TEST-399a2de9bf706e3b`: `tests/axiom_runtime/test_axiom_runtime_native_domain_restore.py:NativeDomainPostgreSQLRestoreTests.test_real_postgres_three_profiles_ci_and_conflict_exact_signed_fresh_restore` — execution not claimed.
- `TEST-ca4a18dc4e05d91e`: `services/control-center-api/tests/test_native_manual_result_api.py:NativeDomainResultAPITests.test_domain_auth_and_repository_grant_precede_profile_and_cursor_processing` — execution not claimed.
- `TEST-702b5fd51563c07f`: `services/control-center-api/tests/test_native_manual_result_api.py:NativeDomainResultAPITests.test_domain_history_is_explicit_bounded_and_keeps_default_legacy_shape` — execution not claimed.
- `TEST-5bfd0b473dee81f8`: `services/control-center-api/tests/test_native_manual_result_api.py:NativeDomainResultAPITests.test_real_three_domain_profiles_flow_through_http_and_remain_separate_from_legacy` — execution not claimed.
- `TEST-34d88b2a2b0c323d`: `services/control-center-api/tests/test_native_manual_result_api.py:NativeDomainResultAPITests.test_missing_owned_domain_core_fails_http_without_empty_or_legacy_fallback` — execution not claimed.
- `TEST-03b5e64bfcce402f`: `tests/test_package_update_work.py:PackageUpdateWorkTests.test_all_nineteen_kinds_project_only_public_fields_without_mutation` — execution not claimed.
- `TEST-72eac9b8036c3e6c`: `tests/test_package_update_work.py:PackageUpdateWorkTests.test_actual_eight_states_preserve_terminal_and_unknown_effects` — execution not claimed.
- `TEST-7226c5ffdf0f3932`: `tests/test_package_update_work.py:PackageUpdateWorkTests.test_native_and_legacy_proposals_keep_exact_separate_request_shapes` — execution not claimed.
- `TEST-5f725784fca6a1ad`: `tests/test_package_update_work.py:PackageUpdateWorkTests.test_dependency_maps_are_typed_and_full_role_sets_remain_private` — execution not claimed.
- `TEST-c5aa2909e6de3554`: `tests/test_package_update_work.py:PackageUpdateWorkTests.test_preflight_refuses_aggregate_and_escaped_payloads_before_serialization` — execution not claimed.
- `TEST-5c3733ba13050cce`: `tests/test_package_update_work.py:PackageUpdateWorkTests.test_intent_is_acyclic_and_strictly_distinct_from_transition` — execution not claimed.
- `TEST-d7253d260834f538`: `tests/test_package_update_work.py:PackageUpdateWorkTests.test_checkpoint_and_fresh_restore_commitments_are_phase_specific` — execution not claimed.
- `TEST-ac2cea910782c6b3`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:PackageUpdateRequestsTests.test_old_queued_then_cancelled_input_reaches_real_fresh_handler_without_authority_copy` — execution not claimed.
- `TEST-06ed8d14745039a7`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:PackageUpdateRequestsTests.test_real_source_parent_bindings_are_regenerated_not_forwarded` — execution not claimed.
- `TEST-02c3d28c3e751db1`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:PackageUpdateRequestsTests.test_only_verified_capability_and_current_actor_can_prepare` — execution not claimed.
- `TEST-172af482e03b0743`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:PackageUpdateRequestsTests.test_terminal_history_remains_history_and_unknown_or_running_never_replay` — execution not claimed.
- `TEST-9e9c06a115dae472`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:PackageUpdateRequestsTests.test_new_key_target_and_source_are_rechecked_before_submission` — execution not claimed.
- `TEST-a87511c0d0a23fc4`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:PackageUpdateRequestsTests.test_real_stage_reprepare_reconciles_lost_response_and_retains_original_parent` — execution not claimed.
- `TEST-ae0156fb94cf0964`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:PackageUpdateRequestsTests.test_stage_dependency_rebinding_cannot_claim_same_bytes_from_another_parent` — execution not claimed.
- `TEST-1b24fc07f7d07001`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:PackageUpdateRequestsTests.test_explicit_parent_remapping_is_repo_scoped_and_only_succeeded` — execution not claimed.
- `TEST-f96d98961c90d7e8`: `tests/axiom_runtime/test_axiom_runtime_retained_stage_reprepare.py:RetainedStageReprepareTests.test_real_authenticated_restage_preserves_old_bytes_and_publishes_new_original` — execution not claimed.
- `TEST-3e77bee59b737d1c`: `tests/axiom_runtime/test_axiom_runtime_retained_stage_reprepare.py:RetainedStageReprepareTests.test_same_content_different_parent_does_not_reconcile_same_new_key` — execution not claimed.
- `TEST-29d4e805c8b6d71d`: `tests/axiom_runtime/test_axiom_runtime_retained_stage_reprepare.py:RetainedStageReprepareTests.test_lost_response_reuses_exact_stage_and_authenticates_both_bodies` — execution not claimed.
- `TEST-3e66cb26f75c07b1`: `tests/axiom_runtime/test_axiom_runtime_retained_stage_reprepare.py:RetainedStageReprepareTests.test_foreign_actor_and_old_key_are_refused_before_any_body` — execution not claimed.
- `TEST-51572b56d4183604`: `tests/axiom_runtime/test_axiom_runtime_retained_stage_reprepare.py:RetainedStageReprepareTests.test_cipher_tamper_never_yields_provisional_plaintext_or_new_stage` — execution not claimed.
- `TEST-73bf8dd7c91c1167`: `tests/axiom_runtime/test_axiom_runtime_retained_stage_reprepare.py:RetainedStageReprepareTests.test_parent_binding_and_stable_source_inode_tamper_are_refused` — execution not claimed.
- `TEST-b315a84fd4d7dfb7`: `tests/axiom_runtime/test_axiom_runtime_retained_stage_reprepare.py:RetainedStageReprepareTests.test_partial_tagless_input_remains_opaque_and_legacy_finished_shape_unchanged` — execution not claimed.
- `TEST-071793d3995bee6c`: `tests/axiom_runtime/test_axiom_runtime_retained_stage_reprepare.py:RetainedStageReprepareTests.test_cancel_or_revoked_authority_prevents_return_and_keeps_old_stage` — execution not claimed.
- `TEST-558dc48a2921feec`: `tests/axiom_runtime/test_axiom_runtime_retained_stage_reprepare.py:RetainedStageReprepareTests.test_quota_charges_old_scratch_and_new_and_retry_has_one_scratch_at_a_time` — execution not claimed.
- `TEST-7b76bd474d517899`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_actual_signed_pair_fresh_restore_admit_reprepare_and_real_handler` — execution not claimed.
- `TEST-a022b2ae6842f090`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_actual_old_installed_writer_rejects_unfamiliar_gate_before_claim` — execution not claimed.
- `TEST-7674e1c470d0097b`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_current_grant_revocation_blocks_admission_and_no_old_work_runs` — execution not claimed.
- `TEST-1b4e946cdc1b7ef5`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_old_jobs_held_new_fresh_jobs_execute_without_new_human_gate` — execution not claimed.
- `TEST-9c78b2d25be58147`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_abort_retains_blocked_unknown_profile_and_never_promises_a_rollback` — execution not claimed.
- `TEST-201f20c6179bdf28`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_status_uses_existing_application_lease_and_public_projection_only` — execution not claimed.
- `TEST-5905483a7603b38c`: `tests/axiom_runtime/test_axiom_runtime_package_update_restore.py:PackageUpdateRestoreTests.test_signed_pending_complete_and_opaque_partial_originals_restore_exactly` — execution not claimed.
- `TEST-30624e933cb194a4`: `tests/axiom_runtime/test_axiom_runtime_package_update_restore.py:PackageUpdateRestoreTests.test_corrupt_signed_checkpoint_never_creates_verification_target` — execution not claimed.
- `TEST-63594618ceed9e20`: `tests/axiom_runtime/test_axiom_runtime_package_update_restore.py:PackageUpdateRestoreTests.test_ordinary_queue_v1_cannot_relabel_or_replace_update_gate` — execution not claimed.
- `TEST-b0fc549a57ffb3de`: `tests/axiom_runtime/test_axiom_runtime_package_update_restore.py:PackageUpdateRestoreTests.test_unrelated_authenticated_evidence_addition_is_not_an_allowed_d2_suffix` — execution not claimed.
- `TEST-e118e38edf8f13fe`: `tests/axiom_runtime/test_axiom_runtime_package_update_restore.py:PackageUpdateRestoreTests.test_missing_update_anchor_with_terminal_marked_old_job_blocks_new_submission` — execution not claimed.
- `TEST-5edb74752959b547`: `tests/axiom_runtime/test_axiom_runtime_package_update_restore.py:PackageUpdateRestoreTests.test_fresh_restore_retains_exact_ciphertext_files_and_original_event_prefixes` — execution not claimed.
- `TEST-cceb132f9e06efb4`: `tests/axiom_runtime/test_axiom_runtime_package_update_crashes.py:PackageUpdateCrashTests.test_process_exit_after_intent_reuses_exact_s0_and_original_receipt` — execution not claimed.
- `TEST-8a3a57b165c13576`: `tests/axiom_runtime/test_axiom_runtime_package_update_crashes.py:PackageUpdateCrashTests.test_process_exit_after_blocked_receipt_before_db_gate_resumes_once` — execution not claimed.
- `TEST-4a207bff01aac407`: `tests/axiom_runtime/test_axiom_runtime_package_update_crashes.py:PackageUpdateCrashTests.test_process_exit_after_signed_checkpoint_before_c_pointer_recovers_exact_file` — execution not claimed.
- `TEST-930a406c865e0775`: `tests/axiom_runtime/test_axiom_runtime_package_update_crashes.py:PackageUpdateCrashTests.test_process_exit_after_fresh_restore_before_r_transition_adopts_actual_s1` — execution not claimed.
- `TEST-0b479f9f2523bf54`: `tests/axiom_runtime/test_axiom_runtime_package_update_crashes.py:PackageUpdateCrashTests.test_process_exit_after_replacement_submit_before_link_adopts_one_job` — execution not claimed.
- `TEST-fb596b1897429116`: `tests/axiom_runtime/test_axiom_runtime_package_update_postgresql.py:PackageUpdatePostgreSQLTests.test_real_postgres_signed_update_restore_admission_replacement_and_actual_execution` — execution not claimed.
- `TEST-89b852aacf0fb55f`: `tests/test_runtime_package_update_deployment.py:PackageUpdateDeployment.test_exact_kernel_pair_and_real_restore_commitments_are_required` — execution not claimed.
- `TEST-3747e82f19bdb904`: `tests/test_runtime_package_update_deployment.py:PackageUpdateDeployment.test_backup_declarations_or_liveness_cannot_replace_update_evidence` — execution not claimed.
- `TEST-427bd1d1437a39b8`: `tests/test_runtime_package_update_deployment.py:PackageUpdateDeployment.test_actual_activation_is_after_switch_and_before_any_service_start` — execution not claimed.
- `TEST-6eed636e2ade2acc`: `tests/test_runtime_package_update_deployment.py:PackageUpdateDeployment.test_rescue_keeps_state_and_services_stopped_without_schema_only_rollback` — execution not claimed.
- `TEST-e2419e1ecb9f22cd`: `tests/test_runtime_package_update_deployment.py:PackageUpdateDeployment.test_transient_operator_credentials_are_not_runtime_writable_or_retained_state` — execution not claimed.
- `TEST-e4f973270bdc66f5`: `tests/test_runtime_package_update_deployment.py:PackageUpdateDeployment.test_disposable_marker_and_empty_host_are_both_mandatory` — execution not claimed.
- `TEST-4f515454fd77777a`: `tests/test_runtime_package_update_deployment.py:PackageUpdateDeployment.test_host_refusal_precedes_any_child_or_installer_process` — execution not claimed.
- `TEST-d36b11ae64985ace`: `tests/test_runtime_package_update_deployment.py:PackageUpdateDeployment.test_retained_job_event_prefix_and_storage_loss_cannot_hide_behind_new_work` — execution not claimed.
- `TEST-1084d42e8315d072`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateApiTests.test_whole_installation_authorization_precedes_any_status_or_mutation` — execution not claimed.
- `TEST-b041cbd3a1dce881`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateApiTests.test_status_uses_current_actor_and_disables_cache` — execution not claimed.
- `TEST-ca7f27aae0dfacad`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateApiTests.test_reprepare_passes_only_ids_and_new_request_key` — execution not claimed.
- `TEST-253acc2fa61c98fb`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateApiTests.test_private_paths_actor_and_server_bindings_cannot_enter_api` — execution not claimed.
- `TEST-f2cd5e60ff072648`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateApiTests.test_invalid_key_and_selection_bounds_never_reach_service` — execution not claimed.
- `TEST-3600d206c46dfd36`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateApiTests.test_revocation_during_service_check_is_not_converted_to_503_or_success` — execution not claimed.
- `TEST-1493e368f093c80f`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateApiTests.test_private_failure_text_never_enters_transport` — execution not claimed.
- `TEST-419de285618adc4b`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateApiTests.test_real_browser_cookie_requires_csrf_before_update_admission` — execution not claimed.
- `TEST-8d864caf7a1bf677`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdatePrivateRequestTests.test_world_readable_secret_request_is_refused` — execution not claimed.
- `TEST-6f2fb02f5d72610d`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdatePrivateRequestTests.test_symlink_and_fifo_are_refused_without_following_or_blocking` — execution not claimed.
- `TEST-fa232ea32a822671`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdatePrivateRequestTests.test_oversized_private_request_is_refused_before_json_decode` — execution not claimed.
- `TEST-39bd936670b76174`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdatePrivateRequestTests.test_duplicate_keys_and_actor_spoof_are_refused_without_private_traceback` — execution not claimed.
- `TEST-cceabf813ba9b80c`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_public_profile_metadata_is_ordinary_not_managed_slot_authority` — execution not claimed.
- `TEST-29e63bbbe2cb6fa1`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_critical_identity_change_rejected_before_registration_and_db_writes` — execution not claimed.
- `TEST-ec22e5f74b450dff`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_admitted_same_native_identity_rename_uses_current_b_preparation` — execution not claimed.
- `TEST-bba7e5b7b2d31aea`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_initial_d1_fence_has_no_foreign_large_payload_or_result_reads` — execution not claimed.
- `TEST-eb828aeee45ca571`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_initial_late_file_change_refuses_before_d1_anchor_publication` — execution not claimed.
- `TEST-9c8b4355536defa0`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_fresh_cold_start_accepts_only_known_empty_store_directories_and_zero_locks` — execution not claimed.
- `TEST-cbdd94891c26b783`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_deleted_database_with_retained_local_update_bytes_refuses_without_initializing` — execution not claimed.
- `TEST-e71158e76319a6ce`: `tests/axiom_runtime/test_axiom_runtime_package_update_restore.py:PackageUpdateRestoreTests.test_actual_signed_a_b_c_repeat_real_c_execution_and_old_b_refusal` — execution not claimed.
- `TEST-ce5f214849a6f69f`: `tests/axiom_runtime/test_axiom_runtime_package_update_restore.py:PackageUpdateRestoreTests.test_repeat_wrong_source_release_refused_without_new_gate` — execution not claimed.
- `TEST-a20d8a24af698c26`: `tests/axiom_runtime/test_axiom_runtime_package_update_restore.py:PackageUpdateRestoreTests.test_repeat_nonadmitted_predecessor_cannot_open_another_update` — execution not claimed.
- `TEST-62551054c9f655e2`: `tests/axiom_runtime/test_axiom_runtime_package_update_restore.py:PackageUpdateRestoreTests.test_repeat_missing_ancestor_receipt_blocks_historical_capture_no_recreation` — execution not claimed.
- `TEST-19afe36753eb762b`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:ActualPackageUpdateDomainProfileTests.test_old_approved_apply_is_retained_and_replacement_needs_new_independent_review` — execution not claimed.
- `TEST-d9bb706828227793`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:ActualPackageUpdateDomainProfileTests.test_actual_unknown_and_retained_running_claim_are_never_replayed` — execution not claimed.
- `TEST-ad1286312055fb77`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:ActualPackageUpdateDomainProfileTests.test_live_A_worker_operating_lease_blocks_update_without_state_rewrite` — execution not claimed.
- `TEST-99bb1272e7a1456c`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:ActualPackageUpdateDomainProfileTests.test_pending_native_and_failed_finished_custody_survive_real_B_capture_and_restore` — execution not claimed.
- `TEST-111d6542b8444829`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:ActualPackageUpdateDomainProfileTests.test_missing_owned_native_dependency_is_refused_by_real_restored_reader` — execution not claimed.
- `TEST-9548f62ccb5ebe85`: `tests/axiom_runtime/test_axiom_runtime_package_update_requests.py:ActualPackageUpdateDomainProfileTests.test_mechanical_authenticated_historical_conflict_has_conditional_full_custody` — execution not claimed.
- `TEST-21783a9812b38164`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateMarkerPortTests.test_missing_fake_and_shared_operator_capabilities_cannot_append` — execution not claimed.
- `TEST-ff5b20a7a63e46a3`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateMarkerPortTests.test_actual_exclusive_capability_does_not_admit_malformed_marker_fields` — execution not claimed.
- `TEST-ff611994e3e19a1f`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateMarkerPortTests.test_actual_exclusive_capability_cannot_create_a_marker_for_missing_job` — execution not claimed.
- `TEST-a36b89f9abaf649c`: `services/control-center-api/tests/test_package_update_api.py:PackageUpdateMarkerPortTests.test_target_identity_header_is_authenticated_before_any_marker_append` — execution not claimed.
- `TEST-19c18a942d000492`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_authentic_cancel_of_retained_running_job_displays_current_state_and_never_replays` — execution not claimed.
- `TEST-30ebb81b7aa55ab1`: `tests/axiom_runtime/test_axiom_runtime_package_updates.py:PackageUpdateTests.test_authentic_revoke_after_admission_preserves_status_and_fresh_independent_apply_preparation` — execution not claimed.
- `TEST-0b02c8915b46d8b7`: `tests/test_runtime_package_update_deployment.py:SafeInstallationFailureDiagnostics.test_exact_role_tasks_and_first_cause_survive_rescue_failure` — execution not claimed.
- `TEST-aa81daab807a67c7`: `tests/test_runtime_package_update_deployment.py:SafeInstallationFailureDiagnostics.test_loop_failure_item_does_not_escape_and_inspection_cleanup_race_does_not_mask_it` — execution not claimed.
- `TEST-790f54a3b23042bc`: `tests/test_runtime_package_update_deployment.py:SafeInstallationFailureDiagnostics.test_own_unit_inspection_is_exact_read_only_and_output_capped` — execution not claimed.
- `TEST-c5cd62e1d548fde9`: `tests/test_runtime_package_update_deployment.py:SafeInstallationFailureDiagnostics.test_secrets_unknown_tasks_codes_and_no_log_text_never_leave_projection` — execution not claimed.
- `TEST-805314e51b5a9127`: `tests/test_runtime_package_update_deployment.py:SafeInstallationFailureDiagnostics.test_synthetic_disk_token_uses_exact_ordinary_private_file_boundary` — execution not claimed.
- `TEST-8952b7cdf2c61085`: `tests/test_runtime_package_update_deployment.py:SafeInstallationFailureDiagnostics.test_systemctl_projection_rejects_private_unknown_duplicate_and_oversize_values` — execution not claimed.
- `TEST-b81ac465c028a450`: `tests/test_runtime_package_update_deployment.py:SafeInstallationFailureDiagnostics.test_tail_bounds_malformed_results_and_unknown_task_reset` — execution not claimed.
- `TEST-655658b704c59083`: `tests/test_runtime_package_update_deployment.py:SafeOwnServiceJournalReasons.test_errno_range_spelling_unknown_and_embedded_codes_are_refused` — execution not claimed.
- `TEST-de469a83fec1dfd9`: `tests/test_runtime_package_update_deployment.py:SafeOwnServiceJournalReasons.test_inspector_uses_only_exact_own_units_boot_play_start_and_fields` — execution not claimed.
- `TEST-25c583b350ba0f88`: `tests/test_runtime_package_update_deployment.py:SafeOwnServiceJournalReasons.test_journal_json_byte_line_count_depth_and_duplicate_bounds` — execution not claimed.
- `TEST-32b2bcd12d50331c`: `tests/test_runtime_package_update_deployment.py:SafeOwnServiceJournalReasons.test_nonzero_inspector_cleanup_race_and_unreaped_failure_stay_explicit` — execution not claimed.
- `TEST-fe23be9d7b8737fc`: `tests/test_runtime_package_update_deployment.py:SafeOwnServiceJournalReasons.test_output_cap_and_timeout_kill_and_reap_only_their_inspectors` — execution not claimed.
- `TEST-7db8c8e6b0b50eda`: `tests/test_runtime_package_update_deployment.py:SafeOwnServiceJournalReasons.test_public_startup_literals_match_current_cli_and_parse_exactly` — execution not claimed.
- `TEST-361d0932260de806`: `tests/test_runtime_package_update_deployment.py:SafeOwnServiceJournalReasons.test_wrong_units_private_messages_and_nonstring_fields_are_never_exported` — execution not claimed.
- `TEST-8b7a4c3146c6de0d`: `tests/test_governance_lifecycle_kernel.py:LifecycleKernelTests.test_first_fail_opens_one_finding_and_pass_alone_does_not_close` — execution not claimed.
- `TEST-fb1ad6d87de54fe8`: `tests/test_governance_lifecycle_kernel.py:LifecycleKernelTests.test_identical_redelivery_is_durable_noop_even_with_original_revision` — execution not claimed.
- `TEST-2f089611869f6633`: `tests/test_governance_lifecycle_kernel.py:LifecycleKernelTests.test_same_producer_conflict_is_quarantined_idempotently` — execution not claimed.
- `TEST-5985100d7487b872`: `tests/test_governance_lifecycle_kernel.py:LifecycleKernelTests.test_replay_detects_tampering_sequence_gaps_and_mutated_events` — execution not claimed.
- `TEST-f6ad55a4c08431da`: `tests/test_governance_lifecycle_decisions.py:LifecycleDecisionTests.test_bound_approval_and_planned_remediation_are_separate_from_finding_state` — execution not claimed.
- `TEST-217bf419400e34dd`: `tests/test_governance_lifecycle_decisions.py:LifecycleDecisionTests.test_role_assignment_and_human_claim_are_not_sufficient_without_binding` — execution not claimed.
- `TEST-ad4707ebc7fefbbd`: `tests/test_governance_lifecycle_decisions.py:LifecycleDecisionTests.test_progress_requires_bound_proof_and_latest_predecessor` — execution not claimed.
- `TEST-b2d2a924efcef426`: `tests/test_governance_lifecycle_decisions.py:LifecycleDecisionTests.test_withdrawal_disables_progress_and_retry_never_reactivates` — execution not claimed.
- `TEST-c5dfe67a22731735`: `tests/test_governance_lifecycle_closure.py:LifecycleClosureTests.test_late_old_failure_preserves_closure_new_failure_reopens_same_finding` — execution not claimed.
- `TEST-008558e4b1cda0ba`: `tests/test_harmonized_requirements.py:HarmonizedWorkbookExternalOutputTests.test_valid_workbook_three_external_outputs_complete_with_candidate_semantics` — execution not claimed.
- `TEST-5da47298f2abeee3`: `tests/test_harmonized_requirements.py:HarmonizedWorkbookExternalOutputTests.test_unknown_workbook_alias_refuses_before_any_external_output` — execution not claimed.
- `TEST-7530c2b06bba5fbd`: `tests/test_requirement_lifecycle.py:RequirementLifecycleTests.test_bound_target_revision_cannot_follow_a_later_revision` — execution not claimed.
- `TEST-2c4669e978820d44`: `tests/test_requirement_lifecycle.py:RequirementLifecycleTests.test_exact_duplicate_target_cannot_silently_follow_a_newer_revision` — execution not claimed.
- `TEST-540c5e7476c6c317`: `tests/test_requirement_lifecycle.py:RequirementLifecycleTests.test_extension_cannot_activate_an_unknown_target` — execution not claimed.
- `TEST-eb7dc69882533ef7`: `tests/test_requirement_lifecycle.py:RequirementLifecycleTests.test_failed_activation_batch_preserves_both_inputs` — execution not claimed.
- `TEST-a1186e838393b5f3`: `tests/test_requirement_lifecycle.py:RequirementLifecycleTests.test_invalid_new_decision_metadata_is_refused_before_recording` — execution not claimed.
- `TEST-d097c9ad188ff0e5`: `tests/test_requirement_artifact_register.py:RequirementArtifactRegisterTests.test_decision_target_binding_keeps_legacy_and_historical_revisions_valid` — execution not claimed.
- `TEST-e398ed07b8f0abc9`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_decision_reference_and_source_symlink_and_case_traversal_are_refused` — execution not claimed.
- `TEST-894f33b93d5f45b2`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_declared_owner_operator_to_confirmed_policy_and_actual_changed_assessment` — execution not claimed.
- `TEST-9d71323817b1a91c`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_missing_decision_and_stale_target_cannot_activate` — execution not claimed.
- `TEST-0289c0cd64c47a52`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_native_source_positive_path_and_changed_source_refusal` — execution not claimed.
- `TEST-b4c2d5aec422d4e7`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_refused_migration_completion_does_not_refresh_ledger_on_disk` — execution not claimed.
- `TEST-5f1abd0729f9c167`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_source_hash_approval_owner_version_and_ledger_drift_refuse_before_writes` — execution not claimed.
- `TEST-789d01334bcc370e`: `tests/test_requirement_lifecycle.py:RequirementLifecycleTests.test_change_links_exact_active_revision_even_when_newer_history_exists` — execution not claimed.
- `TEST-703301614fe8e1a1`: `tests/test_requirement_publication.py:RequirementPublicationTests.test_sigkill_before_and_after_each_replace_rolls_back_all_bytes_and_modes` — execution not claimed.
- `TEST-bdd758eeb289c93a`: `tests/test_requirement_publication.py:RequirementPublicationTests.test_sigkill_after_durable_commit_preserves_new_generation` — execution not claimed.
- `TEST-1dc1bfc7a5c910dc`: `tests/test_requirement_publication.py:RequirementPublicationTests.test_interrupted_rollback_is_itself_recoverable` — execution not claimed.
- `TEST-0cef0806b62614d8`: `tests/test_requirement_publication.py:RequirementPublicationTests.test_recovery_conflict_refuses_before_changing_any_file_or_journal` — execution not claimed.
- `TEST-114a5ba60aa7b00b`: `tests/test_requirement_publication.py:RequirementPublicationTests.test_input_drift_and_late_stage_error_leave_all_outputs_unchanged` — execution not claimed.
- `TEST-9bd27ab17716989c`: `tests/test_requirement_publication.py:RequirementPublicationTests.test_symlink_traversal_out_of_scope_and_corrupt_journal_refuse` — execution not claimed.
- `TEST-6b50ad4e827da2f5`: `tests/test_requirement_publication.py:RequirementPublicationTests.test_lock_excludes_a_second_real_process` — execution not claimed.
- `TEST-eb1740f8213ed34f`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_late_publication_refusal_keeps_case_catalog_and_ledger_unchanged` — execution not claimed.
- `TEST-0dbc29cf20adcef0`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_real_activation_kill_requires_explicit_recovery_before_reexecution` — execution not claimed.
- `TEST-3c3c8f55b241a945`: `tests/test_requirement_publication.py:RequirementPublicationTests.test_shared_read_guards_exclude_writers_and_cannot_publish` — execution not claimed.
- `TEST-15b0280c13c91c6f`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_reanalysis_preserves_activated_decision_analysis_and_updates_pending_case` — execution not claimed.
- `TEST-c2c5281fc76f6d2c`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_reanalysis_preserves_decisions_in_mixed_case_and_refuses_source_drift` — execution not claimed.
- `TEST-7b016430b9feebfd`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_reanalysis_keeps_rejected_history_even_after_source_is_no_longer_current` — execution not claimed.
- `TEST-96a4a2bb5fa921ab`: `tests/test_requirement_owner.py:RequirementOwnerTests.test_missing_bad_wrong_key_and_git_namespace_signatures_refuse` — execution not claimed.
- `TEST-c35f4bdd9ed216c9`: `tests/test_requirement_owner.py:RequirementOwnerTests.test_signature_binds_request_source_analysis_target_reference_and_authority` — execution not claimed.
- `TEST-8ae13b959e44ceec`: `tests/test_requirement_owner.py:RequirementOwnerTests.test_declared_actor_and_group_grants_are_not_identity_proof` — execution not claimed.
- `TEST-509b2ddddea4b579`: `tests/test_requirement_owner.py:RequirementOwnerTests.test_decision_signature_does_not_authorize_activation_or_completion` — execution not claimed.
- `TEST-2170c243ad4a95d8`: `tests/test_requirement_owner.py:RequirementOwnerTests.test_actual_signed_decision_activation_completion_and_receipt_verification` — execution not claimed.
- `TEST-134f2e4a3e2974b6`: `tests/test_requirement_owner.py:RequirementOwnerTests.test_legacy_pending_decision_gets_fresh_activation_approval_without_rewriting_history` — execution not claimed.
- `TEST-06804c29ce71f352`: `tests/test_requirement_owner.py:RequirementOwnerTests.test_authority_rotation_preserves_history_but_invalidates_pending_approval` — execution not claimed.
- `TEST-888ba1dbaa5d7397`: `tests/test_requirement_owner.py:RequirementOwnerTests.test_tampered_receipt_refuses_and_duplicate_json_keys_are_rejected` — execution not claimed.
- `TEST-88800f7e37505217`: `tests/test_requirement_owner.py:RequirementOwnerTests.test_repository_validator_verifies_receipt_schema_signature_and_content_name` — execution not claimed.
- `TEST-0a0c6299b4feb554`: `tests/test_requirement_owner.py:RequirementOwnerTests.test_committed_authority_and_receipt_bytes_are_immutable_history` — execution not claimed.
- `TEST-a3f15f2839f84585`: `tests/test_requirement_owner.py:RequirementOwnerTests.test_cross_case_proposal_target_analysis_is_bound` — execution not claimed.
- `TEST-3497c6be2a2ea97d`: `tests/test_requirement_artifact_history.py:RequirementArtifactHistoryTests.test_explicit_successor_preserves_old_decision_and_allows_exact_new_active_mapping` — execution not claimed.
- `TEST-722f531e1e31c7b8`: `tests/test_requirement_artifact_history.py:RequirementArtifactHistoryTests.test_invalid_or_non_effective_supersession_never_retires_an_effective_mapping` — execution not claimed.
- `TEST-b5ce798b0c7ae961`: `tests/test_requirement_artifact_history.py:RequirementArtifactHistoryTests.test_retired_mapping_retains_its_recorded_requirement_and_approval_checks` — execution not claimed.
- `TEST-58c1b73859e2fea1`: `tests/test_requirement_artifact_history.py:RequirementArtifactHistoryTests.test_old_adoption_can_be_historical_after_git_authority_but_current_adoption_cannot` — execution not claimed.
- `TEST-689088870307d7e4`: `tests/test_requirement_artifact_history.py:RequirementArtifactHistoryTests.test_recorded_policy_review_uses_exact_retired_mapping_not_current_policy_bytes` — execution not claimed.
- `TEST-b88efb0d323762fe`: `tests/test_requirement_artifact_history.py:RequirementArtifactHistoryTests.test_committed_mapping_entries_cannot_be_rewritten_or_deleted` — execution not claimed.
- `TEST-85c571e52b61e6fb`: `tests/test_requirement_derivation.py:RequirementDerivationTests.test_every_affected_group_needs_its_own_exact_signature_and_grant` — execution not claimed.
- `TEST-d8e900065146ff8e`: `tests/test_requirement_derivation.py:RequirementDerivationTests.test_omitted_affected_mapping_and_uncontrolled_target_or_candidate_refuse` — execution not claimed.
- `TEST-0ac5c0b35a4a7140`: `tests/test_requirement_derivation.py:RequirementDerivationTests.test_complete_bundle_can_change_two_policies_for_one_canonical_revision` — execution not claimed.
- `TEST-c6c7054b36160048`: `tests/test_requirement_derivation.py:RequirementDerivationTests.test_partial_or_tampered_receipts_fail_readonly_repository_validation` — execution not claimed.
- `TEST-f7accfec71bee440`: `tests/test_requirement_derivation.py:RequirementDerivationTests.test_invalid_syntax_and_symlink_candidate_cannot_be_prepared` — execution not claimed.
- `TEST-2de452ebb741fc4f`: `tests/test_requirement_derivation.py:RequirementDerivationTests.test_assessment_is_readonly_and_refuses_a_live_authoring_writer` — execution not claimed.
- `TEST-f86e3443b3d1fc33`: `tests/test_requirement_derivation.py:RequirementDerivationTests.test_authority_rotation_invalidates_pending_but_preserves_executed_receipts` — execution not claimed.
- `TEST-fd3ca5daaf3e02b0`: `tests/test_requirement_derivation.py:RequirementDerivationTests.test_signed_source_to_policy_effect_and_new_revision_corrective_rollback` — execution not claimed.
- `TEST-e47adb0ba45041d3`: `tests/test_requirement_derivation.py:RequirementDerivationTests.test_missing_wrong_namespace_and_changed_inputs_refuse_without_publication` — execution not claimed.
- `TEST-1c15345ff48a39aa`: `tests/test_requirement_derivation.py:RequirementDerivationTests.test_pending_publication_blocks_assessment_and_two_real_kills_recover` — execution not claimed.
- `TEST-866356b018370b83`: `tests/test_governance_document_rendering.py:GovernanceDocumentRenderingTests.test_selected_sources_generate_readable_markdown_html_and_docx` — execution not claimed.
- `TEST-3d7f345dfb460e0f`: `tests/test_governance_document_rendering.py:GovernanceDocumentRenderingTests.test_failed_second_conversion_preserves_entire_preceding_batch` — execution not claimed.
- `TEST-7b3de9a2bd57f255`: `tests/test_governance_document_rendering.py:GovernanceDocumentRenderingTests.test_successful_exit_with_invalid_or_wrong_document_is_refused` — execution not claimed.
- `TEST-f4c2a1f41e8412f8`: `tests/test_governance_document_rendering.py:GovernanceDocumentRenderingTests.test_missing_optional_pandoc_is_explicit_and_required_docx_refuses` — execution not claimed.
- `TEST-e7ed00dbe109a894`: `tests/test_governance_document_rendering.py:GovernanceDocumentRenderingTests.test_missing_pandoc_does_not_mix_fresh_text_with_old_docx` — execution not claimed.
- `TEST-9c431854800fed9c`: `tests/test_governance_document_rendering.py:GovernanceDocumentRenderingTests.test_unknown_selection_and_missing_source_refuse_without_outputs` — execution not claimed.
- `TEST-b7b3a28d838eb3ff`: `tests/test_governance_document_rendering.py:GovernanceDocumentRenderingTests.test_actual_child_timeout_preserves_existing_outputs` — execution not claimed.
- `TEST-0422069872168585`: `tests/test_governance_document_rendering.py:GovernanceDocumentRenderingTests.test_colliding_or_unsafe_identities_cannot_overwrite_other_outputs` — execution not claimed.
- `TEST-6b35d2d96b531224`: `tests/test_governance_document_rendering.py:GovernanceDocumentRenderingTests.test_source_and_generated_heading_blocks_keep_markdown_boundaries` — execution not claimed.
- `TEST-ee72056d8de2b322`: `tests/test_governance_document_rendering.py:GovernanceDocumentRenderingTests.test_restrictive_umask_preserves_existing_output_permissions` — execution not claimed.
- `TEST-cc4a2fd678917ecf`: `tests/test_native_tls.py:NativeTLSTests.test_real_verified_tls13_connection` — execution not claimed.
- `TEST-60ae14506f1eb9b0`: `tests/test_native_tls.py:NativeTLSTests.test_tls12_cannot_negotiate` — execution not claimed.
- `TEST-582a6c7defd901ef`: `tests/test_native_tls.py:NativeTLSTests.test_wrong_trust_and_hostname_are_refused` — execution not claimed.
- `TEST-667e669e6b1b2746`: `tests/test_native_tls.py:NativeTLSTests.test_public_key_file_and_symlinks_are_refused` — execution not claimed.
- `TEST-a40bc343689e0c41`: `tests/test_native_tls.py:NativeTLSTests.test_mismatched_and_encrypted_keys_refuse_without_prompting` — execution not claimed.
- `TEST-403a80e2f22bf185`: `tests/test_native_tls.py:NativeTLSTests.test_checked_bytes_are_not_reopened_by_ssl` — execution not claimed.
- `TEST-8cb5d748396b4f44`: `tests/test_native_tls.py:NativeTLSTests.test_deployment_identity_binds_health_ca_and_material` — execution not claimed.
- `TEST-68ec70eee637254d`: `tests/test_native_tls.py:NativeTLSTests.test_deployment_snapshot_copies_the_checked_descriptor_bytes` — execution not claimed.
- `TEST-988111e036b67f52`: `tests/test_native_tls.py:NativeTLSTests.test_cli_preflight_validates_tls_before_state_and_redacts_errors` — execution not claimed.
- `TEST-33ccc22272843877`: `tests/test_native_tls.py:NativeTLSUnitTemplateTests.test_api_receives_tls_credentials_and_worker_does_not` — execution not claimed.
- `TEST-45819cd130459890`: `tests/test_native_tls.py:NativeTLSUnitTemplateTests.test_existing_http_profile_needs_no_tls_variables` — execution not claimed.
- `TEST-c08a3a9f5b41a6d1`: `tests/axiom_runtime/test_axiom_runtime_native_tls.py:NativeHttpsIntegrationTests.test_https_authenticated_job_restart_and_no_plaintext_fallback` — execution not claimed.
- `TEST-4354eb95362f92df`: `tests/test_compliance_execution.py:ComplianceExecution.test_explicit_skip_never_invokes_tests_and_is_not_pass` — execution not claimed.
- `TEST-ced2befba241b487`: `tests/test_compliance_execution.py:ComplianceExecution.test_actual_success_has_nonempty_observed_summary` — execution not claimed.
- `TEST-bd41444380034a89`: `tests/test_compliance_execution.py:ComplianceExecution.test_actual_failure_keeps_exit_and_failure_counts` — execution not claimed.
- `TEST-e0dabd3d407c43ff`: `tests/test_compliance_execution.py:ComplianceExecution.test_actual_empty_or_skipped_suite_cannot_pass` — execution not claimed.
- `TEST-52d2493cab250dc6`: `tests/test_compliance_execution.py:ComplianceExecution.test_stdout_or_invalid_summary_cannot_claim_execution_pass` — execution not claimed.
- `TEST-5753a1de2deb391b`: `tests/test_compliance_execution.py:ComplianceExecution.test_summary_is_bounded_and_inconsistent_success_is_refused` — execution not claimed.
- `TEST-94c5b742bea0bb83`: `tests/test_compliance_execution.py:ComplianceExecution.test_only_complete_actual_unit_execution_can_make_whole_report_pass` — execution not claimed.
- `TEST-37026604922038a2`: `tests/test_compliance_execution.py:ComplianceExecution.test_new_schema_rejects_false_pass_and_legacy_use_of_new_statuses` — execution not claimed.
- `TEST-69f111a03b3bda12`: `tests/test_compliance_execution.py:ComplianceExecution.test_existing_historical_artifacts_still_validate` — execution not claimed.
- `TEST-4852cad322ff2cae`: `tests/test_repo_validation.py:RepoValidationTests.test_extended_governance_compliance_result_is_generated` — execution not claimed.
- `TEST-ac8b85ff1cf5dfed`: `tests/test_compliance_execution.py:ComplianceExecution.test_owned_unit_process_abort_keeps_signal_and_unknown_summary` — execution not claimed.
- `TEST-b12faf1362dbc7d5`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_index_manifest_and_config_ids_bind_the_same_compressed_contents` — execution not claimed.
- `TEST-97d265b214fac5ba`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_plain_oci_and_direct_manifest_root` — execution not claimed.
- `TEST-84ae0cd691b488fc`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_nested_index` — execution not claimed.
- `TEST-46db646eafd9ab08`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_unrelated_engine_id_does_not_bypass_config_verification` — execution not claimed.
- `TEST-7720e43f861d8226`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_wrong_claimed_config_digest_is_rejected` — execution not claimed.
- `TEST-7a7d4dcc0f02481d`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_descriptor_digest_size_and_blob_corruption` — execution not claimed.
- `TEST-1e462ec1c8fbaf4e`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_hash_consistent_wrong_config_layers_platform_or_codec_are_rejected` — execution not claimed.
- `TEST-6e9e9bbfe7948f31`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_ambiguous_runtime_or_fake_attestation_reference_is_rejected` — execution not claimed.
- `TEST-d4094ca4260be7d7`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_corrupted_compressed_bytes_rejected_even_with_rehashed_descriptor` — execution not claimed.
- `TEST-b7bcb64eb5c794f6`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_compressed_content_must_match_config_diff_id` — execution not claimed.
- `TEST-e388f1bd6aeacdb6`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_expansion_budget_is_aggregate_and_stops_before_large_allocation` — execution not claimed.
- `TEST-64e72748370b3c8d`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_depth_metadata_budget_and_cancellation_remain_enforced` — execution not claimed.
- `TEST-01d802977770d3ac`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_cancellation_inside_gzip_closes_decoder_without_expanding_remainder` — execution not claimed.
- `TEST-fd3711151d451d90`: `tests/test_oci_image_archive.py:OCIArchiveTests.test_duplicate_metadata_keys_do_not_get_silently_normalized` — execution not claimed.
- `TEST-39cba3e14d4cb8ce`: `tests/test_container_typed_evidence.py:ContainerTypedTests.test_all_five_oci_images_keep_separate_sbom_scan_and_conservative_trust` — execution not claimed.
- `TEST-929be9a1324f2161`: `tests/test_container_typed_evidence.py:ContainerTypedTests.test_new_config_claim_cannot_be_inconsistent_or_null` — execution not claimed.
- `TEST-1d597bb51db6e84e`: `tests/axiom_runtime/test_axiom_runtime_measured_assurance.py:MeasuredAssuranceTests.test_full105_oci_originals_use_the_shared_verifier_without_inventing_custody` — execution not claimed.
- `TEST-6a1743ec80669c47`: `tests/test_vm_validation_diagnostics.py:PrivateValidationDiagnostics.test_failed_validation_retains_private_bytes_and_exit_without_disclosing_them` — execution not claimed.
- `TEST-868fede2df425c5c`: `tests/test_vm_validation_diagnostics.py:PrivateValidationDiagnostics.test_success_stays_quiet_and_does_not_change_validation` — execution not claimed.
- `TEST-3b1c3e37ed49d2e7`: `tests/test_vm_validation_diagnostics.py:PrivateValidationDiagnostics.test_tail_and_metadata_are_bounded_and_unknown_text_is_never_returned` — execution not claimed.
- `TEST-9b723c4f17288581`: `tests/test_vm_validation_diagnostics.py:PrivateValidationDiagnostics.test_missing_or_invalid_unit_counts_remain_unknown` — execution not claimed.
- `TEST-2a146ea3a23c6cd7`: `tests/test_vm_validation_diagnostics.py:PrivateValidationDiagnostics.test_unsafe_log_paths_refuse_before_validation_and_preserve_existing_bytes` — execution not claimed.
- `TEST-509ddf43537d8cbd`: `tests/test_vm_validation_diagnostics.py:PrivateValidationDiagnostics.test_changed_log_name_does_not_redirect_diagnostic_reads` — execution not claimed.
- `TEST-eb1d5dbea615717a`: `tests/test_vm_validation_diagnostics.py:PrivateValidationDiagnostics.test_concurrent_log_owner_refuses_before_validation_without_truncating` — execution not claimed.
- `TEST-a5244f7d3bd97f59`: `tests/test_native_tls.py:NativeTLSUnitTemplateTests.test_tls_parent_guard_refuses_unsafe_existing_paths_before_installation` — execution not claimed.
- `TEST-911011ff55eadf43`: `tests/axiom_runtime/test_axiom_runtime_permissions.py:PrivateConfigurationTests.test_foreign_owner_refuses_even_when_mode_bits_are_private` — execution not claimed.
- `TEST-de6604342b5f9094`: `tests/test_native_linux_qualification.py:NativeCredentialBindingTests.test_exact_api_and_worker_maps_on_both_introspected_versions` — execution not claimed.
- `TEST-225c00e3f61374f5`: `tests/test_native_linux_qualification.py:NativeCredentialBindingTests.test_missing_extra_wrong_or_duplicate_bindings_refuse` — execution not claimed.
- `TEST-8106f31d445e59df`: `tests/test_native_linux_qualification.py:NativeCredentialBindingTests.test_worker_cannot_receive_api_private_key` — execution not claimed.
- `TEST-42e3a1c3d7407f9f`: `tests/test_native_linux_qualification.py:NativeCredentialBindingTests.test_all_alternate_sources_refuse_without_disclosing_secret_values` — execution not claimed.
- `TEST-09a8d293f729cf35`: `tests/test_native_linux_qualification.py:NativeCredentialBindingTests.test_invalid_shapes_types_and_relative_sources_refuse` — execution not claimed.
- `TEST-8d3b806d926dad2c`: `tests/test_native_linux_qualification.py:NativeCredentialBindingTests.test_missing_or_wrong_schema_and_invalid_unit_resolution_refuse` — execution not claimed.
- `TEST-078aff47de0f5bdc`: `tests/test_native_linux_qualification.py:NativeCredentialBindingTests.test_failed_queries_cannot_establish_absence` — execution not claimed.
- `TEST-336b380e905bada6`: `tests/test_automation_report_outputs.py:AutomationReportOutputTests.test_markdown_preserves_titles_without_table_or_row_injection` — execution not claimed.
- `TEST-879eb6ad0be06b65`: `tests/test_automation_report_outputs.py:AutomationReportOutputTests.test_empty_canonical_inventory_refuses_before_replacing_report_even_with_legacy_alias` — execution not claimed.
- `TEST-991dfd34f5e39cb3`: `tests/test_automation_report_outputs.py:AutomationReportOutputTests.test_missing_governance_source_refuses_instead_of_silent_partial_report` — execution not claimed.
- `TEST-c633c9ee55b5234a`: `tests/test_automation_report_outputs.py:AutomationReportOutputTests.test_real_canonical_control_ids_counts_and_unknown_metadata_without_alias` — execution not claimed.
- `TEST-c7b4f1901e6838c9`: `tests/test_automation_report_outputs.py:AutomationReportOutputTests.test_all_unclassified_remains_unknown_and_does_not_infer_from_gate_candidates` — execution not claimed.
- `TEST-def185cf969c270f`: `tests/test_automation_report_outputs.py:AutomationReportOutputTests.test_malformed_model_duplicate_ids_and_partial_or_unknown_metadata_refuse` — execution not claimed.
- `TEST-d8a1bb40c742b081`: `tests/test_automation_report_outputs.py:AutomationReportOutputTests.test_one_missing_or_extra_canonical_model_refuses_partial_inventory` — execution not claimed.
- `TEST-2d2fde7514c910bf`: `tests/axiom_runtime/test_axiom_runtime_native_measured_result_intake.py:NativeMeasuredIntakeTests.test_competing_started_publication_invalidates_real_finished_preflight_without_duplicate_history` — execution not claimed.
- `TEST-a32f3418733df081`: `tests/axiom_runtime/test_axiom_runtime_source_blocks_v2.py:SourceBlockVersionTests.test_exact_fifteen_actual_old_code_records_reopen_with_unchanged_v1_projection` — execution not claimed.
- `TEST-0a62843c35be228c`: `tests/axiom_runtime/test_axiom_runtime_source_blocks_v2.py:SourceBlockVersionTests.test_v2_preserves_all_structural_fragments_and_differs_explicitly_from_v1` — execution not claimed.
- `TEST-d8f16c38be0b7af3`: `tests/axiom_runtime/test_axiom_runtime_source_blocks_v2.py:SourceBlockVersionTests.test_actual_docx_parts_and_segment_custody_survive_canonical_record_reopen` — execution not claimed.
- `TEST-0d5de6d07ad9727a`: `tests/axiom_runtime/test_axiom_runtime_source_blocks_v2.py:SourceBlockJobTests.test_old_queued_payload_keeps_v1_new_preparation_pins_v2_and_pdf_pins_v1` — execution not claimed.
- `TEST-0230a7f152afd8cc`: `tests/axiom_runtime/test_axiom_runtime_source_blocks_v2.py:SourceBlockJobTests.test_mixed_old_new_originals_delta_review_and_actual_signed_fresh_restore` — execution not claimed.
- `TEST-4403b09e45b6e0a3`: `tests/axiom_runtime/test_axiom_runtime_source_blocks_v2.py:SourceBlockQueueTests.test_actual_signed_queue_restores_gated_and_resumes_each_pinned_parser` — execution not claimed.
- `TEST-24f2ed7903ee9ee2`: `tests/axiom_runtime/test_axiom_runtime_source_blocks_v2.py:SourceBlockVersionTests.test_finite_dispatch_and_tampered_parts_cannot_borrow_a_valid_profile` — execution not claimed.
- `TEST-51dbe8eb20912819`: `tests/axiom_runtime/test_axiom_runtime_source_blocks_v2.py:SourceBlockVersionTests.test_new_helper_loaded_body_and_alias_drift_refuse_before_context_observation` — execution not claimed.
- `TEST-947642b464f350d1`: `tests/axiom_runtime/test_axiom_runtime_source_blocks_v2.py:SourceBlockVersionTests.test_signed_reader_feature_is_required_in_every_job_state_and_cannot_be_substituted` — execution not claimed.
- `TEST-072e6e9b466b0942`: `tests/axiom_runtime/test_axiom_runtime_source_blocks_v2.py:SourceBlockJobTests.test_resigned_source_v2_without_declared_reader_feature_refuses_before_target` — execution not claimed.
- `TEST-1068b7e4b6a3d07f`: `tests/test_end_to_end_governance_report.py:EndToEndGovernanceReportTests.test_empty_original_counterprobe_refuses_without_creating_outputs` — execution not claimed.
- `TEST-d19eb7da80285a1a`: `tests/test_end_to_end_governance_report.py:EndToEndGovernanceReportTests.test_valid_supplied_pass_and_optional_metadata_are_preserved` — execution not claimed.
- `TEST-77561c7afcc17c47`: `tests/test_end_to_end_governance_report.py:EndToEndGovernanceReportTests.test_findings_remain_report_only_and_dominate_the_combination` — execution not claimed.
- `TEST-9fba4446abc99d7e`: `tests/test_end_to_end_governance_report.py:EndToEndGovernanceReportTests.test_missing_malformed_and_contradictory_domain_results_refuse` — execution not claimed.
- `TEST-032b9ad4f0e894d5`: `tests/test_end_to_end_governance_report.py:EndToEndGovernanceReportTests.test_mismatched_target_and_missing_identity_cannot_join` — execution not claimed.
- `TEST-16dec3b500f47afe`: `tests/test_end_to_end_governance_report.py:EndToEndGovernanceReportTests.test_invalid_input_never_overwrites_existing_output_pair` — execution not claimed.
- `TEST-912947baa5f8e8a5`: `tests/test_end_to_end_governance_report.py:EndToEndGovernanceReportTests.test_duplicate_json_keys_and_nonfinite_constants_refuse` — execution not claimed.
- `TEST-06eba9d3bd29455d`: `tests/test_end_to_end_governance_report.py:EndToEndGovernanceReportTests.test_output_aliases_cannot_overwrite_inputs_or_each_other` — execution not claimed.
- `TEST-2c066154719ce55f`: `tests/test_end_to_end_governance_report.py:EndToEndGovernanceReportTests.test_existing_demo_contract_keeps_identical_combined_json` — execution not claimed.
- `TEST-4f3407f1a3edb5aa`: `tests/test_blocking_readiness.py:BlockingReadinessTests.test_matching_short_or_full_architecture_commit_keeps_report_only_readiness` — execution not claimed.
- `TEST-a6016a7881b7642d`: `tests/test_blocking_readiness.py:BlockingReadinessTests.test_missing_empty_or_nonstring_matching_commits_do_not_establish_identity` — execution not claimed.
- `TEST-058ca3e18c425b62`: `tests/test_blocking_readiness.py:BlockingReadinessTests.test_missing_or_different_typed_commit_is_not_current` — execution not claimed.
- `TEST-11b6dd10031483d3`: `tests/test_blocking_readiness.py:BlockingReadinessTests.test_existing_architecture_result_requires_same_explicit_commit` — execution not claimed.
- `TEST-4dce3c61b828e378`: `tests/test_blocking_readiness.py:BlockingReadinessTests.test_recorded_approval_does_not_override_commit_mismatch` — execution not claimed.
- `TEST-91e659116b83e574`: `tests/test_blocking_readiness.py:BlockingReadinessTests.test_direct_signed_tag_does_not_authorize_changed_worktree_metadata` — execution not claimed.
- `TEST-491b174c06319b9e`: `tests/test_blocking_readiness.py:BlockingReadinessTests.test_prefix_or_unknown_baseline_cannot_establish_a_release_pin` — execution not claimed.
- `TEST-b6e4eb107d65bf88`: `tests/test_blocking_readiness.py:BlockingReadinessTests.test_selected_verified_pin_does_not_require_an_unrelated_tag_to_pass` — execution not claimed.
- `TEST-daafeac630c3bfb2`: `tests/test_blocking_readiness.py:BlockingReadinessTests.test_unavailable_release_verification_has_bounded_nonready_diagnostic` — execution not claimed.
- `TEST-dce117480abfa74d`: `tests/test_blocking_readiness.py:BlockingReadinessTests.test_unknown_recorded_mode_is_displayed_without_an_enforcement_claim` — execution not claimed.
- `TEST-f3c8c04683403ed7`: `tests/test_blocking_readiness.py:BlockingReadinessTests.test_verifiable_local_release_keeps_its_existing_assurance_mode` — execution not claimed.
- `TEST-bdc00c49cb82c950`: `tests/test_multi_consumer_readiness.py:MultiConsumerReadinessTests.test_duplicate_rows_cannot_hide_a_foreign_source_in_any_domain` — execution not claimed.
- `TEST-96d5651457f093d6`: `tests/test_multi_consumer_readiness.py:MultiConsumerReadinessTests.test_noncanonical_latest_source_cannot_escape_or_alias_a_consumer` — execution not claimed.
- `TEST-4ad56e56b42319da`: `tests/test_multi_consumer_readiness.py:MultiConsumerReadinessTests.test_optional_domains_and_canonical_nested_sources_remain_supported` — execution not claimed.
- `TEST-e27972004bfc0216`: `tests/test_portfolio_onboarding_status.py:PortfolioOnboardingStatusTests.test_future_timestamp_does_not_claim_current_evidence` — execution not claimed.
- `TEST-21f5c87cf795170e`: `tests/test_portfolio_onboarding_status.py:PortfolioOnboardingStatusTests.test_invalid_or_naive_timestamp_has_bounded_noncurrent_diagnostic` — execution not claimed.
- `TEST-3df8d5d549f0fb1a`: `tests/test_portfolio_onboarding_status.py:PortfolioOnboardingStatusTests.test_missing_or_unrecognized_mode_is_not_promoted_to_active` — execution not claimed.
- `TEST-c9757f696c912067`: `tests/test_portfolio_onboarding_status.py:PortfolioOnboardingStatusTests.test_utc_boundary_and_optional_architecture_keep_existing_scope` — execution not claimed.
- `TEST-de654b0bd55f99c4`: `tests/test_multi_consumer_readiness.py:MultiConsumerReadinessTests.test_historical_and_typed_latest_sources_remain_in_the_consumer_namespace` — execution not claimed.
- `TEST-e22774abb019cd65`: `tests/test_multi_consumer_readiness.py:MultiConsumerReadinessTests.test_telemetry_sources_require_canonical_consumer_paths` — execution not claimed.
- `TEST-3123ac52894594b2`: `tests/test_multi_consumer_readiness.py:MultiConsumerReadinessTests.test_canonical_histories_typed_latest_and_telemetry_keep_report_only_readiness` — execution not claimed.
- `TEST-6f5ebae864efd52f`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_all_thirty_actual_zip_members_three_or_two_required_primaries` — execution not claimed.
- `TEST-e36737072370cd72`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_distinct_legacy_semantic_and_raw_group_subject_namespaces_and_all_proofs_and` — execution not claimed.
- `TEST-8d92b4c7253c759f`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_missing_primaries_and_missing_current_resource_remain_unknown` — execution not claimed.
- `TEST-77047991a624b0ff`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_current_revocation_and_same_label_replaced_key_preserve_recorded_result` — execution not claimed.
- `TEST-1b161b045b3e0c36`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_real_bad_signature_dominates_missing_and_unknown_without_selecting_good_proof` — execution not claimed.
- `TEST-742f4ece8262a590`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_recorded_subject_context_job_and_tested_checks_are_not_inferred_from_matching_metadata` — execution not claimed.
- `TEST-eb216b22bf68edc3`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_actual_supporting_member_tamper_changes_archive_identity` — execution not claimed.
- `TEST-cf55604e49a8dc58`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_every_archive_field_is_exact_not_casefolded_or_source_tested_aliased` — execution not claimed.
- `TEST-4d1e845610d70a26`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_wrong_service_primary_role_subject_and_extra_duplicate_proofs_refuse` — execution not claimed.
- `TEST-8d0dde5f8c90f6f4`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_finite_support_catalog_and_member_identity_refs_custody_refuse` — execution not claimed.
- `TEST-37bbdd3eaf0f1009`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_strict_roundtrip_and_nested_record_policy_derived_fields_tamper` — execution not claimed.
- `TEST-1fc536a1c7b9b63a`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_current_policy_resealed_cross_record_or_inconsistent_eligibility_refuses` — execution not claimed.
- `TEST-399323623b92d53d`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_size_depth_nonfinite_safe_integer_bool_and_shape_preflight` — execution not claimed.
- `TEST-78c653bbf5908356`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_frozen_detached_concurrent_queries_and_no_io_or_current_evaluation` — execution not claimed.
- `TEST-bac86d34eed5f4b0`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_mutable_dataclass_field_substitution_is_not_an_immutable_record` — execution not claimed.
- `TEST-ed7b6826f0014824`: `tests/axiom_runtime/test_axiom_runtime_assurance_archive_support.py:ArchiveSupportTests.test_cancellation_before_during_and_after_chain_has_typed_confirmed_cleanup` — execution not claimed.
- `TEST-cfd235f4355e6d3f`: `tests/axiom_runtime/test_axiom_runtime_assurance_history.py:SQLiteAssuranceHistoryTests.test_real_fenced_capture_has_chain_and_job_witness` — execution not claimed.
- `TEST-18fb95363babe985`: `tests/axiom_runtime/test_axiom_runtime_assurance_history.py:SQLiteAssuranceHistoryTests.test_failed_after_publish_keeps_witness_and_missing_row_cannot_hide` — execution not claimed.
- `TEST-68e676f2ea5104d7`: `tests/axiom_runtime/test_axiom_runtime_assurance_history.py:SQLiteAssuranceHistoryTests.test_head_index_tamper_refuses_without_repair` — execution not claimed.
- `TEST-b2c99268e1207a79`: `tests/axiom_runtime/test_axiom_runtime_assurance_history.py:SQLiteAssuranceHistoryTests.test_changed_archive_and_subject_same_execution_conflicts` — execution not claimed.
- `TEST-b761564f52919dc5`: `tests/axiom_runtime/test_axiom_runtime_assurance_history.py:SQLiteAssuranceHistoryTests.test_repackaged_identical_subject_is_duplicate_and_report_reuse_remains` — execution not claimed.
- `TEST-08a8f20d5f57e300`: `tests/axiom_runtime/test_axiom_runtime_assurance_history.py:SQLiteAssuranceHistoryTests.test_recorded_diagnostic_repeat_does_not_reserve_accepted_first` — execution not claimed.
- `TEST-ed739e324f092b69`: `tests/axiom_runtime/test_axiom_runtime_assurance_history.py:SQLiteAssuranceHistoryTests.test_raw_incompatible_reuse_failure_survives_unrelated_opaque_gap` — execution not claimed.
- `TEST-a4e036c269b06c59`: `tests/axiom_runtime/test_axiom_runtime_assurance_history.py:SQLiteAssuranceHistoryTests.test_invalid_signature_complete_identity_stays_raw_diagnostic_then_valid_is_first_eligible` — execution not claimed.
- `TEST-70e00edbf0f97b8a`: `tests/axiom_runtime/test_axiom_runtime_assurance_history.py:SQLiteAssuranceHistoryTests.test_opaque_accepted_inventory_keeps_replay_unknown` — execution not claimed.
- `TEST-ec49a5a5e693cd3b`: `tests/axiom_runtime/test_axiom_runtime_assurance_history.py:SQLiteAssuranceHistoryTests.test_two_connections_eligible_first_is_atomic_after_recorded_diagnostic` — execution not claimed.
- `TEST-d5318284a8b4cd17`: `tests/axiom_runtime/test_axiom_runtime_assurance_history.py:SQLiteAssuranceHistoryTests.test_independent_connections_cannot_publish_same_empty_frontier` — execution not claimed.
- `TEST-f6d92215b0ac2e22`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_jobs.py:NativeHistoryCaptureTests.test_real_empty_signed_cutoff_complete_registered_native_corpus_and_historical_no_current_source` — execution not claimed.
- `TEST-b9fe7ec19659f332`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_jobs.py:NativeHistoryCaptureTests.test_identical_source_refresh_preserves_old_selector_and_captured_native_history` — execution not claimed.
- `TEST-720c710960175c1c`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_jobs.py:NativeHistoryCaptureTests.test_opaque_legacy_stays_visible_and_append_only_refresh_refuses_rewritten_history` — execution not claimed.
- `TEST-d8850d67c0c9191d`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_jobs.py:NativeHistoryCaptureTests.test_unsigned_source_and_request_shaped_origin_refuse_before_retention` — execution not claimed.
- `TEST-3355817dc2a19338`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_jobs.py:NativeHistoryCaptureTests.test_missing_native_inventory_original_refuses_without_head_repair` — execution not claimed.
- `TEST-ac33951596b20b12`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_schema_migration.py:ExplicitHistorySchemaMigrationTests.test_genuine2_and3_terminal_data_preserved_and_current4_work_operates` — execution not claimed.
- `TEST-d1ae574d0d5c414e`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_schema_migration.py:ExplicitHistorySchemaMigrationTests.test_genuine_pending_source_refuses_without_sql_or_filesystem_mutation` — execution not claimed.
- `TEST-938170385b23a823`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_pinned_git_capture_ignores_modified_worktree_untracked_files_and_later_head` — execution not claimed.
- `TEST-353bb0cd4e88fd10`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_actual_retained89_json_and_one_readme_preserve64_trust_and25_opaque` — execution not claimed.
- `TEST-c9802c2824b4734b`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_actual_git_mode_is_retained_and_changes_frontier_even_when_body_is_equal` — execution not claimed.
- `TEST-58334e7a6bb34209`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_plain_typed_snapshot_or_replaced_inventory_is_not_factory_capability` — execution not claimed.
- `TEST-e1c51a24c975369a`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_git_symbolic_revision_wrong_tree_unsafe_or_extra_identity_are_refused` — execution not claimed.
- `TEST-227891b567f3353a`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_strict_json_malformed_trust_and_unexpected_member_kinds_refuse` — execution not claimed.
- `TEST-adfe4b924c46ce98`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_git_symlink_member_and_root_refuse_instead_of_empty_or_followed_capture` — execution not claimed.
- `TEST-e1792121e8be2133`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_actual_oversize_blob_and_inventory_boundaries_refuse_without_truncation` — execution not claimed.
- `TEST-28a3b1429cbdebac`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_proven_empty_pinned_tree_distinct_from_unreadable_source_and_cancelled_capture` — execution not claimed.
- `TEST-b0da951ada4f6d64`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_actual_signed_package_complete_manifest_positive_and_original_trust_preservation` — execution not claimed.
- `TEST-668af3b774167512`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_signed_package_history_root_files_refuse_but_absent_roots_are_complete_empty` — execution not claimed.
- `TEST-0ea9ceabd97a34e4`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_package_omission_extra_missing_symlink_mode_and_nonhistory_drift_refuse` — execution not claimed.
- `TEST-d47e5d81afa4f154`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_package_metadata_drift_wrong_full_identity_and_duplicate_manifest_refuse` — execution not claimed.
- `TEST-b214c94551550277`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_package_history_subset_limits_precede_any_payload_buffering` — execution not claimed.
- `TEST-b980f63d10c00e95`: `tests/axiom_runtime/test_axiom_runtime_assurance_history_sources.py:AssuranceHistorySourceTests.test_package_directory_link_special_file_unreadability_and_payload_bounds_refuse` — execution not claimed.
- `TEST-58af48f4bf3799c8`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_real_signature_exact_context_and_current_resource_all_actual_v1_prerequisites` — execution not claimed.
- `TEST-65773c1641d0a6c9`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_missing_proof_cannot_inherit_issuer_or_signed_context_from_flags` — execution not claimed.
- `TEST-abbb646636ef33bf`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_base_fail_is_never_hidden_and_nonjoin_unknown_not_upgraded` — execution not claimed.
- `TEST-d7ad45c800281296`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_current_revocation_and_key_replacement_downgrade_without_rewriting_history` — execution not claimed.
- `TEST-01b42bca52e1a2dd`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_missing_authority_and_missing_current_policy_remain_visible_unknowns` — execution not claimed.
- `TEST-df47116f6257f8b7`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_wrong_original_digest_subject_context_role_and_mutated_record_refuse` — execution not claimed.
- `TEST-95d3491d7aa50ca8`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_partial_history_never_becomes_pass_and_conflict_is_never_hidden` — execution not claimed.
- `TEST-cca2bb9707cfe1fe`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_all_matching_proofs_and_no_passing_proof_selection` — execution not claimed.
- `TEST-1db3ce7c677fdf71`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_signed_scoped_assertion_basis_never_relabelled_provider_observation` — execution not claimed.
- `TEST-76379917ae6edc43`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_scoped_only_provenance_requires_current_issuer_but_observed_base_is_independent` — execution not claimed.
- `TEST-0e0f5b9dd539bd7d`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_pilot_root_and_document_byte_signature_never_transfer_execution_or_production_issuer` — execution not claimed.
- `TEST-8e65c2d4132c97ea`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_five_images_and_extra_dependency_all_contribute_without_transfer` — execution not claimed.
- `TEST-f6473cdfd3dddd5a`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_same_bytes_different_original_receipt_and_role_are_not_aliased` — execution not claimed.
- `TEST-8d5317f19b2479e2`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_model_prerequisites_exact_and_malformed_checks_never_silently_drop` — execution not claimed.
- `TEST-a6681a2eb33c9b2a`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_public_projection_detached_immutable_no_foreign_kernel_or_authority_details` — execution not claimed.
- `TEST-6e8931fce2182b95`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_genuine_foreign_context_bad_signature_and_scope_remain_failed_diagnostics` — execution not claimed.
- `TEST-212f03189855e276`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_projection_refuses_forged_nested_fields_and_preserves_owned_context_reference` — execution not claimed.
- `TEST-18d04b91103b4063`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_current_policy_resealed_structural_nonsense_does_not_count_as_authority` — execution not claimed.
- `TEST-570dc7539977fa5f`: `tests/axiom_runtime/test_axiom_runtime_assurance_join_mapping.py:AssuranceJoinMappingTests.test_concurrent_pure_composition_is_deterministic_and_does_not_mutate_inputs` — execution not claimed.
- `TEST-3fb872b14d8af174`: `tests/axiom_runtime/test_axiom_runtime_assurance_links.py:AssuranceReferenceTests.test_catalogue_exact_complete_roles_and_no_private_configuration` — execution not claimed.
- `TEST-6ccc6001bebdf407`: `tests/axiom_runtime/test_axiom_runtime_assurance_links.py:AssuranceReferenceTests.test_page_and_exact_lookup_beyond_generic100_with_purpose_bound_cursors` — execution not claimed.
- `TEST-f34120205e64b575`: `tests/axiom_runtime/test_axiom_runtime_assurance_links.py:AssuranceReferenceTests.test_member_pagination_strict_kind_and_same_job_cursor` — execution not claimed.
- `TEST-cc1442d762f1d0ed`: `tests/axiom_runtime/test_axiom_runtime_assurance_links.py:AssuranceReferenceTests.test_changed_indexed_identity_and_result_ciphertext_refuse` — execution not claimed.
- `TEST-ae26349091b0c97d`: `tests/axiom_runtime/test_axiom_runtime_assurance_links.py:AssuranceReferenceTests.test_actual_authenticated_api_current_acl_no_foreign_or_private_projection` — execution not claimed.
- `TEST-2fdbf9405566305c`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_complete_real_sealed_states_repositories_events_and_no_storage_mutation` — execution not claimed.
- `TEST-bdec455ac5b5e289`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_unknown_ci_kept_and_tracked_set_never_filters_raw_jobs` — execution not claimed.
- `TEST-bdf618eb3cc972c2`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_all_authentication_before_kind_tracking_filters` — execution not claimed.
- `TEST-edf835ed26d25d10`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_required_child_boundary_missing_bool_wrong_or_ambiguous_never_success` — execution not claimed.
- `TEST-678ac62619aee618`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_receive_recomputes_raw_semantics_and_ignores_today_oldactor_grants` — execution not claimed.
- `TEST-17112ec0e5352a70`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_real_concurrent_sql_commit_causes_snapshot_refusal` — execution not claimed.
- `TEST-5176933d703d2414`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_concurrent_pure_snapshots_match_and_inputs_stay_unchanged` — execution not claimed.
- `TEST-9c83d849d2e0d9aa`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_unknown_namespace_missing_blob_symlink_hardlink_fail_readonly` — execution not claimed.
- `TEST-686f6b907b3389a2`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_schema_auxiliary_capture_and_tamper_no_unknown_table_skip` — execution not claimed.
- `TEST-4f86bdb90ecdaf6c`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_explicit_bounds_before_materialization_and_strict_canonical_inputs` — execution not claimed.
- `TEST-f99ab4c8d7e54879`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_cancel_no_repair_or_write_and_empty_absence_not_success` — execution not claimed.
- `TEST-945bbe8ecbfee2a2`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_bulk_receive_regenerates_once_and_validates_every_required_child` — execution not claimed.
- `TEST-ff1e6c690e326d44`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_shared_proposed_result_normalizer_uses_same_known_shapes_and_no_fakeruns` — execution not claimed.
- `TEST-2a260bf48a0fa1dc`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_receiving_blob_alias_shape_and_ciphertext_bit_tamper_refuse` — execution not claimed.
- `TEST-e51bb878c4e85e8e`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_signed_provider_facts_readonly_originalstore_no_current_signer_or_staging` — execution not claimed.
- `TEST-38d1de3d6c30ee6f`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_raw_protocol_boolean_version_never_matches_integer_version` — execution not claimed.
- `TEST-d1f998aef5c82dc3`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryScannerTests.test_running_worker_snapshot_retained_without_finish_recovery_or_fake_ci` — execution not claimed.
- `TEST-12292e962faab8c1`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryActualManualCorpusTests.test_actual_all_three_manual_families_measured_consolidated_and_duplicate` — execution not claimed.
- `TEST-00747ae1a525b224`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryActualManualCorpusTests.test_failed_after_real_finished_publication_and_missing_owned_core_refuse` — execution not claimed.
- `TEST-50984a489d8e0ec6`: `tests/axiom_runtime/test_axiom_runtime_assurance_native_history.py:NativeHistoryActualManualCorpusTests.test_actual_conflict_and_interrupted_started_receipts_stay_in_inventory` — execution not claimed.
- `TEST-249677add8fb9118`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_groups.py:ActualAggregateGroups.test_actual105_originals_preserve_two_shared35_groups_and60_individual_edges` — execution not claimed.
- `TEST-aa847b0818b0ecd7`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_groups.py:FiniteGroupStorage.test_authenticated_scope_port_keeps_opaque_and_old_gaps_global` — execution not claimed.
- `TEST-ad31570c426bd27a`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_groups.py:FiniteGroupStorage.test_known_conflict_dominates_unknown_and_exact_raw_idempotence_survives` — execution not claimed.
- `TEST-29ba023606f8d170`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_groups.py:FiniteGroupStorage.test_composite_never_reserves_or_enters_ci_priors` — execution not claimed.
- `TEST-8ffd02dd9a9b74f7`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_groups.py:FiniteGroupStorage.test_archive_prefix_is_preserved_in_raw_context_not_normalized` — execution not claimed.
- `TEST-1fb876a3247045ad`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_exact_v1_idempotent_pass_conflict_and_legacy_repackaging_reasons` — execution not claimed.
- `TEST-61e557dd90a3d990`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_generated_broad_corpus_differential_with_incomplete_mixed_and_multiple_collisions` — execution not claimed.
- `TEST-66768c2494df585f`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_selection_preserves_incomplete_rows_subject_value_reuse_and_unsorted_input_order` — execution not claimed.
- `TEST-2d05de480f597baa`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_typed_domain_filter_preserves_raw_vs_core_distinction_and_missing_type` — execution not claimed.
- `TEST-2a6f6a440c63eaf4`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_all_rows_prevalidated_before_pruning_including_unrelated_and_incomplete` — execution not claimed.
- `TEST-92dd05127e799fb2`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_strict_json_noncanonical_duplicates_nonfinite_utf8_depth_and_unknown_shapes` — execution not claimed.
- `TEST-2ca8e5409b19f41e`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_metadata_safe_integer_aware_time_and_multibyte_limits` — execution not claimed.
- `TEST-853b45f4253633a7`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_actual_per_row_size_boundary_and_query_boundary` — execution not claimed.
- `TEST-d3f7711c2765bd62`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_actual_64MiB_aggregate_boundary_accounts_for_metadata_before_index_creation` — execution not claimed.
- `TEST-14902a3267143d54`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_actual_100000_row_boundary_and_duplicate_identity_not_hidden_by_count` — execution not claimed.
- `TEST-70793cd07cd867a5`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_immutable_concurrent_queries_and_cancelled_queries_leave_index_unchanged` — execution not claimed.
- `TEST-89cf654d64e7bf36`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_maximum_bounded_many_subject_row_has_constant_callback_count` — execution not claimed.
- `TEST-f886f194d0f91eac`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_row_boundary_cancel_and_external_callback_errors_preserve_exact_types` — execution not claimed.
- `TEST-dfd6e0d46a667acc`: `tests/axiom_runtime/test_axiom_runtime_assurance_replay_index.py:ReplayIndexTests.test_pinned90_actual_originals64Trust25opaque_full_and_core_differential` — execution not claimed.
- `TEST-ab385d1e539695dd`: `tests/axiom_runtime/test_axiom_runtime_assurance_schema_migration.py:SuccessorCases.test_signed_old2_queue_restoration_requalifies_and_executes_new3_work` — execution not claimed.
- `TEST-53760feee5bcc8f1`: `tests/axiom_runtime/test_axiom_runtime_assurance_schema_migration.py:SuccessorCases.test_signed_old2_update_restoration_requalifies_and_executes_new3_work` — execution not claimed.
- `TEST-8eb129831f87e35e`: `tests/axiom_runtime/test_axiom_runtime_assurance_schema_migration.py:SuccessorCases.test_stale_preview_and_wrong_package_refuse_without_state_changes` — execution not claimed.
- `TEST-b96dd08a54396eae`: `tests/axiom_runtime/test_axiom_runtime_assurance_schema_migration.py:SuccessorCases.test_actual_process_death_before_schema_sql_commit_retains2_then_retries` — execution not claimed.
- `TEST-6fcfff83613efad2`: `tests/axiom_runtime/test_axiom_runtime_assurance_schema_migration.py:SuccessorCases.test_actual_process_death_after_schema_sql_commit_retains_blocked3` — execution not claimed.
- `TEST-d3bb6e60cffa96f3`: `tests/axiom_runtime/test_axiom_runtime_assurance_schema_migration.py:SuccessorCases.test_preview_missing_or_unsafe_evidence_directories_never_creates_state` — execution not claimed.
- `TEST-eb790683b674fe76`: `tests/axiom_runtime/test_axiom_runtime_assurance_schema_migration.py:SQLiteSchemaSuccessorTests.test_actual_signed_admitted3_controller_then_explicit4_operable_successor` — execution not claimed.
- `TEST-22537d9c4f94fc19`: `tests/axiom_runtime/test_axiom_runtime_assurance_schema_migration.py:SQLiteSchemaSuccessorTests.test_current4_controller_refuses_target3_before_any_state_mutation` — execution not claimed.
- `TEST-02ed7d108779f7aa`: `tests/axiom_runtime/test_axiom_runtime_assurance_schema_migration.py:SQLiteSchemaSuccessorTests.test_preview_reads_crash_retained_wal_without_source_filesystem_writes` — execution not claimed.
- `TEST-c2e94b0750fe7744`: `tests/axiom_runtime/test_axiom_runtime_history_acquisition.py:NativeHistoryAcquisitionTests.test_real_capture_keeps_background_heartbeat_and_bound_original_renewal_receipt` — execution not claimed.
- `TEST-859a416898312d52`: `tests/axiom_runtime/test_axiom_runtime_history_acquisition.py:NativeHistoryAcquisitionTests.test_authentic_new_rows_and_cancellation_remain_refusals` — execution not claimed.
- `TEST-789d51aa946fd555`: `tests/axiom_runtime/test_axiom_runtime_history_acquisition.py:NativeHistoryAcquisitionTests.test_authentic_event_and_result_changes_remain_refusals` — execution not claimed.
- `TEST-97f48b90bd846bfc`: `tests/axiom_runtime/test_axiom_runtime_history_acquisition.py:NativeHistoryAcquisitionTests.test_authentic_cancel_and_factory_missing_refuse` — execution not claimed.
- `TEST-ed5578f647cfd393`: `tests/axiom_runtime/test_axiom_runtime_joined_assurance_jobs.py:JoinedStandaloneJobTests.test_actual_standalone_higher_trust_and_per_role_current_policy` — execution not claimed.
- `TEST-bf3e618735791600`: `tests/axiom_runtime/test_axiom_runtime_joined_group_families.py:SignedArchiveFamilies.test_actual15_primary_proofs45_members105_then119_preserve_group_truth` — execution not claimed.
- `TEST-c4ef019d3a7b91cc`: `tests/axiom_runtime/test_axiom_runtime_joined_helper_integrity.py:JoinedHelperIntegrityTests.test_exact_canonical_and_separately_loaded_alias_pass_full_closure` — execution not claimed.
- `TEST-952325b4475d7043`: `tests/axiom_runtime/test_axiom_runtime_joined_helper_integrity.py:JoinedHelperIntegrityTests.test_changed_alias_final_registry_cannot_hide_behind_canonical_proxy` — execution not claimed.
- `TEST-3ed59e238186e7b9`: `tests/axiom_runtime/test_axiom_runtime_joined_helper_integrity.py:JoinedHelperIntegrityTests.test_changed_canonical_registry_and_function_body_refuse` — execution not claimed.
- `TEST-70855111c0ccb872`: `tests/axiom_runtime/test_axiom_runtime_joined_helper_integrity.py:JoinedHelperIntegrityTests.test_alias_declared_baseline_scope_and_imported_services_refuse` — execution not claimed.
- `TEST-e9146450f59ab48b`: `tests/axiom_runtime/test_axiom_runtime_joined_helper_integrity.py:JoinedHelperIntegrityTests.test_same_code_detached_function_globals_cannot_launder_alias` — execution not claimed.
- `TEST-8b122e2b37c0b9f8`: `tests/axiom_runtime/test_axiom_runtime_joined_legacy_support.py:JoinedLegacySupportReceivingTests.test_actual_legacy_semantic_subject_and_finite_raw_member_join_restore` — execution not claimed.
- `TEST-83756193f12753d3`: `tests/axiom_runtime/test_axiom_runtime_joined_legacy_support.py:JoinedPostRestoreInstrumentationTests.test_real_timeout_output_and_private_phases_are_bounded` — execution not claimed.
- `TEST-3183c15b9115f988`: `tests/axiom_runtime/test_axiom_runtime_joined_legacy_support.py:JoinedPostRestoreInstrumentationTests.test_small_signed_target_jobs_source2_and_lineage_are_actually_read` — execution not claimed.
- `TEST-9ee387b0e00a4675`: `tests/axiom_runtime/test_axiom_runtime_joined_measured_jobs.py:JoinedMeasuredFamilyTests.test_complete94_and105_actual_originals_keep_unknowns_and_historical_roles` — execution not claimed.
- `TEST-758db1d44a6fd683`: `tests/axiom_runtime/test_axiom_runtime_joined_measured_jobs.py:JoinedMeasuredFamilyTests.test_actual_consolidated14_distinct_staging_context_and_recorded_parent_remain` — execution not claimed.
- `TEST-22dbc56c0493d4d5`: `tests/axiom_runtime/test_axiom_runtime_joined_measured_jobs.py:JoinedMeasuredFamilyTests.test_actual_joined105_parent_to119_consolidated_roles_no_reference_override` — execution not claimed.
- `TEST-1659cb14e756adf5`: `tests/axiom_runtime/test_axiom_runtime_joined_receipt_caps.py:JoinedReceiptNamespaceTests.test_exact_caps_namespace_profile_and_finished_dependency_on_real_job_fence` — execution not claimed.
- `TEST-009e564998fed285`: `tests/axiom_runtime/test_axiom_runtime_lineage_schema_migration.py:MarkedSchema2LineageMigrationTests.test_signed_marked2_restore_explicit_migration_preserves_history` — execution not claimed.
- `TEST-0dce545f5c4c6283`: `tests/axiom_runtime/test_axiom_runtime_lineage_schema_migration.py:MarkedSchema2LineageMigrationTests.test_same_signed_payload_without_lineage_marker_refuses_before_target` — execution not claimed.
- `TEST-20d77c9b95069c2a`: `tests/axiom_runtime/test_axiom_runtime_lineage_schema_migration.py:MarkedSchema2LineageMigrationTests.test_missing_and_corrupt_declared_children_refuse_before_migration_changes` — execution not claimed.
- `TEST-4029fa25c6c76d70`: `tests/axiom_runtime/test_axiom_runtime_lineage_schema_migration.py:MarkedSchema2LineageMigrationTests.test_marked2_queue_keeps_generic_refusal_and_full_controlled_validation` — execution not claimed.
- `TEST-2c97b6edf55ed79a`: `tests/axiom_runtime/test_axiom_runtime_package_update_crashes.py:PackageUpdateCrashTests.test_wrong_preview_and_stale_file_refuse_before_owned_alias_reconciliation` — execution not claimed.
- `TEST-191593129c276bed`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_real_signature_and_separate_outer_archive_identity_preserve_source_tested_distinction` — execution not claimed.
- `TEST-9a68539e56293035`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_all_eighteen_finite_subject_combinations_have_genuine_positive_signatures` — execution not claimed.
- `TEST-4a5728138128a007`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_unknown_provider_association_uses_authorized_signed_assertion_and_actual_job_inventory` — execution not claimed.
- `TEST-e5de4e7598976c66`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_resigned_foreign_context_and_subject_fields_never_inherit_authority` — execution not claimed.
- `TEST-69fd787a518a5d78`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_missing_revoked_expired_future_wrong_scope_and_signature_are_not_admitted` — execution not claimed.
- `TEST-c7794107dfb503de`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_current_key_replacement_and_revocation_never_rewrite_historical_record` — execution not claimed.
- `TEST-5a03d3dd694d6d9d`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_signed_time_is_not_independent_time_and_cannot_activate_future_root` — execution not claimed.
- `TEST-ec2e9be3d0834480`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_strict_missing_duplicate_extra_nonfinite_oversized_and_ambiguous_inputs_refuse` — execution not claimed.
- `TEST-03f2b2577e776fdf`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_frozen_records_roundtrip_and_detached_projection_reject_changed_record` — execution not claimed.
- `TEST-da941ab2be4fe824`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_parallel_verification_is_deterministic_and_does_not_cache_changed_authority` — execution not claimed.
- `TEST-15e4af97cdcdd8c8`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_cancellation_has_no_storage_or_authority_side_effect` — execution not claimed.
- `TEST-68cd3dfef944d0df`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_malformed_private_port_types_refuse_without_coercion_or_untyped_exception` — execution not claimed.
- `TEST-2c08b1f42e265aad`: `tests/axiom_runtime/test_axiom_runtime_producer_context.py:ProducerContextTests.test_unknown_issuer_cannot_publish_malformed_authority_capture_time` — execution not claimed.
- `TEST-0ac95a2f028f4149`: `tests/axiom_runtime/test_axiom_runtime_producer_proof_jobs.py:ProducerProofJobTests.test_actual_separate_context_source_tested_identity_and_historical_policy` — execution not claimed.
- `TEST-9ec60a3e38455b80`: `tests/axiom_runtime/test_axiom_runtime_producer_proof_jobs.py:ProducerProofJobTests.test_historical_context_reconstructed_from_actual_original_facts` — execution not claimed.
- `TEST-fc821ae3c71cc09d`: `tests/axiom_runtime/test_axiom_runtime_producer_semantic_claim.py:ProducerSemanticClaimSQLiteTests.test_genuine_v1_first_to_v2_and_known_conflict` — execution not claimed.
- `TEST-c46d6ec6cd2efcda`: `tests/axiom_runtime/test_axiom_runtime_producer_semantic_claim.py:ProducerSemanticClaimSQLiteTests.test_all_state_capability_signed_restore_and_old_private_reader` — execution not claimed.
- `TEST-d6fa05c676117168`: `tests/axiom_runtime/test_axiom_runtime_producer_semantic_claim.py:ProducerSemanticClaimPostgreSQLTests.test_genuine_v1_first_to_v2_and_known_conflict` — execution not claimed.
- `TEST-1471edeeee1eedf0`: `tests/axiom_runtime/test_axiom_runtime_proposal_references_postgres.py:ProposalReferencesPostgreSQLTests.test_reset_refuses_unknown_table_preserving_rows_and_missing_table_semantics` — execution not claimed.
- `TEST-5ceefa84c4478981`: `tests/axiom_runtime/test_axiom_runtime_schema4_postgres_fixture.py:StrictPrivateMappingReaderTests.test_exact_finite_portal_reads_without_database_work` — execution not claimed.
- `TEST-165334d0232395a1`: `tests/axiom_runtime/test_axiom_runtime_schema4_postgres_fixture.py:StrictPrivateMappingReaderTests.test_wrong_owner_nonce_claim_missing_unknown_and_bool_refuse` — execution not claimed.
- `TEST-31be98f919787455`: `tests/axiom_runtime/test_axiom_runtime_schema4_postgres_fixture.py:StrictPrivateMappingReaderTests.test_arbitrary_remote_foreign_database_role_options_and_mixed_server_refuse` — execution not claimed.
- `TEST-3565bf7c263bb126`: `tests/axiom_runtime/test_axiom_runtime_schema4_postgres_fixture.py:StrictPrivateMappingReaderTests.test_duplicate_nonfinite_permission_hardlink_symlink_and_missing_refuse` — execution not claimed.
- `TEST-6ae2e1a2ad9f1057`: `tests/axiom_runtime/test_axiom_runtime_schema4_postgres_fixture.py:StrictPrivateMappingReaderTests.test_unprotected_parent_refuses_without_file_changes` — execution not claimed.
- `TEST-d57c53a425c8dafb`: `tests/axiom_runtime/test_axiom_runtime_schema4_postgres_fixture.py:ActualNativePostgresMappingGuards.test_actual_owner_comment_role_version_catalog_and_no_other_clients` — execution not claimed.
- `TEST-0a82166a7a12f581`: `tests/axiom_runtime/test_axiom_runtime_schema4_postgres_fixture.py:ActualNativePostgresMappingGuards.test_foreign_table_refuses_before_any_cleanup_and_preserves_owned_counterprobe` — execution not claimed.
- `TEST-16eb6b3d512fe58e`: `tests/axiom_runtime/test_axiom_runtime_schema4_postgres_fixture.py:ActualNativePostgresMappingGuards.test_wrong_comment_and_schema_version_refuse_without_table_loss` — execution not claimed.
- `TEST-5455fbdacf3b3113`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_exact_actual_DTO18_dependency_and_recorded_projection_preserved` — execution not claimed.
- `TEST-65d8ead81613330d`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_all_known_scopes_and_fully_populated119_SYN_capacity_preserve_every_check` — execution not claimed.
- `TEST-93909e23d859c46e`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_same_parent_report_kind_profile_repo_hash_and_consumed_export_bindings` — execution not claimed.
- `TEST-10fe5cb27c8a5028`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_unknown_private_fields_semantic_commitments_authority_and_duplicate_projection` — execution not claimed.
- `TEST-a745015c0e1e88d3`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_check_sets_reason_pairs_eligibility_and_known_conflict_precedence` — execution not claimed.
- `TEST-69b6aeada4e80cde`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_sparse_missing_proof_checks_and_all_unknown_fail_statuses_preserved` — execution not claimed.
- `TEST-b84c7fc90d43f03e`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_role_catalogue_and_same_family_scope_no_missing_extra_or_duplicate` — execution not claimed.
- `TEST-4e3605bd593cb4d3`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_duplicate_business_record_crossactor_and_late_intake_leave_original_values` — execution not claimed.
- `TEST-3b4739df9678d56f`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_attempts_started_finished_and_conflicts_same_processing_identity` — execution not claimed.
- `TEST-96945c82a07b559b`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_history_conflict_pair_uniqueness_refs_cursor_and_reader_repository` — execution not claimed.
- `TEST-200185cb02a4e8f3`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_complete_row_page_count_and_5MiB_budget_refuses_instead_of_truncating` — execution not claimed.
- `TEST-04b40ac73cf768d6`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_strict_encoded_exact_bytes_nonfinite_depth_cycles_and_nodes_before_serialization` — execution not claimed.
- `TEST-473b85732f6db6cb`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_job_result_legacy_shape_with_new_profile_exact_outcomes` — execution not claimed.
- `TEST-52ce672621a16d92`: `tests/test_native_manual_joined_result.py:NativeManualJoinedCoreTests.test_only_own_fixed_schema_IO_and_exact_5MiB_byte_boundary` — execution not claimed.
- `TEST-1d708ac496416dcb`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_exact_SYN_capacity_fixture_and_all_family_shapes_preserve_every_nested_field` — execution not claimed.
- `TEST-2a77f200f58b8f50`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_strict_discriminator_no_mixed_or_unknown_representation` — execution not claimed.
- `TEST-74fdd40cbbed2fda`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_per_proof_failed_unknown_and_absent_current_are_retained_without_passing_selection` — execution not claimed.
- `TEST-d3abdf2e697c7278`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_full_check_sets_unique_identity_order_scope_and_prefix_reason_are_strict` — execution not claimed.
- `TEST-3195b3f45010dfa9`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_CI_and_composite_references_do_not_cross_categories_or_unknown_scope` — execution not claimed.
- `TEST-eec47ac8e69aa151`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_base_or_group_failure_dominates_unknown_and_model_summary_is_exact` — execution not claimed.
- `TEST-0dbb98734ef376ec`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_reservation_requires_nonempty_roles_all_model_and_every_supplied_proof` — execution not claimed.
- `TEST-2f16ed8f4ed9332a`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_unknown_private_fields_authority_reason_and_duplicate_summary_cannot_leak` — execution not claimed.
- `TEST-595bd540a31c3f18`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_actual_Linked2_row_budget_is_dynamic_complete_and_count_limit_remains20` — execution not claimed.
- `TEST-98ccdf0bafeefe8e`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_new_profile_bound_to_same_parent_report_projection_hash_and_record_semantics` — execution not claimed.
- `TEST-2b3a41186d8145eb`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_new_profile_fixed_schema_only_concurrent_detached_projection` — execution not claimed.
- `TEST-0c08979785c7808d`: `tests/test_requirement_structural_import.py:RequirementStructuralImportTests.test_native_and_formal_markdown_text_docx_have_identical_complete_parsed_binding` — execution not claimed.
- `TEST-c6ec716b7f61b72b`: `tests/test_requirement_structural_import.py:RequirementStructuralImportTests.test_default_and_explicit_v1_keep_old_statement_and_do_not_add_bindings` — execution not claimed.
- `TEST-411d94d91cd839aa`: `tests/test_requirement_structural_import.py:RequirementStructuralImportTests.test_signed_decision_activation_preserve_full_clauses_and_bound_owner_receipts` — execution not claimed.
- `TEST-3c473519ce8d13c8`: `tests/test_requirement_structural_import.py:RequirementStructuralImportTests.test_parser_review_warnings_remain_visible_and_bound` — execution not claimed.
- `TEST-d2e50a56b4f7b988`: `tests/test_requirement_structural_import.py:RequirementStructuralImportTests.test_candidate_duplicate_pdf_and_malformed_structures_publish_nothing` — execution not claimed.
- `TEST-f6657346dcc8baa7`: `tests/test_requirement_structural_import.py:RequirementStructuralImportTests.test_unknown_adapter_refuses_before_creating_a_case` — execution not claimed.
- `TEST-346548adecc0f5c3`: `tests/test_requirement_structural_import.py:RequirementStructuralImportTests.test_shortened_statement_or_changed_binding_refuses_even_unsigned_preview` — execution not claimed.
- `TEST-34796014e40f391b`: `tests/test_requirement_structural_import.py:RequirementStructuralImportTests.test_signature_cannot_move_from_structural_case_to_a_shortened_v1_case` — execution not claimed.
- `TEST-5478799cdb26ae3a`: `tests/axiom_runtime/test_axiom_runtime_source_lineage.py:NativeSourceLineageTests.test_structural_source_import_signed_owner_policy_and_native_effect_are_one_causal_chain` — execution not claimed.
- `TEST-27b48453f4081688`: `tests/test_requirement_structural_import.py:RequirementStructuralImportTests.test_cross_proposal_target_checks_v2_clauses_without_reapproving_historical_admission` — execution not claimed.
- `TEST-16a709f1645f23d2`: `tests/test_axiom_ci_test_plan.py:TestSelection.test_runtime_changes_have_one_full_reference_and_critical_backend_gates` — execution not claimed.
- `TEST-ee9bbc6bb7456f2b`: `tests/test_axiom_ci_test_plan.py:TestSelection.test_installer_credentials_and_deployment_keep_long_vm` — execution not claimed.
- `TEST-ddd8f21d8319e8f6`: `tests/test_axiom_ci_test_plan.py:TestSelection.test_shared_dependencies_workflows_and_unknowns_keep_all_safety_gates_and_one_full` — execution not claimed.
- `TEST-239e83f841a58915`: `tests/test_axiom_ci_test_plan.py:TestSelection.test_only_explicit_explanatory_docs_are_light` — execution not claimed.
- `TEST-db6d77a654a3e99b`: `tests/test_axiom_ci_test_plan.py:TestSelection.test_deleted_renamed_unavailable_diff_cannot_suppress_gates` — execution not claimed.
- `TEST-c764eacc6169e91e`: `tests/test_axiom_ci_test_plan.py:TestSelection.test_ui_keeps_real_packaged_update` — execution not claimed.
- `TEST-3188df55ebfb0644`: `tests/test_axiom_ci_test_plan.py:TestSelection.test_full_mode_ignores_light_change_classification` — execution not claimed.
- `TEST-d1d10da06c17b250`: `tests/test_axiom_ci_test_plan.py:TestSelection.test_api_runtime_lock_is_common_dependency` — execution not claimed.
- `TEST-25ebcb8d0ba33d94`: `tests/test_axiom_ci_test_plan.py:TestSelection.test_long_lived_pr_old_shared_changes_never_force_four_full_suites` — execution not claimed.
- `TEST-6bd4c69bcca0031a`: `tests/test_axiom_ci_test_plan.py:TestSelection.test_previously_filtered_roots_reach_conservative_safety_selection` — execution not claimed.
- `TEST-e700c923c5d62812`: `tests/test_axiom_ci_test_plan.py:TestSelection.test_cli_uses_complete_base_to_current_source_not_latest_push` — execution not claimed.
- `TEST-6831e41a0160a6a5`: `tests/test_axiom_ci_test_plan.py:ResultGates.test_every_required_job_failure_skip_or_cancellation_blocks` — execution not claimed.
- `TEST-8b01b9c5786ea78e`: `tests/test_axiom_ci_test_plan.py:ResultGates.test_missing_and_unexpected_jobs_never_produce_green` — execution not claimed.
- `TEST-156f2b26818f6943`: `tests/test_axiom_ci_test_plan.py:ResultGates.test_only_planned_optional_skip_is_allowed` — execution not claimed.
- `TEST-823d29031f0ed7de`: `tests/test_axiom_ci_test_plan.py:ResultGates.test_release_family_cannot_pass_digest_only_or_foreign_candidate_results` — execution not claimed.
- `TEST-1e1f0c5061036953`: `tests/test_axiom_ci_test_plan.py:ResultGates.test_full_entry_joins_actual_same_candidate_and_requires_both_families` — execution not claimed.
- `TEST-4785b0b21b8c914d`: `tests/test_axiom_ci_test_plan.py:ResultGates.test_source_full_mode_needs_source_identity_but_no_fabricated_rc_receipt` — execution not claimed.
- `TEST-4da03441651d181a`: `tests/test_axiom_ci_test_plan.py:ArtifactBinding.test_real_bytes_and_provider_source_required_without_inventing_signature_qualification` — execution not claimed.
- `TEST-09bf6174c119abd3`: `tests/test_axiom_ci_test_plan.py:SmokeCompleteness.test_selected_genuine_classes_are_nonempty_and_include_crypto_and_bootstrap` — execution not claimed.
- `TEST-bbe4abe3c405d01c`: `tests/test_axiom_ci_test_plan.py:SmokeCompleteness.test_empty_or_partial_discovery_and_wrong_module_fail` — execution not claimed.
- `TEST-1102da12a701c994`: `tests/test_axiom_ci_test_plan.py:SmokeCompleteness.test_skipped_expected_failure_failed_or_incomplete_smoke_cannot_pass` — execution not claimed.
- `TEST-c3c981f84c6a3bd6`: `tests/test_axiom_ci_test_plan.py:WorkflowContract.test_existing_job_ids_and_four_installation_profiles_survive` — execution not claimed.
- `TEST-c948b57904314d11`: `tests/test_axiom_ci_test_plan.py:WorkflowContract.test_full_entry_uses_static_callees_same_resolved_source_and_fail_closed_final_gate` — execution not claimed.
- `TEST-24bd77a4c6176aab`: `tests/test_axiom_ci_test_plan.py:WorkflowContract.test_release_uses_same_run_packet_in_installation_update_and_final_join` — execution not claimed.
- `TEST-6e9794a4b8ee1816`: `tests/test_axiom_ci_test_plan.py:WorkflowContract.test_planner_always_runs_for_every_pull_request_root` — execution not claimed.
- `TEST-db1545a1ecb2db0a`: `tests/test_axiom_ci_test_plan.py:WorkflowContract.test_all_current_source_checkouts_are_pinned_and_record_observed_source` — execution not claimed.
- `TEST-29551c69becd378b`: `tests/test_axiom_ci_test_plan.py:WorkflowContract.test_full_qualifications_have_isolated_noncancelling_concurrency` — execution not claimed.
- `TEST-9217af21b7a14972`: `tests/test_axiom_ci_test_plan.py:WorkflowContract.test_smoke_step_uses_checked_runner_and_full_suite_steps_are_retained` — execution not claimed.
- `TEST-c9ea044a12926cb7`: `tests/test_axiom_ci_test_plan.py:WorkflowContract.test_fork_prs_keep_read_only_permissions_without_secrets_or_privileged_trigger` — execution not claimed.
- `TEST-28c34d193f520ac5`: `tests/test_axiom_ci_test_plan.py:WorkflowContract.test_source_receipt_checks_actual_head_and_distinguishes_workflow_identity` — execution not claimed.
- `TEST-56e7e8fd3381b561`: `tests/test_axiom_ci_test_plan.py:WorkflowContract.test_actual_cli_resolves_git_source_and_rejects_bad_release_inputs` — execution not claimed.
- `TEST-4dda9fbc1248c86d`: `tests/native_linux/test_candidate.py:CandidateArguments.test_default_and_complete_candidate_requests_parse` — execution not claimed.
- `TEST-b8dba796f787201b`: `tests/native_linux/test_candidate.py:CandidateArguments.test_every_partial_group_and_invalid_digest_refuses_before_host_inspection` — execution not claimed.
- `TEST-e3b91b6f48f71380`: `tests/native_linux/test_candidate.py:NativeCandidateAdmission.test_supplied_archive_is_verified_reused_without_build_or_private_key_and_preserved` — execution not claimed.
- `TEST-f51a0dfccd603299`: `tests/native_linux/test_candidate.py:NativeCandidateAdmission.test_default_mode_still_builds_actual_test_signed_package` — execution not claimed.
- `TEST-b119c673fac77e59`: `tests/native_linux/test_candidate.py:NativeCandidateAdmission.test_missing_modified_wrong_digest_or_untrusted_archive_refuses_without_output` — execution not claimed.
- `TEST-fbd11189ef54df7d`: `tests/native_linux/test_candidate.py:NativeCandidateAdmission.test_tampered_signature_refuses_even_with_matching_archive_hash` — execution not claimed.
- `TEST-b4794730ba3948e4`: `tests/native_linux/test_candidate.py:NativeCandidateAdmission.test_validly_signed_same_label_but_foreign_content_or_subset_refuses` — execution not claimed.
- `TEST-3b256f0c8e9fb37f`: `tests/native_linux/test_candidate.py:NativeCandidateAdmission.test_foreign_revision_and_dirty_controller_refuse` — execution not claimed.
- `TEST-030e5ed945ad5dee`: `tests/native_linux/test_candidate.py:NativeCandidateAdmission.test_foreign_web_bytes_mode_or_members_refuse` — execution not claimed.
- `TEST-d889a15bdf1a9c67`: `tests/native_linux/test_candidate.py:NativeCandidateAdmission.test_links_hardlinks_directory_fifo_and_relative_input_refuse_without_blocking` — execution not claimed.
- `TEST-902b2b926e6cfecc`: `tests/native_linux/test_candidate.py:NativeCandidateAdmission.test_final_preservation_rejects_archive_bytes_mode_or_anchor_change` — execution not claimed.
- `TEST-8774ed601cdfac12`: `tests/native_linux/test_candidate.py:NativeCandidateAdmission.test_final_preservation_rejects_independent_registry_change` — execution not claimed.
- `TEST-6958e136f2470747`: `tests/native_linux/test_candidate.py:NativeCandidateAdmission.test_final_preservation_rejects_public_anchor_change` — execution not claimed.
- `TEST-6aa36e318312c81b`: `tests/native_linux/test_ci_candidate_packet.py:ActualCandidatePacketTests.test_actual_signed_bytes_independent_git_roots_and_same_run_survive_transfer` — execution not claimed.
- `TEST-f3a20e4c864bd391`: `tests/native_linux/test_ci_candidate_packet.py:ActualCandidatePacketTests.test_matching_hash_of_unsigned_nonarchive_is_not_a_release_admission` — execution not claimed.
- `TEST-32b36dc4de2f1d32`: `tests/native_linux/test_ci_candidate_packet.py:ActualCandidatePacketTests.test_received_packet_cannot_supply_trust_or_borrow_another_run` — execution not claimed.
- `TEST-084aec3ec588f9c3`: `tests/native_linux/test_ci_candidate_packet.py:ActualCandidatePacketTests.test_changed_reviewed_profile_or_public_key_refuses` — execution not claimed.
- `TEST-53b46120f7cd89fc`: `tests/native_linux/test_ci_candidate_packet.py:ActualCandidatePacketTests.test_results_require_actual_matching_install_and_update_summary` — execution not claimed.
- `TEST-e256ad75d6f1cff2`: `tests/native_linux/test_ci_candidate_packet.py:ActualCandidatePacketTests.test_failed_or_rebuilt_summary_cannot_be_a_supplied_rc_success` — execution not claimed.
- `TEST-2f23496daba8a20c`: `tests/test_axiom_ci_test_plan.py:WorkflowContract.test_full_entry_refuses_control_character_output_injection_before_checkout` — execution not claimed.
- `TEST-3bafa23d1c9ad6ce`: `tests/native_linux/test_ci_candidate_packet.py:ActualCandidatePacketTests.test_each_installation_requires_current_source_actual_profile_and_complete_checks` — execution not claimed.
- `TEST-7e70c88fb7923660`: `tests/test_ci_artifact_qualification.py:CompletedArtifactQualificationTests.test_running_newest_source_is_skipped_for_completed_older_source` — execution not claimed.
- `TEST-3781ceb04b085fba`: `tests/test_ci_artifact_qualification.py:CompletedArtifactQualificationTests.test_all_unavailable_reports_specific_fault_without_retry` — execution not claimed.
- `TEST-01b2da08207b74ab`: `tests/test_ci_artifact_qualification.py:CompletedArtifactQualificationTests.test_completed_run_without_completed_catalog_job_is_skipped` — execution not claimed.
- `TEST-47d4e4cc673e38c4`: `tests/test_ci_artifact_qualification.py:CompletedArtifactQualificationTests.test_completed_path_preserves_exact_attempt_revision_and_digest` — execution not claimed.
- `TEST-773d09aaf2e2a977`: `tests/test_ci_artifact_qualification.py:CompletedArtifactQualificationTests.test_candidate_budget_does_not_visit_eleventh_entry` — execution not claimed.
- `TEST-ceec9b6c97541bae`: `tests/test_ci_artifact_qualification.py:CompletedArtifactQualificationTests.test_incomplete_or_changed_catalog_is_not_accepted` — execution not claimed.
- `TEST-fa75ea0cc3600c8f`: `tests/test_ci_artifact_qualification.py:CompletedArtifactQualificationTests.test_invalid_artifact_rows_are_skipped_before_provider_requests` — execution not claimed.
- `TEST-22e99c18acb4f318`: `tests/test_ci_artifact_qualification.py:CompletedArtifactQualificationTests.test_provider_failure_propagates_instead_of_switching_credentials` — execution not claimed.
- `TEST-f498579e34c8ebaa`: `tests/test_ci_artifact_qualification.py:NegativeArtifactQualificationTests.test_exact_refusals_use_distinct_revision_actual_catalog_and_private_invalid_credential` — execution not claimed.
- `TEST-95e2ee473c218d4d`: `tests/test_ci_artifact_qualification.py:NegativeArtifactQualificationTests.test_unexpected_success_in_either_negative_job_never_passes` — execution not claimed.
- `TEST-737e23e88b8f75f8`: `tests/test_ci_artifact_qualification.py:NegativeArtifactQualificationTests.test_wrong_reason_cancellation_unknown_or_partial_capture_never_passes` — execution not claimed.
- `TEST-91d59985dcb3b3df`: `tests/test_ci_artifact_qualification.py:NegativeArtifactQualificationTests.test_wrong_job_result_cannot_stand_in_for_the_requested_negative` — execution not claimed.
- `TEST-17a2245c6f47e2b9`: `tests/test_ci_artifact_qualification.py:NegativeArtifactQualificationTests.test_catalog_failure_missing_original_selection_or_active_job_refuses` — execution not claimed.
- `TEST-3a415c810addfcd5`: `tests/test_ci_artifact_qualification.py:NegativeArtifactQualificationTests.test_only_actual_401_counts_as_invalid_credential_refusal` — execution not claimed.
- `TEST-8f50e1b87296b4f8`: `tests/test_ci_artifact_qualification.py:NegativeArtifactQualificationTests.test_unexpected_exceptions_propagate_and_are_sanitized_without_secret_output` — execution not claimed.
- `TEST-d5d99d4df88d4327`: `tests/test_ci_artifact_qualification.py:NegativeArtifactQualificationTests.test_matching_refusal_with_evidence_side_effect_is_not_a_pass` — execution not claimed.
- `TEST-5a0e80fcc2172ce8`: `tests/test_ci_artifact_qualification.py:NegativeArtifactQualificationTests.test_existing_application_registry_and_adapter_emit_exact_reasons_with_gets_only` — execution not claimed.
- `TEST-c917a9f3edcd0e76`: `tests/axiom_runtime/test_axiom_runtime_source_bridge_operating.py:SourceBridgeOperatingTests.test_source_owner_policy_worker_findings_and_original_graph_are_readable_after_fresh_restore` — execution not claimed.
- `TEST-d63954d8518195dc`: `tests/axiom_runtime/test_axiom_runtime_source_bridge_postgresql.py:SourceBridgePostgreSQLTests.test_source_owner_policy_api_graph_survives_signed_fresh_postgresql_restore` — execution not claimed.
- `TEST-fe954bae77a313b5`: `tests/axiom_runtime/test_axiom_runtime_operating_profile.py:OperatingProfileQualificationTests.test_private_check_config_is_not_database_health_and_db_failure_is_bounded` — execution not claimed.
- `TEST-67ba2878fe862bb4`: `tests/axiom_runtime/test_axiom_runtime_operating_profile.py:OperatingProfileQualificationTests.test_authenticated_profile_separate_cli_worker_and_liveness_during_db_service_failure` — execution not claimed.
- `TEST-e69dc84d2483949f`: `tests/axiom_runtime/test_axiom_runtime_operating_profile.py:OperatingProfileQualificationTests.test_named_configured_original_object_limit_is_actual_and_staging_is_not_completion` — execution not claimed.
- `TEST-4af67050fdc11992`: `tests/test_open_gap_report.py:OpenGapReportTests.test_draft_remains_a_report_only_finding` — execution not claimed.
- `TEST-2fc1fd0ef6d5589c`: `tests/test_open_gap_report.py:OpenGapReportTests.test_zero_gaps_keeps_csv_contract_and_replaces_previous_findings` — execution not claimed.
- `TEST-0d3602001a16a0b0`: `tests/test_document_consistency_projection.py:ProjectionDecisionTests.test_complete_bound_decisions_in_any_order` — execution not claimed.
- `TEST-d678a75a1669fc8d`: `tests/test_document_consistency_view.py:DocumentConsistencyViewTests.test_projection_is_an_explicit_allowlist` — execution not claimed.
- `TEST-09d23475bfd873cc`: `tests/test_document_consistency_view.py:DocumentConsistencyViewTests.test_one_time_public_snapshot_is_redacted_and_stale_after_source_approval` — execution not claimed.
- `TEST-babd21fa76c9f030`: `tests/test_document_consistency_projection.py:ProjectionDecisionTests.test_missing_duplicate_and_incomplete_decisions_are_refused` — execution not claimed.
- `TEST-a5c4fe8bf0f08b5a`: `tests/test_document_consistency_projection.py:ProjectionDecisionTests.test_unknown_stale_or_invalid_decisions_are_refused` — execution not claimed.
- `TEST-330fb0189f53b465`: `tests/test_document_consistency_view.py:DocumentConsistencyViewTests.test_semantic_prose_and_evidence_never_enter_public_projection` — execution not claimed.
- `TEST-e2b2b8191071fb03`: `tests/test_document_consistency_view.py:DocumentConsistencyViewTests.test_manifest_or_source_change_marks_projection_stale` — execution not claimed.
- `TEST-a7cefefc58938711`: `tests/axiom_runtime/test_axiom_runtime_document_review.py:InstalledDocumentReviewTests.test_signed_snapshot_stays_stale_without_git` — execution not claimed.
- `TEST-a92e6119765ead24`: `tests/axiom_runtime/test_axiom_runtime_document_review.py:InstalledDocumentReviewTests.test_private_decisions_project_without_installation_writes` — execution not claimed.
- `TEST-1f8d1c2e4d83e738`: `tests/axiom_runtime/test_axiom_runtime_document_review.py:InstalledDocumentReviewTests.test_invalid_identity_tamper_and_untrusted_inputs_refused` — execution not claimed.
- `TEST-6dabe89ef405c19b`: `tests/axiom_runtime/test_axiom_runtime_document_review.py:InstalledDocumentReviewTests.test_partial_or_stale_reviews_never_fall_back_to_saved_snapshot` — execution not claimed.
- `TEST-176efba6c46c5501`: `tests/axiom_runtime/test_axiom_runtime_document_review.py:InstalledDocumentReviewTests.test_signed_but_incomplete_register_population_is_refused` — execution not claimed.
- `TEST-7ae55282dc2fa5a0`: `tests/test_document_consistency_projection.py:ProjectionDecisionTests.test_ambiguous_findings_and_substituted_manifest_are_refused` — execution not claimed.
- `TEST-8948314a6ef9065f`: `tests/test_reconcile_documentation_after_merge.py:DocumentationRefreshTests.test_git_range_refreshes_api_and_deployment_changes_individually` — execution not claimed.
- `TEST-b9644244ba47268d`: `tests/test_reconcile_documentation_after_merge.py:DocumentationRefreshTests.test_git_range_retains_removal_when_moved_to_docs_and_unicode_paths` — execution not claimed.
- `TEST-7a52ff5d4872b990`: `tests/test_reconcile_documentation_after_merge.py:DocumentationRefreshTests.test_workflow_command_reports_required_only_for_implementation` — execution not claimed.
- `TEST-e0eddf5bb51f0c67`: `tests/test_reconcile_documentation_after_merge.py:DocumentationRefreshTests.test_git_range_skips_api_documentation_without_writes` — execution not claimed.
- `TEST-c90aafd95a6a6dfa`: `tests/test_reconcile_documentation_after_merge.py:DocumentationRefreshTests.test_malformed_inventory_markers_leave_all_surfaces_untouched` — execution not claimed.
- `TEST-222714a8b04b23f3`: `tests/test_reconcile_documentation_after_merge.py:DocumentationRefreshTests.test_reserved_markers_in_proposal_rejected_and_strange_paths_stay_one_line` — execution not claimed.
- `TEST-c162b26f2fbfd43b`: `tests/test_demo_scenarios.py:DemoScenarioTests.test_examples_use_one_policy_evaluation_per_control_report` — execution not claimed.
- `TEST-50f0f7a36127b188`: `tests/test_demo_scenarios.py:DemoScenarioTests.test_control_error_never_becomes_a_finding_or_pass` — execution not claimed.
- `TEST-d5e0ff2b900ce338`: `tests/test_demo_scenarios.py:DemoScenarioTests.test_missing_extra_or_inconsistent_results_are_rejected` — execution not claimed.
- `TEST-9423a1ef2b22f851`: `tests/test_demo_scenarios.py:DemoScenarioTests.test_foreign_input_cannot_be_substituted` — execution not claimed.
- `TEST-610458cec7ae5306`: `tests/test_demo_scenarios.py:DemoScenarioTests.test_failed_second_evaluation_does_not_replace_first_summary` — execution not claimed.
- `TEST-4a28bc29ac239ae8`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_review_queue_distinguishes_legacy_locators_without_reclassifying_them` — execution not claimed.
- `TEST-a6449ffa550fa552`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_review_queue_withholds_analysis_for_changed_missing_and_ambiguous_declarations` — execution not claimed.
- `TEST-4881b60c6a5fb7b8`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_review_queue_does_not_select_one_of_two_source_declarations` — execution not claimed.
- `TEST-26d9e5ffdebbac33`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_review_queue_rechecks_admission_and_excludes_decided_rows` — execution not claimed.
- `TEST-a01b7bc4290946fe`: `tests/test_requirement_structural_import.py:RequirementStructuralImportTests.test_review_queue_reuses_the_bound_adapter_and_retains_all_clauses` — execution not claimed.
- `TEST-4f6c7395f6f2d3b6`: `tests/test_ha_architecture_diagnostic.py:DirectCheckoutTests.test_synthetic_archive_preserves_findings_and_never_grants_authority` — execution not claimed.
- `TEST-b13fc7a2c696b246`: `tests/test_ha_architecture_diagnostic.py:DirectCheckoutTests.test_rejects_foreign_or_incomplete_producer_and_artifact` — execution not claimed.
- `TEST-5061c02b41462305`: `tests/test_ha_architecture_diagnostic.py:DirectCheckoutTests.test_rejects_changed_provider_pages_at_readback` — execution not claimed.
- `TEST-391ae093f68b825b`: `tests/test_ha_architecture_diagnostic.py:DirectCheckoutTests.test_rejects_ambiguous_or_mismatched_log` — execution not claimed.
- `TEST-cd04da2cdb75c811`: `tests/test_ha_architecture_diagnostic.py:DirectCheckoutTests.test_rejects_wrong_input_extra_member_and_opa_conflict` — execution not claimed.
- `TEST-2aaa0efffc1b2388`: `tests/test_ha_architecture_diagnostic.py:DirectCheckoutTests.test_no_output_on_interruption_or_forbidden_destination` — execution not claimed.
- `TEST-e6d8e673076e6b6f`: `tests/test_ha_architecture_diagnostic.py:DirectCheckoutTests.test_cli_rejects_mixed_authority_before_network` — execution not claimed.
- `TEST-6d343ca7f6051e6e`: `tests/test_ha_architecture_diagnostic.py:DirectCheckoutTests.test_gh_reader_limits_and_reaps_real_subprocesses` — execution not claimed.
- `TEST-bf63d3a08a0c6b4c`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_fresh_export_reads_preserve_signed_file_set_without_bytecode_flag` — execution not claimed.
- `TEST-1b3aad0e9f4d3ab5`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_reader_shares_lock_and_withholds_output_on_writer_or_journal` — execution not claimed.
- `TEST-cfd74910fc47ee5d`: `tests/test_requirement_lifecycle_operator.py:RequirementLifecycleOperatorTests.test_report_discards_buffer_if_first_writer_appears` — execution not claimed.
- `TEST-7203f0a88ab55e85`: `tests/test_requirement_publication.py:RequirementPublicationTests.test_snapshot_rechecks_inputs_with_and_without_existing_lock` — execution not claimed.
- `TEST-1d4ae046179e66c4`: `tests/test_requirement_publication.py:RequirementPublicationTests.test_snapshot_refuses_unsafe_state_and_staged_writes` — execution not claimed.
- `TEST-0fd0301c09f01394`: `tests/test_lifecycle_architecture_candidates.py:ArchitectureCandidateTests.test_actual_architecture_producer_output_adapts_without_marker_inference` — execution not claimed.
- `TEST-9fa9981c4d704383`: `tests/test_lifecycle_architecture_candidates.py:ArchitectureCandidateTests.test_three_messages_are_two_gate_outcomes_not_three_marker_findings` — execution not claimed.
- `TEST-83781033dbb96ebe`: `tests/test_lifecycle_candidate_output.py:CandidateOutputTests.test_isolated_commands_leave_installation_intact_and_reproduce_both_examples` — execution not claimed.
- `TEST-fd2d555e39691e48`: `tests/test_lifecycle_architecture_candidates.py:ArchitectureCandidateTests.test_tampering_and_future_observation_are_rejected` — execution not claimed.
- `TEST-74e052c062dadab4`: `tests/test_lifecycle_architecture_candidates.py:ArchitectureCandidateTests.test_duplicate_missing_and_unknown_gates_are_rejected` — execution not claimed.
- `TEST-89f18d347c8392b2`: `tests/test_lifecycle_candidate_output.py:CandidateOutputTests.test_rejects_input_aliases_and_links_to_unrelated_files` — execution not claimed.
- `TEST-a6790dab8f40f49c`: `tests/test_lifecycle_candidate_output.py:CandidateOutputTests.test_failed_stage_preserves_existing_output_and_removes_partial_file` — execution not claimed.
- `TEST-74113a2544ca4503`: `tests/test_lifecycle_candidate_output.py:CandidateOutputTests.test_rechecks_output_after_adapter_returns` — execution not claimed.
- `TEST-0d82e94b6bd1cb50`: `tests/test_lifecycle_candidate_output.py:CandidateOutputTests.test_exclusive_capture_preserves_concurrent_result` — execution not claimed.
- `TEST-7e2a47bd80b3b6db`: `tests/test_lifecycle_devsecops_candidates.py:DevSecOpsCandidateTests.test_existing_red_and_green_producer_reports_map_all_explicit_rows` — execution not claimed.
- `TEST-e4f28bf48ecf06f5`: `tests/test_lifecycle_devsecops_candidates.py:DevSecOpsCandidateTests.test_each_declared_status_and_source_pointer_is_retained` — execution not claimed.
- `TEST-b7a7a04dd9c6a529`: `tests/test_lifecycle_devsecops_candidates.py:DevSecOpsCandidateTests.test_digest_context_and_time_conflicts_are_rejected` — execution not claimed.
- `TEST-6319e4ca33177350`: `tests/test_lifecycle_devsecops_candidates.py:DevSecOpsCandidateTests.test_summary_only_or_text_cannot_invent_control_candidates` — execution not claimed.
- `TEST-b9786094f6a2ee3b`: `tests/axiom_runtime/test_axiom_runtime_packaging.py:RuntimePackagingTests.test_installed_lifecycle_contract_and_demos_use_only_named_synthetic_data` — execution not claimed.
- `TEST-f2b424c876313574`: `tests/axiom_runtime/test_axiom_runtime_packaging.py:RuntimePackagingTests.test_incomplete_synthetic_lifecycle_resources_cannot_be_signed` — execution not claimed.
- `TEST-50d4125f35f97cc2`: `tests/test_lifecycle_demo_boundaries.py:DemoBoundaryTests.test_replay_validates_both_reports_and_rejects_modified_views` — execution not claimed.
- `TEST-a438b9b0a5acd7bf`: `tests/test_lifecycle_demo_boundaries.py:DemoBoundaryTests.test_conflicting_outputs_fail_before_either_history_starts` — execution not claimed.
- `TEST-ee340fc1210ea22f`: `tests/test_governance_lifecycle_exceptions.py:LifecycleExceptionTests.test_demo_rebuild_expiry_and_historical_replay_are_deterministic` — execution not claimed.
- `TEST-e33844e77ccc87f7`: `tests/test_governance_lifecycle_closure.py:LifecycleClosureTests.test_demo_and_explicit_time_rebuild_preserve_history` — execution not claimed.
- `TEST-2e00c7a7f8833abd`: `tests/test_governance_lifecycle_contracts.py:LifecycleContractTests.test_p01_complete_packet_has_valid_contracts_and_prerequisites` — execution not claimed.
- `TEST-d6308af031703e4a`: `tests/test_lifecycle_demo_boundaries.py:DemoBoundaryTests.test_contract_reader_refuses_duplicate_members_before_projection` — execution not claimed.
- `TEST-70a03c31b4c6ee17`: `tests/test_governance_lifecycle_contracts.py:LifecycleContractTests.test_p07_snapshot_tampering_and_missing_resources_rejected` — execution not claimed.
- `TEST-552f7b3c68057ccb`: `tests/test_governance_lifecycle_kernel.py:LifecycleKernelTests.test_git_prefix_rejects_modified_deleted_or_reprofiled_history` — execution not claimed.
- `TEST-3da6cca349935869`: `tests/test_governance_lifecycle_kernel.py:LifecycleKernelTests.test_current_index_cannot_hide_later_history_or_invent_counts` — execution not claimed.
- `TEST-a7ebca64d4a857af`: `tests/test_publication_handoff.py:PublicationHandoffTests.test_preview_keeps_all_six_products_and_site_unchanged` — execution not claimed.
- `TEST-446f2d12f91e832d`: `tests/test_publication_handoff.py:PublicationHandoffTests.test_site_contains_the_checked_bytes_and_five_resolving_downloads` — execution not claimed.
- `TEST-844a87923e7b5412`: `tests/test_publication_handoff.py:PublicationHandoffTests.test_wrong_revision_inputs_and_duplicate_metadata_stop_preview` — execution not claimed.
- `TEST-6937f9510ff959df`: `tests/test_publication_handoff.py:PublicationHandoffTests.test_dirty_source_is_rejected_even_with_matching_metadata` — execution not claimed.
- `TEST-b16cdf99357267d0`: `tests/test_publication_handoff.py:PublicationHandoffTests.test_rehashed_wrong_requirement_index_cannot_reach_site` — execution not claimed.
- `TEST-5f2e651296630729`: `tests/test_publication_handoff.py:PublicationHandoffTests.test_mutated_export_missing_product_and_extra_file_stop_both_routes` — execution not claimed.
- `TEST-73414b0086977d80`: `tests/test_publication_handoff.py:PublicationHandoffTests.test_linked_inputs_and_destination_are_refused` — execution not claimed.
- `TEST-1f0f05ab22fd1592`: `tests/test_publication_handoff.py:PublicationHandoffTests.test_invalid_page_and_stale_bundle_are_preserved` — execution not claimed.
- `TEST-5adf97628623b508`: `tests/test_publication_handoff.py:PublicationHandoffTests.test_workflows_verify_before_upload_and_keep_publication_guards` — execution not claimed.
- `TEST-d9f76b377dc2cfdb`: `tests/test_governance_lifecycle_overview.py:LifecycleOverviewTests.test_checked_in_overview_is_exact_replay_with_separate_scenario_identity` — execution not claimed.
- `TEST-cc38509ad1298a5a`: `tests/test_governance_lifecycle_overview.py:LifecycleOverviewTests.test_closure_completion_and_reopening_are_distinct` — execution not claimed.
- `TEST-1f60ca7f016aa147`: `tests/test_governance_lifecycle_overview.py:LifecycleOverviewTests.test_recording_time_controls_visibility_and_preserves_source_digests` — execution not claimed.
- `TEST-2eaacf7adeb690ba`: `tests/test_governance_lifecycle_overview.py:LifecycleOverviewTests.test_before_first_event_is_empty_and_has_no_inferred_coverage` — execution not claimed.
- `TEST-fff8992463ce6ab8`: `tests/test_governance_lifecycle_overview.py:LifecycleOverviewTests.test_invalid_future_suffix_cannot_be_hidden_by_earlier_cutoff` — execution not claimed.
- `TEST-b1d3f7b3ce0935b3`: `tests/test_governance_lifecycle_overview.py:LifecycleOverviewTests.test_schema_rejects_live_claims_negative_counts_and_extra_totals` — execution not claimed.
- `TEST-1648aff25254514f`: `tests/test_governance_lifecycle_overview.py:LifecycleOverviewTests.test_missing_scenario_cannot_be_reported_as_empty` — execution not claimed.
- `TEST-edc30d24d5f773d6`: `tests/test_governance_lifecycle_overview.py:LifecycleOverviewTests.test_generator_protects_history_models_and_output_aliases` — execution not claimed.
- `TEST-01f4ed50868f5dbf`: `tests/test_governance_lifecycle_overview.py:LifecycleOverviewTests.test_deterministic_generation_and_validation_rejects_stale_or_tampered_output` — execution not claimed.
- `TEST-2c085e469a323133`: `tests/test_installed_lifecycle_overview.py:InstalledOverviewTests.test_isolated_overview_reproduces_three_separate_report_only_scenarios` — execution not claimed.
- `TEST-b554ddf88d7370aa`: `tests/test_installed_lifecycle_overview.py:InstalledOverviewTests.test_earlier_cutoff_projects_history_instead_of_copying_the_snapshot` — execution not claimed.
- `TEST-e4c2e6d06b66a7a0`: `tests/test_installed_lifecycle_overview.py:InstalledOverviewTests.test_no_default_output_or_link_can_change_the_installation` — execution not claimed.
- `TEST-d2ebda4bfb8802ed`: `tests/test_installed_lifecycle_overview.py:InstalledOverviewTests.test_mixed_history_and_missing_checkout_never_trigger_reconstruction` — execution not claimed.
- `TEST-38044e5a5a2df712`: `tests/test_installed_lifecycle_overview.py:InstalledOverviewTests.test_changed_projection_blocks_earlier_export_and_preserves_destinations` — execution not claimed.
- `TEST-b2e21fb511944695`: `tests/test_installed_lifecycle_overview.py:InstalledOverviewTests.test_identical_export_names_are_rejected_before_projection` — execution not claimed.
- `TEST-3c9805a088c45794`: `tests/test_governance_lifecycle_viewer.py:LifecycleViewerTests.test_checked_in_html_is_exact_verified_overview_and_has_one_app_script` — execution not claimed.
- `TEST-b48f3dfe8a6aec73`: `tests/test_governance_lifecycle_viewer.py:LifecycleViewerTests.test_csp_matches_exact_script_and_denies_network_forms_and_external_assets` — execution not claimed.
- `TEST-9200e6c75aa2a6b2`: `tests/test_governance_lifecycle_viewer.py:LifecycleViewerTests.test_untrusted_text_roundtrips_without_creating_html_or_executable_scripts` — execution not claimed.
- `TEST-cf0fa2baedee3714`: `tests/test_governance_lifecycle_viewer.py:LifecycleViewerTests.test_output_cannot_overwrite_inputs_or_official_viewer_including_symlinks` — execution not claimed.
- `TEST-4880626030d8f384`: `tests/test_governance_lifecycle_viewer.py:LifecycleViewerTests.test_generation_rejects_forged_overview_before_touching_existing_output` — execution not claimed.
- `TEST-88e88b2827d80a1a`: `tests/test_governance_lifecycle_viewer.py:LifecycleViewerTests.test_validation_rejects_modified_html_even_if_embedded_data_is_unchanged` — execution not claimed.
- `TEST-651874e3a6e9be5c`: `tests/test_installed_lifecycle_overview.py:InstalledOverviewTests.test_viewer_is_rendered_from_verified_scenarios_without_an_installed_html_copy` — execution not claimed.
- `TEST-551dc747bc6b5f1c`: `tests/test_installed_lifecycle_overview.py:InstalledOverviewTests.test_missing_demo_input_preserves_viewer_and_cleans_up` — execution not claimed.
- `TEST-7ed36a188788cd66`: `tests/test_installed_lifecycle_overview.py:InstalledOverviewTests.test_stale_report_stops_viewer_before_writing` — execution not claimed.
- `TEST-733695dda31b78d9`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_preflight_replays_original_capture_directory_without_writes` — execution not claimed.
- `TEST-b55835fedca56a2b`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_preflight_rejects_changed_provider_inventory_and_unpinned_profile` — execution not claimed.
- `TEST-4794c3e710e25dd7`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_observation_replay_is_idempotent_and_conflict_is_quarantined` — execution not claimed.
- `TEST-638edc80eafa828c`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_observation_rejects_stale_initial_capture_and_missing_history` — execution not claimed.
- `TEST-1f2b0feebff4416b`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_preparation_binds_current_scope_subject_and_revision_without_consent` — execution not claimed.
- `TEST-9483f7f6a0103fd6`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_preparation_refuses_missing_failure_history_and_stale_evidence` — execution not claimed.
- `TEST-9a5855bc7d362f5b`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_action_and_withdrawal_are_replayed_without_modifying_input` — execution not claimed.
- `TEST-815e58511b0edd5a`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_action_refuses_stale_head_or_wrong_subject` — execution not claimed.
- `TEST-fd1b1a61f1a6edca`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_consumer_replays_supplied_closure_with_independent_policy_evaluation` — execution not claimed.
- `TEST-3b1fdbdc4f03b451`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_consumer_rejects_missing_prefix_wrong_scope_and_substituted_policy` — execution not claimed.
- `TEST-020ea17ffffffd64`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_refresh_and_duplicate_emit_only_exclusive_external_review_history` — execution not claimed.
- `TEST-c74a35f840edf3e9`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_refresh_refuses_truncation_edited_content_and_substituted_digest` — execution not claimed.
- `TEST-1ae2fc8d8ef05b7b`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_prepare_cli_only_returns_a_draft_for_the_selected_consumer` — execution not claimed.
- `TEST-4f7dfe05bab7dd2d`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_action_cli_rejects_an_invalid_snapshot_without_creating_a_candidate` — execution not claimed.
- `TEST-1d0264ef0c0f7463`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_capture_alias_and_internal_output_refused_before_replay` — execution not claimed.
- `TEST-f3a34fe4c93973cc`: `tests/test_documentation_refresh_publication.py:DocumentationPublicationTests.test_create_and_reuse_only_identical_draft_then_dispatch_five_checks` — execution not claimed.
- `TEST-e069efcbe40cfd82`: `tests/test_documentation_refresh_publication.py:DocumentationPublicationTests.test_refuse_different_parent_tree_draft_branch_repo_or_target` — execution not claimed.
- `TEST-929a0d0fc98b6f0f`: `tests/test_documentation_refresh_publication.py:DocumentationPublicationTests.test_branch_races_or_orphan_never_overwrite_remote` — execution not claimed.
- `TEST-f348734ce8442cda`: `tests/test_documentation_refresh_publication.py:DocumentationPublicationTests.test_stop_dispatch_after_head_changes` — execution not claimed.
- `TEST-c9c7d089204bcab1`: `tests/test_documentation_refresh_publication.py:DocumentationPublicationTests.test_reject_invalid_context_symlinks_and_changed_remote` — execution not claimed.
- `TEST-2121aee216564296`: `tests/test_documentation_refresh_publication.py:DocumentationPublicationTests.test_refuse_wrong_provider_tree_or_moved_branch_before_dispatch` — execution not claimed.
- `TEST-c6436fea91738416`: `tests/test_documentation_refresh_publication.py:DocumentationWriterAssessmentTests.test_only_reviewed_workflow_and_writer_bytes_are_recognized` — execution not claimed.
- `TEST-0e930d8b630ed33f`: `tests/test_reconcile_documentation_after_merge.py:DocumentationRefreshTests.test_automatic_range_keeps_earlier_rebased_implementation_and_squash` — execution not claimed.
- `TEST-678c542217ae7fdb`: `tests/test_reconcile_documentation_after_merge.py:DocumentationRefreshTests.test_automatic_range_rejects_missing_stale_and_unrelated_event_data` — execution not claimed.
- `TEST-9601aed1104d4d82`: `tests/axiom_runtime/test_axiom_runtime_providers.py:ProviderRegistryTests.test_github_checks_uploaded_blob_before_creating_tree` — execution not claimed.
- `TEST-e55d4f1cbb2089c5`: `tests/axiom_runtime/test_axiom_runtime_providers.py:ProviderRegistryTests.test_github_verifies_each_blob_observation_before_draft_and_on_retry` — execution not claimed.
- `TEST-b6eb63166e823220`: `tests/test_axiom_lifecycle_index_types.py:LifecycleIndexTypeTests.test_accepts_reordered_equivalent_indexes` — execution not claimed.
- `TEST-e9adde2ef5e1f327`: `tests/test_axiom_lifecycle_index_types.py:LifecycleIndexTypeTests.test_rejects_equal_python_values_with_different_json_types` — execution not claimed.
- `TEST-6feab7067a80d660`: `tests/test_axiom_lifecycle_index_types.py:LifecycleIndexTypeTests.test_rejects_missing_duplicate_and_stale_index` — execution not claimed.
- `TEST-a9ee9c2eee8cf203`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_large_record_validates_each_independent_document_once` — execution not claimed.
- `TEST-0fcfcdf2e541dbf8`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_enclosing_contracts_cover_nested_structure_and_limits` — execution not claimed.
- `TEST-1aa63f145ee0764f`: `tests/test_native_manual_joined_result.py:NativeManualLinked2CoreTests.test_nested_schema_and_semantic_drift_rejected_on_fresh_reads` — execution not claimed.
- `TEST-bc00296ce1c772dc`: `tests/axiom_runtime/test_axiom_runtime_measured_action.py:MeasuredActionTests.test_operator_cli_rechecks_bound_request_without_writes_or_authority` — execution not claimed.
- `TEST-65561c24b7e79177`: `tests/axiom_runtime/test_axiom_runtime_measured_action.py:MeasuredActionTests.test_superseded_attempt_changed_main_and_catalog_are_rejected` — execution not claimed.
- `TEST-520991bc131a897f`: `tests/axiom_runtime/test_axiom_runtime_measured_action.py:MeasuredActionTests.test_every_manifest_clock_must_be_current` — execution not claimed.
- `TEST-17367ffab4de1e19`: `tests/axiom_runtime/test_axiom_runtime_measured_action.py:MeasuredActionTests.test_revocation_expiry_and_request_mismatch_fail_closed` — execution not claimed.
- `TEST-e3e4be0b80942db3`: `tests/axiom_runtime/test_axiom_runtime_measured_action.py:MeasuredActionTests.test_operator_cli_compares_two_real_jobs_and_binds_the_review` — execution not claimed.
- `TEST-d09d96acbd054d49`: `tests/axiom_runtime/test_axiom_runtime_measured_action.py:MeasuredActionTests.test_different_run_keeps_finding_but_not_delivery_or_request` — execution not claimed.
- `TEST-4baf778cc867ed7c`: `tests/axiom_runtime/test_axiom_runtime_measured_action.py:MeasuredActionTests.test_conflicting_redelivery_and_foreign_producer_are_refused` — execution not claimed.
- `TEST-475c38da29b3b196`: `tests/axiom_runtime/test_axiom_runtime_measured_action.py:MeasuredActionTests.test_no_self_comparison_wrong_job_or_legacy_digest` — execution not claimed.
- `TEST-5683abb90e5fefce`: `tests/axiom_runtime/test_axiom_runtime_providers.py:ProviderRegistryTests.test_github_checks_target_ref_before_preparation_and_delivery` — execution not claimed.
- `TEST-9c8671d3d545f491`: `tests/axiom_runtime/test_axiom_runtime_providers.py:ProviderRegistryTests.test_github_stops_writes_at_first_contradictory_commit_or_ref` — execution not claimed.
- `TEST-e3b49a064633de51`: `tests/axiom_runtime/test_axiom_runtime_providers.py:ProviderRegistryTests.test_github_refuses_null_source_ref_and_changed_commit_tree_on_readback` — execution not claimed.
- `TEST-f60fdaee5b0de50f`: `tests/axiom_runtime/test_axiom_runtime_providers.py:ProviderRegistryTests.test_github_rechecks_both_refs_and_comparison_on_reconciliation` — execution not claimed.
- `TEST-7f19ce85ca9e751c`: `tests/test_repository_sbom.py:RepositorySbomTests.test_generation_writes_sbom_and_metadata_only_when_branch_is_stable` — execution not claimed.
- `TEST-39f7de14fca98460`: `tests/test_repository_sbom.py:RepositorySbomTests.test_generation_refuses_stale_or_non_default_branch_commits` — execution not claimed.
- `TEST-722b14143e1c9b27`: `tests/test_repository_sbom.py:RepositorySbomTests.test_generation_fails_if_default_branch_moves_before_artifact_write` — execution not claimed.
- `TEST-9ce32557fa2a56d5`: `tests/test_repository_sbom.py:RepositorySbomWorkflowTests.test_workflow_stages_only_the_matching_document_and_commit_metadata` — execution not claimed.
- `TEST-9ea4de63660fae0a`: `tests/test_repository_sbom.py:RepositorySbomWorkflowTests.test_workflow_stops_without_artifacts_on_branch_drift_or_foreign_document` — execution not claimed.
- `TEST-3f8b998a27495591`: `tests/test_harmonized_requirements.py:PublicArtifactHygieneTests.test_scans_every_input_including_wide_xml_and_binary_attachments` — execution not claimed.
- `TEST-4147d38ce35a584a`: `tests/test_harmonized_requirements.py:PublicArtifactHygieneTests.test_detects_forbidden_term_in_office_xml_without_printing_the_term` — execution not claimed.
- `TEST-8fb52169ac7a0baf`: `tests/test_harmonized_requirements.py:PublicArtifactHygieneTests.test_refuses_missing_directory_malformed_or_undecodable_inputs_even_after_clean_file` — execution not claimed.
- `TEST-e51ee1b675caf55f`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshWorkflowTests.test_dependency_review_supports_dispatched_automation_branches` — execution not claimed.
- `TEST-5fc0478633bb029a`: `tests/test_dependency_review_scope.py:DependencyReviewScopeTests.test_lockfile_alone_requires_review_on_addition_and_deletion` — execution not claimed.
- `TEST-5b86035707574aed`: `tests/test_dependency_review_scope.py:DependencyReviewScopeTests.test_remote_branch_selection_retains_the_exact_compared_commits` — execution not claimed.
- `TEST-1feb5a9f81f8a543`: `tests/test_dependency_review_scope.py:DependencyReviewScopeTests.test_documentation_only_skips_review_and_unresolved_refs_fail_closed` — execution not claimed.
- `TEST-2b23de4c6c44770e`: `tests/test_operations_report.py:OperationsReportTests.test_healthy_state_is_read_only_and_deterministic` — execution not claimed.
- `TEST-3f166c98c73ab6ef`: `tests/test_operations_report.py:OperationsReportTests.test_configured_heartbeats_have_scheduled_triggers` — execution not claimed.
- `TEST-d4e52ab159881bed`: `tests/test_operations_report.py:OperationsReportTests.test_workflow_only_reads_and_retains_observations` — execution not claimed.
- `TEST-d9ab48d38ec0dbb9`: `tests/test_operations_report.py:OperationsReportTests.test_security_refresh_failure_is_visible_despite_successful_pr_check` — execution not claimed.
- `TEST-2b96c51dbebe10d4`: `tests/test_operations_report.py:OperationsReportTests.test_missing_stale_failed_and_stuck_scheduled_runs` — execution not claimed.
- `TEST-23908c4f740aee16`: `tests/test_operations_report.py:OperationsReportTests.test_collector_uses_schedule_event_and_preserves_access_errors` — execution not claimed.
- `TEST-716c823bc85df9ac`: `tests/native_linux/test_ci_candidate_packet.py:ActualCandidatePacketTests.test_missing_partial_or_foreign_installed_acl_evidence_refuses` — execution not claimed.
- `TEST-eed7e747d2d92397`: `tests/test_result_ledger.py:ResultLedgerTests.test_identical_retry_resolves_only_with_bound_success_and_original_snapshot` — execution not claimed.
- `TEST-1a8fae61db3748d5`: `tests/test_result_ledger.py:ResultLedgerTests.test_collection_resolution_requires_later_success_of_same_evidence_type` — execution not claimed.
- `TEST-c91e60a3caf4f248`: `tests/test_source_document_process_status.py:SourceProcessReviewTests.test_matching_commitments_preserve_partial_review` — execution not claimed.
- `TEST-27c6d4ec2735cd9e`: `tests/test_source_document_process_status.py:SourceProcessReviewTests.test_register_drift_invalidates_saved_current_flag` — execution not claimed.
- `TEST-791312c9f5f03f41`: `tests/test_source_document_process_status.py:SourceProcessReviewTests.test_source_drift_invalidates_saved_current_flag` — execution not claimed.
- `TEST-f1c3cde4086106a5`: `tests/test_source_document_process_status.py:SourceProcessReviewTests.test_missing_source_and_unavailable_tracking_are_unknown` — execution not claimed.
- `TEST-f270a21eda848574`: `tests/test_source_document_process_status.py:SourceProcessReviewTests.test_missing_projection_does_not_fall_back_to_example_review` — execution not claimed.
- `TEST-68a876c46240a189`: `tests/test_source_document_process_status.py:SourceProcessReviewTests.test_invalid_public_projection_is_rejected` — execution not claimed.
- `TEST-e711199b612ee6e4`: `tests/test_source_document_process_status.py:SourceProcessReviewTests.test_intake_workflow_tracks_projection_inputs_and_runs_regressions` — execution not claimed.
- `TEST-17e5e4af80e347ea`: `tests/test_portable_capacity.py:CapacityAuditTests.test_exact_negative_decision_is_audited` — execution not claimed.
- `TEST-6379d8bc509ddab0`: `tests/test_portable_capacity.py:CapacityAuditTests.test_changed_decision_is_rejected` — execution not claimed.
- `TEST-e63cf434e1b8a534`: `tests/test_portable_capacity.py:CapacityAuditTests.test_missing_receipt_is_rejected` — execution not claimed.
- `TEST-678babe10ddf9d95`: `tests/test_portable_capacity.py:CapacityAuditTests.test_duplicate_expected_identity_is_rejected` — execution not claimed.
- `TEST-36e6676e80616097`: `tests/test_portable_capacity.py:CapacityAuditTests.test_missing_or_duplicate_repository_coverage_is_rejected` — execution not claimed.
- `TEST-651517406cc27109`: `tests/test_portable_capacity.py:CapacityAuditTests.test_negative_profile_index_is_not_an_alias` — execution not claimed.
- `TEST-acff43dd5a0858cf`: `tests/test_portable_capacity.py:CapacityAuditTests.test_swapped_physical_job_despite_same_logical_job_is_rejected` — execution not claimed.
- `TEST-e9a3bd3bf2ff48c5`: `tests/test_portable_capacity.py:CapacityAuditTests.test_profile_and_stored_locator_are_checked` — execution not claimed.
- `TEST-544524098dd87a5a`: `tests/test_portable_capacity.py:CapacityAuditTests.test_receipt_digest_is_bound_to_original` — execution not claimed.
- `TEST-b53e880f82b83712`: `tests/test_portable_capacity.py:CapacityAuditTests.test_untyped_verification_cannot_pass` — execution not claimed.
- `TEST-8f61a876fe64ff1f`: `tests/test_portable_capacity.py:CapacityAuditTests.test_changed_native_archive_is_rejected` — execution not claimed.
- `TEST-9e3a507f17754b22`: `tests/test_portable_capacity.py:CapacityAuditTests.test_stored_receipt_copy_cannot_disagree` — execution not claimed.
- `TEST-ae106e8d613a0d77`: `tests/test_portable_capacity.py:CapacityAuditTests.test_phase_and_recovery_must_match_durable_checkpoint` — execution not claimed.
- `TEST-a06433cbe5505281`: `tests/test_portable_capacity.py:CapacityAuditTests.test_changed_phase_cannot_be_summarized` — execution not claimed.
- `TEST-6e5b01147bb315ce`: `tests/test_portable_capacity.py:CapacityAuditTests.test_boolean_recovery_is_not_a_task_count` — execution not claimed.
- `TEST-a1e82d4297eb6fb2`: `tests/test_portable_capacity.py:CapacityAuditTests.test_fractional_type_is_not_a_repository_count` — execution not claimed.
- `TEST-864b049681b4a255`: `tests/test_portable_capacity.py:CapacityAuditTests.test_production_and_publication_claims_are_refused` — execution not claimed.
- `TEST-c9833e9fcbf7d707`: `tests/test_portfolio_onboarding_status.py:PortfolioOnboardingStatusTests.test_crossing_freshness_threshold_changes_status_once` — execution not claimed.
- `TEST-a0349020da7bc676`: `tests/test_portfolio_onboarding_status.py:PortfolioOnboardingStatusTests.test_generated_projection_matches_registry_and_summary` — execution not claimed.
- `TEST-ab81f12749e50a0c`: `tests/test_operational_review_publication.py:OperationalPublicationTests.test_only_review_branch_is_pushed_and_checks_are_dispatched` — execution not claimed.
- `TEST-868b8f3b5bc1afa8`: `tests/test_operational_review_publication.py:OperationalPublicationTests.test_no_change_opens_no_pr` — execution not claimed.
- `TEST-c059009a006e7486`: `tests/test_operational_review_publication.py:OperationalPublicationTests.test_normative_change_is_rejected_even_when_already_staged` — execution not claimed.
- `TEST-c4cccb8c75ae5c57`: `tests/test_operational_review_publication.py:OperationalPublicationTests.test_unreviewed_parent_commit_cannot_enter_pr` — execution not claimed.
- `TEST-0d3f428f60e191f2`: `tests/test_operational_review_publication.py:OperationalPublicationTests.test_invalid_run_identity_is_rejected_before_publication` — execution not claimed.
- `TEST-81e7ab95335632cb`: `tests/test_runtime_package.py:RuntimePackageTests.test_deterministic_package_excludes_worktree_changes_and_untracked_private_state` — execution not claimed.
- `TEST-b82f58a864d13ddf`: `tests/test_runtime_package.py:RuntimePackageTests.test_admission_reconstructs_original_commit_tree_modes_and_clean_worktree` — execution not claimed.
- `TEST-35ee69c73bdbd8a7`: `tests/test_runtime_package.py:RuntimePackageTests.test_independent_hash_is_checked_before_extraction_or_git_execution` — execution not claimed.
- `TEST-ee15e058f4827670`: `tests/test_runtime_package.py:RuntimePackageTests.test_resigned_archive_with_changed_source_cannot_keep_original_git_identity` — execution not claimed.
- `TEST-9e8d1d23d4a091be`: `tests/test_runtime_package.py:RuntimePackageTests.test_unsafe_archive_and_unlisted_members_are_rejected` — execution not claimed.
- `TEST-730f39e93f3ca018`: `tests/test_runtime_package.py:RuntimePackageTests.test_missing_prepared_dependencies_fail_without_network_or_environment` — execution not claimed.
- `TEST-87179b23806d41f5`: `tests/test_runtime_package.py:RuntimePackageTests.test_mutated_admission_manifest_cannot_become_dependency_authority` — execution not claimed.
- `TEST-29dbb6f566b7c051`: `tests/test_runtime_package.py:RuntimePackageTests.test_untracked_import_shadow_cannot_enter_admitted_source_before_environment_preparation` — execution not claimed.
- `TEST-f65041ba9446edcc`: `tests/test_runtime_package.py:RuntimePackageTests.test_unsigned_unknown_opa_and_unlocked_wheels_are_never_executed_or_bundled` — execution not claimed.
- `TEST-8e6338b1669c4e84`: `tests/test_runtime_package.py:RuntimePackageTests.test_tracked_private_material_or_symlink_cannot_silently_change_exact_source_scope` — execution not claimed.
- `TEST-a932430e3373bfd9`: `tests/test_runtime_package.py:RuntimePackageTests.test_partial_admission_cannot_overwrite_existing_root` — execution not claimed.
- `TEST-4a018655625d12c3`: `tests/test_consumer_lifecycle_acceptance.py:ConsumerGuardHistoryTests.test_guard_preserves_the_base_prefix_when_a_candidate_is_added` — execution not claimed.
- `TEST-7235dfe1ccb395ca`: `tests/test_consumer_lifecycle_acceptance.py:ConsumerGuardHistoryTests.test_guard_refuses_replaced_or_deleted_history_before_provider_lookup` — execution not claimed.
- `TEST-b547dbfbc02cb86d`: `tests/test_consumer_lifecycle_acceptance.py:ConsumerAcceptanceTests.test_active_operation_requires_strict_guard_from_github_actions` — execution not claimed.
- `TEST-e50e09dd56bfe602`: `tests/test_consumer_lifecycle_acceptance.py:ConsumerAcceptanceTests.test_new_capture_is_independently_checked_and_history_is_preserved` — execution not claimed.
- `TEST-a2746f84a83e5aaa`: `tests/test_consumer_lifecycle_acceptance.py:ConsumerAcceptanceTests.test_inactive_publication_rejects_grants_but_preserves_withdrawal` — execution not claimed.
- `TEST-bb613f18267ebc08`: `tests/test_consumer_lifecycle_acceptance.py:ConsumerAcceptanceTests.test_capture_loader_rejects_forged_transport_or_missing_history` — execution not claimed.
- `TEST-98843f562bc09307`: `tests/test_consumer_lifecycle_acceptance.py:ConsumerAcceptanceTests.test_personal_acceptance_enables_only_exact_implementation` — execution not claimed.
- `TEST-041bee76434e2372`: `tests/test_consumer_lifecycle_acceptance.py:ConsumerAcceptanceTests.test_provider_recheck_detects_withdrawal_before_new_operation` — execution not claimed.
- `TEST-591888ca4901942f`: `tests/test_consumer_lifecycle_acceptance.py:ConsumerAcceptanceTests.test_runner_stops_before_collecting_evidence_without_acceptance` — execution not claimed.
- `TEST-e86475ad457111f4`: `tests/test_consumer_lifecycle_acceptance.py:ConsumerAcceptanceTests.test_manual_workflow_and_dispatched_checks_preserve_publication_gate` — execution not claimed.
- `TEST-4c9919df4f5ec62d`: `tests/test_operational_review_publication.py:OperationalPublicationTests.test_consumer_review_dispatches_guard_for_the_proposed_branch_only` — execution not claimed.
- `TEST-5016523b86a91edd`: `tests/test_operational_review_publication.py:OperationalPublicationTests.test_consumer_publication_stops_before_push_when_verification_fails` — execution not claimed.
- `TEST-ac2dd504316a84a9`: `tests/test_consumer_lifecycle_evidence.py:ConsumerEvidenceTests.test_evidence_read_token_does_not_replace_publisher_write_token` — execution not claimed.
- `TEST-ecdb71048a8cf5d6`: `tests/test_consumer_lifecycle_evidence.py:ConsumerEvidenceTests.test_real_capture_matches_independent_opa_gate` — execution not claimed.
- `TEST-f5adb65d1a168b07`: `tests/test_consumer_lifecycle_evidence.py:ConsumerEvidenceTests.test_manual_fork_rerun_and_incomplete_runs_are_rejected` — execution not claimed.
- `TEST-ce155609687acb75`: `tests/test_consumer_lifecycle_evidence.py:ConsumerEvidenceTests.test_publisher_cannot_modify_other_consumer_or_existing_history` — execution not claimed.
- `TEST-8eb7a6cec14c3540`: `tests/test_lifecycle_operating_acceptance.py:OperatingAcceptanceTests.test_personal_acceptance_enables_only_exact_implementation` — execution not claimed.
- `TEST-517cb2f6103263e9`: `tests/test_lifecycle_operating_acceptance.py:OperatingAcceptanceTests.test_provider_recheck_detects_withdrawal_before_new_operation` — execution not claimed.
- `TEST-a1f2d2c63fa30c45`: `tests/test_lifecycle_operating_acceptance.py:OperatingAcceptanceTests.test_new_capture_is_independently_checked_and_history_is_preserved` — execution not claimed.
- `TEST-0a17df5f1e0a37a4`: `tests/test_lifecycle_operating_acceptance.py:OperatingAcceptanceTests.test_runner_stops_before_collecting_evidence_without_acceptance` — execution not claimed.
- `TEST-d35609190f10252d`: `tests/test_lifecycle_operating_acceptance.py:OperatingAcceptanceTests.test_inactive_publication_rejects_grants_but_preserves_withdrawal` — execution not claimed.
- `TEST-9c7d758c1661a7c9`: `tests/test_lifecycle_operating_acceptance.py:OperatingAcceptanceTests.test_pilot_runner_requires_current_authority_for_action_and_refresh` — execution not claimed.
- `TEST-5b6880d8547c48d0`: `tests/test_lifecycle_operating_acceptance.py:OperatingAcceptanceTests.test_manual_workflow_and_dispatched_checks_preserve_publication_gate` — execution not claimed.
- `TEST-82714c13ece29524`: `tests/test_operational_review_publication.py:OperationalPublicationTests.test_lifecycle_pilot_requires_acceptance_gate_and_only_pushes_review_branch` — execution not claimed.
- `TEST-a3d2c8dd93fdddaf`: `tests/test_operational_review_publication.py:OperationalPublicationTests.test_lifecycle_pilot_cannot_rewrite_acceptance_or_publish_role_configuration` — execution not claimed.
- `TEST-671e6ad54b8dc8b1`: `tests/test_governance_workbench.py:WorkbenchTests.test_launcher_resolves_workbench_from_another_directory` — execution not claimed.
- `TEST-d49a6b4a861fcc13`: `tests/test_governance_workbench.py:WorkbenchTests.test_launcher_refuses_short_key_before_starting` — execution not claimed.
- `TEST-dafea9440d939c9c`: `tests/test_governance_workbench.py:WorkbenchTests.test_registered_source_review_notes_reopen_and_packet_preserve_authority` — execution not claimed.
- `TEST-2fa74bd11a4b936f`: `tests/test_governance_workbench.py:WorkbenchTests.test_registered_review_blocks_stale_sources_and_published_notes` — execution not claimed.
- `TEST-9bf7c54beb9f1110`: `tests/test_governance_workbench.py:WorkbenchTests.test_changed_source_blocks_note_and_export` — execution not claimed.
- `TEST-da90681199a69296`: `tests/test_governance_workbench.py:WorkbenchTests.test_pr_requires_explicit_publication_confirmation` — execution not claimed.
- `TEST-280f44c1627194da`: `tests/test_governance_workbench.py:WorkbenchTests.test_one_browser_cookie_jar_keeps_two_ports_signed_in_after_logout` — execution not claimed.
- `TEST-ef7cec1f725744a7`: `tests/test_governance_workbench.py:WorkbenchTests.test_two_running_instances_keep_sessions_keys_and_drafts_separate` — execution not claimed.
- `TEST-db248b872b2e756b`: `tests/test_governance_workbench.py:WorkbenchTests.test_expired_session_refuses_private_operations_and_relogin_preserves_saved_draft` — execution not claimed.
- `TEST-b7147114012ee371`: `tests/test_governance_workbench.py:WorkbenchTests.test_http_login_csrf_host_and_private_data` — execution not claimed.
- `TEST-a62f8aa616f87b34`: `tests/test_governance_workbench.py:WorkbenchTests.test_js_escapes_untrusted_source_text` — execution not claimed.
- `TEST-62d662d85b4829d6`: `tests/test_governance_workbench.py:WorkbenchTests.test_workspace_navigation_client` — execution not claimed.
- `TEST-53adfd0fb678e1ac`: `tests/test_governance_workbench.py:WorkbenchTests.test_guided_intake_client_validation_and_metadata_suggestions` — execution not claimed.
- `TEST-d3b2a3929e7b3e85`: `tests/test_governance_workbench.py:WorkbenchTests.test_guided_requirement_review_progress_and_history_separation` — execution not claimed.
- `TEST-3de41dbcd1220a14`: `tests/test_governance_repository_security.py:GovernanceRepositorySecurityTests.test_only_rules_applicable_to_main_are_observed` — execution not claimed.
- `TEST-42cc7b394f56b8ad`: `tests/test_governance_repository_security.py:GovernanceRepositorySecurityTests.test_assessment_cli_writes_both_reports_for_secure_input` — execution not claimed.
- `TEST-2dde929a3c0afe3d`: `tests/test_governance_repository_security.py:GovernanceRepositorySecurityTests.test_missing_codeql_reports_a_finding_and_only_explicit_strict_mode_fails` — execution not claimed.
- `TEST-d506461b0182fcfd`: `tests/test_governance_repository_security.py:GovernanceRepositorySecurityTests.test_secure_observation_passes_without_authorizing_enforcement` — execution not claimed.
- `TEST-1c72f6d7a2eea0ba`: `tests/test_governance_repository_security.py:GovernanceRepositorySecurityTests.test_missing_root_controls_are_visible_findings` — execution not claimed.
- `TEST-9ddc463e70760a85`: `tests/test_governance_repository_security.py:GovernanceRepositorySecurityTests.test_codeql_analyzes_both_languages_under_the_required_check` — execution not claimed.
- `TEST-e6b3380c2e0d8e87`: `tests/test_governance_repository_security.py:GovernanceRepositorySecurityTests.test_mutable_codeql_action_fails_pinning_even_with_scanning_present` — execution not claimed.
- `TEST-c77d0f4f4c42e2d4`: `tests/test_governance_repository_security.py:GovernanceRepositorySecurityTests.test_read_only_assessment_uploads_the_json_and_summary_report` — execution not claimed.
- `TEST-1c08f2d928d650ce`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshPublicationTests.test_timestamp_only_change_opens_no_pr` — execution not claimed.
- `TEST-d9c6bc1734eabbf0`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshPublicationTests.test_material_change_opens_bounded_pr_and_dispatches_every_required_check` — execution not claimed.
- `TEST-65bba4cc3ad87010`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshPublicationTests.test_second_material_change_updates_same_pr_without_force_or_main_write` — execution not claimed.
- `TEST-8dfb25b45150eb3d`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshPublicationTests.test_normative_change_is_rejected` — execution not claimed.
- `TEST-7a0a04ae7be9a41e`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshPublicationTests.test_open_pr_without_remote_branch_fails_closed` — execution not claimed.
- `TEST-4f6223a8a987e9f8`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshPublicationTests.test_api_errors_fail_closed_before_versioned_publication` — execution not claimed.
- `TEST-8217ebd3ee98fee0`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshPublicationTests.test_legacy_protection_404_requires_confirmed_ruleset_protection` — execution not claimed.
- `TEST-bfa6872e406fd1ce`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshPublicationTests.test_time_is_the_only_ignored_report_field` — execution not claimed.
- `TEST-b45dfb08145de74d`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshWorkflowTests.test_refresh_requires_viewer_and_validation_before_publication` — execution not claimed.
- `TEST-ab0537b61a2f1120`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshWorkflowTests.test_refresh_is_trusted_main_only_and_never_merges` — execution not claimed.
- `TEST-3e4644a77d8a5af7`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshWorkflowTests.test_viewer_projection_validation_uses_the_generated_report` — execution not claimed.
- `TEST-ca88a581d651691b`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshWorkflowTests.test_daily_schedule_has_one_writer_and_read_only_assessment_stays_event_driven` — execution not claimed.
- `TEST-95f850133f981889`: `tests/test_self_security_refresh_publication.py:SelfSecurityRefreshWorkflowTests.test_codeql_can_read_private_repository_workflow_metadata` — execution not claimed.
- `TEST-04abf32aad4da8ae`: `tests/test_repository_onboarding.py:RepositoryOnboardingTests.test_scanner_reports_missing_pipeline_and_references` — execution not claimed.
- `TEST-ee4e5b8bb6d1946f`: `tests/test_repository_onboarding.py:RepositoryOnboardingTests.test_azure_pipeline_is_recognized_by_both_commands` — execution not claimed.
- `TEST-a651a61f89e6bb7a`: `tests/test_repository_onboarding.py:RepositoryOnboardingTests.test_valid_missing_integration_is_advisory` — execution not claimed.
- `TEST-0c6f8b0464a9fd37`: `tests/test_repository_onboarding.py:RepositoryOnboardingTests.test_nonzero_exit_cannot_turn_a_pass_payload_into_readiness` — execution not claimed.
- `TEST-518d4a9d3679d374`: `tests/test_repository_onboarding.py:RepositoryOnboardingTests.test_malformed_incomplete_or_contradictory_scans_are_unavailable` — execution not claimed.
- `TEST-6c7e972369047d5e`: `tests/test_repository_onboarding.py:RepositoryOnboardingTests.test_scanner_start_failure_is_reported_without_private_diagnostics` — execution not claimed.
- `TEST-894e99ebd4021906`: `tests/test_blocking_mode_alignment.py:BlockingModeAlignmentTests.test_current_projection_and_model_validate` — execution not claimed.
- `TEST-b9ed3d41414a7859`: `tests/test_blocking_mode_alignment.py:BlockingModeAlignmentTests.test_new_blocking_without_readiness_or_record_requires_review` — execution not claimed.
- `TEST-7aec1c3da020b6e6`: `tests/test_blocking_mode_alignment.py:BlockingModeAlignmentTests.test_record_created_after_cutoff_cannot_disguise_new_blocking` — execution not claimed.
- `TEST-f3e057799ef63a8f`: `tests/test_blocking_mode_alignment.py:BlockingModeAlignmentTests.test_expired_legacy_review_requires_action` — execution not claimed.
- `TEST-7d3bdfe26f34406e`: `tests/test_blocking_mode_alignment.py:BlockingModeAlignmentTests.test_extended_review_expires_after_12_december_in_berlin` — execution not claimed.
- `TEST-8daa247b82b2d0fb`: `tests/test_blocking_mode_alignment.py:BlockingModeAlignmentTests.test_ready_and_approved_blocking_is_aligned_without_legacy_record` — execution not claimed.
- `TEST-2b44382b4b7525d9`: `tests/test_blocking_mode_alignment.py:BlockingModeAlignmentTests.test_orphaned_legacy_record_requires_review` — execution not claimed.
- `TEST-cc65c81046059b52`: `tests/test_consumer_scale_simulation.py:ConsumerScaleSimulationTests.test_simulation_is_isolated_and_counts_consumers` — execution not claimed.
- `TEST-b361b26fe2aa204e`: `tests/test_consumer_scale_simulation.py:ConsumerScaleSimulationTests.test_synthetic_repository_identity_is_stable_and_unique` — execution not claimed.
- `TEST-20868e0a31b572a2`: `tests/test_consumer_scale_simulation.py:ConsumerScaleSimulationTests.test_optional_output_is_valid_json` — execution not claimed.
- `TEST-cb154f57f04002ad`: `tests/test_consumer_scale_simulation.py:ConsumerScaleSimulationTests.test_cli_rejects_official_status_output` — execution not claimed.
- `TEST-add1b7d72f84f37a`: `tests/test_axiom_lifecycle_review.py:ReviewTests.test_stored_observations_reconstruct_each_original_receipt` — execution not claimed.
- `TEST-54b1b97217d83bfb`: `tests/test_evidence_attestation.py:EvidenceAttestationTests.test_pilot_cli_verifies_registered_example_without_promotion` — execution not claimed.
- `TEST-de2e8b8b32fc7494`: `tests/test_evidence_attestation.py:EvidenceAttestationTests.test_pilot_cli_reports_unknown_issuer_without_candidate` — execution not claimed.
- `TEST-caa18075279ea89d`: `tests/test_evidence_attestation.py:EvidenceAttestationTests.test_valid_signature_does_not_authorize_another_collection` — execution not claimed.
- `TEST-50a781fd982b35e7`: `tests/test_evidence_attestation.py:EvidenceAttestationTests.test_example_and_successful_assessment_validate` — execution not claimed.
- `TEST-09c31c13335f8a3d`: `tests/test_evidence_attestation.py:EvidenceAttestationTests.test_signed_statement_tampering_invalidates_signature_and_context` — execution not claimed.
- `TEST-1d95799861ae2fb7`: `tests/test_evidence_attestation.py:EvidenceAttestationTests.test_collected_subject_mismatch_is_reported` — execution not claimed.
- `TEST-aae30be6a8b2b6de`: `tests/test_evidence_attestation.py:EvidenceAttestationTests.test_unknown_trust_root_cannot_be_attested` — execution not claimed.
- `TEST-224eeb895463bcf7`: `tests/axiom_runtime/test_axiom_runtime_packaging.py:RuntimePackagingTests.test_installed_extra_missing_modified_and_mode_changes_rejected` — execution not claimed.
- `TEST-9ff17ebcbe39c459`: `tests/axiom_runtime/test_axiom_runtime_operating_lease.py:OperatingLeaseTests.test_application_close_releases_only_after_evidence_and_store_close` — execution not claimed.
- `TEST-edc799c2d95767ce`: `tests/axiom_runtime/test_axiom_runtime_operating_lease.py:OperatingLeaseTests.test_api_lifespan_closes_runtime_in_a_surviving_host_process` — execution not claimed.
- `TEST-ce2d1114b8f47afc`: `tests/axiom_runtime/test_axiom_runtime_operating_lease.py:OperatingLeaseTests.test_partial_bootstrap_failure_does_not_leave_a_live_lease` — execution not claimed.
- `TEST-4f825527153358d1`: `tests/axiom_runtime/test_axiom_runtime_operating_lease.py:OperatingLeaseTests.test_replaced_lease_prevents_actual_store_transaction` — execution not claimed.
- `TEST-593477182d8bce5a`: `tests/test_portable_service.py:ServiceTests.test_paused_service_makes_no_provider_call_and_workbench_reads_allowlist` — execution not claimed.
- `TEST-9d88f13366932509`: `tests/test_portable_controller.py:ControllerTests.test_complete_native_job_uses_same_opa_and_immutable_producer_receipt` — execution not claimed.
- `TEST-22975a13f7891634`: `tests/test_portable_publisher.py:PublisherTests.test_shadow_requires_full_window_new_mainline_and_exact_committed_content` — execution not claimed.
- `TEST-8838d8f85f912e7f`: `tests/test_portable_controller.py:ControllerTests.test_queue_restart_dedup_and_exact_profile_binding` — execution not claimed.
- `TEST-1e77ea978d5434c2`: `tests/test_portable_service.py:ServiceTests.test_restored_host_binding_holds_work_but_allows_paused_status` — execution not claimed.
- `TEST-6a873087e9f26685`: `tests/test_portable_publisher.py:PublisherTests.test_feature_push_or_unknown_native_default_branch_cannot_fulfil_mainline_shadow` — execution not claimed.
- `TEST-f975084b2ba04ddb`: `tests/test_portable_publisher.py:PublisherTests.test_shadow_never_publishes_same_committed_candidate` — execution not claimed.
- `TEST-6b65ef7e5ce4cd69`: `tests/test_portable_controller.py:ControllerTests.test_changed_native_job_never_records_receipt_and_keeps_failed_capture` — execution not claimed.
- `TEST-a737cc7ffabcb206`: `tests/test_portable_publisher.py:PublisherTests.test_complete_real_git_proposal_and_lost_reply_recovery_reuse_frozen_commit` — execution not claimed.
- `TEST-36a973fb844c8b83`: `tests/test_portable_publisher.py:PublisherTests.test_lost_reply_reconciles_existing_open_change_without_writing` — execution not claimed.
- `TEST-52effdbe525599fd`: `tests/test_portable_publisher.py:PublisherTests.test_terminal_native_changes_are_not_reopened` — execution not claimed.
- `TEST-d1c54c8d0330ccf9`: `tests/test_portable_publisher.py:PublisherTests.test_modified_raw_result_is_detected_before_freeze` — execution not claimed.
- `TEST-34e6955d0515213d`: `tests/test_portable_publisher.py:PublisherTests.test_git_reader_and_publisher_credentials_are_separate` — execution not claimed.
- `TEST-2c8e232d23c1e775`: `tests/test_portable_controller.py:ControllerTests.test_profile_rejects_cross_issuer_credentials_and_free_env` — execution not claimed.
- `TEST-262629d03f0e7e52`: `tests/test_portable_intake.py:StateTests.test_legacy_restore_keeps_original_database_and_later_evidence_separate` — execution not claimed.
- `TEST-230d48426bde0516`: `tests/axiom_runtime/test_axiom_runtime_packaging.py:RuntimePackagingTests.test_changed_source_during_signing_is_not_published` — execution not claimed.
- `TEST-656277e85f5416ce`: `tests/test_requirement_artifact_register.py:PlatformReviewTests.test_zero_similarity_is_a_measured_score` — execution not claimed.
- `TEST-01ee6ecd51cc7668`: `tests/test_requirement_artifact_register.py:PlatformReviewTests.test_absent_candidates_preserve_recorded_decisions_without_similarity_scores` — execution not claimed.
- `TEST-51059b74ab65de87`: `tests/axiom_runtime/test_axiom_runtime_packaging.py:RuntimePackagingTests.test_installed_document_review_uses_only_required_synthetic_inputs` — execution not claimed.
- `TEST-433b84c99657939e`: `tests/axiom_runtime/test_axiom_runtime_packaging.py:RuntimePackagingTests.test_document_review_selects_inputs_only_for_present_commands` — execution not claimed.
- `TEST-1fcf50ea34bc5282`: `tests/axiom_runtime/test_axiom_runtime_packaging.py:RuntimePackagingTests.test_document_review_rejects_missing_untracked_or_executable_inputs_before_signing` — execution not claimed.
- `TEST-eaa327f78eeb44c7`: `tests/test_document_consistency_review_model.py:DocumentConsistencyReviewModelTests.test_generated_dscb_labels_have_one_definition_and_keep_line_references` — execution not claimed.
- `TEST-1058ceda159dbe1d`: `tests/test_document_consistency_review_model.py:DocumentConsistencyReviewModelTests.test_same_prefix_mentions_cannot_supply_missing_requirement_targets` — execution not claimed.
- `TEST-ad61447a3d63005c`: `tests/test_document_consistency_review_model.py:DocumentConsistencyReviewModelTests.test_explicit_target_resolves_and_repeated_definition_still_fails` — execution not claimed.
- `TEST-7dc710ccc83a5eb0`: `tests/test_architecture_evidence.py:ArchitectureEvidenceTests.test_findings_survive_successful_pipeline_and_nested_zip_intake` — execution not claimed.
- `TEST-2a2b7f84551d1e38`: `tests/test_architecture_evidence.py:ArchitectureEvidenceTests.test_four_clean_gates_and_pull_request_checkout_keep_their_context` — execution not claimed.
- `TEST-04ec0cc9d25a5c07`: `tests/test_architecture_evidence.py:ArchitectureEvidenceTests.test_missing_inconsistent_or_noninteger_counts_cannot_publish` — execution not claimed.
- `TEST-c79b16c2005ff8bb`: `tests/test_architecture_evidence.py:ArchitectureEvidenceTests.test_empty_mixed_or_contradictory_evidence_cannot_publish` — execution not claimed.
- `TEST-812655ab23914af4`: `tests/test_architecture_evidence.py:ArchitectureEvidenceTests.test_multiple_candidates_and_repeated_json_keys_are_rejected` — execution not claimed.
- `TEST-66e4f607739d1769`: `tests/test_architecture_evidence.py:ArchitectureEvidenceTests.test_direct_github_run_cannot_substitute_another_checkout` — execution not claimed.
- `TEST-7f37aef59265e459`: `tests/test_mainline_result_context.py:MainlineContextTests.test_only_push_to_main_counts_and_survives_later_diagnostics` — execution not claimed.
- `TEST-25b0221e70e2bf62`: `tests/test_mainline_result_context.py:MainlineContextTests.test_fallback_stays_in_history_without_official_projection` — execution not claimed.
- `TEST-73abdf3697b392dc`: `tests/test_mainline_result_context.py:MainlineContextTests.test_ambiguous_or_mismatched_selection_cannot_gain_official_status` — execution not claimed.
- `TEST-4e2c3109077608d8`: `tests/test_mainline_result_context.py:MainlineContextTests.test_same_run_number_does_not_replace_selected_link_or_context` — execution not claimed.
- `TEST-9189d089b8140824`: `services/control-center-api/tests/test_public_api.py:PublicBundleTests.test_tracked_fallback_is_not_official_even_if_history_claims_main_push` — execution not claimed.
- `TEST-61442a966b3f12fd`: `tests/axiom_runtime/test_axiom_runtime_measured_assurance.py:MeasuredAssuranceTests.test_scan_window_includes_boundary_and_retains_precise_oldest_image` — execution not claimed.
- `TEST-7fdd819b0d1ae8e6`: `tests/axiom_runtime/test_axiom_runtime_measured_assurance.py:MeasuredAssuranceTests.test_scan_invalid_manifest_time_cannot_borrow_freshness` — execution not claimed.
- `TEST-46193f1ee583fa33`: `tests/axiom_runtime/test_axiom_runtime_measured_assurance.py:MeasuredAssuranceTests.test_scan_future_or_expired_manifest_fails_even_with_missing_peer` — execution not claimed.
- `TEST-0c53d7fb684249e0`: `tests/axiom_runtime/test_axiom_runtime_measured_action.py:MeasuredActionTests.test_preview_includes_both_run_boundaries_with_equivalent_offsets` — execution not claimed.
- `TEST-e5e524c34e46369d`: `tests/axiom_runtime/test_axiom_runtime_measured_action.py:MeasuredActionTests.test_preview_rejects_malformed_and_out_of_run_clocks_before_provider_access` — execution not claimed.
- `TEST-72989ee012375996`: `tests/axiom_runtime/test_axiom_runtime_measured_action.py:MeasuredActionTests.test_preview_rejects_ambiguous_run_and_observation_clocks` — execution not claimed.
- `TEST-ca0a295b94790990`: `tests/test_repository_control_inventory.py:RepositoryControlInventoryTests.test_complete_inventory_and_missing_levels_preserve_both_reports` — execution not claimed.
- `TEST-1c5218bc421701ca`: `tests/test_repository_control_inventory.py:RepositoryControlInventoryTests.test_missing_control_is_refused_before_any_policy_evaluation_or_output` — execution not claimed.
- `TEST-93f16890fe50500b`: `tests/test_repo_validation.py:RepoValidationTests.test_control_evaluation_report_is_generated` — execution not claimed.
- `TEST-1aa782f2fe3868cd`: `tests/axiom_runtime/test_axiom_runtime_assessments.py:DomainAssessmentTests.test_repository_inventory_is_bound_and_checked_before_opa` — execution not claimed.
- `TEST-5b0eada45c0c6ce6`: `tests/axiom_runtime/test_axiom_runtime_source_lineage.py:NativeSourceLineageTests.test_repository_model_missing_before_queue_and_before_worker_cannot_hide_a_finding` — execution not claimed.
- `TEST-410a3520087c8b92`: `tests/test_source_document_process_status.py:RequirementMappingProjectionTests.test_published_mapping_counts_match_register` — execution not claimed.
- `TEST-90a5020916cc0a2f`: `tests/test_requirement_artifact_register.py:PlatformReviewTests.test_platform_review_excludes_superseded_decisions` — execution not claimed.
- `TEST-a2054a99102e3e34`: `tests/test_source_document_process_status.py:SourceProcessReviewTests.test_broken_successor_history_stops_report_generation` — execution not claimed.
- `TEST-577c895be3d9dc29`: `tests/test_governance_requirement_lifecycle_view.py:RequirementLifecycleViewTests.test_only_terminal_effective_mappings_contribute_to_source_and_opa_totals` — execution not claimed.

## Open mapping questions

- **GAP-source**: Native shared routes retain original document versions, digests and frozen projections and connect explicit deltas and scoped local review recommendations. Human source adoption, GRQ activation, replacement decisions and effective policy derivation remain separately governed transitions.
- **GAP-source-reports**: Retained report generators and source schemas exist; source authority/version and the native shared report/delta/review workflow require reconciliation. A generic import or source file is not that workflow.
- **GAP-controls**: All selected V1 structured decisions (16 released-L1 or46 current controls), full native reports and explicit manual recorded-result profiles are connected. Working46 keeps its retained catalog/model digest and policy-only findings. Definition references confer no execution or acceptance; official/latest selection, required producer authority, replay and lifecycle transitions remain separate Goal work.
- **GAP-architecture**: All4 existing gates/remediations/advice and full native reports connect to manual records for released4 or working11 requirement markers, retaining catalog/model identity. Markers remain not_individually_assessed; aggregate gate coverage is not individual architecture compliance. Official eligibility, producer authority, governed lifecycle and cross-version operating acceptance remain separate.
- **GAP-opa-validation**: Pinned validation and native assessment use trusted source. Separate historical validation/publication packages are donor evidence only; current installed validation and all required target profiles still need scope-bound proof.
- **GAP-ci-evidence**: Native bounded byte/streaming archive acquisition and separate actual CI run facts feed receipt-bound scanner and full measured/container services. Checkout/producer attestation, GitHub artifact job/attempt identity and real target qualification remain separate unmet proof dimensions.
- **GAP-measured-typed**: Native selected94/full105 measured and distinct13-staging/one-compose consolidated processing retain technical and assurance rows. Versioned joined profiles bind per-role original/proof/producer selectors and actual V1 aggregate groups; finite archive support preserves assertion scope. Complete105/119 input custody and45 supported attested contributors do not establish whole CI/producer/staging acceptance. Selected94 lacks full-container prerequisites; real targets/current provider associations/roots and unsupported execution context remain explicit unknowns.
- **GAP-history**: Native schema4 retains authenticated accepted-result inventory, raw V1 versus eligible-first decisions, bounded legacy cutoff/native frontier and immutable SQL publication witnesses. Diagnostic/failed/opaque records remain inventory; historical restore uses retained children without refreshing current actor grants, root policy or model interpretation. Versioned joined manual record/attempt/conflict histories retain complete bounded rows. Opaque25 and active same-domain legacy writers need authentic recovery/bridge; official/latest/lifecycle authority, coherent rollback monotonicity and human acceptance remain separate Goal work.
- **GAP-trust-replay**: Native statement-only legacy proofs and full domain-separated producer context proofs bind real immutable originals, shared cryptography, finite independently configured key policy and versioned physical replay. Joined profiles consume actual unchanged V1 aggregate groups plus separate composite input identities. Real configured authority/provider association, complete legacy context/current writer bridge and independently qualified signing-time authority remain open; SYN fixtures and source mappings grant no operational trust or full O16/O17 acceptance.
- **GAP-results**: Versioned joined standalone/measured/consolidated reports, strict reader projections and512KiB deterministic manual record/attempt/conflict histories connect complete retained technical/assurance rows. Server-origin Plan2 requires validated parent/manifest bytes, independent review/current ACL and verified delivery; arbitrary Plan1 stays128KiB. These are recorded candidate effects, not official/latest/lifecycle/source/release/human authority. Definition mapping claims no execution or acceptance.
- **GAP-collector**: Generic job durability/cancellation is connected. Discovery cadence, typed collection attempts, quarantine/retry/cache/health and immutable publication-batch semantics need the existing collector contract connected to native state.
- **GAP-scm-publication**: Draft candidate changes and independent approval/reconciliation are connected for built-in providers; official accepted-result publication, exact scoped grants, lost-effect recovery and real enterprise targets remain separate.
- **GAP-packaging**: Native package integrity/current baseline consumption exist. Existing baseline release/version approvals, full installed feature set and each selected OS/provider/IdP operating profile need their own evidence.
- **GAP-operations**: Candidate update service joins actual signed A/B/C content, private deterministic slot authority, critical state/config binding, acyclic signed capture/fresh restore, separate activation/admission and fresh work across all19 projected kinds. Bounded marker-prefix/predecessor history and metadata-only D1 share existing stores/leases. Ordinary queue-v1 keeps its exact same-package rules; old approvals/unknown claims remain held. Actual new29 update,30 Domain and16 API/CLI definitions are not execution proof. A historical conflict seed is explicitly mechanical and conditional. Current-source SQLite/PG/full validation, real managed-service signed delivery, source-host-loss, multihost/unowned legacy scope and operating acceptance remain separate Goal work.
- **GAP-models-reports**: Versioned models are consumed; editing/derivation approval, complete traceability/render/report/export orchestration and exact required consumer data contracts remain separate. Existing generators should be reused.
- **GAP-security**: Security/SBOM/operations sources and CI are retained; complete native operating assessment, scoped publication and actual post-install security results require current-source integration/evidence.
- **GAP-review**: The coordinator uses current neutral review/receipt services; actual agent execution and human acceptance are separate. Existing source/operator CLI routes may satisfy effects without another runtime copy.
- **GAP-requirements-dcr**: Real native source review closure now feeds ephemeral current GRQ advice and exact registered-version DCR eligibility. Formal governed source-case writing, human adoption/activation and source-to-effective-policy lineage remain separate; current structural/advisory output grants no authority or historical replay.
- **GAP-lifecycle**: Existing explicit-input observation/action/closure and replay/projection operators already provide bounded TEST-ONLY finding, scoped synthetic consent, action-evidence, close/reopen and recovery effects from immutable installed code with a private writable ledger. A separate native API/CLI clone or new lifecycle kernel is not required for that effect. Scoped live/consumer producer authentication, existing authority/consent/action resources, official eligibility and operating acceptance remain separate conditions; native declared-input records and synthetic fixture trust do not supply them. Accepted pilot files remain untouched; no blanket status promotion or mandatory new native bridge is inferred. Offline review replays supplied GRS-002 and demo consumer histories against installed contracts. A candidate digest cannot authenticate its origin or prove absence of a later revision. Fresh provider and operator acceptance, publication and the separate scan case remain open.
- **GAP-viewer**: Existing default viewer selection is retained; the installed authenticated Control Center consumes complete recorded candidate rows and repository-scoped retained proposal references beyond generic last100. Discovery stays unclassified until selection through the existing strong reader; complete history, governed official/latest transitions and actual deployment acceptance remain separate. No static public result file is written by these read ports.
- **GAP-readiness-capacity**: Retain source decision aids and measured historical profiles; qualify current target versions/editions, capacities and negative/stale/missing required-status behavior where scoped blocking is authorized.
- **GAP-documentation**: Local tests cover review proposals, export verification and site staging. A digest match does not attest the renderer or visually approve exports. Live review, PR creation and Pages deployment need separate evidence.
- **GAP-authoring-communication**: Retained development authoring capability; verify required exported artifacts and optional build dependencies when used. No need to invent a distinct production runtime copy of each historical CLI.

These are candidate reconciliation questions, not accepted nonconformance findings or permission to replace existing governed routes.
