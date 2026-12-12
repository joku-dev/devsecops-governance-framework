#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_PYTHON="${AXIOM_RUNTIME_PYTHON:-python3.13}"
RUNTIME_VENV="${AXIOM_RUNTIME_VENV:-$ROOT/.venv-axiom-runtime}"
if [[ ! -x "$RUNTIME_VENV/bin/python" ]]; then
  "$RUNTIME_PYTHON" -m venv "$RUNTIME_VENV"
fi
"$RUNTIME_VENV/bin/python" -m pip install --require-hashes -r "$ROOT/services/control-center-api/requirements-runtime.lock"
cd "$ROOT"
export PYTHONPATH="$ROOT/scripts:$ROOT/services/control-center-api${PYTHONPATH:+:$PYTHONPATH}"
"$RUNTIME_VENV/bin/python" -m unittest discover -s tests/axiom_runtime
"$RUNTIME_VENV/bin/python" -m unittest discover -s services/control-center-api/tests
