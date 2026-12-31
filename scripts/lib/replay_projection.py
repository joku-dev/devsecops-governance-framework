"""Read existing result pointers for the report-only replay projection."""


def latest_projections(index: dict):
    """Use per-type selections when present, even if none qualify as mainline."""
    for repo in index.get("repositories", []):
        selected = repo.get("latest_results", [repo.get("latest_result")])
        for item in selected:
            if not item or not item.get("source_file"):
                continue
            # The legacy DevSecOps pointer omits both fields. The report also
            # checks the event and branch in the snapshot for every domain.
            if "latest_results" in repo or any(key in item for key in ("evidence_type", "branch", "pipeline_event")):
                if item.get("branch") != "main" or item.get("pipeline_event") != "push":
                    continue
            yield item


def replay_domains(typed_index: dict) -> dict[str, str]:
    """Label same-run rows by the typed index, without parsing file names."""
    return {
        item["source_file"]: f"typed_evidence ({item['evidence_type']})"
        for item in latest_projections(typed_index)
        if item.get("evidence_type") in ("vulnerability_scan", "sbom")
    }
