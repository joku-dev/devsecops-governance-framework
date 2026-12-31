# AXIOM V2.1 on macOS and Linux

The candidate runtime uses the same Python modules and signed package format on
macOS and Linux. API and worker have separate entrypoints and share durable
PostgreSQL state. SQLite is the local reference/test backend. Existing Workbench,
pilot state and public-snapshot deployments retain their own paths.

The [streaming originals and measured-assurance guide](axiom-v2.1-streaming-measured.md)
adds the explicit large-original/snapshot profiles, exact source/run capture,
full 94-/105-role assessment and controlled upload reconciliation.

## Observe a CI run through a configured adapter

CI and SCM are independent configuration axes. Add an explicit `ci_integrations`
mapping to the private runtime configuration; its key is the registered opaque
SCM repository ID, while `native_id` and `path` identify the CI project. This can
map a GitHub SCM repository to an explicitly configured GitLab CI project.
That mapping is an operator declaration, not independently verified evidence
that the CI project checked out that SCM repository.

```json
{
  "ci_integrations": {
    "<registered opaque repository ID>": {
      "provider": "gitlab-ci",
      "instance": "https://gitlab.example",
      "native_id": "42",
      "path": "group/nested/builds",
      "token_file": "/absolute/operator/credentials/ci-read-token"
    }
  }
}
```

The token is an independently provisioned operator-owned regular file with mode
`0600`. The instance is an HTTPS origin without a trailing slash, credentials,
query or API path. `gitlab-ci` uses `/api/v4`; `github-actions` uses
`https://api.github.com` for `https://github.com` and `/api/v3` for an explicitly
configured enterprise origin. Its CI path is `owner/repository`. Neither the
request nor a provider response can redirect credentials to a different origin.
JSON responses are bounded and redirects are refused. Binary artifact redirects
use the separate explicit-origin contract below.

The authenticated Control Center operation **CI-Lauf prüfen** and HTTP job kind
`inspect_ci` accept only `run_id`, `attempt` and expected commit `revision`.
The local CLI enqueues the same durable work:

```bash
python scripts/axiom_runtime.py inspect-ci --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' \
  --run-id 123 --attempt 1 --revision '<expected full commit>' \
  --subject '<locally granted operator subject>' --idempotency-key ci-123-1
python scripts/axiom_runtime.py worker --config /absolute/operator/runtime.json --once
```

Use the isolated runtime environment for these commands. The CLI relies on
local access to the private runtime configuration and its configured operator
grant; it is not a remote OIDC login. The worker rechecks that grant before
executing the job. Reusing the same idempotency key/payload returns the existing
job. A changed payload requires a new key. Re-observing a changing CI run is an
explicit new job, never an update of its old observation.

GitHub reads a specific run attempt and checks the returned run, attempt,
repository and commit. GitLab checks project, pipeline and commit, and exposes
the **current pipeline snapshot**. Its accepted `attempt=1` is a contract
convention; it is not proof of the first historical execution. Higher attempts
are explicitly unsupported. See the upstream
[GitHub run-attempt contract](https://docs.github.com/en/rest/actions/workflow-runs#get-a-workflow-run-attempt)
and [GitLab pipeline contract](https://docs.gitlab.com/api/pipelines/#retrieve-a-single-pipeline).

The result retains normalized state/conclusion and original provider status and
conclusion. A failed CI run can produce a successful observation job whose
`ci.conclusion` is `failure`; a provider/identity error fails the job. Unknown
provider states remain unknown. No result grants Governance acceptance, evidence
Trust or blocking authority. Dispatch remains unsupported. Bamboo and
hosted-target qualification remain open.
The [functional acceptance map](../planning/axiom-v2-functional-architecture-acceptance.md)
records the remaining services and tests.

## Collect CI artifacts into the shared evidence store

The Control Center operations **CI-Jobs und Artefakte anzeigen** (`catalog_ci`)
and **CI-Artefakt aufnehmen** (`collect_ci`) use the same durable operator jobs
as the CLI. First request the catalog with the exact run, attempt and revision;
then select native job and artifact IDs from its result. The collection payload
adds only `job_id` and `artifact_id`. URLs, credentials, origins and filesystem
destinations are never request fields.

```bash
python scripts/axiom_runtime.py catalog-ci --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' \
  --run-id 123 --attempt 1 --revision '<expected full commit>' \
  --subject '<locally granted operator subject>' --idempotency-key catalog-123-1
python scripts/axiom_runtime.py worker --config /absolute/operator/runtime.json --once
python scripts/axiom_runtime.py collect-ci --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' \
  --run-id 123 --attempt 1 --revision '<expected full commit>' \
  --job-id '<native job ID>' --artifact-id '<native artifact ID>' \
  --subject '<locally granted operator subject>' --idempotency-key capture-123-1
python scripts/axiom_runtime.py worker --config /absolute/operator/runtime.json --once
```

GitHub catalogs jobs through the specific attempt endpoint and artifacts through
the workflow-run endpoint. Its artifact response binds run/repository/head SHA
but provides no reliable job or attempt association. Consequently collection
retains the selected job as **requested**, and reports artifact job/attempt
binding as `unavailable`, including on a later attempt. Names, timestamps and
successful upload steps never substitute for this missing identity. GitLab
catalogs pipeline jobs including retries; each retry has a distinct native job
ID. Its archive is fetched by that job ID. Pipeline `attempt=1` keeps its
current-snapshot meaning. See the upstream
[GitHub artifact API](https://docs.github.com/en/rest/actions/artifacts),
[GitHub job API](https://docs.github.com/en/rest/actions/workflow-jobs), and
[GitLab jobs/artifacts APIs](https://docs.gitlab.com/api/job_artifacts/).

An optional private profile field `artifact_origins` lists exact HTTPS origins
allowed for signed storage redirects, for example
`["https://operator-confirmed-storage.example"]`. There is no wildcard, implicit
storage trust or response-selected allowlist. Provision the actual required
origin for the selected installation; without it redirected downloads fail.
Every redirect drops the bearer credential, even when it returns to the API
origin. Binary requests ignore proxy environment settings, verify TLS and permit
at most three redirects. Signed URLs and response bodies are absent from errors.
JSON catalogs have at most ten pages of 100 rows per collection.

Collection requires a completed run/job, checks catalog identity both before
and after download and checks a provider SHA-256 digest when supplied. Downloads
are limited to 16 MiB; ZIP contents to 256 entries and 16 MiB total expansion,
with an expansion-ratio limit. All members and CRCs are checked in memory before
any receipt is stored. Traversal, absolute/ambiguous paths, duplicate names,
case aliases, file/directory conflicts, encryption, special files and links are
rejected. Files are never extracted to provider-chosen paths.

The original ZIP and each regular member pass through the common encrypted
`EvidenceStore`, with independent SHA-512 receipts and immutable acquisition
metadata. The job result returns archive/member evidence IDs; a suitable JSON
bundle member can be submitted to the existing `evaluate` job. That evaluation
continues to declare its input provenance. Acquisition metadata, operator SCM/CI
mapping and checksums do not verify producer claims. Producer signatures,
complete SCM/checkout context closure, full-domain evaluation, controlled retry
health reporting and real hosted-target qualification remain separate open
requirements. No official result index/latest state, Trust level or blocking
mode is updated. An interrupted storage write can leave retained private
receipts; only a succeeded capture job presents a completed member set.

## Assess the selected domain model

Upload a domain assessment JSON through **Evidenz aufnehmen**, then select
**Fachmodell bewerten** with its returned evidence ID. HTTP uses
`assess_evidence` with only `evidence_id`; callers cannot select executable paths,
OPA arguments or enforcement modes. The CLI enqueues the same job:

```bash
python scripts/axiom_runtime.py assess-evidence --config /absolute/operator/runtime.json \
  --repository-id '<registered opaque repository ID>' --evidence-id '<stored evidence ID>' \
  --subject '<locally granted operator subject>' --idempotency-key assessment-1
python scripts/axiom_runtime.py worker --config /absolute/operator/runtime.json --once
```

Configure the checksum-approved absolute `opa` binary in the private runtime
configuration. The input envelope contains `schema_version:1`, `domain`
(`devsecops` or `architecture`), `profile`, `repository`, full commit `revision`
and the existing V1 `payload`. Complete, explicitly synthetic fixtures are
[DevSecOps](../../examples/axiom-v2.1-assessment-devsecops.synthetic.json) and
[architecture](../../examples/axiom-v2.1-assessment-architecture.synthetic.json).
They declare positive test claims for `team/service`, native ID42 and revision
`aaaa…`; they are not observed project evidence or approvals. Use a matching
isolated fixture repository to reproduce them. Actual assessments need their
actual identity/revision/input rather than copied positive declarations.

For DevSecOps, supply a consistent `run_context` when present. Its
`repository_id` and `commit_id` must match the subject. Its `run_id` and
`event` must agree with the corresponding pipeline fields when both are
present. A conflict returns `assessment_run_context_mismatch`. Check the
original run before preparing a corrected envelope. Keep the original bytes
and identify any mapping to the declared envelope. A captured run ID is
checked independently even when `pipeline.pipeline_run_id` is absent.
An unknown artifact attempt stays unknown. See
[GCR-2026-264](../../governance/change-requests/GCR-2026-264-v2.1-domain-run-context.md).

`released-l1` evaluates the unchanged selected released package:16 DevSecOps L1
controls or four architecture gates. `repository-model` evaluates current source
bytes:46 DevSecOps model controls or four architecture gates. The latter is a
source-bound assessment, not an approved replacement baseline. The service
freezes input, repository/revision, model/schema/policy/helper bytes, release
checksums and actual OPA identity; queued work rejects drift before execution.

Before accepting a DevSecOps `repository-model` job, AXIOM checks the L1,
L2, L3 and GOV files under `model/controls` against the 46 unique IDs in
`control-coverage.yaml`. The binding includes that roster. A missing level
or a conflicting selection prevents a new assessment. The full control and
coverage generators also reject an incomplete inventory before writing.
Treat any existing reports as previous results. Restore the complete,
reviewed source set or verify and restore the installed package, then
submit a fresh assessment. A single signed mapping can establish provenance
for one control while the rest of the selected model remains unmapped.

In native DevSecOps `repository-model` reports a single OPA query can
cover two controls. The control row counts only denials beginning with its
own identifier for the following shared queries. A control with a separate
structured evidence check keeps that check.

| Query | Control IDs in the query |
| --- | --- |
| `vulnerability_gate` | DSCB-L1-REQ-009 and DSCB-L1-REQ-010 |
| `access_control` | DSCB-L2-REQ-003 and DSCB-L2-REQ-004 |
| `artifact_signing` | DSCB-L2-REQ-007 and DSCB-L2-REQ-008 |
| `iac` | DSCB-L2-REQ-009 and DSCB-L2-REQ-010 |
| `pipeline_security_gates` | DSCB-L2-REQ-011 and DSCB-L2-REQ-012 |

For example, a scan can be present while a critical vulnerability remains
unresolved. In that case 009 passes and 010 fails. The policy still fails,
and the private assessment retains its complete messages. A missing or
unrecognized leading ID, separator or description keeps the aggregate
failure for mapped controls. The released profile retains its original
aggregate behavior. Compare stored results using their source digests.
Reprepare work queued against an earlier reader.

The result retains V1 control states, including `not_tested` and
`not_applicable`, architecture findings/remediations and advisory evidence.
Architecture gate execution does not supply individual requirement decisions.
Results remain declared-input/unverified/report-only; the existing proposal
preparation can attach them to a reviewable candidate. No official latest state,
Trust, source decision, release or blocking permission follows from a pass.
The old **Pipeline-L1-Gates bewerten** operation keeps its limited portable scope.

For CI-acquired members, both evaluation paths first verify the completed local
capture and exact member/archive receipt custody. Known typed CI and nested V1
run/revision/repository contradictions are rejected. GitHub source-head and PR
merge checkout stay distinct; unknown role or missing artifact job/attempt proof
is not invented. All provider HTTP header/body reads share the monotonic deadline
and cancellation checks; connect/handshake have separate timeout bounds and system
DNS still follows resolver limits. No hard guarantee against a blocked system
resolver is claimed.

## Capture and restore a controlled native snapshot

The operator path supports a single host with one shared private state root per
deployment, SQLite or PostgreSQL, and a fresh restore destination. It is not an
HTTP/worker job: an ordinary runtime would itself hold the shared operating lease
that an exclusive snapshot must refuse. Stop all API/worker processes for that
state through the normal service procedure before capture. Running jobs must
reach a terminal state; backup refuses active work.

Run the commands as the runtime-state owner. Supply a separate private32-byte raw
AES backup-key file, ML-DSA-65 signing private key and independently pinned trust
registry. Keep all input/output/key/trust paths absolute and outside state.
The backup key must differ from the runtime evidence/DB key. Existing snapshot
files are not replaced. Do not copy keys or configuration into the state tree.

```bash
python scripts/axiom_runtime.py backup-runtime --config /absolute/operator/source-runtime.json \
  --snapshot-file /absolute/operator/backups/snapshot-1.json \
  --backup-key-file /absolute/operator/keys/backup.aes256 \
  --backup-trust-registry /absolute/operator/trust/backup-publishers.json \
  --backup-signing-key /absolute/operator/keys/backup-publisher.private.pem \
  --backup-signing-key-id backup-publisher-1 --deployment-id deployment-1 \
  --snapshot-id snapshot-1 --runtime-revision '<actual captured runtime revision>'
python scripts/axiom_runtime.py restore-runtime --config /absolute/operator/fresh-runtime.json \
  --snapshot-file /absolute/operator/backups/snapshot-1.json \
  --backup-key-file /absolute/operator/keys/backup.aes256 \
  --backup-trust-registry /absolute/operator/trust/backup-publishers.json \
  --backup-signing-key-id backup-publisher-1 --deployment-id deployment-1 \
  --snapshot-id snapshot-1 --runtime-revision '<same expected runtime revision>'
```

Provision the fresh target configuration/runtime key independently. Its state
root may contain only the persistent operation lock, and its PostgreSQL database
must have no runtime state. Select the matching deployment, snapshot, runtime
revision, repositories, backend/schema/layout and expected signer deliberately;
metadata assertions do not independently prove installed code or rollback age.
The trust registry has the same pinned public-key structure as package trust
below. Root administration of another service UID, automatic chown/migration and
service switching are not qualified by these commands.

All native runtimes take a lifetime shared local/PG lease before opening state.
Their store transactions also take the matching shared PG transaction fence;
lost/replaced leases fail closed. Capture takes exclusive local/PG leases plus
PG table locks. Authentic jobs/events/approvals and evidence, including known
receipt/archive/member/parent references, are checked before signing. Missing
referenced state, wrong table layout, or a nonterminal job prevents success.
Sessions and login flows are excluded: restored users reauthenticate.

The explicit v2 snapshot envelope supports64MiB canonical content,4,096 evidence
files and10,000 rows per table. A real16MiB evidence blob is included in tests;
exceeding capacity is refused. AES-GCM encrypts captured state and ML-DSA signs
its bound envelope. Restore checks actual signer identity, expected context,
layout, authenticated content and complete references before staging. A different
trusted signer cannot substitute for the expected signer. Files are published
without replacing the lock/root anchor; an incomplete marker blocks runtime
startup after interruption and is removed only after successful restoration.

The configuration, runtime key, independent backup key, signing private key and
trust registry remain separate operator responsibilities. Retained terminal
approval history does not reactivate jobs. In-place switching, controlled
update/rollback, production recovery, independent monotonic replay detection,
HA/NFS and complete operating acceptance remain open. No running personal VM or
user database is modified by the isolated qualification tests.

## Build and verify an immutable package

Use the pinned runtime controller environment, which includes `cryptography`
and its native ML-DSA-65 implementation. Build the actual Control Center assets
with the pinned Node toolchain first. Node is a build dependency; native API and
worker services do not require Node.

Package signing uses an external operator-owned ML-DSA-65 private key. The
verifier receives a separate trust registry; it never trusts a key supplied by
the archive. Registry JSON has this structure:

```json
{
  "schema_version": 1,
  "keys": [
    {
      "key_id": "runtime-publisher-1",
      "public_key_path": "/absolute/operator/trust/publisher.public.pem",
      "public_key_sha512": "<128 lowercase hexadecimal characters>",
      "not_before": "2026-01-01T00:00:00Z",
      "not_after": "2028-01-01T00:00:00Z",
      "revoked": false
    }
  ]
}
```

Provision and review this registry independently of received packages. The
public-key fingerprint, key validity and revocation are checked. The private key
must be an operator-owned regular file with mode `0600`; keep it outside the
checkout and package. A registry may contain current and replacement publisher
keys to support rotation. Removing or revoking a key prevents new verification;
retained historical artifacts are not rewritten.

```bash
.venv-axiom-runtime/bin/python scripts/package_axiom_runtime.py build \
  --archive /absolute/output/axiom-runtime.tar.gz \
  --trust-registry /absolute/operator/trust/registry.json \
  --key-id runtime-publisher-1 \
  --private-key /absolute/operator/keys/publisher.private.pem \
  --web-dist /absolute/build/control-center/dist \
  --include scripts/lib/axiom_runtime \
  --include services/control-center-api \
  --include scripts/axiom_runtime.py \
  --include scripts/package_axiom_runtime.py

.venv-axiom-runtime/bin/python scripts/package_axiom_runtime.py verify \
  --archive /absolute/output/axiom-runtime.tar.gz \
  --trust-registry /absolute/operator/trust/registry.json
```

By default, packaging selects indexed runtime data and code from the working
tree. Explicit `--include` files or directories add intended untracked candidate
files; they do not automatically add other untracked files. Missing tracked
files stay missing. A package manifest records the observed HEAD as context,
not as proof that the packaged uncommitted bytes equal that commit. Every
selected byte, relative path, file size and executable mode has a SHA-512 entry.
Source changes during the build prevent publication.

For repository-model assessments, review the Python reader and the artifact
signing rule together. When either file changes, check its SHA-256 with
`shasum -a 256 scripts/lib/axiom_runtime/assessments.py policies/opa/artifact_signing.rego`
and update the matching entry in `config/axiom-artifact-signing-pair.json`
in the same reviewed change. Keep the profile `axiom-artifact-signing-pair-v1`
and both exact paths. Exercise positive and negative assessment cases before
signing. The builder never refreshes this declaration automatically.

The builder checks the declaration before signing. Archive verification,
extraction and installed verification check the same bytes without running
package code. For `package_required_signing_pair_missing` or
`package_signing_pair_mismatch`, restore a complete reviewed set and rebuild.
A matching declaration establishes byte consistency. Reviewers still need to
verify the rule's behavior and obtain any required owner decision. For older
packages without a declaration, the installer recognizes the five recorded
reader versions with their shared historical rule. Standalone tools without a
reader and standalone legacy baseline readers without a rule remain supported.

The archive contains canonical `MANIFEST.json`, an ML-DSA-65 `SIGNATURE.json` and
`payload/` files. Its `release_id` is the SHA-512 of the canonical manifest; its
`archive_sha512` identifies the actual compressed archive. These are different
identities. The manifest signature binds the package purpose and all file
hashes. Verification rejects missing/extra/duplicate members, traversal, links,
unsafe modes, altered files, malformed signatures and oversized inputs.
Git metadata, virtual environments, OS/editor artifacts and private-key files
are excluded. Known private-key material is also rejected by content inspection;
operators still review explicitly selected files for other sensitive material.

Built frontend files enter only through the explicit `--web-dist` directory.
They are installed as `web/`; set `web_root` to `"web"` in runtime configuration.
This package-relative mount avoids embedding an archive or release hash in the
configuration or assets. No caller-supplied path from a request selects assets.

### Installed document review

Run the trusted operator tools with an externally pinned registry and the
release ID from the approved installation record. The destination supplies
data only. No Git checkout or temporary index is required.

```bash
.venv-axiom-runtime/bin/python -B scripts/package_axiom_runtime.py document-review \
  --destination "$AXIOM_RELEASE" --trust-registry "$OPERATOR_REGISTRY" \
  --release-id "$EXPECTED_RELEASE_ID"
```

With no review inputs, the command prints the existing public snapshot as
JSON and recomputes freshness. Stale data stays visible with its limitations.
For a new redacted projection, supply all of the private inputs together.

```bash
.venv-axiom-runtime/bin/python -B scripts/package_axiom_runtime.py document-review \
  --destination "$AXIOM_RELEASE" --trust-registry "$OPERATOR_REGISTRY" \
  --release-id "$EXPECTED_RELEASE_ID" --report "$PRIVATE_REPORT" \
  --manifest "$PRIVATE_MANIFEST" --decision "$DECISION_ONE" \
  --decision "$DECISION_TWO" --comparison-count 3
```

Repeat `--decision` once per finding. The comparison count is the actual
number of targeted comparisons and can differ from the finding count.
Keep the inputs in an operator-controlled directory outside the release.
The command verifies all package members and the current requirement
population before emitting one redacted result to stdout. Invalid release
identity, missing members, stale private inputs or inconsistent decisions
cause exit 2 with no result. There is no publication, ownership approval
or write to the installed release. The Git-based publisher remains available
in a working checkout.

## Native macOS

Use Python 3.13 and an isolated environment. Verify/extract with the trusted
controller before executing any received runtime code:

```bash
.venv-axiom-runtime/bin/python scripts/package_axiom_runtime.py extract \
  --archive /absolute/output/axiom-runtime.tar.gz \
  --trust-registry /absolute/operator/trust/registry.json \
  --destination /absolute/releases/<release_id>
```

Extraction rechecks the signature and all contents before creating the release.
An existing release is accepted only if its signed contents are still identical;
it is never repaired or overwritten in place. Keep the environment outside the
immutable code tree:

```bash
python3.13 -m venv /absolute/environments/<release_id>
/absolute/environments/<release_id>/bin/python -m pip install --require-hashes \
  -r /absolute/releases/<release_id>/services/control-center-api/requirements-runtime.lock
/absolute/environments/<release_id>/bin/python \
  /absolute/releases/<release_id>/scripts/axiom_runtime.py check-config \
  --config /absolute/private/runtime.json
/absolute/environments/<release_id>/bin/python \
  /absolute/releases/<release_id>/scripts/axiom_runtime.py serve \
  --config /absolute/private/runtime.json
```

Start `worker --config /absolute/private/runtime.json` in a separate terminal
using the same interpreter and package entrypoint. Keep runtime state outside the
release. Configure PostgreSQL for shared operation; SQLite remains a local
reference backend and does not disable authentication.

For native HTTPS, pass the same absolute `--tls-cert-file` and `--tls-key-file`
paths to both `check-config` and `serve`. The certificate file contains the
server chain; its matching unencrypted PEM key must be private. Provision both
outside the package and runtime data. The server requires TLS 1.3, verifies
material before opening runtime state and refuses invalid or partial TLS
selection without falling back to HTTP. It remains bound to loopback; a tunnel
must preserve the certificate hostname and clients must trust its actual CA.
No TLS flags retain the explicitly local HTTP profile. The worker takes no TLS
flags. Native API shutdown allows 20 seconds for existing connections before
cancelling outstanding server tasks; durable submitted jobs remain in storage.

For example, append these flags to the two commands above:

```bash
--tls-cert-file /absolute/private/server-chain.pem \
--tls-key-file /absolute/private/server-key.pem
```

The runtime checks and loads the same descriptor bytes, using private unlinked
temporary descriptors. Certificates must be regular files owned by root or the
reader and not writable by group/others; keys use the private-file/ACL rules
below. Do not copy test CAs into system trust or use clients with verification
disabled. TLS 1.3 alone establishes neither PQ key exchange nor BSI conformity.

Configuration is an operator-owned regular JSON file with mode `0600`. It
contains an absolute `state_root`, `database` (`driver`: `postgresql`, `dsn`),
`evidence_key_base64` (a randomly generated 32-byte AES key), `repositories` and
`oidc` (`issuer`, `audience`, `jwks_url`, server-side subject-to-repository grants). Optional `oidc.ca_file` is an absolute
operator-provisioned CA file for API-token JWKS HTTPS. Invalid or unreadable CA
configuration fails startup; system trust is used when omitted. Redirects and
certificate/hostname errors are refused. Proxy environment variables cannot
redirect this identity traffic.
On Linux, systemd may expose a root-owned credential through a per-user POSIX
ACL. Its apparent group bits represent an ACL mask; they do not prove group
access. The runtime recognizes a valid ACL only when effective access is limited
to root and the current reader, with no group/other access. Unknown or malformed
ACLs fail closed; an ordinary group/world-readable file is still rejected.
The type/permissions and bytes are checked through the same no-follow descriptor.
This addresses the documented
[systemd credential ACL behavior](https://github.com/systemd/systemd/issues/29435)
without replacing the private-configuration requirement.

Browser login additionally needs the configured browser endpoints, client
credentials, redirect URI and a separate session-encryption key. Keep private
configuration and keys outside packages; back them up separately from data.

## One browser identity for V2.1 workspaces

Native `create_api` with `oidc.browser` composes one OIDC login for saved results
and runtime work. Configure the client callback as
`https://<control-center-origin>/api/v1/auth/callback`. Updating an old
`/api/runtime/v1/auth/callback` registration is an explicit migration; the old
configuration is rejected at startup. Existing old cookies are not promoted to
new sessions. Retain the session-encryption key across restarts.

The `oidc.browser` configuration retains `client_id`, `client_secret`,
`authorization_endpoint`, `token_endpoint`, `redirect_uri` and
`session_key_base64`. Verified discovery must match those configured endpoints
and `oidc.jwks_url`. Optional browser `ca_file` selects an operator-provided trusted CA; it inherits
`oidc.ca_file` when omitted. API-token JWKS and browser discovery/exchange keep
separate configuration scopes, and CA selection belongs to the frozen identity
profile. TLS verification is never disabled. Additional endpoint origins require the explicit
`allowed_endpoint_origins` list. Configuration is trusted local deployment data.

Add `snapshot_policy` with the same version-1 reader policy documented in the
[Control Center identity guide](control-center-identity.md) to grant saved-result access.
Omitting that policy gives no snapshot reader grants. Runtime roles remain in
`oidc.grants`, keyed by subject and opaque runtime repository identity, and are
rechecked against the current private configuration. Changes to the browser or
issuer/audience/JWKS profile close both native workspaces until controlled API
restart; profile-bound old sessions/flows cannot revive pre-change grants after
restart. Runtime grant-only edits remain effective on each request and worker
execution. A snapshot reader does not
receive runtime roles; a runtime viewer cannot submit operator work. Tokens stay
server-side. API JWTs retain separate audience/type verification.

The native identity-store adapter encrypts durable login/session records. Its
overall 2,304-record capacity is checked atomically across independent SQLite or
PostgreSQL connections; expired records are pruned on admission. Login callbacks
consume their flow once, including after API restart. Both logout entrypoints
revoke the same browser session and clear both UI workspaces. The snapshot-only
Compose profile retains its original process-local 256-flow/2,048-session store
and single-worker requirement. A shared origin is not permission inheritance.

Without `oidc.browser`, native composition deliberately serves only the retained
public snapshot and authenticated service-token runtime API; no browser runtime
workspace is advertised. This is a separate explicit composition, never fallback
after a protected identity error. The standalone snapshot app still requires an
explicit `AXIOM_AUTH_MODE=public` or complete `oidc` environment profile.

The [internal HTTPS profile](control-center-internal-https.md) from PR447 is retained.
Native HTTPS is now available directly through the pinned Uvicorn context
factory. Its systemd rollout still needs matching source-bound execution;
real enterprise IdP acceptance remains separate. The local browser test uses an ephemeral localhost CA
and test IdP, rather than a production identity or certificate.

## Automated Linux VM installation

`infra/ansible/runtime.yml` targets one explicit Ubuntu 24.04 or 26.04 host
(amd64 or arm64). It uses the checked-in controller verifier and the external
trust registry before extracting or transferring candidate code. On the target
it verifies the retained archive SHA-512 and all transferred file hashes, sizes
and modes against the controller-authenticated manifest. This is a transitive
controller-to-host integrity check; it does not execute an unverified packaged
verifier to establish trust in itself.

Prepare an `axiom` inventory group with one SSH host and keep host-key checking
enabled. Private deployment variables include:

- `axiom_v2_archive`, `axiom_v2_archive_sha512`, `axiom_v2_trust_registry` and
  `axiom_v2_runtime_config`: controller paths/digest selected by the operator.
- `axiom_v2_controller_python`: explicitly select the separate pinned runtime
  interpreter with cryptography 51.0.1 / ML-DSA-65. The Ansible controller requires
  Python 3.13 and `requirements-deployment.lock` (cryptography 50.0.2); keep those
  environments separate. Combining the locks cannot provide the required signer.
- `axiom_v2_local_postgres`: defaults to true; false selects an explicitly
  managed external PostgreSQL instance.
- `axiom_v2_tls_certificate` and `axiom_v2_tls_private_key`: optional paired
  absolute controller paths selecting native TLS 1.3. Optional
  `axiom_v2_tls_ca_certificate` selects the CA for the verified target health
  request; otherwise system trust applies. `axiom_v2_tls_health_host` is
  `localhost` by default, optionally `127.0.0.1`; provision a matching SAN.

```bash
ansible-playbook -i /private/inventory.yml infra/ansible/runtime.yml \
  -e @/private/axiom-runtime-deployment.json --check
ansible-playbook -i /private/inventory.yml infra/ansible/runtime.yml \
  -e @/private/axiom-runtime-deployment.json
```

Check mode verifies the signed package and selected TLS material on the controller,
checks existing target TLS-parent metadata without following the final link, and then ends. It does
not simulate installation or prove database migrations, remote dependencies or
service health. Normal execution first executes a transient service to prove
credentials, no-new-privileges, private temporary storage and read-only system
protection actually work. A systemd-compatible command alone is insufficient.
An unsupported environment is rejected before package/account/database changes.
Normal execution then checks free space, creates an unprivileged
service account and optional dedicated PostgreSQL database, installs hash-locked
dependencies, validates private configuration and starts API/worker units.
Private configuration is hidden from command output and delivered through
systemd credentials. Credentials are snapshots taken at service start: apply
configuration/grant changes through the playbook so both services restart with
the new credentials. Editing `/etc/.../runtime.json` alone does not hot-reload
the credential copies of already running services.

The controller snapshots the checked TLS bytes under `no_log`; the target
publishes a complete content-addressed root-owned `0700` bundle with `0600`
files below the configuration directory's `transport` directory. Existing
transport parents must already be private root-owned directories without a
symlink; the preflight refuses an unsafe parent before installation writes.
Existing bundles are verified, never repaired or replaced. Only the API unit receives
certificate/key credentials. Rotation changes the unit's selected bundle and
restarts it; stage-only preparation retains the active unit and credentials.
Old bundles remain retained. Activation failure stops services and requires the
controlled recovery path; it does not automatically restore earlier units or
credentials. Omitting TLS
from an already managed HTTPS endpoint refuses before activation; disabling it
requires the explicit boolean `axiom_v2_allow_tls_disable: true`. Health requests
verify CA and hostname and ignore proxy environment settings. TLS keys and CA
provisioning remain an external secret-management/backup responsibility; runtime
snapshots do not contain them. The real IdP decision remains a later acceptance.

The local database uses the `axiom-v2` role and `axiom_v2` database with DSN
`postgresql:///axiom_v2?host=/var/run/postgresql` and peer authentication.
Set `state_root` to `/var/lib/axiom-v2`. Defaults are loopback port 8768, immutable
code under `/opt/axiom-v2/releases/<release_id>`, separate environments under
`/opt/axiom-v2/environments/<release_id>`, and stable `current`/`current-env`
links. Reapplying an identical release verifies existing bytes and does not
rewrite them. Runtime imports must not write bytecode into the release.

Use explicit separate values for a V2.1 installation, for example base
`/opt/axiom-v2-1`, state `/var/lib/axiom-v2-1`, account/unit prefix `axiom-v2-1`,
configuration `/etc/axiom-v2-1` and database `axiom_v2_1`. Set respectively
`axiom_v2_base`, `axiom_v2_state`, `axiom_v2_user`, `axiom_v2_unit_prefix`,
`axiom_v2_config_dir` and `axiom_v2_database_name`, and update private DSN and
`state_root` to match. Legacy technical variable names/defaults are preserved;
changing paths never authorizes reuse of another installation's units.

Each generated unit binds its installation paths, service account, unit prefix
and database name in an ownership marker. Conflicting managed and unmanaged
units are rejected before installation. The older marker is accepted only with
its original default paths/account/database and matching unit directives.
Existing database roles must be unprivileged and the database must belong to
the selected account. Previous unit/code/environment/configuration copies are
retained for explicit recovery; the controlled-update candidate does not restart
old code merely because the database schema number is unchanged.

A single transport archive carries controller-verified regular files into a
private unpublished target directory. The complete target manifest/digest/mode
check still precedes immutable publication. This avoids thousands of separate
Ansible file transfers without changing signed admission or target integrity.

## Upgrade and recovery boundaries

The current GCR-2026-211 implementation candidate connects the existing role to
[controlled package updates](axiom-v2.1-controlled-package-updates.md). Its new
source changes are not qualified by the older installation results below.

Stage the actual signed B archive with `axiom_v2_stage_only: true`. This verifies
and prepares code, environment and private candidate configuration without
switching the active services. Stop the managed API/worker for the exclusive
local plan/capture/fresh-restore verification operations. The B controller binds
the actual A/B pair and retained state through the versioned update protocol.

To activate a different release, the existing role requires
`axiom_v2_package_update_id`, `axiom_v2_package_update_subject` and
`axiom_v2_package_update_source_release_id`. The source ID must match the actual
previous managed release. B must report the same pair and verified checkpoint/
restore commitments. Operator backup/compatibility booleans alone are not update
readiness. After switching paired code/environment/configuration, the role calls
the actual B activation operation before starting either managed service. New
execution remains gated until a separate current operator admits it.

The role retains prior copies and checks service liveness. A failed activation
leaves services stopped and preserves the retained state and trusted B recovery
path. There is no schema-equality-only automatic restart of A, database/history
rewind, implicit migration or downgrade. Existing terminal stream-v1 and ordinary
same-package queue-v1 semantics remain separate. Successful liveness does not
establish workflow compatibility, governance approval or operating acceptance.

## Verification status

### Integration on 31 December 2026

The [native runtime jobs](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/52929198640) and [VM workflow](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/52929198680) passed on `38b0311a`, the same source tree as merge `86cd3d95`.

| Test scope | Evidence boundary |
| --- | --- |
| macOS, Python 3.12 and 3.13 | Hosted test jobs. Use Python 3.13 for the native installation. |
| Ubuntu 24.04 and 26.04, amd64 and arm64 | Four disposable native profiles with the configured installation checks. |
| PostgreSQL | Integration checks on a test database. Site-specific restore, access and capacity still require operational verification. |

[Installation and operating guide](axiom-v2.1-betrieb.md) · [Browser tasks](axiom-v2.1-bedienung.md)

### Historical qualification before the integration

The following open checks and results refer to the earlier scope recorded here.

Package tests use real ML-DSA-65 signatures and include altered files, metadata,
permissions, duplicates, links, traversal, extra/missing members, changed source
bytes, external trust and web-dist cases. Ansible syntax checks are separate
from actual VM execution. `tests/native_linux/qualify.py` is an explicit,
destructive test for a disposable Ubuntu/systemd machine with matching
`--disposable-machine-id`, separate `--ansible-playbook`, built `--web-dist` and
new `--output`. It refuses pre-existing AXIOM installations, uses a unique test
namespace and test-only keys, and stops its services after the run. The native
workflow selects separate Ubuntu 24.04 and 26.04 amd64/arm64 runners. The harness
requires `--expected-ubuntu-version` and `--expected-architecture`; it compares
both with the actual guest before creating a test namespace and retains them
in its private receipt. A runner label alone is not target-profile evidence.
Those matrix entries configure execution; until their source-bound jobs pass,
they do not extend the qualified profiles below. The harness checks signed
admission, private credentials, actual HTTPS JWKS, unauthorized/viewer rejection,
native TLS 1.3 API submission into the systemd worker and PostgreSQL, immutable integrity,
restart/idempotence, conflicting-unit refusal and tamper rejection. Detailed
private evidence stays on each test host; the workflow uploads no package or
operating-log artifacts. A configured job is not a passing execution.
The HTTPS extension also tests mismatched/public keys, plaintext/untrusted/TLS1.2
refusal, API-only key credentials, implicit downgrade rejection and a staged
certificate rotation that preserves the active endpoint. These new checks need
their own terminal run; earlier HTTP API proofs do not establish HTTPS rollout.

The 8 December OrbStack attempt revealed a global service drop-in disabling
credentials and hardening; it failed service activation and was stopped. It is
not a passing native operating proof. The installer now rejects that environment
early. Full-VM qualification and production readiness remain separate. A selected-host acceptance still needs installation,
health/restart, worker execution, authenticated job/evidence, and backup/restore
checks. Remote use requires the configured HTTPS/OIDC boundary; a signed package
does not prove PQ transport or formal BSI conformity.

### Confirmed disposable Ubuntu profiles

Source `3e0853d9` passed all four pre-HTTPS native profiles in
[run49034122894](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49034122894).
Its observed merge checkout `ab4518d5` has the exact same Git tree. Each profile
passed 22 checks, including four genuine transient-service hardening refusals.
This retains the earlier two-profile `9b758378` proof as historical evidence.

| Profile | Native installation result | Job |
| --- | --- | --- |
| Ubuntu24.04 amd64 / system Python3.12 | Passed | `150824796100` |
| Ubuntu24.04 arm64 / system Python3.12 | Passed | `150824796138` |
| Ubuntu26.04 amd64 | Passed | `150824796197` |
| Ubuntu26.04 arm64 | Passed | `150824796065` |

All use separate Python3.13 runtime-crypto/Ansible controllers, a test-only
ML-DSA-65 signer, actual local PostgreSQL/service identities and an ephemeral
trusted HTTPS JWKS. They exercise API/worker/evidence and restart/idempotence,
not only liveness; their API transport was loopback HTTP. Package metadata
retains the observed merge revision. These selected
profile proofs do not establish real enterprise IdP/SCM/CI qualification,
the new native HTTPS increment/PQ transport, controlled update/recovery,
actual backup/restore, release publication or complete product acceptance.

## Quellenworkflow in V2.1

Im Control Center zuerst beide Quellversionen mit Quellenkennung, tatsächlichem
Dateinamen und deklarierter Version aufnehmen. Die erfolgreichen Importaufträge
liefern separate Original-Evidenzkennungen. Danach „Quellversionen vergleichen“
mit den beiden Auftragskennungen ausführen. Im abgeschlossenen Auftrag zeigt
„Quellenvergleich prüfen“ beide Versionen und explizite Anforderungsdeltas.
Eine getrennte, berechtigte Reviewer-Identität kann eine begründete Empfehlung
zu genau diesem Vergleich dokumentieren. Import- und Vergleichsinitiator sind
für diesen Review ausgeschlossen. Die zuständige Quellenentscheidung bleibt nötig.

Die API verwendet die Jobs `intake_source`, `compare_sources` und
`record_source_review`; sie ist identisch an den gemeinsamen Kerndienst angeschlossen.
Lokale Operator können den Vergleich auch über `compare-sources` mit
`--old-source-job-id` und `--new-source-job-id` einreihen. `record-source-review`
benötigt `--comparison-job-id`, `--comparison-digest`, `--decision` und `--rationale`.
Beide benötigen `--config`, `--repository-id`, `--subject` und `--idempotency-key`.
`--subject` bezeichnet einen Grant der vertrauenswürdigen lokalen Konfiguration;
die CLI führt damit keine interaktive OIDC-Anmeldung durch. Der separate Worker
prüft die aktuellen Rollen vor Ausführung erneut.

Zulässige Empfehlungen: `recommend_approval`, `request_changes`, `reject_candidate`.
Kein Ergebnis aktiviert abgeleitete Governance oder ändert das Quellenregister.
Historische Importe ohne Originalreceipt müssen für diesen Ablauf explizit neu
aufgenommen werden. Details und Nachweisgrenzen stehen in
[GCR-2026-197](../../governance/change-requests/GCR-2026-197-v2.1-source-lifecycle.md).

## Scanner-Nachweise über Originalbelege prüfen

Zuerst den repository-normalisierten Scannerbericht gemäß
`schemas/vulnerability-scan-input.schema.json` und das zugehörige Artefakt als
getrennte Evidenz aufnehmen oder aus geprüfter CI-Aufnahme auswählen. Danach
„Scanner-Nachweis prüfen“ mit beiden Evidenzkennungen und deklarierter getesteter
Commit-Revision ausführen. Die Ausgabe trennt Inhaltsintegrität, Findings,
deklarierte Produktionzeit, aktuelle Signaturprüfung und fehlende Herkunftsnachweise.
Ein ausgewähltes Paar beweist keine tatsächliche Scannerprüfung dieses Artefakts.

CLI: `verify-evidence --scan-evidence-id … --subject-evidence-id … --revision …`
mit `--config`, `--repository-id`, `--subject` und `--idempotency-key`.
Profil ist derzeit `vulnerability-scan-v1`. Unterstützt ist der bestehende
normalisierte Inputvertrag; native Scannerformate benötigen ihre passenden
Normalisierer. Vollständige gemessene L1-Bewertung und große Imagearchive sind
separate noch offene Anschlüsse. [GCR-2026-198](../../governance/change-requests/GCR-2026-198-v2.1-receipt-bound-scan-verification.md)
beschreibt die tatsächlichen Bindungen und Grenzen.
