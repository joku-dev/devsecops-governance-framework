# AXIOM V2.1 — PR450 CodeQL technical triage, 14 December 2026

The authentic GitHub Advanced Security check
[151751516615](https://github.com/joku-dev/devsecops-governance-framework/runs/151751516615)
on source `6a774df7152d49694ca21bea6e86d2914969adf9` reports14 new annotations,
with a13high/1medium summary and a failure conclusion. The separate
[Analyze job](https://github.com/joku-dev/devsecops-governance-framework/actions/runs/49316968576/job/151749528177)
successfully analyzes/uploads Python and JavaScript/TypeScript results.
Analysis success does not dispose of findings.

Scope is the14 publicly returned annotations for this PR check. The individual
alert list requires access not available to this readback; whole-repository
open-alert counts, alert numbers, query IDs and SARIF result identities are
not inferred. The identifiers below are local review identifiers, not GitHub
alert IDs. Per-site severity is absent from the annotation payload; the13/1
severity summary is retained separately from its13failure/1warning levels.

## Individual technical dispositions

| ID | Original source location | Annotation | Technical disposition |
| --- | --- | --- | --- |
| CQL-6A-001 | `services/control-center-api/tests/test_ci_artifact_https.py:76` | TLS version | Synthetic provider server now explicitly requires TLS1.2 or newer; source correction awaits rescan. |
| CQL-6A-002 | `services/control-center-api/tests/test_measured_pipeline_api.py:80` | TLS version | Same explicit synthetic provider minimum; source correction awaits rescan. |
| CQL-6A-003 | `services/control-center-api/tests/test_runtime_jwks_tls.py:83` | TLS version | Synthetic JWKS server minimum is explicit; source correction awaits rescan. |
| CQL-6A-004 | `services/control-center-api/tests/test_shared_identity.py:60` | Clear-text storage | Fixed synthetic client/AES fixture values, private temporary parent and0600 file; no production credential input found. Technical fixture disposition, no remote dismissal. |
| CQL-6A-005 | `tests/axiom_runtime/test_axiom_runtime_bootstrap.py:47` | Clear-text storage | Fixed synthetic sentinel deliberately0644 to test private-file refusal. Named-case original execution is unknown in this triage; static fixture provenance is established. |
| CQL-6A-006 | `tests/axiom_runtime/test_axiom_runtime_native_tls.py:63` | TLS version | Positive native client minimumTLS1.3; explicitTLS1.2 refusal remains. Source correction awaits rescan. |
| CQL-6A-007 | `tests/native_linux/qualify.py:574` | TLS version | Native trust/hostname client minimumTLS1.3 is explicit. Linux qualifier main requires its own current execution. |
| CQL-6A-008 | `tests/native_linux/qualify.py:587` | TLS version | Same native-client minimum; negative TLS1.2 remains min=max1.2. Source correction awaits rescan. |
| CQL-6A-009 | `tests/test_native_tls.py:69` | TLS version | Native helper positive minimumTLS1.3; low-protocol clients remain validTLS1.2 counterprobes. Source correction awaits rescan. |
| CQL-6A-010 | `tests/test_runtime_package_update_deployment.py:900` | Clear-text storage | Fixed synthetic log canary in isolated private temporary storage; bounded output redaction, no production credential input found. |
| CQL-6A-011 | `tests/test_runtime_package_update_deployment.py:916` | Clear-text storage | Same synthetic log-projection contract, separately inspected original sink. |
| CQL-6A-012 | `tests/test_runtime_package_update_deployment.py:949` | Clear-text storage | Synthetic log-redaction sentinel; private parent and cleanup retained, separately inspected sink. |
| CQL-6A-013 | `tests/test_runtime_package_update_deployment.py:959` | Clear-text storage | Same bounded synthetic log counterprobe, separately inspected sink. |
| CQL-6A-014 | `services/control-center-api/tests/test_measured_pipeline_api.py:70` | HTTP response splitting | Ordinary synthetic redirect now restricts identifiers to its archive catalog and quotes the path component. Actual valid302 and unknown/encoded-CRLF404 probes cover the correction; rescan pending. |

## Evidence interpretation

The clear-text assessment follows each value from its fixed synthetic source to
the exact sink, temporary-parent permissions, file mode, cleanup and output
projection. The shared-identity site is additionally bound to a named actual
API73 case; the four package-update log sites are in the unchanged root tests
with the current1602/zero-skip original. Neither membership nor source review
is claimed for an uninspected bootstrap execution. Synthetic data is not a
general exclusion from security review.

The eight source corrections have36 focused actual cases with zero skips:
TLS/JWKS/CIHTTPS, measured-pipeline API and native HTTPS CLI/API/worker plus
existing native-qualifier diagnostic units. The Linux installation/qualifier
main and fresh CodeQL scan are not established by those local cases. Mandatory
validation and source-bound specialist/Steward review remain separately bound
to the final increment.

Owner routing is `joku-dev`. These are technical agent dispositions, with no
human decision or remote dismissal recorded. The original CodeQL check remains
failed; there is no all-alert-clear, production exploit, waiver, compliance,
source-approval or release claim. A fresh scan may produce additional findings.

Change record:
[GCR-2026-251](../../governance/change-requests/GCR-2026-251-v2.1-qualification-diagnostics-and-test-transport.md).
