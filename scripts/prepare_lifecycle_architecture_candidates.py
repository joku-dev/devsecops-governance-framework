#!/usr/bin/env python3
"""Prepare diagnostic architecture gate candidates without inferring marker findings."""
import argparse
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.governance_lifecycle.adapter import json_bytes
from lib.governance_lifecycle.architecture_candidates import adapt_architecture
from lib.governance_lifecycle.candidate_output import destination, publish
from prepare_lifecycle_devsecops_candidates import write_candidates


def prepare_ha(run_id, output, **transport):
    """Emit only a new diagnostic package with its producer checks."""
    from lib.governance_lifecycle.architecture_archive import prepare_archive
    from lib.governance_lifecycle.ha_github import collect

    target = destination(output, exclusive=True)
    archive, context, producer = collect(run_id, **transport)
    candidates, checks = prepare_archive(archive, context, evaluated_at=producer["evaluated_at"])
    payload = json_bytes({"profile": "axiom-v2.1-architecture-diagnostic/1",
                          "official_state": False, "enforcement": "report_only",
                          "trust_status": "unverified", "acceptance_status": "not_evaluated",
                          "producer": producer, "checks": checks, "diagnostic": candidates})
    publish(target, payload, exclusive=True)
    return candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--report", type=Path)
    source.add_argument("--ha-github-run", type=int, help="Read one ha-CPsWMS main push via gh (report-only)")
    parser.add_argument("--context", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--evaluated-at")
    args = parser.parse_args()
    if args.ha_github_run is not None:
        if args.context is not None or args.evaluated_at is not None:
            parser.error("GitHub mode derives context and time from the capture")
        result = prepare_ha(args.ha_github_run, args.output)
    else:
        if args.context is None or args.evaluated_at is None:
            parser.error("--report requires --context and --evaluated-at")
        result = write_candidates(args.report, args.context, args.output,
                                  evaluated_at=args.evaluated_at, adapter=adapt_architecture)
    print(f"Prepared {len(result['candidates'])} unverified gate candidates; no marker inference or lifecycle intake.")


if __name__ == "__main__":
    main()
