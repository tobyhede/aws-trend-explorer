#!/bin/sh
# Checks the deploy gate's behaviour. Slow: each case runs the full release checks.
#
#   sh hosted/check_gate.sh
#
# Copies of the tracked tree stand in for a preview release and a failing check,
# so no evidence file in this checkout is changed.
set -u
cd "$(dirname "$0")/.."
root=$(pwd)
failures=0

pass() { echo "ok   $1"; }
fail() { echo "FAIL $1"; failures=$((failures + 1)); }

expect() { # expect <0|nonzero> <name> <dir> <gate args...>
  want=$1 name=$2 dir=$3; shift 3
  out=$(cd "$dir" && sh hosted/gate.sh "$@" 2>&1); code=$?
  if [ "$want" = 0 ] && [ "$code" -eq 0 ]; then pass "$name"
  elif [ "$want" != 0 ] && [ "$code" -ne 0 ]; then pass "$name"
  else fail "$name (exit $code)"; echo "$out" | tail -20 | sed 's/^/     /'
  fi
  last_output=$out
}

# The manual publish runs the gate in production mode and does not repeat its checks.
if grep -q '^sh hosted/gate.sh production$' hosted/publish.sh \
  && ! grep -Eq 'verify\.py|check\.mjs|check_site\.py|release\.json' hosted/publish.sh; then
  pass 'publish.sh runs the gate instead of its own checks'
else
  fail 'publish.sh runs the gate instead of its own checks'
fi

# Every wrangler command names an exact version.
if grep -n 'wrangler@' hosted/publish.sh | grep -qv 'wrangler@4\.169\.1 '; then
  fail 'publish.sh pins wrangler@4.169.1'
else
  pass 'publish.sh pins wrangler@4.169.1'
fi

expect 0 'clean tree, production' "$root" production
expect 0 'clean tree, preview' "$root" preview
expect nonzero 'no mode is refused' "$root"
expect nonzero 'an unknown mode is refused' "$root" staging

# A copy of the tracked and new files, without .venv, stands in for a fresh clone.
copy=$(mktemp -d "${TMPDIR:-/tmp}/gate-check.XXXXXX")
trap 'rm -rf "$copy"' EXIT INT TERM
copy_tree() { # copy_tree <dir>: the tracked and new files of this checkout
  set -o pipefail 2>/dev/null || true
  git ls-files -z --cached --others --exclude-standard | tar --null -T - -cf - | tar -xf - -C "$1"
}
if ! copy_tree "$copy" || [ ! -f "$copy/hosted/gate.sh" ]; then
  echo "check_gate: could not copy the tracked tree to $copy" >&2
  exit 1
fi

# venv creation fails (no ensurepip): the gate falls back to uv, or names the fix.
shims=$(mktemp -d "${TMPDIR:-/tmp}/gate-shims.XXXXXX")
trap 'rm -rf "$copy" "$shims"' EXIT INT TERM
mkdir "$shims/nouv" "$shims/withuv"
for d in nouv withuv; do
  for tool in dirname rm; do ln -s "$(command -v "$tool")" "$shims/$d/$tool"; done
  printf '#!/bin/sh\necho "ensurepip is not available" >&2\nexit 1\n' > "$shims/$d/python3"
  chmod +x "$shims/$d/python3"
done
printf '#!/bin/sh\necho "$*" > "%s/uv-called"\nexit 1\n' "$shims" > "$shims/withuv/uv"
chmod +x "$shims/withuv/uv"
venv_case() { # venv_case <shim dir>: run the gate in the copy with only that PATH
  out=$(cd "$copy" && env -u PYTHON PATH="$1" /bin/sh hosted/gate.sh production 2>&1); code=$?
}
venv_case "$shims/nouv"
case "$code:$out" in
  0:*) fail 'no venv and no uv is refused (exit 0)' ;;
  *PYTHON*) pass 'no venv and no uv is refused and names PYTHON' ;;
  *) fail 'no venv and no uv is refused and names PYTHON'; echo "$out" | sed 's/^/     /' ;;
esac
venv_case "$shims/withuv"
if [ "$code" -ne 0 ] && grep -q '^venv' "$shims/uv-called" 2>/dev/null; then
  pass 'a failed venv falls back to uv venv'
else
  fail 'a failed venv falls back to uv venv'; echo "$out" | sed 's/^/     /'
fi
rm -rf "$copy/.venv"

# Fresh clone: no .venv and no PYTHON, so the gate installs requirements.txt itself.
unset PYTHON
expect 0 'fresh copy with no .venv, production' "$copy" production
[ -x "$copy/.venv/bin/python" ] && pass 'the gate created .venv' || fail 'the gate created .venv'
export PYTHON="$copy/.venv/bin/python"

release=product_change/refresh_evidence/release.json
cp "$copy/$release" "$copy/$release.orig"
sed 's/"preview": false/"preview": true/' "$copy/$release.orig" > "$copy/$release"
grep -q '"preview": true' "$copy/$release" || fail 'could not mark the copy as a preview'
expect nonzero 'preview release, production is refused' "$copy" production
case "$last_output" in
  *'marked as a preview'*) pass 'the refusal says why' ;;
  *) fail 'the refusal says why'; echo "$last_output" | sed 's/^/     /' ;;
esac
expect 0 'preview release, preview passes' "$copy" preview

# A release.json without a preview key fails with a clear message, not a traceback.
grep -v '"preview"' "$copy/$release.orig" > "$copy/$release"
expect nonzero 'release.json without preview is refused' "$copy" preview
case "$last_output" in
  *Traceback*|*KeyError*) fail 'the missing preview key is reported clearly'; echo "$last_output" | sed 's/^/     /' ;;
  *'preview'*) pass 'the missing preview key is reported clearly' ;;
  *) fail 'the missing preview key is reported clearly'; echo "$last_output" | sed 's/^/     /' ;;
esac
mv "$copy/$release.orig" "$copy/$release"

# Each check, made to fail on its own, fails the gate in both modes.
for check in product_change/verify.py hosted/check.mjs hosted/check_site.py; do
  cp "$copy/$check" "$copy/$check.orig"
  case "$check" in
    *.py) echo 'raise SystemExit("deliberate failure")' > "$copy/$check" ;;
    *.mjs) echo 'process.exit(1);' > "$copy/$check" ;;
  esac
  expect nonzero "failing $check, production" "$copy" production
  expect nonzero "failing $check, preview" "$copy" preview
  mv "$copy/$check.orig" "$copy/$check"
done

if [ "$failures" -eq 0 ]; then echo 'all gate checks passed'; else echo "$failures gate check(s) failed"; exit 1; fi
