# Focused context, reviews and shared evidence

Start with root `AGENTS.md` and the matching row in
[the AI index](../../ai-index.md). The [topic catalog](../../ai-reference-index.md)
is loaded on demand. Keep a [short work package](templates/work-package.md):
result, owned area, acceptance, checks, last inspected state and next step.
Shared foundations or unclear impact widen reading and review; context selection
does not lower any source, security, independent-review or release requirement.

## Use the existing router and review protocol

Use the pinned validation environment after `./scripts/bootstrap_validation_env.sh`.
The examples use `.venv-validation/bin/python`; an operator may point to another
already verified environment with the same repository-pinned dependencies.

```bash
.venv-validation/bin/python scripts/dispatch_governance_agents.py --json \
  docs/operations/agents/efficient-workflow.md
.venv-validation/bin/python scripts/dispatch_governance_agents.py --json \
  scripts/lib/axiom_runtime/recovery.py
.venv-validation/bin/python scripts/dispatch_governance_agents.py --json \
  scripts/lib/axiom_runtime/store.py scripts/lib/private_credentials.py
```

The explanation selects Governance Analyst and Steward. Runtime recovery also
selects Architecture, Evidence and Release. Storage/credentials explicitly add
the corresponding data, architecture, DevSecOps and release perspectives; add
Policy when OPA is affected. A shared PostgreSQL test fixture also broadens an
otherwise explanatory scope. These are deterministic role selections, not
executed reviews or additional model calls.

For a real cross-domain change, create a private plan for **all** changed paths,
including dependencies actually changed. `base` is the inspected task baseline;
do not silently substitute a different branch or use only convenient files.

```bash
review_dir="$(mktemp -d "${TMPDIR:-/tmp}/axiom-review.XXXXXX")"
base="$(git rev-parse HEAD)" # capture before the task; keep this exact value
# Make the bounded edits, then prepare the review of that complete delta:
.venv-validation/bin/python scripts/dispatch_governance_agents.py \
  --base-ref "$base" --goal 'Concrete bounded task' \
  --plan-output "$review_dir/plan.json" --results-template "$review_dir/results.json"
```

Before a semantic review, inspect the baseline review/result, their original
revision, scope, findings and execution kind. Compare the actual delta **and**
imports/callers, schemas, configuration, locks and shared test helpers. An old
review of a bounded increment covers only that increment. Missing baselines or
uncertain impact require broader review. Do not mark old work as a fresh review.

In each applicable role output record a small inheritance table:

| Original plan/result hash and revision | Original finding/execution scope | Inspected source/dependency delta | Still applicable / reopen / unknown |
| --- | --- | --- | --- |
| Actual reference | Actual path, behavior and environment | Actual bytes/modes/contracts/helpers and rationale | Decision with limits; no automatic completion |

The required roles and complete current scope remain in the new plan. An inherited
finding does not complete a new role response. `role_lens` remains appropriate
for allowed coordinator perspectives; a separately required independent review
still needs an actual independent reviewer. Additional agents get bounded files,
questions, the current plan and evidence references, rather than the whole chat.
Specialists precede Steward. Recreate a plan after HEAD/index/source/contract
changes, then finish the required final review at the stable integrated commit.
Bundle review findings and finish source corrections before starting an expensive
final gate; the required final commit review still follows that shared evidence.
Exact unchanged bytes may justify transfer of an execution; new commit metadata
alone is not a reason to run the same tests again.

## One shared validation record

Run the required bootstrap/full validation and any impact-specific checks against
the final integrated source. Save original stdout/stderr privately. All reviewers
use the **same** `results.json` `validations` list with command, actual outcome and
evidence reference. The runner imports it without executing validators:

```bash
.venv-validation/bin/python scripts/run_agent_reviews.py \
  --plan "$review_dir/plan.json" --output-dir "$review_dir/prepared" \
  --validation-results "$review_dir/results.json"
```

This is prepare-only: no provider is started. An additional reviewer is not a
rerun reason. Keep a sibling `validation-context.json` with the inspected:

- HEAD/tree, all relevant working-file hashes **and modes**, source-before/after,
  plan/result hashes and any generated-output cleanup or source-adoption delta;
- platform, Python/OPA identities, dependency-lock and installed-version hashes;
- test definitions, relevant environment/skip preconditions, exact commands,
  exit codes, test counts/skips, elapsed process time and original log references.

This context is a reviewable evidence convention, not a new recorder or an
authenticated attestation. `--validation-results` imports declarations; it does
not authenticate that sibling or their logs. Reviewers inspect applicability.
Repeat checks when inputs/environment/tests change, evidence is insufficient,
or a mandatory gate requires execution. A component pass does not replace the
final integrated gate. The [existing protocol](how-to-run-agent-review.md) and
[tool contract](agent-review-tooling-reference.md) remain authoritative.

## Diagnose the existing log without another execution

The measurement CLI's `diagnose` hashes an existing regular log and retains a
bounded tail in the same pass, so both describe the same consumed bytes. It records
the explicitly supplied phase, last identifiable failed/successful
test, the last unittest footer's duration, error class, raw-log reference and
an optional reproduction command from an existing JSON argv array.

```bash
.venv-validation/bin/python scripts/axiom_measurements.py diagnose \
  --log "$review_dir/stderr.log" --phase focused-tests \
  --command-file "$review_dir/command.json" --output "$review_dir/diagnostic.json"
```

The output must be a new private file outside the checkout (mode 0600). Raw logs
stay referenced and unchanged. Missing fields remain null; a test duration is
not wall-clock or active effort. No command, test, model or ledger write occurs.
`--include-private-excerpt` explicitly includes a bounded failure excerpt; it and
argv can contain sensitive data. Keep diagnostics private, out of public packets
and out of the usage ledger. A bounded last failure is not a full failure inventory.

## Existing measurement and honest comparisons

Use `scripts/axiom_measurements.py usage-report`, the private SQLite ledger and
the [existing review-usage hook](axiom-v2.1-measurement.md#codex-aufrufe-und-reviews).
No second recorder or IDE-session capture is introduced. Summarize existing data
into a new dated private report; never relabel the July `latest` snapshot as current.
Calls outside the configured hooks, including unobserved IDE/collaboration calls,
remain unmeasured. Null is not zero. Leaf calls, turn aggregates, cumulative
counters and parent/child captures remain separate under the existing rules.

Compare only matching task scopes, source assumptions and known model/Reasoning
regimes. Keep opening-context bytes/files, observed tokens, summed process time,
elapsed time, implementation, review and rework separate. Without comparable
before/after records, report no savings percentage. Synthetic fixtures verify
the tooling, not real savings. Do not start extra model calls for a savings number
or change global model settings. Record further ideas briefly and stop after the
work package's acceptance criteria are met.
