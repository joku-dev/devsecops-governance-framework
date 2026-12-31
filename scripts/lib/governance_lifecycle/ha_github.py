"""Read the selected ha-CPsWMS direct-checkout producer. No lifecycle writes."""
from datetime import datetime, timezone
from hashlib import sha256
import os
import re
import selectors
import subprocess
import time

from .adapter import json_bytes, strict_json
from .contracts import require, timestamp
from .live_evidence import positive_id

REPOSITORY = "joku-dev/ha-CPsWMS"
REPOSITORY_ID = 1236254434
GOVERNANCE = "joku-dev/devsecops-governance-framework"
WORKFLOW_ID = 305872850
WORKFLOW = ".github/workflows/architecture-governance.yml"
WORKFLOW_SHA256 = "ab6b5227630baa64ec40598c8bce46359ce8373659580c8dd3902ee14b8fe90b"
NAME = "Architecture Runtime Governance"
TAG = "architecture-baseline-l1-v0.1.0"
TAG_OBJECT = "32259f10c3ceaafdee35f75ba941576cae873a66"
REVISION = "9fd5249b74e329ae36e9fecec7ede49032bffd7c"
ARTIFACT = "architecture-governance-evidence"
MAX_BYTES = 16 * 1024 * 1024


def github_get(endpoint, *, raw=False, timeout=90):
    """Bound the CLI pipe while reading, including the final process wait."""
    command = ["gh", "api", "--hostname", "github.com", "--method", "GET", endpoint]
    if raw:
        command.extend(["-H", "Accept: application/vnd.github.raw+json"])
    environment = os.environ.copy()
    if environment.get("CONSUMER_EVIDENCE_TOKEN"):
        environment["GH_TOKEN"] = environment["CONSUMER_EVIDENCE_TOKEN"]
    deadline = time.monotonic() + timeout
    output = bytearray()
    with subprocess.Popen(command, env=environment, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as child:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise TimeoutError("GitHub read deadline exceeded")
                    chunk = os.read(child.stdout.fileno(), min(65536, MAX_BYTES + 1 - len(output)))
                    if not chunk:
                        break
                    output.extend(chunk)
                    require(len(output) <= MAX_BYTES, "Invalid GitHub response size")
            require(child.wait(timeout=max(0, deadline - time.monotonic())) == 0, "GitHub GET failed")
        except subprocess.TimeoutExpired:
            raise TimeoutError("GitHub read deadline exceeded") from None
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    return bytes(output)


def _single(page, key):
    rows = page[key]
    require(type(page["total_count"]) is int and page["total_count"] == 1
            and type(rows) is list and len(rows) == 1, "Expected exactly one " + key + " record")
    return rows[0]


def _job_log(raw, commit, run_id, artifact):
    # Check only the pinned workflow's two checkout outputs and one upload.
    # Never persist arbitrary log lines, credentials or signed download URLs.
    lines = [line.partition(" ")[2] for line in raw.decode("utf-8-sig").splitlines()]
    syncs = [x for x in lines if x.startswith("Syncing repository: ")]
    command = "[command]/usr/bin/git log -1 --format=%H"
    outputs = [i for i, line in enumerate(lines) if line == command]
    require(syncs == ["Syncing repository: " + name for name in (REPOSITORY, GOVERNANCE)]
            and len(outputs) == 2 and lines.index(syncs[0]) < outputs[0] < lines.index(syncs[1]) < outputs[1]
            and outputs[1] + 1 < len(lines)
            and [lines[i + 1] for i in outputs] == [commit, REVISION], "Checkout evidence differs")
    artifact_id = positive_id(artifact["id"])
    upload = [
        "SHA256 digest of uploaded artifact zip is " + artifact["digest"][7:],
        f"Artifact {ARTIFACT}.zip successfully finalized. Artifact ID {artifact_id}",
        f"Artifact download URL: https://github.com/{REPOSITORY}/actions/runs/{run_id}/artifacts/{artifact_id}",
    ]
    markers = ("SHA256 digest of uploaded artifact zip is ", f"Artifact {ARTIFACT}.zip successfully finalized.",
               "Artifact download URL: ")
    require([x for x in lines if x.startswith(markers)] == upload
            and lines.index(upload[0]) > outputs[1], "Upload evidence differs")


def collect(run_id, *, fetch=github_get, clock=None):
    """GET a complete observation. Injected transports remain explicit on replay."""
    root = "repos/" + REPOSITORY
    base = "repos/" + GOVERNANCE
    path = root + "/actions/runs/" + positive_id(run_id)

    def read(endpoint, **kwargs):
        raw = fetch(endpoint, **kwargs)
        require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "Invalid GitHub response size")
        return raw

    def get(endpoint):
        return strict_json(read(endpoint))

    def head():
        return get(root + "/branches/main")["commit"]["sha"]

    run = get(path)
    commit = run["head_sha"]
    require(type(commit) is str and re.fullmatch("[0-9a-f]{40}", commit) and head() == commit,
            "Expected current main commit")
    require(all(run[k]["full_name"] == REPOSITORY and type(run[k]["id"]) is int
                and run[k]["id"] == REPOSITORY_ID for k in ("repository", "head_repository")),
            "Repository or fork differs")
    require(positive_id(run["id"]) == str(run_id) and positive_id(run["run_attempt"]) == "1"
            and run["head_branch"] == "main" and run["event"] == "push"
            and run["status"] == "completed" and run["conclusion"] == "success", "Run is ineligible")
    require(positive_id(run["workflow_id"]) == str(WORKFLOW_ID) and run["path"] == WORKFLOW
            and run["name"] == NAME and run["referenced_workflows"] == [], "Unexpected producer")
    workflow = read(root + "/contents/" + WORKFLOW + "?ref=" + commit, raw=True)
    require(sha256(workflow).hexdigest() == WORKFLOW_SHA256, "Producer workflow changed")
    ref = get(base + "/git/ref/tags/" + TAG)
    tag = get(base + "/git/tags/" + TAG_OBJECT)
    require(ref["ref"] == "refs/tags/" + TAG and ref["object"]["type"] == "tag"
            and ref["object"]["sha"] == tag["sha"] == TAG_OBJECT and tag["tag"] == TAG
            and tag["object"]["type"] == "commit" and tag["object"]["sha"] == REVISION,
            "Governance tag or revision differs")
    jobs = path + "/jobs?per_page=100"
    artifacts = path + "/artifacts?per_page=100"
    job = _single(get(jobs), "jobs")
    require(positive_id(job["run_id"]) == str(run_id) and positive_id(job["run_attempt"]) == "1"
            and job["head_sha"] == commit and job["head_branch"] == "main" and job["name"] == NAME
            and job["status"] == "completed" and job["conclusion"] == "success", "Job differs")
    steps = ["Checkout application repository", "Checkout governance repository",
             "Collect architecture governance input", "Generate architecture governance report",
             "Upload architecture governance evidence"]
    require([s["name"] for s in job["steps"] if s["name"] in steps and s["conclusion"] == "success"] == steps,
            "Incomplete producer steps")
    artifact = _single(get(artifacts), "artifacts")
    parent = artifact["workflow_run"]
    require(positive_id(parent["id"]) == str(run_id) and parent["head_sha"] == commit
            and parent["head_branch"] == "main"
            and all(positive_id(parent[k]) == str(REPOSITORY_ID) for k in ("repository_id", "head_repository_id"))
            and artifact["name"] == ARTIFACT and artifact["expired"] is False
            and type(artifact["size_in_bytes"]) is int and 0 < artifact["size_in_bytes"] <= MAX_BYTES,
            "Artifact association or availability differs")
    upload = next(s for s in job["steps"] if s["name"] == steps[-1])
    require(timestamp(upload["started_at"]) <= timestamp(artifact["created_at"]) <= timestamp(upload["completed_at"]),
            "Artifact created outside the upload step")
    archive = read(root + "/actions/artifacts/" + positive_id(artifact["id"]) + "/zip")
    require(len(archive) == artifact["size_in_bytes"] and artifact["digest"] == "sha256:" + sha256(archive).hexdigest(),
            "Artifact size or digest differs")
    _job_log(read(root + "/actions/jobs/" + positive_id(job["id"]) + "/logs"), commit, run_id, artifact)
    require(json_bytes(get(path)) == json_bytes(run) and json_bytes(_single(get(jobs), "jobs")) == json_bytes(job)
            and json_bytes(_single(get(artifacts), "artifacts")) == json_bytes(artifact) and head() == commit,
            "Provider observation changed during capture")
    at = clock() if clock else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    times = (run["run_started_at"], job["started_at"], artifact["created_at"], job["completed_at"],
             run["updated_at"], at)
    require(list(map(timestamp, times)) == sorted(map(timestamp, times))
            and timestamp(at) < timestamp(artifact["expires_at"]), "Artifact timeline differs")
    return archive, {
        "repository_id": REPOSITORY, "branch": "main", "commit_id": commit, "producer_id": NAME,
        "run_id": str(run_id), "run_attempt": 1, "baseline_ref": TAG, "policy_revision": REVISION,
        "event": "push", "purpose": "release", "release_context": True, "synthetic": fetch is not github_get,
        "observed_at": artifact["created_at"],
    }, {
        "provider": "github", "repository_native_id": REPOSITORY_ID, "workflow_id": WORKFLOW_ID,
        "workflow_sha256": WORKFLOW_SHA256, "job_id": job["id"], "artifact_id": artifact["id"],
        "artifact_digest": artifact["digest"], "tag_object": TAG_OBJECT, "evaluated_at": at,
        "transport": "github_api_get_via_gh" if fetch is github_get else "injected_transport",
    }
