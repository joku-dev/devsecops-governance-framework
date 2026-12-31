#!/usr/bin/env python3
"""Read-only local feedback. No Actions outputs, test execution or gate credit."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess

if __package__:
    from .axiom_test_plan import SHA, DIGEST, EXPLANATORY, selection
else:
    from axiom_test_plan import SHA, DIGEST, EXPLANATORY, selection

READER = "scripts/lib/axiom_runtime/scm_reviews.py"
REGRESSION = "tests/axiom_runtime/test_axiom_runtime_scm_reviews.py"
SCM_CONTEXT = (READER, REGRESSION, "scripts/lib/axiom_runtime/providers.py",
               "scripts/lib/portable_intake/assurance.py", "scripts/lib/portable_intake/operations.py",
               "scripts/lib/axiom_runtime/contracts.py", "scripts/axiom_runtime.py", "tests/test_provider_assurance.py")
SCM_CHECK = "python3 -m unittest discover -s tests/axiom_runtime -p test_axiom_runtime_scm_reviews.py"
MANDATORY = ("./scripts/bootstrap_validation_env.sh", "./scripts/validate_all.sh",
             "revision-bound review and impact checks", "all applicable PR and protected branch checks",
             "full qualification and exact artifact admission for release")


def changes(root, start, end):
    """Only immutable commit or tree IDs. Use the same no-renames policy as CI."""
    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=root,
                                       stderr=subprocess.DEVNULL)
    try:
        for oid in (start, end):
            if not SHA.fullmatch(oid) or git("cat-file", "-t", oid).strip() not in (b"commit", b"tree"):
                return [], "unresolved_revision"
        raw = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--raw",
                  "--no-abbrev", "--ignore-submodules=none", "-z", start, end, "--")
        if not raw:
            return [], "empty_diff"
        fields = raw.decode("utf-8").split("\0")
        if fields.pop() or len(fields) % 2:
            return [], "incomplete_diff"
        rows = []
        for meta, path in zip(fields[::2], fields[1::2]):
            old, new, _, _, status = meta.split()
            if not path or not old.startswith(":"):
                return [], "incomplete_diff"
            rows.append((status, path, old[1:], new))
        return rows, None
    except (OSError, ValueError, subprocess.CalledProcessError):
        return [], "unavailable_diff"


def describe(rows, error=None):
    reasons = {error} if error else set()
    if not rows:
        reasons.add("no_changes_available")
    checks, context, paths = set(), set(), []
    for status, path, old, new in rows:
        why = selection([(status, path)])["reasons"]
        paths.append(dict(status=status, path=path, old_mode=old, mode=new, reasons=why))
        if (status, old, new) not in {("A", "000000", "100644"), ("M", "100644", "100644")}:
            reasons.add("deletion_rename_or_mode")
        elif path in (READER, REGRESSION):
            context.update(SCM_CONTEXT)
            checks.update([SCM_CHECK, "python3 -m unittest discover -s tests -p test_provider_assurance.py"])
        elif path.startswith(EXPLANATORY) and path.endswith(".md"):
            checks.add("git diff --check <start> <target> --")
        elif path == "apps/control-center/src/App.tsx":
            context.update([path, "apps/control-center/package.json", "apps/control-center/package-lock.json"])
            checks.add("npm --prefix apps/control-center test")
        else:
            reasons.update(why)
            reasons.add("dependency_scope_unresolved")
    ordinary = selection([(s, p) for s, p, _, _ in rows])
    return dict(paths=paths, dependencies=sorted(context), reasons=ordinary["reasons"],
                fallback=sorted(reasons), feedback=sorted(checks) if not reasons else list(MANDATORY),
                shadow=selection([], full=True) if reasons else ordinary, current_selector=ordinary)


def bound(root, target, path):
    try:
        # A local path alone does not establish that the dependency exists on the target.
        entry = subprocess.check_output(
            ["git", "--no-replace-objects", "ls-tree", "-z", target, "--", path],
            cwd=root, stderr=subprocess.DEVNULL)
        file = root / path
        if file.is_symlink() or not file.is_file():
            return False
        mode = b"100755" if file.stat().st_mode & stat.S_IXUSR else b"100644"
        if not entry.startswith(mode + b" blob "):
            return False
        return entry.split()[2] == subprocess.check_output(
            ["git", "hash-object", "--no-filters", "--", path], cwd=root, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return False


def preview(root, start, target, pr_base):
    local = describe(*changes(root, start, target))
    cumulative = describe(*changes(root, pr_base, target))
    missing = [p for p in local["dependencies"] if not bound(root, target, p)]
    if missing:
        local.update(fallback=sorted(set(local["fallback"]) | {"missing_local_dependency"}),
                     feedback=list(MANDATORY), shadow=selection([], full=True))
    return dict(mode="local_preview_only", start=start, target=target, pr_base=pr_base,
                slice=local, cumulative=cumulative, mandatory=MANDATORY,
                qualification=selection([], full=True), gate_credit=False)


def reference(record, expected, *, impact, fresh_required=True):
    """Review aid for sharing one existing local log. Never a PASS or a cache."""
    decision = dict(action="recheck", impact=impact, original=record, gate_credit=False)
    keys = {"revision", "tree", "files_modes", "dependencies", "install", "tools",
            "platform", "configuration", "preconditions", "test_inputs", "argv", "scope",
            "kind", "required_checks"}
    if not isinstance(record, dict):
        return decision
    identity = record.get("identity")
    if (fresh_required is not False or not isinstance(impact, str) or not impact.strip()
            or not isinstance(identity, dict) or set(identity) != keys or identity != expected
            or identity["kind"] != "local_validation" or not all(identity.values())
            or not isinstance(identity["scope"], str) or not identity["scope"].strip()
            or not all(isinstance(identity[k], str) and SHA.fullmatch(identity[k]) for k in ("revision", "tree"))
            or not all(isinstance(identity[k], str) and DIGEST.fullmatch(identity[k])
                       for k in ("files_modes", "dependencies", "install", "test_inputs", "configuration",
                                 "preconditions", "tools", "platform"))
            or any(not isinstance(identity[k], list) or not all(isinstance(v, str) and v.strip() for v in identity[k])
                   for k in ("argv", "required_checks"))
            or type(record.get("exit")) is not int or record["exit"] != 0
            or type(record.get("tests")) is not int or record["tests"] < 1
            or type(record.get("skips")) is not int or record["skips"] != 0
            or not record.get("at") or not record.get("log")):
        return decision
    try:
        when = datetime.fromisoformat(record["at"])
        if when.tzinfo is None or when > datetime.now(timezone.utc):
            return decision
        log = Path(record["log"])
        info = log.lstat()
        if not log.is_absolute() or not stat.S_ISREG(info.st_mode) or not info.st_size:
            return decision
        raw = log.read_bytes()
        footer = re.search(rb"^Ran ([0-9]+) tests? in [0-9.]+s\s+OK\s*\Z", raw, re.MULTILINE)
        if (footer and int(footer[1]) == record["tests"] and len(re.findall(rb"^Ran ", raw, re.MULTILINE)) == 1
                and not re.search(rb"^(?:FAILED|FAIL:|ERROR:)", raw, re.MULTILINE)
                and hashlib.sha256(raw).hexdigest() == record.get("sha256")):
            decision["action"] = "reference_original_only"
    except (ValueError, TypeError, OSError):
        pass
    return decision


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("start", "target", "pr-base"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    print(json.dumps(preview(Path.cwd(), args.start, args.target, args.pr_base), sort_keys=True, indent=2))
