#!/usr/bin/env python3
"""Prepare diagnostic control candidates, never accepted lifecycle observations."""
import argparse
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.governance_lifecycle.adapter import json_bytes, strict_json
from lib.governance_lifecycle.candidate_output import destination, publish
from lib.governance_lifecycle.devsecops_candidates import adapt_devsecops


def write_candidates(report, context, output, *, evaluated_at, adapter=adapt_devsecops):
    report, context, output = Path(report), Path(context), Path(output)
    inputs = (report, context)
    target = destination(output, inputs=inputs)
    result = adapter(report.read_bytes(), strict_json(context.read_bytes()), evaluated_at=evaluated_at)
    publish(target, json_bytes(result), inputs=inputs)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--context", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--evaluated-at", required=True)
    args = parser.parse_args()
    result = write_candidates(args.report, args.context, args.output, evaluated_at=args.evaluated_at)
    print(f"Prepared {len(result['candidates'])} unverified control candidates; no lifecycle intake or state change.")


if __name__ == "__main__":
    main()
