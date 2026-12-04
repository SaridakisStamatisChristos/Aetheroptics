#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"
"$PYTHON" -c 'import sys; assert sys.version_info[:2] in ((3,11),(3,12)), "Python 3.11 or 3.12 required"'
"$PYTHON" -m venv .venv
args=()
if [[ "${1:-}" == "--offline" ]]; then
  args+=(--no-index --find-links "${2:-wheelhouse}" --no-build-isolation)
fi
.venv/bin/python -m pip install "${args[@]}" '.[gui]'
.venv/bin/python -m aetheroptics doctor --json
