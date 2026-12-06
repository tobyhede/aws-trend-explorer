#!/bin/sh
# The deploy gate. Every publish runs it before anything is uploaded, by hand or from Workers Builds.
#
#   sh hosted/gate.sh production   # refuses a release marked as a preview
#   sh hosted/gate.sh preview      # allows one, so branch previews still build
#
# Then runs the release check, the counting check and the upload-set check, and exits non-zero if any fails.
# Python: $PYTHON if set, else .venv/bin/python. If .venv is missing it creates one (python3 -m venv, else uv venv)
# and installs requirements.txt; if .venv lacks duckdb it installs requirements.txt into it.
# A release.json with no "preview" key is refused in production mode and treated as a preview in preview mode.
set -eu
cd "$(dirname "$0")/.."

mode=${1:-}
case "$mode" in
  production|preview) ;;
  *) echo 'usage: sh hosted/gate.sh production|preview' >&2; exit 2 ;;
esac

if [ -z "${PYTHON:-}" ]; then
  # Trust .venv only when it has the dependencies: a venv whose install never finished is repaired.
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
    if ! .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt; then
      rm -rf .venv
      echo 'gate: installing requirements.txt failed; removed the new .venv.' >&2
      echo 'gate: rerun when the package index is reachable, or set PYTHON to a Python 3 that has duckdb installed.' >&2
      exit 1
    fi
  elif ! .venv/bin/python -c 'import duckdb' 2>/dev/null; then
    echo 'gate: .venv has no duckdb; installing requirements.txt'
    if ! .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt; then
      echo 'gate: installing requirements.txt into .venv failed.' >&2
      echo 'gate: delete .venv and rerun, or set PYTHON to a Python 3 that has duckdb installed.' >&2
      exit 1
    fi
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
mode = sys.argv[1]
if 'preview' not in release and mode == 'production':
    raise SystemExit('gate: product_change/refresh_evidence/release.json has no "preview" key. '
                     'Set "preview": true or false before a production deploy.')
if release.get('preview', True) and mode == 'production':
    raise SystemExit('gate: this release is marked as a preview. Build from the final source snapshot '
                     'before a production deploy, or run the gate in preview mode for a branch preview.')
PYCODE

"$PYTHON" product_change/verify.py
node hosted/check.mjs
"$PYTHON" hosted/check_site.py
echo "gate: $mode checks passed"
