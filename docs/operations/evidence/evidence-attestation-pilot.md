# Evidence Attestation And Subject-Binding Pilot

## Outcome

The repository can verify a representative Ed25519 signature against a
registered public key and prove that the signature covers the exact evidence
context and subject digest. The capability is deliberately `report_only`.

A successful assessment reports `candidate_level: attested`, while
`effective_level` remains `integrity_verified`. It demonstrates the
cryptographic mechanism without changing results, policies, released
baselines, consumer workflows, or delivery decisions.

## Signed Statement

The canonical JSON statement binds all of these values:

| Claim | Purpose |
|---|---|
| `repository_id` | prevents cross-repository reuse |
| `commit_id` | binds evidence to the evaluated revision |
| `run_id` and `run_attempt` | distinguishes retries and reruns |
| `artifact_name` | binds the platform artifact identity |
| subject `id`, `algorithm`, and `digest` | binds the exact evidence bytes |

Canonicalization uses UTF-8 JSON with sorted keys and no insignificant
whitespace. The pilot format is
`governance-evidence-attestation-json-v0.1`; it is an internal experimental
format, not a released consumer contract or an endorsement of a final
attestation standard.

## Trust Root

`model/evidence/evidence-trust-roots.yaml` contains only a demo public key, its
issuer, algorithm, status, validity start, and permitted repository scope. No
private key or production secret is stored. `pilot_report_only` roots cannot
authorize blocking.

Production adoption still requires Security, Platform, and Governance approval
for issuer ownership, key generation and storage, rotation, revocation,
repository scope, incident response, and audit retention.

## Verification

Run the representative example:

```bash
python3 scripts/verify_evidence_attestation.py \
  docs/examples/evidence-attestation.example.json \
  --output /tmp/evidence-attestation-assessment.json
```

Read the assessment JSON even when the command exits successfully. A
failed check is a report-only finding. The example verifies the signature
and the registered issuer, key and repository scope. The command takes its
expected context and subject from the signed statement itself. It cannot
establish which artifact was collected or independently confirm the run.

For a separate comparison, pass the independently collected repository,
commit, run, attempt and artifact name as `expected_context` and the
collected subject identifier, algorithm and digest as `expected_subject`
to `assess_attestation`. A valid signature may accompany a failed comparison.
The [native proof job](../guides/native-assurance-proofs.md) resolves the
originals and their capture context from prior jobs. Pilot keys grant no
production authority.

## Files And Boundaries

- attestation schema: `schemas/evidence-attestation.schema.json`
- assessment schema: `schemas/evidence-attestation-assessment.schema.json`
- trust-root registry schema: `schemas/evidence-trust-root-registry.schema.json`
- public pilot registry: `model/evidence/evidence-trust-roots.yaml`
- verifier library: `scripts/lib/evidence_attestation.py`
- command: `scripts/verify_evidence_attestation.py`
- signed example: `docs/examples/evidence-attestation.example.json`
- committed assessment: `generated/reports/evidence-attestation-pilot.json`

The pilot does not mutate Trust records or indexes. Operational promotion to
`attested` additionally requires every `provenance_verified` prerequisite,
producer-side signed attestations, approved trust roots, migration guidance,
release review, and explicit maintainer approval.

## Release Decision

No release is required. This is an internal report-only verifier and example;
no downstream field is mandatory, no reusable workflow or released package is
changed, and existing evidence remains valid. Selecting a production format or
requiring producer emission is consumer-facing and needs a separate release
and migration decision.
