# Governance Change Request

## Summary

Add an optional internal HTTPS installation profile to the Control Center. The
maintainer requested local certificate issuance, persistent certificate storage
and a way to trust the installation on client devices without operating a separate
network reverse proxy.

## Change ID

`GCR-2026-189`

## Source Document Intake

Full source-document intake is not required. This increment introduces application
deployment configuration, operational helpers, tests and descriptive guidance. It
does not introduce an authoritative source, control or evidence contract.

## Artifact Intake Classification

| Field | Value |
| --- | --- |
| Artifact name | Control Center internal HTTPS profile |
| Artifact type | Application deployment, operational helper, tests, CI and descriptive documentation |
| Target path | `deploy/control-center/`, `.github/workflows/control-center.yml`, `docs/operations/guides/`, `docs/operations/planning/` |
| Owner | AXIOM maintainer; implementation under the explicit internal HTTPS request |
| Source Document Intake required? | no |
| Evidence contract impact | none |
| Runtime governance impact | none; the existing application OIDC boundary remains enforced |
| Release impact | no baseline release; optional application deployment increment |
| Validation required | Real TLS verification with exported CA, protected reads and signed-token login, persistent CA across container replacement, both proxy error-log boundaries, fail-closed configuration, pinned repository validation and strict documentation build |

## Intended Boundary

- Package Caddy with a pinned image, non-root execution and persistent private CA
  storage. Issue certificates locally; do not depend on a public CA.
- Use the same configured HTTPS origin for UI, API and OIDC callback. This profile
  supports the standard external HTTPS port 443 and an explicitly selected host
  interface. Other ingress arrangements retain the existing operator-managed path.
- Force OIDC mode in the HTTPS overlay itself. Missing identity configuration must
  fail closed, including when the identity overlay is accidentally omitted.
- Keep the API and web service internal to the Compose network in this profile.
- Export only the public CA certificate through an operator command. Never expose
  the private CA volume through HTTP or mount it into the application.
- Retain local CA data during normal update/recreation and document backup,
  recovery, CA replacement and client trust. Do not claim automatic client enrollment.
- Preserve callback query/header confidentiality on both Nginx and Caddy failure
  paths. This increment does not add durable application audit logging.

## Impact and Acceptance

This completes an additional deployment part of CC-F23/CC-F24 and WP-CC-06. It
does not implement persistent audit data, a live AXIOM connection or governance
actions. The data contract remains the public historical snapshot. The actual
network name, host interface, client trust and real OIDC provider must be configured
and accepted for each installation. Internal networking alone does not establish
an air-gapped build/distribution profile.

Existing external-ingress and local public profiles remain available. Existing
controls, accepted status records, operating-acceptance protected files and released
baselines are outside this change. The inherited release-integrity finding is
neither repaired nor cleared by this application increment.

## Release Decision

- [x] No baseline release required.
- [x] Report-only governance semantics preserved; application access remains enforced.
- [x] No source-document replacement review required.

## Review and Validation Plan

Verify the actual container lifecycle and TLS trust chain, including rejection
without the exported CA, unchanged CA identity after recreation, root-only export,
anonymous denial, an authenticated repository journey and logout. Exercise API-down
and web-down callback requests and inspect all proxy logs for disposable query and
header markers. Review the configuration, operational instructions and remaining
acceptance boundaries; report local and CI results separately.
