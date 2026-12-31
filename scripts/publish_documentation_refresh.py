#!/usr/bin/env python3
"""Propose exactly the generated documentation on a new branch or verify its draft."""

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlencode


ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = (
    "README.md",
    "docs/operations/guides/repository-function-catalog.md",
    "docs/operations/guides/repository-technical-function-inventory.md",
    "generated/reports/documentation-refresh-audit.md",
)
CHECKS = ("governance-ci.yml", "codeql.yml", "governance-repository-security.yml",
          "consumer-lifecycle-guard.yml", "dependency-review.yml")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def api(method, endpoint, payload=None):
    command = ["gh", "api", "--method", method, endpoint]
    if payload is not None:
        command.extend(["--input", "-"])
    result = subprocess.run(command, input=json.dumps(payload) if payload is not None else None,
                            capture_output=True, text=True, check=True, timeout=90)
    return json.loads(result.stdout) if result.stdout.strip() else None


def git(root, *args, index=None, data=None):
    env = os.environ.copy()
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    return subprocess.run(["git", *args], cwd=root, env=env, input=data, capture_output=True,
                          check=True, timeout=60).stdout.decode().rstrip("\n")


def proposal_tree(root, parent):
    """Build the expected Git tree independently of the runner's staging area."""
    entries = []
    with tempfile.TemporaryDirectory() as temp:
        index = Path(temp) / "index"
        git(root, "read-tree", parent, index=index)
        for name in DOCUMENTS:
            path = root / name
            require(path.is_file() and path.resolve() == path, "Expected regular documentation file")
            raw = path.read_bytes()
            blob = git(root, "hash-object", "-w", "--stdin", data=raw)
            git(root, "update-index", "--add", "--cacheinfo", "100644", blob, name, index=index)
            entries.append(dict(path=name, mode="100644", type="blob", content=raw.decode("utf-8")))
        return git(root, "write-tree", index=index), entries


def publish(root, repository, number, merge, build_status, request=api):
    require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)
            and not {".", ".."}.intersection(repository.split("/")), "Invalid repository")
    require(re.fullmatch(r"[1-9][0-9]*", number), "Invalid pull number")
    require(re.fullmatch(r"[0-9a-f]{40}", merge), "Invalid merge revision")
    parent = git(root, "rev-parse", "HEAD")
    git(root, "merge-base", "--is-ancestor", merge, parent)
    base_tree = git(root, "rev-parse", "HEAD^{tree}")
    expected, entries = proposal_tree(root, parent)
    require(expected != base_tree, "Empty documentation proposal")
    branch = f"automation/docs-refresh-pr-{number}-{merge[:12]}"
    ref = "refs/heads/" + branch
    repo = "repos/" + repository
    head = repository.split("/")[0] + ":" + branch
    lookup = repo + "/pulls?" + urlencode(dict(state="open", head=head))
    existing = request("GET", lookup)
    require(isinstance(existing, list) and len(existing) <= 1, "Ambiguous draft lookup")
    require(request("GET", repo + "/git/ref/heads/main")["object"]["sha"] == parent,
            "Trusted main moved")
    if existing:
        draft = existing[0]
    else:
        matches = request("GET", repo + "/git/matching-refs/heads/" + branch)
        require(isinstance(matches, list) and not any(x["ref"] == ref for x in matches),
                "Branch exists without an open draft")
        tree = request("POST", repo + "/git/trees", dict(base_tree=base_tree, tree=entries))
        require(tree["sha"] == expected, "Unexpected documentation tree")
        commit = request("POST", repo + "/git/commits", dict(
            message=f"docs: reconcile documentation after PR #{number}",
            tree=expected, parents=[parent]))
        revision = commit["sha"]
        require(re.fullmatch(r"[0-9a-f]{40}", revision), "Invalid commit identity")
        require(commit["tree"]["sha"] == expected and [p["sha"] for p in commit["parents"]] == [parent],
                "Unexpected documentation commit")
        # POST creates a new ref. A concurrent creator causes a refusal, never an update.
        created = request("POST", repo + "/git/refs", dict(ref=ref, sha=revision))
        require(created["ref"] == ref and created["object"]["sha"] == revision,
                "Unexpected documentation branch")
        draft = request("POST", repo + "/pulls", dict(
            base="main", head=branch, draft=True,
            title=f"docs: document merged implementation from PR #{number}",
            body=f"Documentation proposal for PR #{number} ({merge}).\n\n"
                 "Review the README, catalog, technical inventory and audit. Complete the functional "
                 "mapping and affected documentation before marking this PR ready.\n\n"
                 f"Strict MkDocs build: {build_status}."))
        require(draft["head"]["sha"] == revision, "Created draft head changed")

    pull = draft["number"]
    require(type(pull) is int and pull > 0, "Invalid draft number")
    revision = draft["head"]["sha"]
    require(re.fullmatch(r"[0-9a-f]{40}", revision), "Invalid draft revision")

    def verify_draft(item):
        require(item["number"] == pull and item["state"] == "open" and item["draft"] is True,
                "Expected an open documentation draft")
        for side, name, sha in (("base", "main", parent), ("head", branch, revision)):
            value = item[side]
            require(value["repo"]["full_name"] == repository and value["ref"] == name
                    and value["sha"] == sha, "Draft repository, branch or revision changed")

    verify_draft(draft)
    checked = request("GET", repo + "/git/commits/" + revision)
    require(checked["sha"] == revision and checked["tree"]["sha"] == expected
            and [p["sha"] for p in checked["parents"]] == [parent], "Draft content or parent changed")
    for workflow in CHECKS:
        verify_draft(request("GET", f"{repo}/pulls/{pull}"))
        require(request("GET", repo + "/git/ref/heads/" + branch)["object"]["sha"] == revision,
                "Remote draft branch moved")
        payload = dict(ref=branch)
        if workflow == "dependency-review.yml":
            payload = dict(ref="main", inputs=dict(base_ref="main", head_ref=branch))
        request("POST", f"{repo}/actions/workflows/{workflow}/dispatches", payload)
    return pull, revision


if __name__ == "__main__":
    pr, sha = publish(ROOT, os.environ["GITHUB_REPOSITORY"], os.environ["PR_NUMBER"],
                      os.environ["MERGE_SHA"], os.environ["DOCS_BUILD_STATUS"])
    print(f"Requested documentation checks for draft #{pr} at {sha}")
