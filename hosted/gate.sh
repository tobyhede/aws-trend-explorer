#!/bin/sh
# The deploy gate. Every publish runs it before anything is uploaded, by hand or from Workers Builds.
#
#   sh hosted/gate.sh production   # refuses a release marked as a preview
#   sh hosted/gate.sh preview      # allows one, so branch previews still build
#
# Then runs the release check, the counting check and the upload-set check, and exits non-zero if any fails.
# Python: $PYTHON if set, else .venv/bin/python; if neither exists, it creates .venv (python3 -m venv, else uv venv)
# and installs requirements.txt.
set -eu
cd "$(dirname "$0")/.."

mode=${1:-}
case "$mode" in
  production|preview) ;;
  *) echo 'usage: sh hosted/gate.sh production|preview' >&2; exit 2 ;;
esac

if [ -z "${PYTHON:-}" ]; then
  if [ ! -x .venv/bin/python ]; then
    echo 'gate: creating .venv and installing requirements.txt'
    if ! python3 -m venv .venv; then
      rm -rf .venv
      if command -v uv >/dev/null 2>&1; then
        echo 'gate: python3 -m venv failed; creating .venv with uv venv'
        uv venv --seed .venv
      else
        echo 'gate: python3 -m venv failed (is ensurepip missing?) and uv is not on PATH.' >&2
        echo 'gate: set PYTHON to a Python 3 that has duckdb installed, or install uv.' >&2
        exit 1
      fi
    fi
    .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
  fi
  PYTHON=$(pwd)/.venv/bin/python
fi
export PYTHON
export PYTHONDONTWRITEBYTECODE=1

"$PYTHON" - "$mode" <<'PYCODE'
import json
import sys
from pathlib import Path

release = json.loads(Path('product_change/refresh_evidence/release.json').read_text())
if 'preview' not in release:
    raise SystemExit('gate: product_change/refresh_evidence/release.json has no "preview" key. '
                     'Set "preview": true or false before deploying.')
if release['preview'] and sys.argv[1] == 'production':
    raise SystemExit('gate: this release is marked as a preview. Build from the final source snapshot '
                     'before a production deploy, or run the gate in preview mode for a branch preview.')
PYCODE

"$PYTHON" product_change/verify.py
node hosted/check.mjs
"$PYTHON" hosted/check_site.py
echo "gate: $mode checks passed"
