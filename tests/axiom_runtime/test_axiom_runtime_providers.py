"""GitHub/GitLab wire-contract fixtures; these are not hosted integration claims."""
from __future__ import annotations

import base64
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from urllib.parse import parse_qs, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from lib.axiom_runtime.contracts import JobCancelled, MutationNotStarted, RuntimeFault, canonical_json, repository_identity
from lib.axiom_runtime.providers import ProviderHTTPError, ProviderRegistry


class WireProvider:
    """Stateful HTTP-shaped fixture, including writes and independent read-back."""

    def __init__(self, repository, token):
        self.repo, self.token = repository, token
        self.provider = repository["provider"]
        self.route = "/repos/" + repository["path"] if self.provider == "github" else "/projects/" + repository["native_id"]
        self.base = "a" * 40
        self.branches = {"main": self.base}
        self.commits = {self.base: {"message": "Base commit", "parents": [], "files": {}}}
        self.blobs, self.trees, self.changes = {}, {}, []
        self.requests, self.writes = [], []
        self.wrong_identity = False
        self.extra_diff = False
        self.corrupt_content = False
        self.symlink_mode = False
        self.fail_after_suffix = None
        self._tree(self.commits[self.base]["files"])

    def _identity(self, value):
        return hashlib.sha1(canonical_json(value).encode()).hexdigest()

    @staticmethod
    def _blob(raw):
        return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\x00" + raw).hexdigest()

    def _tree(self, files):
        nested = {}
        for path, content in files.items():
            tree = nested
            parts = path.split("/")
            for name in parts[:-1]:
                tree = tree.setdefault(name, {})
            blob = self._blob(content)
            self.blobs[blob] = content
            tree[parts[-1]] = blob
        def build(values):
            entries = []
            for path, item in sorted(values.items()):
                if type(item) is dict:
                    entries.append({"path": path, "type": "tree", "mode": "040000", "sha": build(item)})
                else:
                    entries.append({"path": path, "type": "blob", "mode": "100644", "sha": item})
            identity = self._identity(entries)
            self.trees[identity] = {"sha": identity, "tree": entries, "truncated": False, "files": deepcopy(files)}
            return identity
        return build(nested)

    def _native_commit(self, identity):
        value = self.commits[identity]
        if self.provider == "github":
            return {"sha": identity, "message": value["message"], "parents": [{"sha": sha} for sha in value["parents"]],
                    "tree": {"sha": self._tree(value["files"])}}
        return {"id": identity, "message": value["message"], "parent_ids": value["parents"]}

    def request(self, method, url, *, headers, payload=None):
        if headers.get("Authorization") != "Bearer " + self.token:
            raise ProviderHTTPError(401)
        parsed = urlsplit(url)
        prefix = "/api/v4" if self.provider == "gitlab" else ""
        path = unquote(parsed.path[len(prefix):])
        query = parse_qs(parsed.query)
        self.requests.append({"method": method, "url": url, "payload": deepcopy(payload)})
        result = self._request(method, path, query, payload)
        if method != "GET":
            self.writes.append({"method": method, "path": path, "payload": deepcopy(payload)})
            if self.fail_after_suffix and path.endswith(self.fail_after_suffix):
                self.fail_after_suffix = None
                raise TimeoutError("private token " + self.token)
        return deepcopy(result)

    def _request(self, method, path, query, payload):
        if path == self.route and method == "GET":
            identity = "other" if self.wrong_identity else self.repo["native_id"]
            return {"id": identity, "full_name": self.repo["path"], "path_with_namespace": self.repo["path"], "default_branch": "main"}
        if not path.startswith(self.route + "/"):
            raise AssertionError("Unexpected provider path: " + path)
        suffix = path[len(self.route):]
        if method == "GET" and suffix.startswith(("/git/ref/heads/", "/repository/branches/")):
            name = suffix.split("/heads/", 1)[1] if "/heads/" in suffix else suffix.split("/branches/", 1)[1]
            if name not in self.branches:
                raise ProviderHTTPError(404)
            sha = self.branches[name]
            return {"ref": "refs/heads/" + name, "object": {"type": "commit", "sha": sha},
                    "commit": {"id": sha}, "name": name}
        if method == "GET" and suffix.startswith(("/contents/", "/repository/files/")):
            path = suffix.split("/contents/", 1)[1] if "/contents/" in suffix else suffix.split("/repository/files/", 1)[1]
            revision = query["ref"][0]
            commit = self.commits[self.branches.get(revision, revision)]
            if path not in commit["files"]:
                raise ProviderHTTPError(404)
            content = commit["files"][path]
            if self.corrupt_content:
                content += b"wrong"
            return {"type": "file", "path": path, "sha": self._blob(content), "size": len(content),
                    "encoding": "base64", "content": base64.b64encode(content).decode(), "execute_filemode": False}
        if method == "GET" and suffix.startswith("/git/trees/"):
            value = deepcopy(self.trees[suffix.rsplit("/", 1)[1]])
            value.pop("files", None)
            if self.symlink_mode:
                for entry in value["tree"]:
                    if entry["type"] == "blob":
                        entry["mode"] = "120000"
            return value
        if method == "GET" and suffix.startswith("/git/commits/"):
            return self._native_commit(suffix.rsplit("/", 1)[1])
        if method == "GET" and suffix.startswith("/repository/commits/"):
            commit = suffix.split("/repository/commits/", 1)[1].split("/")[0]
            if suffix.endswith("/diff"):
                rows = [{"new_path": name, "old_path": name, "new_file": True, "renamed_file": False,
                         "deleted_file": False, "b_mode": "100644"} for name in self.commits[commit]["files"]]
                if self.extra_diff:
                    rows.append({"new_path": "policies/opa/unexpected.rego", "old_path": "policies/opa/unexpected.rego", "new_file": True, "b_mode": "100644"})
                return rows
            return self._native_commit(commit)
        if method == "GET" and suffix.startswith("/compare/"):
            commit = suffix.rsplit("...", 1)[1]
            rows = [{"filename": name, "status": "added", "sha": self._blob(raw)}
                    for name, raw in self.commits[commit]["files"].items()]
            if self.extra_diff:
                rows.append({"filename": "policies/opa/unexpected.rego", "status": "added"})
            base = suffix.split("/compare/")[1].split("...")[0]
            return {"total_commits": 1, "status": "ahead", "ahead_by": 1, "behind_by": 0,
                    "base_commit": {"sha": base}, "merge_base_commit": {"sha": base},
                    "commits": [{"sha": commit}], "files": rows}
        if suffix in ("/pulls", "/merge_requests") and method == "GET":
            return self.changes
        if method == "GET" and suffix.startswith(("/pulls/", "/merge_requests/")):
            identifier = int(suffix.rsplit("/", 1)[1])
            for change in self.changes:
                if change.get("number", change.get("iid")) == identifier:
                    return change
            raise ProviderHTTPError(404)
        if method == "POST" and suffix == "/git/blobs":
            raw = base64.b64decode(payload["content"], validate=True)
            identity = self._blob(raw)
            self.blobs[identity] = raw
            return {"sha": identity}
        if method == "POST" and suffix == "/git/trees":
            files = deepcopy(self.trees[payload["base_tree"]]["files"])
            for item in payload["tree"]:
                files[item["path"]] = self.blobs[item["sha"]]
            identity = self._tree(files)
            return {"sha": identity}
        if method == "POST" and suffix == "/git/commits":
            files = self.trees[payload["tree"]]["files"]
            identity = self._identity({"message": payload["message"], "parents": payload["parents"], "tree": payload["tree"]})
            self.commits[identity] = {"message": payload["message"], "parents": payload["parents"], "files": deepcopy(files)}
            return self._native_commit(identity)
        if method == "POST" and suffix == "/git/refs":
            name = payload["ref"].removeprefix("refs/heads/")
            if name in self.branches:
                raise ProviderHTTPError(422)
            self.branches[name] = payload["sha"]
            return {"ref": payload["ref"], "object": {"type": "commit", "sha": payload["sha"]}}
        if method == "POST" and suffix == "/repository/commits":
            name = payload["branch"]
            if name in self.branches or payload.get("force") is not False:
                raise ProviderHTTPError(400)
            files = deepcopy(self.commits[payload["start_sha"]]["files"])
            for action in payload["actions"]:
                if action["action"] != "create" or action["file_path"] in files:
                    raise ProviderHTTPError(400)
                files[action["file_path"]] = base64.b64decode(action["content"], validate=True)
            identity = self._identity({"files": {path: base64.b64encode(raw).decode() for path, raw in files.items()}, "parent": payload["start_sha"], "message": payload["commit_message"]})
            self.commits[identity] = {"message": payload["commit_message"], "parents": [payload["start_sha"]], "files": files}
            self.branches[name] = identity
            return {"id": identity}
        if method == "POST" and suffix in ("/pulls", "/merge_requests"):
            identity = len(self.changes) + 1
            native = self.repo["native_id"]
            if self.provider == "github":
                source, target = payload["head"], payload["base"]
                result = {"number": identity, "state": "open", "draft": payload["draft"], "title": payload["title"], "body": payload["body"],
                          "html_url": self.repo["instance"] + "/" + self.repo["path"] + "/pull/" + str(identity),
                          "head": {"ref": source, "sha": self.branches[source], "repo": {"id": native}},
                          "base": {"ref": target, "sha": self.branches[target], "repo": {"id": native}}, "merged_at": None}
            else:
                source, target = payload["source_branch"], payload["target_branch"]
                result = {"iid": identity, "state": "opened", "draft": payload["title"].startswith("Draft: "),
                          "title": payload["title"], "description": payload["description"], "source_branch": source, "target_branch": target,
                          "source_project_id": native, "target_project_id": native, "sha": self.branches[source],
                          "web_url": self.repo["instance"] + "/" + self.repo["path"] + "/-/merge_requests/" + str(identity)}
            self.changes.append(result)
            return result
        raise AssertionError("Unexpected wire request: " + method + " " + suffix)


class ProviderRegistryTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="axiom-provider-wire-")
        self.token_file = Path(self.folder.name) / "token"
        self.token = "private-provider-test-token"
        self.token_file.write_text(self.token)
        self.token_file.chmod(0o600)

    def tearDown(self):
        self.folder.cleanup()

    def system(self, provider):
        repository = {"provider": provider, "instance": "https://github.com" if provider == "github" else "https://gitlab.example.test",
                      "native_id": "42", "path": "team/service" if provider == "github" else "team/nested/group/service", "default_branch": "main"}
        identity = repository_identity(repository)[0]
        wire = WireProvider(repository, self.token)
        config = {identity: {"token_file": str(self.token_file), "target_branch": "main", "candidate_prefix": "axiom-candidates/"}}
        registry = ProviderRegistry(config, wire)
        plan = registry.prepare(repository, {"evaluation": {"status": "fail", "findings": ["review required"]}}, "Review this candidate")
        return repository, wire, registry, plan

    def test_both_providers_deliver_verified_draft_and_reconcile_idempotently(self):
        for provider in ("github", "gitlab"):
            with self.subTest(provider=provider):
                repository, wire, registry, plan = self.system(provider)
                self.assertEqual(wire.writes, [])
                receipt = registry.apply(repository, plan)
                self.assertTrue(receipt["verified"])
                self.assertTrue(receipt["draft"])
                self.assertFalse(receipt["merged"])
                self.assertFalse(receipt["baseline_activated"])
                self.assertFalse(receipt["blocking_authorized"])
                self.assertEqual(wire.branches["main"], wire.base)
                count = len(wire.writes)
                repeated = registry.apply(repository, plan)
                self.assertTrue(repeated["reconciled"])
                self.assertEqual(repeated["change_id"], receipt["change_id"])
                self.assertEqual(len(wire.writes), count)
                self.assertEqual(len(wire.changes), 1)
                self.assertNotIn(self.token, json.dumps(plan))
                self.assertNotIn(self.token, json.dumps(receipt))
                self.assertNotIn(str(self.token_file), json.dumps(plan))
                self.assertNotIn(self.token, json.dumps(wire.requests))

    def test_github_checks_target_ref_before_preparation_and_delivery(self):
        for fault in ("wrong-branch", "wrong-type", "missing-ref"):
            with self.subTest(fault=fault):
                repo, wire, registry, plan = self.system("github")
                original = wire.request

                def contradictory(method, url, **kwargs):
                    result = original(method, url, **kwargs)
                    if url.endswith("/git/ref/heads/main"):
                        if fault == "wrong-branch":
                            result["ref"] = "refs/heads/another"
                        elif fault == "wrong-type":
                            result["object"]["type"] = "tag"
                        else:
                            del result["ref"]
                    return result

                wire.request = contradictory
                with self.assertRaisesRegex(RuntimeFault, "proposal_branch_identity_changed"):
                    registry.prepare(repo, {}, "Synthetic proposal")
                with self.assertRaisesRegex(MutationNotStarted, "proposal_branch_identity_changed"):
                    registry.apply(repo, plan)
                self.assertEqual([], wire.writes)

    def test_github_stops_writes_at_first_contradictory_commit_or_ref(self):
        cases = (("base", None), ("tree", "/git/commits"), ("parent", "/git/commits"),
                 ("message", "/git/commits"), ("ref", "/git/refs"), ("type", "/git/refs"),
                 ("tip", "/git/refs"))
        for fault, last_write in cases:
            with self.subTest(fault=fault):
                repo, wire, registry, plan = self.system("github")
                original = wire.request

                def contradictory(method, url, **kwargs):
                    result = original(method, url, **kwargs)
                    if fault == "base" and url.endswith("/git/commits/" + wire.base):
                        result["sha"] = "b" * 40
                    elif method == "POST" and url.endswith("/git/commits"):
                        if fault == "tree":
                            result["tree"]["sha"] = "b" * 40
                        elif fault == "parent":
                            result["parents"].append({"sha": "b" * 40})
                        elif fault == "message":
                            result["message"] = "Unrelated"
                    elif method == "POST" and url.endswith("/git/refs"):
                        if fault == "ref":
                            result["ref"] = "refs/heads/another"
                        elif fault == "type":
                            result["object"]["type"] = "tree"
                        elif fault == "tip":
                            result["object"]["sha"] = "b" * 40
                    return result

                wire.request = contradictory
                with self.assertRaises(RuntimeFault) as caught:
                    registry.apply(repo, plan)
                self.assertEqual(last_write is None, isinstance(caught.exception, MutationNotStarted))
                self.assertEqual("proposal_branch_identity_changed" if last_write == "/git/refs"
                                 else "proposal_commit_binding_changed", caught.exception.code)
                self.assertEqual(last_write, wire.writes[-1]["path"][len(wire.route):] if wire.writes else None)
                self.assertEqual([], wire.changes)
                wire.request = original
                receipt = registry.apply(repo, plan)
                self.assertEqual(last_write == "/git/refs", receipt["reconciled"])
                self.assertEqual(1, len(wire.changes))

    def test_github_refuses_null_source_ref_and_changed_commit_tree_on_readback(self):
        for fault in ("null-source", "readback-tree"):
            with self.subTest(fault=fault):
                repo, wire, registry, plan = self.system("github")
                original = wire.request

                def contradictory(method, url, **kwargs):
                    if fault == "null-source" and unquote(url).endswith("/git/ref/heads/" + plan["source_branch"]):
                        return None
                    result = original(method, url, **kwargs)
                    if fault == "readback-tree" and "/git/commits/" in url and not url.endswith(wire.base):
                        returned = result["tree"]["sha"]
                        other = "b" * 40
                        wire.trees[other] = {**wire.trees[returned], "sha": other}
                        result["tree"]["sha"] = other
                    return result

                wire.request = contradictory
                with self.assertRaises(RuntimeFault) as caught:
                    registry.apply(repo, plan)
                if fault == "null-source":
                    self.assertIsInstance(caught.exception, MutationNotStarted)
                    self.assertEqual("proposal_branch_identity_changed", caught.exception.code)
                    self.assertEqual([], wire.writes)
                else:
                    self.assertNotIsInstance(caught.exception, MutationNotStarted)
                    self.assertEqual("proposal_commit_binding_changed", caught.exception.code)
                    self.assertIn(plan["source_branch"], wire.branches)
                self.assertEqual([], wire.changes)

    def test_github_rechecks_both_refs_and_comparison_on_reconciliation(self):
        for fault in ("source", "final-target", "final-source", "base_commit", "merge_base_commit",
                      "commits", "total_commits", "ahead_by", "behind_by", "status"):
            with self.subTest(fault=fault):
                repo, wire, registry, plan = self.system("github")
                receipt = registry.apply(repo, plan)
                count = len(wire.writes)
                original = wire.request
                reads = {"main": 0, plan["source_branch"]: 0}

                def contradictory(method, url, **kwargs):
                    result = original(method, url, **kwargs)
                    if "/git/ref/heads/" in url:
                        name = unquote(url.split("/git/ref/heads/")[1])
                        reads[name] += 1
                        if ((fault == "source" and name != "main" and reads[name] == 1)
                                or (fault == "final-target" and name == "main" and reads[name] == 2)
                                or (fault == "final-source" and name != "main" and reads[name] == 2)):
                            result["ref"] = "refs/heads/different"
                    elif "/compare/" in url:
                        if fault in ("base_commit", "merge_base_commit"):
                            result[fault]["sha"] = "b" * 40
                        elif fault == "commits":
                            result[fault][0]["sha"] = "b" * 40
                        elif fault in ("total_commits", "ahead_by", "behind_by"):
                            result[fault] = bool(result[fault])
                        elif fault == "status":
                            result[fault] = "diverged"
                    return result

                wire.request = contradictory
                with self.assertRaisesRegex(MutationNotStarted, "proposal_branch_identity_changed|proposal_commit_history_changed"):
                    registry.apply(repo, plan)
                wire.request = original
                self.assertEqual(receipt["change_id"], registry.apply(repo, plan)["change_id"])
                self.assertEqual(count, len(wire.writes))

    def test_github_checks_uploaded_blob_before_creating_tree(self):
        repo, wire, registry, plan = self.system("github")
        original = wire.request

        def contradictory(method, url, **kwargs):
            result = original(method, url, **kwargs)
            if method == "POST" and url.endswith("/git/blobs"):
                result["sha"] = "b" * 40
            return result

        wire.request = contradictory
        with self.assertRaises(RuntimeFault) as raised:
            registry.apply(repo, plan)
        self.assertNotIsInstance(raised.exception, MutationNotStarted)
        self.assertEqual(raised.exception.code, "proposal_blob_identity_changed")
        self.assertEqual([w["path"] for w in wire.writes], [wire.route + "/git/blobs"])
        self.assertFalse(any("/git/trees" in r["url"] for r in wire.requests))

    def test_github_verifies_each_blob_observation_before_draft_and_on_retry(self):
        for fault in ("comparison", "tree", "missing-tree-id", "contents", "path", "size", "all-ids"):
            for retry in (False, True):
                with self.subTest(fault=fault, retry=retry):
                    repo, wire, registry, _ = self.system("github")
                    changes = {"axiom-candidates/a.txt": b"", "axiom-candidates/b.txt": "Prüfung\n"}
                    plan = registry.prepare(repo, {}, "Review both files", changes)
                    if retry:
                        registry.apply(repo, plan)
                    count = len(wire.writes)
                    original = wire.request

                    def contradictory(method, url, **kwargs):
                        result = original(method, url, **kwargs)
                        path = urlsplit(url).path
                        if "/compare/" in path and fault in ("comparison", "all-ids"):
                            result["files"][1]["sha"] = "b" * 40
                        elif "/git/trees/" in path and method == "GET":
                            for entry in result["tree"]:
                                if entry["path"] == "b.txt":
                                    if fault == "missing-tree-id":
                                        del entry["sha"]
                                    elif fault in ("tree", "all-ids"):
                                        entry["sha"] = "b" * 40
                        elif "/contents/" in path and path.endswith("/b.txt"):
                            if fault in ("contents", "all-ids"):
                                result["sha"] = "b" * 40
                            elif fault == "path":
                                result["path"] = "axiom-candidates/a.txt"
                            elif fault == "size":
                                result["size"] += 1
                        return result

                    wire.request = contradictory
                    with self.assertRaises(RuntimeFault) as raised:
                        registry.apply(repo, plan)
                    self.assertEqual(isinstance(raised.exception, MutationNotStarted), retry)
                    self.assertEqual(raised.exception.code, "proposal_blob_identity_changed")
                    self.assertEqual(len(wire.changes), int(retry))
                    if retry:
                        self.assertEqual(len(wire.writes), count)
                    wire.request = original
                    previous = len(wire.writes)
                    receipt = registry.apply(repo, plan)
                    self.assertTrue(receipt["verified"] and receipt["reconciled"])
                    self.assertEqual(len(wire.changes), 1)
                    self.assertEqual(len(wire.writes), previous + (0 if retry else 1))

    def test_github_reconciliation_rejects_consistently_wrong_pr_binding_without_writes(self):
        for fault in ("wrong-base", "missing-base", "foreign-url", "wrong-number", "string-number"):
            with self.subTest(fault=fault):
                repo, wire, registry, plan = self.system("github")
                registry.apply(repo, plan)
                count = len(wire.writes)
                change = wire.changes[0]
                if fault == "wrong-base":
                    change["base"]["sha"] = "b" * 40
                elif fault == "missing-base":
                    del change["base"]["sha"]
                elif fault == "foreign-url":
                    change["html_url"] = "https://github.com/other/service/pull/1"
                elif fault == "wrong-number":
                    change["number"] = 23
                else:
                    change["number"] = "1"
                with self.assertRaises(MutationNotStarted) as raised:
                    registry.apply(repo, plan)
                self.assertEqual(raised.exception.code, "proposal_change_identity_changed")
                self.assertEqual(len(wire.writes), count)

    def test_github_checks_each_observation_and_reconciles_only_after_verified_readback(self):
        for observation in ("creation", "detail", "listing", "listing-head"):
            with self.subTest(observation=observation):
                repo, wire, registry, plan = self.system("github")
                original = wire.request
                retry = observation.startswith("listing")
                if retry:
                    registry.apply(repo, plan)
                count = len(wire.writes)

                def contradictory(method, url, **kwargs):
                    response = original(method, url, **kwargs)
                    route = urlsplit(url).path
                    if observation == "creation" and method == "POST" and route.endswith("/pulls"):
                        response["base"]["sha"] = "c" * 40
                    if observation == "detail" and route.endswith("/pulls/1"):
                        del response["base"]["sha"]
                    if observation == "listing" and method == "GET" and route.endswith("/pulls"):
                        response[0]["base"]["sha"] = "b" * 40
                    if observation == "listing-head" and method == "GET" and route.endswith("/pulls"):
                        response[0]["head"]["sha"] = "c" * 40
                    return response

                wire.request = contradictory
                with self.assertRaises(RuntimeFault) as raised:
                    registry.apply(repo, plan)
                self.assertEqual(raised.exception.code, "proposal_change_identity_changed")
                self.assertEqual(isinstance(raised.exception, MutationNotStarted), retry)
                self.assertEqual(len(wire.writes) == count, retry)
                wire.request = original
                count = len(wire.writes)
                receipt = registry.apply(repo, plan)
                self.assertTrue(receipt["verified"] and receipt["reconciled"])
                self.assertEqual(receipt["base_revision"], wire.base)
                self.assertEqual(receipt["url"], "https://github.com/team/service/pull/1")
                self.assertEqual(len(wire.writes), count)

    def test_nested_gitlab_uses_native_project_id_and_encoded_file_branch_paths(self):
        repository, wire, registry, plan = self.system("gitlab")
        registry.apply(repository, plan)
        self.assertTrue(all("/api/v4/projects/42" in request["url"] for request in wire.requests))
        self.assertTrue(any("axiom%2Fv2%2F" in request["url"] for request in wire.requests))
        self.assertTrue(any("axiom-candidates%2F" in request["url"] for request in wire.requests))

    def test_stale_base_is_rejected_before_first_write(self):
        for provider in ("github", "gitlab"):
            repository, wire, registry, plan = self.system(provider)
            wire.branches["main"] = "c" * 40
            with self.assertRaises(MutationNotStarted) as raised:
                registry.apply(repository, plan)
            self.assertEqual(raised.exception.code, "proposal_base_revision_changed")
            self.assertEqual(wire.writes, [])

    def test_wrong_repository_is_rejected_before_first_write(self):
        repository, wire, registry, plan = self.system("github")
        wire.wrong_identity = True
        with self.assertRaises(MutationNotStarted):
            registry.apply(repository, plan)
        self.assertEqual(wire.writes, [])

    def test_swapped_or_changed_plan_is_rejected_before_provider_calls(self):
        repository, wire, registry, plan = self.system("gitlab")
        changed = deepcopy(plan)
        changed["files"][0]["content_base64"] = base64.b64encode(b"tampered").decode()
        count = len(wire.requests)
        with self.assertRaises(MutationNotStarted) as raised:
            registry.apply(repository, changed)
        self.assertEqual(raised.exception.code, "proposal_plan_changed")
        self.assertEqual(len(wire.requests), count)

    def test_protected_and_traversal_paths_cannot_be_proposed(self):
        repository, wire, registry, _ = self.system("gitlab")
        for path in ("policies/opa/bypass.rego", "releases/baseline.json", "status/results.json", "axiom-candidates/../model/control.yaml", "axiom-candidates/.git/config", "axiom-candidates/x%2Fy.json"):
            with self.subTest(path=path), self.assertRaises(RuntimeFault):
                registry.prepare(repository, {}, "Review", changes={path: "content"})
        self.assertEqual(wire.writes, [])

    def test_unsafe_credential_file_permissions_and_symlinks_are_rejected(self):
        repository, wire, registry, plan = self.system("github")
        self.token_file.chmod(0o644)
        with self.assertRaises(MutationNotStarted) as raised:
            registry.apply(repository, plan)
        self.assertEqual(raised.exception.code, "provider_credential_unavailable")
        self.token_file.chmod(0o600)
        original = self.token_file.with_name("original-token")
        self.token_file.rename(original)
        self.token_file.symlink_to(original)
        with self.assertRaises(MutationNotStarted):
            registry.apply(repository, plan)
        self.assertEqual(wire.writes, [])

    def test_arbitrary_api_origin_and_missing_configuration_are_explicit(self):
        repository, wire, _, _ = self.system("github")
        identity = repository_identity(repository)[0]
        registry = ProviderRegistry({identity: {"token_file": str(self.token_file), "api_base": "https://attacker.example/api"}}, wire)
        with self.assertRaises(RuntimeFault) as raised:
            registry.prepare(repository, {}, "Review")
        self.assertEqual(raised.exception.code, "provider_endpoint_not_allowed")
        with self.assertRaises(RuntimeFault) as raised:
            ProviderRegistry({}, wire).prepare(repository, {}, "Review")
        self.assertEqual((raised.exception.code, raised.exception.status), ("proposal_provider_not_configured", 503))

    def test_lost_create_response_is_unknown_then_exact_branch_reconciles(self):
        for provider, suffix in (("github", "/git/refs"), ("gitlab", "/repository/commits")):
            with self.subTest(provider=provider):
                repository, wire, registry, plan = self.system(provider)
                wire.fail_after_suffix = suffix
                with self.assertRaises(RuntimeFault) as raised:
                    registry.apply(repository, plan)
                self.assertNotIsInstance(raised.exception, MutationNotStarted)
                self.assertNotIn(self.token, str(raised.exception))
                self.assertIn(plan["source_branch"], wire.branches)
                result = registry.apply(repository, plan)
                self.assertTrue(result["reconciled"])
                self.assertEqual(len(wire.changes), 1)

    def test_lost_change_response_is_unknown_then_no_duplicate_change(self):
        for provider, suffix in (("github", "/pulls"), ("gitlab", "/merge_requests")):
            repository, wire, registry, plan = self.system(provider)
            wire.fail_after_suffix = suffix
            with self.assertRaises(RuntimeFault) as raised:
                registry.apply(repository, plan)
            self.assertNotIsInstance(raised.exception, MutationNotStarted)
            count = len(wire.writes)
            result = registry.apply(repository, plan)
            self.assertTrue(result["reconciled"])
            self.assertEqual(len(wire.writes), count)
            self.assertEqual(len(wire.changes), 1)

    def test_wrong_readback_content_after_write_is_unknown_not_success(self):
        for provider in ("github", "gitlab"):
            repository, wire, registry, plan = self.system(provider)
            wire.corrupt_content = True
            with self.assertRaises(RuntimeFault) as raised:
                registry.apply(repository, plan)
            self.assertNotIsInstance(raised.exception, MutationNotStarted)
            self.assertEqual(raised.exception.code, "proposal_content_verification_failed")
            self.assertFalse(wire.changes)

    def test_unexpected_added_path_after_write_prevents_change_creation(self):
        for provider in ("github", "gitlab"):
            repository, wire, registry, plan = self.system(provider)
            wire.extra_diff = True
            with self.assertRaises(RuntimeFault) as raised:
                registry.apply(repository, plan)
            self.assertEqual(raised.exception.code, "proposal_affected_paths_changed")
            self.assertFalse(wire.changes)

    def test_symlink_tree_mode_cannot_be_reconciled_as_regular_content(self):
        repository, wire, registry, plan = self.system("github")
        registry.apply(repository, plan)
        wire.symlink_mode = True
        with self.assertRaises(MutationNotStarted) as raised:
            registry.apply(repository, plan)
        self.assertEqual(raised.exception.code, "proposal_tree_not_regular")

    def test_declined_existing_change_is_not_reopened(self):
        for provider in ("github", "gitlab"):
            repository, wire, registry, plan = self.system(provider)
            registry.apply(repository, plan)
            wire.changes[0]["state"] = "closed"
            count = len(wire.writes)
            with self.assertRaises(MutationNotStarted):
                registry.apply(repository, plan)
            self.assertEqual(len(wire.writes), count)

    def test_existing_change_modified_to_fork_or_ready_state_is_rejected(self):
        for provider in ("github", "gitlab"):
            with self.subTest(provider=provider):
                repository, wire, registry, plan = self.system(provider)
                registry.apply(repository, plan)
                count = len(wire.writes)
                wire.changes[0]["draft"] = False
                with self.assertRaises(MutationNotStarted):
                    registry.apply(repository, plan)
                wire.changes[0]["draft"] = True
                if provider == "github":
                    wire.changes[0]["head"]["repo"]["id"] = "foreign"
                else:
                    wire.changes[0]["source_project_id"] = "foreign"
                with self.assertRaises(MutationNotStarted):
                    registry.apply(repository, plan)
                self.assertEqual(len(wire.writes), count)

    def test_existing_branch_with_unreviewed_commit_cannot_be_reconciled(self):
        for provider in ("github", "gitlab"):
            repository, wire, registry, plan = self.system(provider)
            registry.apply(repository, plan)
            commit = wire.branches[plan["source_branch"]]
            wire.commits[commit]["parents"] = ["d" * 40]
            count = len(wire.writes)
            with self.assertRaises(MutationNotStarted) as raised:
                registry.apply(repository, plan)
            self.assertEqual(raised.exception.code, "proposal_commit_binding_changed")
            self.assertEqual(len(wire.writes), count)

    def test_already_existing_candidate_path_is_not_overwritten(self):
        repository, wire, registry, _ = self.system("gitlab")
        wire.commits[wire.base]["files"]["axiom-candidates/existing.json"] = b"historical content"
        with self.assertRaises(RuntimeFault) as raised:
            registry.prepare(repository, {}, "Review", changes={"axiom-candidates/existing.json": "replacement"})
        self.assertEqual(raised.exception.code, "candidate_path_already_exists")
        self.assertEqual(wire.writes, [])

    def test_cancellation_before_write_is_confirmed_but_after_write_is_unknown(self):
        repository, wire, registry, plan = self.system("gitlab")
        with self.assertRaises(JobCancelled) as raised:
            registry.apply(repository, plan, lambda: True)
        self.assertTrue(raised.exception.cleanup_confirmed)
        self.assertEqual(wire.writes, [])
        with self.assertRaises(RuntimeFault) as raised:
            registry.apply(repository, plan, lambda: bool(wire.writes))
        self.assertNotIsInstance(raised.exception, MutationNotStarted)
        self.assertIn(plan["source_branch"], wire.branches)
        self.assertFalse(wire.changes)


if __name__ == "__main__":
    unittest.main()
