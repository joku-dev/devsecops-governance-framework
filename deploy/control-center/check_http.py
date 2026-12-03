#!/usr/bin/env python3
"""Check a running Control Center; this never starts or changes a service."""

import json
import re
import sys
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen


def check(base_url: str) -> None:
    parsed = urlsplit(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Supply an HTTP(S) Control Center URL")
    base_url = base_url.rstrip("/")

    def get(path: str) -> dict:
        with urlopen(base_url + path, timeout=15) as response:
            if response.status != 200:
                raise AssertionError(f"Unexpected status for {path}: {response.status}")
            return json.load(response)

    with urlopen(base_url + "/", timeout=15) as response:
        html = response.read().decode("utf-8")
    assert "AXIOM" in html and "<html" in html.lower(), "Frontend HTML was not served"
    assets = re.findall(r'(?:src|href)="(/assets/[^"<>]+)"', html)
    assert assets, "Expected built frontend assets"
    for asset in assets:
        with urlopen(base_url + asset, timeout=15) as response:
            assert response.status == 200 and response.read(1), "Frontend asset unavailable"

    get("/api/v1/health")
    listing = get("/api/v1/repositories")
    meta = listing["meta"]
    assert meta["read_only"] is True and meta["live"] is False
    assert meta["mode"] == "public_snapshot"
    assert listing["repositories"], "Expected the packaged public repositories"

    # Prefer a measured record without hard-coding a historical run or count.
    selected = next((item for item in listing["repositories"] if item.get("measured_l1")), None)
    assert selected is not None, "The pilot needs a real measured repository"
    owner, name = selected["repository_id"].split("/", 1)
    path = f"/api/v1/repositories/{quote(owner, safe='')}/{quote(name, safe='')}"
    detail = get(path)["repository"]
    assert detail["repository_id"] == selected["repository_id"]
    assert detail["official_results"] == selected["official_results"]

    assessment = detail.get("measured_l1")
    assert assessment and assessment.get("controls"), "Expected measured controls"
    control = next((item for item in assessment["controls"] if item.get("evidence_refs")), None)
    assert control is not None, "Expected a control with bound evidence"
    evidence = get(path + "/controls/" + quote(control["control_id"], safe=""))
    assert evidence["repository_id"] == detail["repository_id"]
    assert evidence["assessment"]["run"] == assessment["run"]
    assert evidence["control"]["control_id"] == control["control_id"]
    assert {item["ref"] for item in evidence["evidence_sources"]} == set(control["evidence_refs"])

    try:
        with urlopen(Request(base_url + "/api/v1/repositories", method="POST"), timeout=15):
            raise AssertionError("An unimplemented write operation was accepted")
    except HTTPError as error:
        assert error.code == 405, f"Unexpected write response: {error.code}"

    print(json.dumps({
        "status": "passed", "mode": meta["mode"],
        "repositories": len(listing["repositories"]),
        "repository": selected["repository_id"], "control": control["control_id"],
        "frontend_assets": len(assets),
        "source_revision_verified": meta["source_revision_verified"],
    }))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python deploy/control-center/check_http.py http://127.0.0.1:8088")
    check(sys.argv[1])
