# AXIOM Control Center: read-only pilot

**AXIOM V2.1** · [Native Installation, Betrieb und Wiederherstellung](axiom-v2.1-betrieb.md) · [Bedienung der geschützten Runtime](axiom-v2.1-bedienung.md)

Die folgenden Hinweise zur bisherigen Workbench beziehungsweise zur öffentlichen Projektion gelten jeweils nur für das dort beschriebene Betriebsprofil.

This guide describes the public-snapshot projection. The protected V2.1 runtime
has a separate durable job boundary for actual original intake, provider capture
and assessment; use the [streaming/measured guide](axiom-v2.1-streaming-measured.md)
and [central Goal](../planning/axiom-v2.1-goal-and-status.md) for that development scope.

## What this increment provides

The Control Center is a separate React/TypeScript/Carbon application backed by a
FastAPI read API. It reads existing public versioned AXIOM records and provides a
repository → official result or measured control → evidence journey.

Official DevSecOps and architecture results retain their own runs and baselines.
Only an index selection tied to a push on `main` can appear in
`official_results`. The API verifies the selected source and the viewer checks
the matching history entry. When only a branch, pull request or manual run
is available, that domain stays empty. The static viewer retains the tracked
result and history. No alternative result is selected from history.
Measured L1 controls and their matching assurance are a separate view. Source
timestamps are historical; API load time does not refresh them. The first slice
does not include the consolidated staging overlay.

The data contract remains `public_snapshot`: selected public historical records,
without persistent audit writes, live activity or private Workbench/audit data.
Access has two explicit profiles: local anonymous `public`, and `oidc` with login
and server-side repository read grants. The default Compose exposure is loopback.
This page describes public mode; see the [identity guide](control-center-identity.md)
for protected configuration, HTTPS requirements and remaining enterprise acceptance.
The optional [internal HTTPS profile](control-center-internal-https.md) packages
the TLS ingress and local CA for an internal installation without an existing proxy.
The [development plan](../planning/AXIOM_Control_Center_Codex_Handover_v0_1.md)
retains the broader audit and dynamic-operation roadmap.

## Follow a recorded assessment

1. Select a repository under **Gespeicherte Ergebnisse**. Read the official domain
   results separately from **L1-Messung**. The API load time describes the snapshot.
   The measurement and domain cards show their own run times.
2. Choose **L1-Controls öffnen**, select a control and inspect the evidence reference,
   artifact and digest. Check the run, attempt, commit and reference baseline before
   comparing the technical result with trust, replay, provenance or attestation.
   A missing reference stays visible. **Detail schließen** returns to the control.
3. In **Runtime und Aufträge**, select an authorized repository. Use **Zum Auftragsbestand**
   and **Einzelne Zuordnungen prüfen** on a supported assessment. The trace links
   focus stored references. Escape returns to the link. A gap has no link.
   A stored mapping alone does not establish that the policy is active today.
4. **Verlauf öffnen** reads the selected job's events on request. Expand a row,
   use the table or inspect the original JSON. The list follows recorded sequence.
   The job state can update independently. Reopen the history to read it again.
   Escape or **Verlauf schließen** returns to the trigger. Opening a history starts no job.
5. The [synthetic finding history](#protected-runtime-synthetic-finding-history)
   keeps the initial technical finding visible alongside responsibility, deadline,
   consent, execution, exception and reopening where recorded. These fixtures
   cannot establish a real remediation or operating approval.

## Local Docker start

Prerequisites: a compatible Linux-container runtime with Docker Compose, build
access to the pinned image and package dependencies, and a checkout containing
the intended public source records.

From the repository root:

```bash
docker compose -f deploy/control-center/compose.yaml config --quiet
docker compose -f deploy/control-center/compose.yaml up --build --wait
```

Open `http://127.0.0.1:8088`. The webserver forwards API requests to the internal API
service. The API has no separately published host port. To choose a different
local web port, set `AXIOM_CONTROL_CENTER_PORT` or use the documented Compose
`--env-file` option with a copy of `deploy/control-center/.env.example`.

Check the running read-only journey:

```bash
python3 deploy/control-center/check_http.py http://127.0.0.1:8088
```

Inspect or stop this isolated installation:

```bash
docker compose -f deploy/control-center/compose.yaml logs --tail 100
docker compose -f deploy/control-center/compose.yaml down
```

The initial images contain an explicit allowlist of application code, schemas and
public data. They do not include the complete Git checkout or local Workbench
state. The images and services use non-root users, read-only filesystems and
temporary writable storage. The base Compose file explicitly sets
`AXIOM_AUTH_MODE=public`; the separate OIDC overlay selects protected access.

The data is fixed at image build time. To use a newer accepted snapshot, update
the source checkout intentionally and rebuild the API image. Restarting the
same image does not fetch new consumer results.

### Source identity in the image

The first API image does not contain Git metadata. It exposes the exact source
hashes but reports `source_revision: null` and does not create commit-pinned Git
links without proof. This is an explicit limitation of the first packaged profile.
It does not claim that the image's data is the latest remote state.

### Verification scope

The dedicated `Control Center` GitHub workflow installs the locked application
dependencies, runs focused tests, builds the frontend and runs the Compose images
on an isolated CI runner. It also exercises the HTTPS login journey in Chromium
with an ephemeral test provider, plus anonymous denial and callback-log redaction
in the protected container profile. Read the actual workflow result for the exact commit;
the existence of the workflow is not evidence that it passed.

If the local development host lacks Docker, native API/browser checks can still
run. Report the missing container execution separately rather than equating
static configuration checks with a successful deployment.

## Native development

Use Python 3.12 and the Node version declared in the root `.node-version`. The
frontend has its own package and lock; it does not replace the root Workbench
regression package.

Create the API environment and install the runtime lock used by Control Center CI, including the protected API tests.

```bash
python3.12 -m venv services/control-center-api/.venv
services/control-center-api/.venv/bin/python -m pip install --require-hashes -r services/control-center-api/requirements-runtime.lock
```

Start the API from the repository root:

```bash
AXIOM_AUTH_MODE=public PYTHONPATH=services/control-center-api services/control-center-api/.venv/bin/python -m uvicorn axiom_control_center.app:create_app --factory --host 127.0.0.1 --port 8767 --workers 1 --no-proxy-headers --no-access-log
```

In a second terminal:

```bash
npm --prefix apps/control-center ci --ignore-scripts
npm --prefix apps/control-center run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` to the local API. The development
server is not a production webserver.

`AXIOM_DATA_ROOT` can select a compatible local public-data bundle for the API.
The API implementation and its imported AXIOM library code still require their
expected schema layout. There is no HTTP parameter for arbitrary filesystem paths
or remote URLs. Selecting a path does not approve a private data source; this
increment's data contract and images still contain only the selected public records.

The API requires an explicit access mode. Native starts without `AXIOM_AUTH_MODE`
fail rather than assuming public access. Clear protected-profile settings when
starting an intentionally public local instance.

## API contract

| Method and path | Result |
| --- | --- |
| `GET /api/v1/health` | Readiness for the loaded public snapshot. |
| `GET /api/v1/openapi.json` | Machine-readable application contract. |
| `GET /api/v1/auth/session` | Explicit public/OIDC mode and application session state. |
| `GET /api/v1/repositories` | Repository summaries with separate official and measured results. |
| `GET /api/v1/repositories/{owner}/{name}` | Selected repository and measured controls. |
| `GET /api/v1/repositories/{owner}/{name}/controls/{control_id}` | Selected stored control, matching assurance and bound evidence metadata. |

There is no governance or audit write endpoint. OIDC mode adds login/callback and
session logout routes described in the identity guide. Unknown repository/control identifiers return a
not-found response; invalid source data must remain an explicit unavailable/error
state rather than being converted into empty successful results. The OpenAPI JSON
is local; no external Swagger/ReDoc assets are required.

<a id="synthetic-history"></a>

## Protected Runtime · synthetic finding history

In the local browser test, choose **History**, open the Runtime workspace
and select **Lifecycle Test**. Under **Befundverläufe**, choose **Verlauf
prüfen** for a stored receipt. The test server creates three examples
with independent receipt IDs. One records a closure followed by a newer
failure. One records a withdrawn exception and a later renewal. The
truncated copy must show an unconfirmed history. Expand a row to compare
its effective time with the time it was recorded and inspect its source
and transaction digests. A row shows the original
decision. Its expanded status refers to the displayed UTC cutoff, so a
later withdrawal leaves the earlier approval visible.
Closing the view and reopening it requests a fresh replay.

The protected read path is
`GET /api/runtime/v1/repositories/{repository_id}/evidence/{evidence_id}/lifecycle`.
It requires a non-service identity with read access to that Runtime
repository. It applies only to the installed synthetic GRS-002 profile
for `synthetic/governance-lifecycle`. The test account exists only in
the isolated browser harness. The public snapshot and static viewer
have no such route.

For a separate local test, use an authorized operator and the existing
`intake_evidence` job. Supply the following two parts from the same
synthetic demo run, keeping the expected ledger head from its index.

* `content_base64` encodes a UTF-8 JSON object containing only `as_of`
  from the index and `transactions` from the complete ordered ledger.
  The view accepts one unambiguous finding, up to 32 transactions and
  512 KiB of decoded content.
* `metadata` contains only `profile` set to `axiom-synthetic-lifecycle-v1`,
  the opaque Runtime `repository_id`, the index finding's `finding_id`
  and `head_digest` from `ledger_head_ref.digest`. A generic upload with
  empty metadata has no such binding.

The receipt identifies the selected bytes. Replay checks every transaction
and its embedded resources. These checks do not authenticate the test
author or establish that a submitted history is the latest one. A gap,
a conflict, an unavailable verifier for a supplied signature or an
inconsistent selection cannot yield a confirmed view. The measured
scan 010 retains its own evidence and consent requirements.

## Focused verification

```bash
./scripts/bootstrap_validation_env.sh
AXIOM_RUNTIME_TEST_OPA="$PWD/.venv-validation/bin/opa" PYTHONPATH=scripts:services/control-center-api services/control-center-api/.venv/bin/python -m unittest discover -s services/control-center-api/tests -v
npm --prefix apps/control-center test
AXIOM_TEST_PYTHON="$PWD/services/control-center-api/.venv/bin/python" npm --prefix apps/control-center run test:integration
npm --prefix apps/control-center run build
```

The integration check starts its own explicit-public temporary loopback API and exercises React
DOM interactions against real repository data. It uses jsdom and does not verify
browser layout or visual accessibility. Separate DOM tests cover session expiry,
logout errors and delayed-response clearing. Browser and container execution
remain separate checks; the identity guide includes the Chromium command.

With the pinned environment prepared above, finish the repository validation for the intended change.

```bash
./scripts/validate_all.sh
```

For documentation, prepare the existing documentation environment and run
`.venv-docs/bin/mkdocs build --strict`. Inspect generated changes and retain only
the intended artifacts. Never update accepted evidence just to make a display
appear current.

## Next increments

1. Accept the implemented OIDC/repository-authorization profile with an actual
   enterprise IdP, HTTPS ingress and reviewed data selection before protected shared use.
2. Add persistent audit scope, reviewer assessments, findings, actions and stable
   audit snapshots with PostgreSQL, migration and recovery procedures.
3. Connect actual runtime observations and then server-sent updates; keep observed
   activity separate from official accepted results.
4. Integrate additional Dashboard areas through the same explicit data boundary.

See the [foundation ADR](../planning/control-center-foundation-adr.md),
[identity ADR](../planning/control-center-identity-adr.md),
[source inventory](../planning/control-center-source-inventory.md) and
[handover](../planning/AXIOM_Control_Center_Codex_Handover_v0_1.md).
