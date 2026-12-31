#!/usr/bin/env python3
"""Offline review of supplied lifecycle evidence. No network, publication or authorization."""
import argparse
import base64
import os
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import stat
import subprocess
import zipfile

from jsonschema.exceptions import ValidationError

from lib.governance_lifecycle.adapter import json_bytes, strict_json
from lib.governance_lifecycle.candidate_output import destination, publish
from lib.governance_lifecycle.contracts import ROOT, require
from lib.governance_lifecycle.review import advance, load_profile, preflight, prepare, review

MAX_BYTES = 128 * 1024 * 1024


def _read(path, limit):
    require(not path.is_symlink() and stat.S_ISREG(path.stat().st_mode), "Regular input required")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_size <= limit, "Review input exceeds size limit")
        raw = stream.read(limit + 1)
    require(len(raw) <= limit, "Review input exceeds size limit")
    return raw


def read_input(path, digest=None):
    raw = _read(path, MAX_BYTES)
    if digest is not None:
        require(hashlib.sha256(raw).hexdigest() == digest, "History digest differs")
    return strict_json(raw)


def read_capture(path, profile):
    """Snapshot a preflight directory once, or read the encoded capture of a supplied receipt."""
    if not path.is_dir():
        return read_input(path)
    require(not path.is_symlink(), "Invalid capture directory")
    remaining = profile.admission.MAX_CAPTURE_BYTES
    encoded = {}
    for count, item in enumerate(path.rglob("*"), 1):
        require(count <= 256 and not item.is_symlink(), "Invalid capture entry")
        if item.is_dir():
            continue
        data = _read(item, remaining)
        remaining -= len(data)
        encoded[item.relative_to(path).as_posix()] = base64.b64encode(data).decode("ascii")
    return encoded


def execute(args):
    profile = load_profile(args.profile)
    result = {"profile": profile.name, "operation": args.operation, "official_state": False,
              "live_activation_approved": False, "enforcement": "report_only",
              "provider_authenticated": False, "consent_granted": False, "action_executed": False}
    if args.operation == "preflight":
        capture = preflight(profile, read_capture(args.capture, profile))
        return {**result, "source": capture["source"], "criterion": capture["criterion"],
                "repository_id": capture["repository_id"]}
    history = None
    if args.history is not None:
        require(bool(args.history_sha256), "Expected history digest required")
        history = read_input(args.history, args.history_sha256)
    else:
        require(args.operation == "observe" and args.initial and args.history_sha256 is None,
                "Missing history")
    if args.operation == "refresh":
        return {**result, "projection": review(profile, history)}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if args.operation == "prepare":
        request = prepare(profile, history, read_input(args.body), args.discussion_number, at=now)
        return {**result, "draft_request": request}

    observation = args.operation == "observe"
    path = args.capture if observation else args.snapshot
    inputs = [p for p in (args.history, path) if p is not None]
    target = destination(args.output, inputs=inputs, exclusive=True)
    require(not target.is_relative_to(ROOT), "Use a private destination outside the repository")
    if observation and path.is_dir():
        require(not target.is_relative_to(path.resolve()), "Output must be separate from capture")
    value = read_capture(path, profile) if observation else read_input(path)
    require(type(value) is dict, "Capture or snapshot object required")
    candidate, outcome = advance(profile, history, at=now, **({"capture": value} if observation
                                                             else {"snapshot": value}))
    projection = review(profile, candidate)
    raw = json_bytes(candidate)
    require(len(raw) <= MAX_BYTES, "Candidate exceeds review input limit")
    publish(target, raw, inputs=inputs, exclusive=True)
    return {**result, "outcome": outcome, "projection": projection,
            "history_sha256": hashlib.sha256(raw).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--profile", choices=("grs-002", "operation-readiness"), required=True)
    commands = parser.add_subparsers(dest="operation", required=True)
    for name in ("preflight", "observe", "action", "prepare", "refresh"):
        command = commands.add_parser(name, allow_abbrev=False)
        if name != "preflight":
            source = command.add_mutually_exclusive_group(required=True)
            source.add_argument("--history", type=Path)
            if name == "observe":
                source.add_argument("--initial", action="store_true")
            command.add_argument("--history-sha256", required=name != "observe")
        if name in ("preflight", "observe"):
            command.add_argument("--capture", type=Path, required=True)
        if name == "action":
            command.add_argument("--snapshot", type=Path, required=True)
        if name in ("observe", "action"):
            command.add_argument("--output", type=Path, required=True)
        if name == "prepare":
            command.add_argument("--body", type=Path, required=True)
            command.add_argument("--discussion-number", type=int, required=True)
    args = parser.parse_args()
    try:
        result = execute(args)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError, ValidationError,
            zipfile.BadZipFile, subprocess.SubprocessError, RecursionError, OverflowError) as error:
        # A schema or provider exception can embed a statement or the entire input.
        parser.exit(1, f"Lifecycle {args.operation} refused ({type(error).__name__}). "
                       "Check the profile, evidence, history, prerequisites and destination.\n")
    print(json_bytes(result).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
