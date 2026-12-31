"""Bounded candidate-only GitHub/GitLab proposal adapters.

Only deployment configuration selects provider endpoints and credentials. Plans
contain the exact reviewed candidate bytes; applying a plan creates a draft
change request, never merges, edits policy, or activates a baseline.
"""
from __future__ import annotations

import base64
from copy import deepcopy
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from lib.portable.adapters import NoRedirect
from lib.portable_intake.operations import SCM, branch
from lib.private_credentials import check_private_file

from .http_deadlines import _DeadlineHTTPSHandler
from .scm_sources import git_blob_sha1

from .contracts import JobCancelled, MutationNotStarted, RuntimeFault, canonical_json, digest, label, repository_identity

MAX_FILES = 8
MAX_FILE_BYTES = 128 * 1024
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
PROTECTED_ROOTS = frozenset({"policies", "releases", "status", "architecture", "model", "schemas", "scripts", "infra", ".github", ".git", ".gitlab", "governance"})
PROTECTED_NAMES = frozenset({"AGENTS.md", "CODEOWNERS", ".gitlab-ci.yml", ".gitattributes", ".gitmodules", ".gitignore"})
PLAN_FIELDS = frozenset({"version", "repository_id", "repository", "base_revision", "target_branch", "files", "evaluation_digest", "description", "title"})


JOINED_PLAN_PROFILE = "axiom-native-joined-report-plan-v1"
JOINED_ORIGIN_PROFILE = "axiom-native-joined-report-plan-origin-v1"
JOINED_PLAN_FIELDS = PLAN_FIELDS | {"profile", "native_origin"}
JOINED_FILE_BYTES = 512 * 1024
JOINED_TOTAL_BYTES = 2 * 1024 * 1024
_JOINED_ORIGIN_TOKEN = object()


def _files_commitment(changes):
    return digest({path: {"sha512": hashlib.sha512(raw).hexdigest(), "size": len(raw)} for path, raw in sorted(changes.items())})


def joined_origin_document(job, binding, descriptor, changes):
    return {"profile": JOINED_ORIGIN_PROFILE, "report_job_id": job["id"], "repository_id": job["repository_id"],
        "export_binding_digest": digest(binding), "parent_result_digest": binding["parent"]["result_digest"],
        "descriptor_digest": digest(descriptor), "public_files_digest": _files_commitment(changes)}


class _JoinedOrigin:
    __slots__ = ("registry", "raw")
    def __init__(self, token, registry, origin):
        if token is not _JOINED_ORIGIN_TOKEN: raise RuntimeFault("proposal_joined_origin_required", 409)
        object.__setattr__(self, "registry", registry)
        object.__setattr__(self, "raw", canonical_json(origin).encode())

    def __setattr__(self, name, value):
        raise AttributeError("immutable_joined_origin")

    def verify(self, registry, repository_id, descriptor_digest, changes, description):
        if self.registry is not registry: raise RuntimeFault("proposal_joined_origin_required", 409)
        value = json.loads(self.raw)
        if (value["repository_id"] != repository_id or value["descriptor_digest"] != descriptor_digest
                or value["public_files_digest"] != _files_commitment(changes)
                or description != "Recorded joined assurance candidate; recorded evidence and replay cutoff. No acceptance or authority promotion."):
            raise RuntimeFault("proposal_joined_origin_changed", 409)
        return value


def _plan_limit(plan):
    # Used only after source-origin validation on a detached version2 plan.
    return JOINED_FILE_BYTES if plan["version"] == 2 else MAX_FILE_BYTES


class ProviderHTTPError(Exception):
    def __init__(self, status):
        super().__init__("provider_http_" + str(status))
        self.status = status


def _strict_json(raw):
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result
    def invalid(_):
        raise ValueError("nonfinite value")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


class HTTPSJSONTransport:
    """No redirects, response-body errors or tokens in URLs/logs."""

    def __init__(self, *, total_timeout=60.0, max_response_bytes=MAX_RESPONSE_BYTES):
        if type(total_timeout) not in (int, float) or not 0 < total_timeout <= 300:
            raise RuntimeFault('provider_deadline_invalid', 503)
        self.total_timeout = total_timeout
        if type(max_response_bytes) is not int or not 1 <= max_response_bytes <= 48 * 1024 * 1024:
            raise RuntimeFault("provider_response_budget_invalid", 503)
        self.max_response_bytes = max_response_bytes

    def request(self, method, url, *, headers, payload=None, cancelled=lambda: False):
        request = Request(url, method=method, headers=headers,
                          data=canonical_json(payload).encode("utf-8") if payload is not None else None)
        deadline = time.monotonic() + self.total_timeout
        def check():
            if cancelled():
                raise JobCancelled(cleanup_confirmed=True)
            if time.monotonic() >= deadline:
                raise RuntimeFault('provider_deadline_exceeded', 504)
        try:
            check()
            with build_opener(NoRedirect, ProxyHandler({}), _DeadlineHTTPSHandler(check, deadline)).open(
                    request, timeout=min(10, max(.001, deadline - time.monotonic()))) as response:
                raw = response.read(self.max_response_bytes + 1)
                if len(raw) > self.max_response_bytes:
                    raise RuntimeFault("provider_response_too_large", 502)
                return _strict_json(raw)
        except HTTPError as error:
            raise ProviderHTTPError(error.code) from None
        except RuntimeFault:
            raise
        except (URLError, TimeoutError, OSError, ValueError, http.client.HTTPException):
            raise RuntimeFault("provider_transport_failed", 502) from None


def _sha(value):
    if type(value) is not str or not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", value):
        raise RuntimeFault("provider_commit_identity_invalid", 502)
    return value


def _safe_path(value, prefixes):
    label(value, maximum=512, code="candidate_path_invalid")
    path = PurePosixPath(value)
    if (path.is_absolute() or "\\" in value or ":" in value or "%" in value or str(path) != value
            or any(part in ("", ".", "..") or part.startswith(".") for part in path.parts)
            or not path.parts or path.parts[0] in PROTECTED_ROOTS or path.name in PROTECTED_NAMES
            or not any(value.startswith(prefix) for prefix in prefixes)):
        raise RuntimeFault("candidate_path_not_allowed", 403)
    return value


def _prefix(value):
    label(value, maximum=256, code="candidate_prefix_invalid")
    if not value.endswith("/"):
        raise RuntimeFault("candidate_prefix_invalid")
    _safe_path(value + "candidate.json", (value,))
    return value


def _token_file(path):
    try:
        path = Path(path)
        if not path.is_absolute():
            raise ValueError()
        initial = path.lstat()
        if not stat.S_ISREG(initial.st_mode) or initial.st_nlink != 1 or initial.st_size > 16384:
            raise ValueError()
        check_private_file(path)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            current = os.fstat(fd)
            if ((current.st_dev, current.st_ino, current.st_uid, current.st_gid, current.st_mode, current.st_nlink)
                    != (initial.st_dev, initial.st_ino, initial.st_uid, initial.st_gid, initial.st_mode, initial.st_nlink)
                    or not stat.S_ISREG(current.st_mode) or current.st_size > 16384):
                raise ValueError()
            raw = os.read(fd, 16385)
        finally:
            os.close(fd)
        token = raw.decode("ascii").strip()
        if not token or len(token) > 16384 or any(ord(char) < 33 or ord(char) > 126 for char in token):
            raise ValueError()
        return token
    except (OSError, ValueError, UnicodeError, TypeError):
        raise RuntimeFault("provider_credential_unavailable", 503) from None


class _Client:
    def __init__(self, profile, config, transport, cancelled=lambda: False):
        self.profile, self.transport, self.cancelled = profile, transport, cancelled
        instance = profile["instance"].rstrip("/")
        provider = profile["provider"]
        default = ("https://api.github.com" if instance == "https://github.com" else instance + "/api/v3") if provider == "github" else instance + "/api/v4"
        self.base = config.get("api_base", default)
        parsed, origin = urlsplit(self.base), urlsplit(instance)
        github_cloud = provider == "github" and instance == "https://github.com" and self.base == "https://api.github.com"
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment
                or ".." in parsed.path.split("/") or (not github_cloud and (parsed.scheme, parsed.netloc) != (origin.scheme, origin.netloc))):
            raise RuntimeFault("provider_endpoint_not_allowed", 503)
        if self.base.rstrip("/") != default.rstrip("/"):
            # One known API root per fixed deployment instance; no arbitrary
            # endpoint can be supplied through a repository or job payload.
            raise RuntimeFault("provider_endpoint_not_allowed", 503)
        self.base = self.base.rstrip("/")
        token = _token_file(config.get("token_file"))
        self.headers = {"Authorization": "Bearer " + token, "Accept": "application/json", "Content-Type": "application/json", "User-Agent": "axiom-runtime/2"}
        if provider == "github":
            self.headers["X-GitHub-Api-Version"] = "2022-11-28"
        self.calls, self.wrote = 0, False

    def request(self, method, path, payload=None):
        if not path.startswith("/") or path.startswith("//") or "\\" in path or self.calls >= 128:
            raise RuntimeFault("provider_request_budget_or_path_invalid", 502)
        if self.cancelled():
            if self.wrote:
                raise RuntimeFault("proposal_cancelled_after_write", 409)
            raise JobCancelled(cleanup_confirmed=True)
        self.calls += 1
        if method != "GET":
            # Set before transmission: a timed out response can hide a write
            # which the provider already accepted.
            self.wrote = True
        options = {'headers': self.headers, 'payload': payload}
        if isinstance(self.transport, HTTPSJSONTransport):
            options['cancelled'] = self.cancelled
        return self.transport.request(method, self.base + path, **options)

    def get(self, path):
        return self.request("GET", path)

    def optional(self, path):
        try:
            return self.get(path)
        except ProviderHTTPError as error:
            if error.status == 404:
                return None
            raise

    def pages(self, path, field=None, limit=10):
        separator = "&" if "?" in path else "?"
        rows = []
        for page in range(1, limit + 1):
            result = self.get(path + separator + urlencode({"per_page": 100, "page": page}))
            result = result[field] if field else result
            if type(result) is not list:
                raise RuntimeFault("provider_page_invalid", 502)
            rows.extend(result)
            if len(result) < 100:
                return rows
        raise RuntimeFault("provider_page_budget_exceeded", 502)


def _derived(plan):
    plan = deepcopy(plan)
    plan["plan_digest"] = digest(plan)
    plan["source_branch"] = "axiom/v2/" + plan["plan_digest"][:64]
    plan["body"] = ("AXIOM governance candidate. No merge, baseline activation or blocking authorization.\n\n"
                    + plan["description"] + "\n\nAXIOM-Plan: " + plan["plan_digest"])
    return plan


class ProviderRegistry:
    def __init__(self, config, transport=None):
        if type(config) is not dict:
            raise RuntimeFault("provider_configuration_invalid", 503)
        self.config = deepcopy(config)
        self.transport = transport or HTTPSJSONTransport()

    def configured(self, repository):
        repository_id, _ = repository_identity(repository)
        return repository_id in self.config

    def _selection(self, repository):
        repository_id, identity = repository_identity(repository)
        if repository_id not in self.config:
            raise RuntimeFault("proposal_provider_not_configured", 503)
        config = deepcopy(self.config[repository_id])
        if type(config) is not dict or set(config) - {"token_file", "target_branch", "candidate_prefix", "allowed_prefixes", "api_base"}:
            raise RuntimeFault("provider_configuration_invalid", 503)
        if urlsplit(identity["instance"]).path:
            raise RuntimeFault("provider_instance_origin_required", 503)
        label(repository.get("path"), maximum=512, code="repository_path_invalid")
        parts = repository["path"].split("/")
        if (any(not part or part in (".", "..") or "\\" in part or "%" in part for part in parts)
                or identity["provider"] == "github" and len(parts) != 2):
            raise RuntimeFault("repository_path_invalid")
        prefix = _prefix(config.get("candidate_prefix", "axiom-candidates/"))
        prefixes = config.get("allowed_prefixes", [prefix])
        if type(prefixes) is not list or not 1 <= len(prefixes) <= 8:
            raise RuntimeFault("candidate_prefix_invalid")
        prefixes = tuple(_prefix(value) for value in prefixes)
        if not any(prefix.startswith(value) for value in prefixes):
            raise RuntimeFault("candidate_prefix_invalid")
        target = branch(config.get("target_branch", repository.get("default_branch", "main")))
        profile = {**identity, "path": repository["path"]}
        return repository_id, profile, config, target, prefix, prefixes

    def review_observation(self, repository, selector, *, cancelled=lambda: False):
        """Read a pinned review snapshot without granting authority or writing to SCM."""
        from .scm_reviews import observe
        return observe(self, repository, selector, cancelled=cancelled)

    def source_content(self, repository, selector, *, cancelled=lambda: False):
        """Read exact commit/blob bytes; never use branch aliases or producer claims."""
        from .scm_sources import read_source
        return read_source(self, repository, selector, cancelled=cancelled)

    def _joined_origin(self, application, job, descriptor, changes, *, stored=False, cancelled=lambda: False):
        if application.provider_registry() is not self: raise RuntimeFault("proposal_joined_origin_required", 409)
        from .native_report_jobs import _joined_plan_origin
        origin = _joined_plan_origin(application, job, descriptor, changes, stored=stored, check=cancelled)
        return _JoinedOrigin(_JOINED_ORIGIN_TOKEN, self, origin)

    def prepare_joined_report(self, application, job, descriptor, changes, cancelled=lambda: False):
        origin = self._joined_origin(application, job, descriptor, changes, cancelled=cancelled)
        return self._prepare(application.jobs.repository(job['repository_id']), descriptor,
            job['payload']['export_binding']['publication']['description'], changes, origin=origin)

    def prepare(self, repository, evaluation_result, description, changes=None):
        return self._prepare(repository, evaluation_result, description, changes)

    def _prepare(self, repository, evaluation_result, description, changes=None, *, origin=None):
        repository_id, profile, config, target, prefix, prefixes = self._selection(repository)
        if (type(description) is not str or not description or len(description) > 8192
                or any(ord(char) < 32 and char not in "\n\t" for char in description)):
            raise RuntimeFault("proposal_description_invalid")
        native = None
        if origin is not None:
            if type(origin) is not _JoinedOrigin or type(changes) is not dict: raise RuntimeFault("proposal_joined_origin_required", 409)
            native = origin.verify(self, repository_id, digest(evaluation_result), changes, description)
        maximum = JOINED_FILE_BYTES if native is not None else MAX_FILE_BYTES
        if native is not None and (len(changes) != 2 or sum(map(len, changes.values())) > JOINED_TOTAL_BYTES): raise RuntimeFault("candidate_files_invalid", 409)
        client = _Client(profile, config, self.transport)
        scm = SCM(profile, client)
        try:
            scm.check_identity()
            base = self._branch_tip(client, scm, target)
            evaluation_digest = digest(evaluation_result)
            if changes is None:
                report = {"schema_version": 1, "kind": "axiom-governance-candidate", "repository_id": repository_id,
                          "evaluation_digest": evaluation_digest, "evaluation": evaluation_result,
                          "official_acceptance": False, "blocking_authorized": False}
                changes = {prefix + evaluation_digest + ".json": canonical_json(report) + "\n"}
            if type(changes) is not dict or not 1 <= len(changes) <= MAX_FILES:
                raise RuntimeFault("candidate_files_invalid")
            files = []
            for path, content in sorted(changes.items()):
                _safe_path(path, prefixes)
                raw = content.encode("utf-8") if type(content) is str else content
                if type(raw) is not bytes or len(raw) > maximum:
                    raise RuntimeFault("candidate_file_too_large", 413)
                if self._content(client, scm, path, base, maximum_bytes=maximum) is not None:
                    raise RuntimeFault("candidate_path_already_exists", 409)
                files.append({"path": path, "content_base64": base64.b64encode(raw).decode("ascii"),
                              "sha512": hashlib.sha512(raw).hexdigest(), "size": len(raw)})
            return _derived({"version": 2 if native is not None else 1, **({"profile": JOINED_PLAN_PROFILE, "native_origin": native} if native is not None else {}), "repository_id": repository_id, "repository": profile,
                             "base_revision": base, "target_branch": target, "files": files,
                             "evaluation_digest": evaluation_digest, "description": description,
                             "title": "AXIOM governance candidate"})
        except ProviderHTTPError as error:
            raise RuntimeFault("provider_http_" + str(error.status), 503) from None
        except (KeyError, TypeError, ValueError) as error:
            if isinstance(error, RuntimeFault):
                raise
            raise RuntimeFault("provider_preparation_failed", 502) from None

    def _validate_plan(self, repository, plan, *, origin=None):
        repository_id, profile, config, target, _, prefixes = self._selection(repository)
        native = type(plan) is dict and plan.get("version") == 2
        fields = JOINED_PLAN_FIELDS if native else PLAN_FIELDS
        if type(plan) is not dict or set(plan) != fields | {"plan_digest", "source_branch", "body"}:
            raise RuntimeFault("proposal_plan_invalid", 409)
        core = {key: deepcopy(plan[key]) for key in fields}
        if (plan != _derived(core) or type(plan["version"]) is not int or plan["version"] not in (1, 2) or plan["repository_id"] != repository_id
                or plan["repository"] != profile or plan["target_branch"] != target):
            raise RuntimeFault("proposal_plan_changed", 409)
        _sha(plan["base_revision"])
        if type(plan["files"]) is not list or not 1 <= len(plan["files"]) <= MAX_FILES:
            raise RuntimeFault("candidate_files_invalid")
        paths = set(); changes = {}; total = 0
        for item in plan["files"]:
            if type(item) is not dict or set(item) != {"path", "content_base64", "sha512", "size"}:
                raise RuntimeFault("candidate_files_invalid")
            path = _safe_path(item["path"], prefixes)
            try:
                raw = base64.b64decode(item["content_base64"], validate=True)
            except (TypeError, ValueError):
                raise RuntimeFault("candidate_content_invalid") from None
            if (path in paths or type(item["size"]) is not int or len(raw) != item["size"]
                    or len(raw) > _plan_limit(plan) or hashlib.sha512(raw).hexdigest() != item["sha512"]):
                raise RuntimeFault("candidate_content_changed", 409)
            paths.add(path); changes[path] = raw; total += len(raw)
        if native:
            if type(origin) is not _JoinedOrigin or plan["profile"] != JOINED_PLAN_PROFILE: raise RuntimeFault("proposal_joined_origin_required", 409)
            expected = origin.verify(self, repository_id, plan["evaluation_digest"], changes, plan["description"])
            if plan["native_origin"] != expected: raise RuntimeFault("proposal_joined_origin_changed", 409)
            if len(changes) != 2 or total > JOINED_TOTAL_BYTES: raise RuntimeFault("candidate_files_invalid", 409)
        return profile, config

    def _content(self, client, scm, path, revision, *, maximum_bytes=MAX_FILE_BYTES):
        github = scm.provider == "github"
        if github:
            route = scm.route + "/contents/" + "/".join(quote(part, safe="") for part in path.split("/"))
        else:
            route = scm.route + "/repository/files/" + quote(path, safe="")
        value = client.optional(route + "?" + urlencode({"ref": revision}))
        if value is None:
            return None
        if type(value) is not dict or value.get("encoding") != "base64":
            raise RuntimeFault("provider_content_invalid", 502)
        if github and value.get("type") != "file":
            raise RuntimeFault("provider_content_not_regular", 502)
        if not github and value.get("execute_filemode") is not False:
            raise RuntimeFault("provider_content_not_regular", 502)
        raw = base64.b64decode("".join(value["content"].split()), validate=True)
        if len(raw) > maximum_bytes:
            raise RuntimeFault("provider_content_too_large", 502)
        if github and (value.get("path") != path or type(value.get("size")) is not int
                       or value["size"] != len(raw) or value.get("sha") != git_blob_sha1(raw)):
            raise RuntimeFault("proposal_blob_identity_changed", 409)
        return raw

    @staticmethod
    def _github_ref(value, name):
        obj = value.get("object") if type(value) is dict else None
        if (type(obj) is not dict or obj.get("type") != "commit"
                or value.get("ref") != "refs/heads/" + name):
            raise RuntimeFault("proposal_branch_identity_changed", 409)
        return _sha(obj.get("sha"))

    def _branch_tip(self, client, scm, name, *, optional=False):
        try:
            if scm.provider == "github":
                route = scm.route + "/git/ref/heads/" + quote(branch(name), safe="")
                return self._github_ref(client.get(route), name)
            return _sha(scm.branch_sha(name))
        except ProviderHTTPError as error:
            if optional and error.status == 404:
                return None
            raise

    def _message(self, plan):
        return "AXIOM governance candidate\n\nAXIOM-Plan: " + plan["plan_digest"]

    def _github_commit_tree(self, value, plan, commit, expected_tree):
        parents = [parent["sha"] for parent in value["parents"]]
        tree = _sha(value["tree"]["sha"])
        if (value["sha"] != commit or parents != [plan["base_revision"]]
                or value["message"].rstrip("\n") != self._message(plan)
                or (expected_tree is not None and tree != expected_tree)):
            raise RuntimeFault("proposal_commit_binding_changed", 409)
        return tree

    @staticmethod
    def _verify_github_comparison(comparison, base, commit):
        # A single direct child must be compared to the reviewed parent.
        for key, expected in (("total_commits", 1), ("ahead_by", 1), ("behind_by", 0)):
            if type(comparison.get(key)) is not int or comparison[key] != expected:
                raise RuntimeFault("proposal_commit_history_changed", 409)
        if (comparison.get("status") != "ahead" or comparison["base_commit"]["sha"] != base
                or comparison["merge_base_commit"]["sha"] != base
                or [row["sha"] for row in comparison["commits"]] != [commit]):
            raise RuntimeFault("proposal_commit_history_changed", 409)

    def _verify_commit(self, client, scm, plan, commit, expected_tree=None):
        tree_sha = None
        if scm.provider == "github":
            value = client.get(scm.route + "/git/commits/" + quote(commit, safe=""))
            tree_sha = self._github_commit_tree(value, plan, commit, expected_tree)
            comparison = client.get(scm.route + "/compare/" + plan["base_revision"] + "..." + commit)
            self._verify_github_comparison(comparison, plan["base_revision"], commit)
            rows = comparison["files"]
            paths = [row["filename"] for row in rows]
            compared_blobs = {row["filename"]: row.get("sha") for row in rows}
            if any(row["status"] != "added" for row in rows):
                raise RuntimeFault("proposal_unexpected_file_change", 409)
        else:
            value = client.get(scm.route + "/repository/commits/" + quote(commit, safe=""))
            parents, identity, message = value["parent_ids"], value["id"], value["message"]
            rows = client.pages(scm.route + "/repository/commits/" + quote(commit, safe="") + "/diff")
            paths = [row["new_path"] for row in rows]
            if any(row.get("new_file") is not True or row.get("renamed_file") or row.get("deleted_file") or row.get("too_large") or row.get("collapsed")
                   or row.get("b_mode") != "100644" for row in rows):
                raise RuntimeFault("proposal_unexpected_file_change", 409)
            if identity != commit or parents != [plan["base_revision"]] or message.rstrip("\n") != self._message(plan):
                raise RuntimeFault("proposal_commit_binding_changed", 409)
        if len(paths) != len(plan["files"]) or set(paths) != {item["path"] for item in plan["files"]}:
            raise RuntimeFault("proposal_affected_paths_changed", 409)
        for item in plan["files"]:
            if tree_sha is not None:
                blob = git_blob_sha1(base64.b64decode(item["content_base64"], validate=True))
                if compared_blobs[item["path"]] != blob:
                    raise RuntimeFault("proposal_blob_identity_changed", 409)
                self._verify_tree_path(client, scm, tree_sha, item["path"], blob)
            raw = self._content(client, scm, item["path"], commit, maximum_bytes=_plan_limit(plan))
            if raw is None or len(raw) != item["size"] or hashlib.sha512(raw).hexdigest() != item["sha512"]:
                raise RuntimeFault("proposal_content_verification_failed", 409)

    def _verify_tree_path(self, client, scm, tree_sha, path, expected_blob):
        parts = path.split("/")
        for index, name in enumerate(parts):
            tree = client.get(scm.route + "/git/trees/" + tree_sha)
            if tree.get("sha") != tree_sha or tree.get("truncated") is not False or type(tree.get("tree")) is not list:
                raise RuntimeFault("proposal_tree_incomplete", 409)
            entries = [item for item in tree["tree"] if item.get("path") == name]
            if len(entries) != 1:
                raise RuntimeFault("proposal_tree_path_changed", 409)
            entry = entries[0]
            if index < len(parts) - 1:
                if entry.get("type") != "tree" or entry.get("mode") != "040000":
                    raise RuntimeFault("proposal_tree_not_regular", 409)
                tree_sha = _sha(entry["sha"])
            elif entry.get("type") != "blob" or entry.get("mode") != "100644":
                raise RuntimeFault("proposal_tree_not_regular", 409)
            elif entry.get("sha") != expected_blob:
                raise RuntimeFault("proposal_blob_identity_changed", 409)

    def _changes(self, client, scm, plan):
        if scm.provider == "github":
            route = scm.route + "/pulls?" + urlencode({"state": "all", "head": scm.profile["path"].split("/")[0] + ":" + plan["source_branch"], "base": plan["target_branch"]})
        else:
            route = scm.route + "/merge_requests?" + urlencode({"scope": "all", "state": "all", "source_branch": plan["source_branch"], "target_branch": plan["target_branch"]})
        return client.pages(route)

    @staticmethod
    def _verify_github_binding(scm, plan, value):
        # A matching branch tip cannot establish which base the PR actually reports.
        number = value.get("number")
        base = value.get("base")
        if (type(number) is not int or number < 1
                or type(base) is not dict or base.get("sha") != plan["base_revision"]
                or value.get("html_url") != f"{scm.profile['instance']}/{scm.profile['path']}/pull/{number}"):
            raise RuntimeFault("proposal_change_identity_changed", 409)

    def _verify_change(self, client, scm, plan, value, commit):
        if scm.provider == "github":
            self._verify_github_binding(scm, plan, value)
        normalized = scm.normalize(value)
        if scm.provider == "github":
            detailed = client.get(scm.route + "/pulls/" + quote(normalized["id"], safe=""))
            self._verify_github_binding(scm, plan, detailed)
            draft = detailed.get("draft") is True
            title, body = detailed.get("title"), detailed.get("body")
            expected_title = plan["title"]
        else:
            detailed = client.get(scm.route + "/merge_requests/" + quote(normalized["id"], safe=""))
            draft = detailed.get("draft") is True
            title, body = detailed.get("title"), detailed.get("description")
            expected_title = "Draft: " + plan["title"]
        detailed_normalized = scm.normalize(detailed)
        if (detailed_normalized["id"] != normalized["id"] or detailed_normalized["url"] != normalized["url"]
                or (scm.provider == "github" and detailed_normalized != normalized)):
            raise RuntimeFault("proposal_change_identity_changed", 409)
        normalized = detailed_normalized
        if (normalized["state"] != "open" or normalized["source"] != plan["source_branch"]
                or normalized["target"] != plan["target_branch"] or normalized["sha"] != commit
                or not draft or title != expected_title or body != plan["body"]):
            raise RuntimeFault("proposal_change_verification_failed", 409)
        return normalized

    def _create_commit(self, client, scm, plan):
        if scm.provider == "gitlab":
            result = client.request("POST", scm.route + "/repository/commits", {
                "branch": plan["source_branch"], "start_sha": plan["base_revision"], "force": False,
                "commit_message": self._message(plan),
                "actions": [{"action": "create", "file_path": item["path"], "encoding": "base64", "content": item["content_base64"]} for item in plan["files"]]})
            return _sha(result["id"]), None
        parent = client.get(scm.route + "/git/commits/" + plan["base_revision"])
        if parent.get("sha") != plan["base_revision"]:
            raise RuntimeFault("proposal_commit_binding_changed", 409)
        base_tree = _sha(parent["tree"]["sha"])
        entries = []
        for item in plan["files"]:
            value = client.request("POST", scm.route + "/git/blobs", {"content": item["content_base64"], "encoding": "base64"})
            blob = git_blob_sha1(base64.b64decode(item["content_base64"], validate=True))
            if value.get("sha") != blob:
                raise RuntimeFault("proposal_blob_identity_changed", 409)
            entries.append({"path": item["path"], "mode": "100644", "type": "blob", "sha": blob})
        tree = client.request("POST", scm.route + "/git/trees", {"base_tree": base_tree, "tree": entries})
        expected_tree = _sha(tree["sha"])
        value = client.request("POST", scm.route + "/git/commits", {
            "message": self._message(plan), "tree": expected_tree, "parents": [plan["base_revision"]]})
        commit = _sha(value["sha"])
        self._github_commit_tree(value, plan, commit, expected_tree)
        ref = client.request("POST", scm.route + "/git/refs", {
            "ref": "refs/heads/" + plan["source_branch"], "sha": commit})
        if self._github_ref(ref, plan["source_branch"]) != commit:
            raise RuntimeFault("proposal_branch_identity_changed", 409)
        return commit, expected_tree

    def apply(self, repository, plan, cancelled=lambda: False, *, origin=None):
        if type(plan) is dict and plan.get("version") == 2: plan = json.loads(canonical_json(plan))
        client = None
        try:
            profile, config = self._validate_plan(repository, plan, origin=origin)
            client = _Client(profile, config, self.transport, cancelled)
            scm = SCM(profile, client)
            scm.check_identity()
            if self._branch_tip(client, scm, plan["target_branch"]) != plan["base_revision"]:
                raise RuntimeFault("proposal_base_revision_changed", 409)
            existing = self._changes(client, scm, plan)
            if len(existing) > 1:
                raise RuntimeFault("proposal_multiple_changes", 409)
            commit = self._branch_tip(client, scm, plan["source_branch"], optional=True)
            reconciled = commit is not None
            expected_tree = None
            if existing and commit is None:
                raise RuntimeFault("proposal_branch_missing", 409)
            if commit is None:
                for item in plan["files"]:
                    if self._content(client, scm, item["path"], plan["base_revision"], maximum_bytes=_plan_limit(plan)) is not None:
                        raise RuntimeFault("candidate_path_already_exists", 409)
                commit, expected_tree = self._create_commit(client, scm, plan)
            self._verify_commit(client, scm, plan, commit, expected_tree)
            if not existing:
                if scm.provider == "github":
                    created = client.request("POST", scm.route + "/pulls", {"head": plan["source_branch"], "base": plan["target_branch"], "title": plan["title"], "body": plan["body"], "draft": True})
                else:
                    created = client.request("POST", scm.route + "/merge_requests", {"source_branch": plan["source_branch"], "target_branch": plan["target_branch"], "title": "Draft: " + plan["title"], "description": plan["body"], "remove_source_branch": False})
            else:
                created = existing[0]
            verified = self._verify_change(client, scm, plan, created, commit)
            if (self._branch_tip(client, scm, plan["target_branch"]) != plan["base_revision"]
                    or self._branch_tip(client, scm, plan["source_branch"], optional=True) != commit):
                raise RuntimeFault("proposal_branch_changed_during_delivery", 409)
            return {"provider": profile["provider"], "repository_id": plan["repository_id"], "plan_digest": plan["plan_digest"],
                    "base_revision": plan["base_revision"], "commit_sha": commit, "source_branch": plan["source_branch"],
                    "target_branch": plan["target_branch"], "change_id": verified["id"], "url": verified["url"],
                    "state": verified["state"], "draft": True, "verified": True, "reconciled": reconciled,
                    "merged": False, "blocking_authorized": False, "baseline_activated": False}
        except JobCancelled:
            if client is not None and client.wrote:
                raise RuntimeFault("proposal_outcome_unknown", 409) from None
            raise
        except Exception as error:
            wrote = client is not None and client.wrote
            if isinstance(error, RuntimeFault):
                code, status = error.code, error.status
            elif isinstance(error, ProviderHTTPError):
                code, status = "provider_http_" + str(error.status), 502
            else:
                code, status = "proposal_provider_verification_failed", 502
            if wrote:
                # The job service records outcome_unknown. Explicit retry may
                # reconcile the deterministic branch and exact existing PR/MR.
                raise RuntimeFault(code, status) from None
            raise MutationNotStarted(code, status) from None
