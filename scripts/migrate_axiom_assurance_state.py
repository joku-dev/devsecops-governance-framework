#!/usr/bin/env python3
"""Explicit offline native schema-2→3 migration; no startup repair or admission."""
import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/control-center-api'))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--subject', required=True)
    args = parser.parse_args(argv)
    from lib.axiom_runtime.bootstrap import load_config
    from lib.axiom_runtime.assurance_proofs import migrate_state
    from lib.axiom_runtime.contracts import RuntimeFault
    try:
        result = migrate_state(load_config(args.config), subject=args.subject)
    except RuntimeFault as error:
        print(json.dumps({'operation': 'explicit_assurance_state_migration', 'error': error.code}), file=sys.stderr)
        return 2
    print(json.dumps(result)); return 0


if __name__ == '__main__':
    raise SystemExit(main())
