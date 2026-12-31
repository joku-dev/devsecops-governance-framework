"""Transport-independent identifiers and errors for the AXIOM runtime.

These contracts describe runtime work. They do not approve a normative source,
release a baseline, or enable a blocking consumer integration.
"""
from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import urlsplit, urlunsplit

JOB_KINDS = frozenset({"capture_assurance_history", "verify_assurance_proof", "intake_native_result", "intake_source", "intake_evidence", "evaluate", "prepare_proposal", "apply_proposal", "inspect_ci", "catalog_ci", "collect_ci", "assess_evidence", "compare_sources", "record_source_review", "verify_evidence", "import_original", "capture_ci_facts", "capture_scm_source", "collect_ci_originals", "assess_measured", "assess_consolidated"})
MUTATING_KINDS = frozenset({"apply_proposal"})
TERMINAL_STATES = frozenset({"succeeded", "failed", "cancelled", "outcome_unknown"})
# JSON includes base64 transport encoding of the bounded 16 MiB binary input.
# This budget matches the HTTP boundary; decoded evidence remains capped at 16 MiB.
MAX_PAYLOAD_BYTES = 24 * 1024 * 1024


class RuntimeFault(ValueError):
    """A stable, public error code; detailed exception text is never persisted."""

    def __init__(self, code: str, status: int = 400):
        super().__init__(code)
        self.code, self.status = code, status


class MutationNotStarted(RuntimeFault):
    """The trusted handler verified that no external mutation was attempted."""


class JobCancelled(Exception):
    """Only a handler which confirmed termination of its work may raise this."""

    def __init__(self, *, cleanup_confirmed: bool = False):
        super().__init__("job_cancelled" if cleanup_confirmed else "cleanup_unconfirmed")
        self.cleanup_confirmed = cleanup_confirmed


def canonical_json(value) -> str:
    """Reject non-JSON values and ambiguous/non-finite object representations."""
    def check(item, depth=0):
        if depth > 64:
            raise RuntimeFault("payload_nesting_exceeded")
        if type(item) is dict:
            if any(type(key) is not str for key in item):
                raise RuntimeFault("payload_key_invalid")
            for child in item.values():
                check(child, depth + 1)
        elif type(item) is list:
            for child in item:
                check(child, depth + 1)
        elif type(item) not in (str, int, float, bool, type(None)):
            raise RuntimeFault("payload_type_invalid")
    check(value)
    try:
        encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        size = len(encoded.encode("utf-8"))
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise RuntimeFault("payload_invalid") from None
    if size > MAX_PAYLOAD_BYTES:
        raise RuntimeFault("payload_too_large", 413)
    return encoded


def digest(value) -> str:
    return hashlib.sha512(canonical_json(value).encode("utf-8")).hexdigest()


def principal_key(issuer: str, subject: str) -> str:
    """One opaque issuer/subject identity for transport and worker checks."""
    binding = json.dumps([issuer, subject], separators=(",", ":"))
    return "oidc:" + hashlib.sha512(binding.encode()).hexdigest()


def label(value, *, maximum=1024, code="identifier_invalid") -> str:
    if type(value) is not str or not value or len(value) > maximum or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise RuntimeFault(code)
    return value


def repository_identity(repository: dict) -> tuple[str, dict]:
    """Provider-native identity survives renamed paths and nested GitLab groups."""
    if type(repository) is not dict or repository.get("provider") not in ("github", "gitlab"):
        raise RuntimeFault("repository_provider_invalid")
    instance = label(repository.get("instance"), maximum=2048)
    try:
        parts = urlsplit(instance)
        if (parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None
                or parts.password is not None or parts.query or parts.fragment or ".." in parts.path.split("/")):
            raise ValueError()
        if parts.scheme == "http" and parts.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError()
        port = parts.port
        hostname = parts.hostname.lower()
        if ":" in hostname:
            hostname = "[" + hostname + "]"
        authority = hostname + (":" + str(port) if port and (parts.scheme, port) not in (("https", 443), ("http", 80)) else "")
        instance = urlunsplit((parts.scheme, authority, parts.path.rstrip("/"), "", ""))
    except (ValueError, AttributeError):
        raise RuntimeFault("repository_instance_invalid") from None
    native = repository.get("native_id")
    if type(native) is int and native > 0:
        native = str(native)
    native = label(native, maximum=512, code="repository_native_id_invalid")
    identity = {"provider": repository["provider"], "instance": instance, "native_id": native}
    return "repo_" + digest(identity), identity


def validate_job_payload(payload: dict) -> str:
    if type(payload) is not dict:
        raise RuntimeFault("job_payload_invalid")
    # Runtime jobs cannot mint a baseline approval, select arbitrary code or turn
    # report-only integrations into blocking integrations.
    forbidden = {"handler", "callback", "argv", "shell", "activate_baseline", "approve_baseline"}
    if forbidden.intersection(payload):
        raise RuntimeFault("job_payload_forbidden")
    for key in ("mode", "enforcement_mode"):
        if key in payload and payload[key] != "report-only":
            raise RuntimeFault("blocking_activation_not_authorized", 403)
    if any(payload.get(key) not in (None, False) for key in ("blocking", "fail_on_findings")):
        raise RuntimeFault("blocking_activation_not_authorized", 403)
    return canonical_json(payload)


def opaque_id(value: str, prefix: str) -> str:
    if type(value) is not str or not re.fullmatch(re.escape(prefix) + r"[a-f0-9]{32}", value):
        raise RuntimeFault("identifier_invalid")
    return value
