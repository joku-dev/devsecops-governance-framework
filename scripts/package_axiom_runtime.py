#!/usr/bin/env python3
"""Build, verify and safely install a signed AXIOM runtime release."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

# Verification must not introduce unsigned __pycache__ members into a release.
sys.dont_write_bytecode = True

from lib.axiom_runtime.crypto import CryptographySigner
from lib.axiom_runtime.packaging import build_package, extract_package, load_trust_registry, verify_installed, verify_package


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("build", "verify", "extract", "verify-installed"):
        command = commands.add_parser(name)
        command.add_argument("--trust-registry", required=True, help="Absolute operator-owned registry; never read from the archive")
        if name != "verify-installed":
            command.add_argument("--archive", required=True)
        if name == "build":
            command.add_argument("--source-root", default=str(Path(__file__).resolve().parents[1]))
            command.add_argument("--key-id", required=True)
            command.add_argument("--private-key", required=True)
            command.add_argument("--include", action="append", default=[])
            command.add_argument("--web-dist")
        if name in ("extract", "verify-installed"):
            command.add_argument("--destination", required=True)
        if name == "verify-installed":
            command.add_argument("--release-id")
    review = commands.add_parser("document-review", help="Print a redacted projection from a verified installation")
    review.add_argument("--trust-registry", required=True, type=Path)
    review.add_argument("--destination", required=True, type=Path)
    review.add_argument("--release-id", required=True)
    review.add_argument("--report", type=Path)
    review.add_argument("--manifest", type=Path)
    review.add_argument("--decision", type=Path, action="append")
    review.add_argument("--comparison-count", type=int)
    args = parser.parse_args(argv)
    if args.action == "document-review":
        from lib.axiom_runtime.document_review import project_installed
        try:
            result = project_installed(args.destination, args.trust_registry, args.release_id,
                                       report=args.report, manifest=args.manifest,
                                       decisions=args.decision, comparison_count=args.comparison_count)
        except Exception:
            # Schema and parsing diagnostics can contain private review material.
            print("AXIOM document review refused.", file=sys.stderr)
            return 2
        print(json.dumps(result, sort_keys=True))
        return 0
    registry = load_trust_registry(args.trust_registry)
    if args.action == "build":
        result = build_package(args.source_root, args.archive, signer=CryptographySigner(registry),
            key_id=args.key_id, private_key_path=args.private_key, includes=args.include, web_dist=args.web_dist)
    elif args.action == "verify":
        result = verify_package(args.archive, registry)
    elif args.action == "extract":
        result = extract_package(args.archive, args.destination, registry)
    else:
        result = verify_installed(args.destination, registry, expected_release_id=args.release_id)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError):
        print("AXIOM package verification/build failed; no activation was performed.", file=sys.stderr)
        raise SystemExit(2)
