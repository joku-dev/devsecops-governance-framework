# AXIOM V2.1 development feedback pilot

## WP-AXIOM-V21-ACC-001 · O30 review readback

This [work package](templates/work-package.md) covers a single component of
V2.1-07 on `feat/axiom-v2.1` from `b8f0fe343f8ea25003bb20f3f1722e0f4681e705`.
For AX21-O30-C2, reject incompatible GitHub account types for a single
native ID across pages and both reads before counting participants. Preserve
stable subjects, dismissals and cancellation. Synthetic fixtures exercise
the real reader. AX21-O30-C1 and C2 still require actual authorized GitHub
access, independent review and readback. No publication or grant follows.

Use the [focused handoff](efficient-workflow.md) with the selector, review
reader and their tests. Follow ProviderRegistry, portable assurance, SCM
normalization and the operator command for impact. Widen on uncertain
dependencies. Keep logs, review plans and measurement records private.
Close the component only after a reproduced regression, focused checks,
unchanged baseline and gates, bootstrap, full validation and revision-bound
review. Stop for owner review before adoption.

## Remaining order and risks

1. O08 needs the authorized source decision and effective evaluation.
2. O16 then O17 need trusted origin, attestation and replay before relying
   on evidence for actions. Preserve O31 run, attempt and artifact bindings.
3. O30 needs the authorized GitHub draft, independent review and readback.
   Check the affected Control Center views with the same evidence.
4. O19 needs separate consent, action and closure for DSCB-L1-REQ-010 in
   ha-CPsWMS, report-only. No consumer operations are part of this pilot.
5. Requalify the integrated source and actual release artifacts on all
   required platforms, resolve findings and obtain human acceptance.

Follow the [core scope and 80/20 priority](../planning/axiom-v2.1-goal-and-status.md).
The high-risk trust and authority steps remain separate from local feedback.

## Local operation and rollback

Use the repository root and full Git object IDs. For staged changes, inspect
`git diff --cached --stat` first. `git write-tree` creates a local Git object.
The preview itself is read-only. It prints paths, so keep its JSON private.
Use the validation interpreter for the selector and the locked runtime
interpreter for SCM integration tests.

```bash
start=b8f0fe343f8ea25003bb20f3f1722e0f4681e705
target=$(git write-tree)
main=$(git rev-parse origin/main)
python3 -B scripts/ci/axiom_preview.py --start "$start" --target "$target" --pr-base "$main"
python3 -B -m unittest discover -s tests -p 'test_axiom_ci_*.py'
python3 -B -m unittest discover -s tests/axiom_runtime -p 'test_axiom_runtime_scm_reviews.py' -v
python3 -B -m unittest discover -s tests -p 'test_provider_assurance.py'
python3 -B -m unittest discover -s tests/axiom_runtime -p 'test_axiom_runtime_*scm*.py'
./scripts/bootstrap_validation_env.sh
./scripts/validate_all.sh
```

Use the reviewed PR base and the intended integration tree. The preview
does not construct a test merge or inspect unstaged changes. Each
`current_selector` calls the existing selector on that comparison alone.
Only the cumulative PR comparison describes integration. `shadow` widens
uncertain scope to full qualification. Treat any error, missing baseline,
unexpected dependency or unresolved review as a reason to expand checks.
The platform matrix, full release path, admission and protected checks
continue to be controlled by the original workflows.

Use [diagnose](efficient-workflow.md#diagnose-the-existing-log-without-another-execution)
on the first failed log. Append `-k test_actor_type_must_be_stable_across_pages_and_reads`
to the review test command for a single reproduction. Run the entire
affected suite after repair. Share one validation record via
`--validation-results`. The optional Python helper `reference` compares an
original local unittest record against independently inspected inputs.
See `tests/test_axiom_ci_preview.py` for the private record format. Use
`fresh_required=False` only for another reader of the same execution.
A reference requires original log inspection. It authenticates neither
the author nor an environment. A new required execution stays mandatory.

## Observations on 27 December 2026

One pair on the same failing tree, CPython 3.11.18 on macOS, synthetic
GitHub responses. The process interval ends when the failed test log is
available. Diagnostic parsing, planning, later integration and review are
outside it. Running the module first may warm caches. The focused case
reported the same assertion. Its subsequent repair passed the nine review
tests, 28 SCM tests including those nine, 26 provider tests and 11 portable
assurance tests in their respective environments. A missing runtime
dependency in the validation environment required a separate retry with
the locked runtime. These are component results.

```json
{
  "workpackage": "WP-AXIOM-V21-ACC-001",
  "slice": "AX21-O30-C2",
  "baseline_commit": "b8f0fe343f8ea25003bb20f3f1722e0f4681e705",
  "reference_pr_base": "0c1504fb3f9d47da86e376ac9b38635339a417b2",
  "pairs": 1,
  "feedback_process_ms": [183.445417, 136.385375],
  "test_cases": [9, 1],
  "context_files": [11, 8],
  "context_bytes": [180315, 120477],
  "tokens": null,
  "repeated_full_runs_saved": null,
  "review_effort_saved": null,
  "hosted_seconds_saved": null,
  "slice_paths": 2,
  "cumulative_paths": 804,
  "long_vm_shadow_slice": false,
  "long_vm_cumulative": true,
  "operating_policy_changed": false,
  "owner_decision": "PENDING"
}
```

The measured file bundles share the same eight source and test inputs.
The wider bundle also reads the GitHub SCM qualification, provider and SCM
source test modules. They remain part of impact validation. The two-path
comparison isolates the reader and regression. Adding the tooling widens
the pilot again. A smaller feedback bundle gives no credit for model
tokens, review effort or CI cost. No workflow consumes the preview.

To disable, omit the preview and use the original selector and review
procedure. The runtime fix has no tooling dependency. Keep the pilot
opt-in pending owner review. Reconsider adoption only with several
comparable slices, verified gate parity and a separate decision on any
operating rule. The next proposed check is authorized O30 readback with
independent review, subject to the existing owner and consumer boundaries.
