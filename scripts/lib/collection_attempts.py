"""Shared lifecycle projection for append-only evidence collection attempts."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime


def collection_identity(record: dict) -> tuple[str, str, str] | None:
    source = record.get("source", {})
    repository_id = record.get("repository_id") or source.get("repository_id")
    run_id = source.get("run_id")
    artifact_name = source.get("artifact_name")
    if not repository_id or not run_id or not artifact_name:
        return None
    return repository_id, str(run_id), artifact_name


def _instant(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo is not None else None


def _successful_retries(events, conflicts, as_of):
    # A collector may finish normally after quarantining conflicting bytes.
    # Do not use a disputed event or snapshot as evidence of an identical retry.
    disputed = {row.get("target_path") for row in conflicts}
    retries = defaultdict(list)
    for event in events:
        start = _instant(event.get("started_at"))
        end = _instant(event.get("completed_at"))
        path = event.get("_source_file")
        collector = (event.get("collector") or {}).get("id")
        identity = collection_identity(event)
        kind = event.get("evidence_type")
        if (
            event.get("record_type") != "intake-operation-event" or event.get("status") != "success"
            or event.get("errors") != [] or not path or path in disputed
            or not identity or not collector or not kind
            or start is None or end is None or end < start or (as_of is not None and end > as_of)
        ):
            continue
        retries[identity, kind, collector].append((start, end, path, event["completed_at"]))
    return retries, disputed


def project_collection_attempt_lifecycle(
    attempts: list[dict],
    snapshots: list[dict],
    *,
    events: list[dict] | None = None,
    conflicts: list[dict] | None = None,
    as_of: datetime | None = None,
) -> list[dict]:
    # One archive can contain both an SBOM and a vulnerability scan.
    # A producer timestamp cannot establish when central intake succeeded.
    successful = defaultdict(list)
    for snapshot in snapshots:
        trust = snapshot.get("trust") or {}
        capture = trust.get("capture") or {}
        source = capture.get("source") or {}
        repository = snapshot.get("repository_id")
        identity = collection_identity({"repository_id": repository, "source": source})
        kind = capture.get("evidence_type")
        verified_at = trust.get("verified_at")
        verified = _instant(verified_at)
        if (
            identity is None or not repository or source.get("repository_id") != repository
            or not isinstance(kind, str) or not kind or snapshot.get("evidence_type", kind) != kind
            or capture.get("status") != "collected" or verified is None
        ):
            continue
        successful[identity, kind].append(
            (verified, snapshot.get("_source_file") or "", verified_at)
        )

    retries, disputed = _successful_retries(events or [], conflicts or [], as_of)
    projected = []
    for attempt in attempts:
        errors = attempt.get("errors", [])
        retryable = bool(errors) and all(error.get("retryable") is True for error in errors)
        attempted = _instant(attempt.get("attempted_at"))
        key = collection_identity(attempt), attempt.get("evidence_type")
        candidates = successful.get(key, ())
        resolutions = []
        if attempted is not None:
            resolutions.extend(row for row in candidates if attempted < row[0] and (as_of is None or row[0] <= as_of))
            # Identical deliveries retain the first snapshot. A separate success
            # event can establish a later retry only with that snapshot present.
            collector = (attempt.get("collector") or {}).get("id")
            for start, end, path, completed in retries.get((*key, collector), ()):
                if start > attempted and any(
                    when <= attempted and source and source not in disputed
                    for when, source, _ in candidates
                ):
                    resolutions.append((end, path, completed))
        resolution = min(resolutions, default=None)
        if resolution:
            _, source_file, resolved_at = resolution
            state = "resolved"
        elif retryable:
            state = "open"
        else:
            state = "permanent"
        projected.append({
            **attempt,
            "lifecycle": {
                "state": state,
                "retryable": retryable,
                "resolved_at": resolved_at if resolution else None,
                "resolution_source": (source_file or None) if resolution else None,
            },
        })
    return projected
