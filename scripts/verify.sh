#!/usr/bin/env bash
# The only entry point for verification. Non-zero on any failure.
#   bash scripts/verify.sh          everything that is fast (seconds)
#   bash scripts/verify.sh --all    also build the site (needs mdbook)
#
# The selftest runs first: a checker that has quietly stopped being able to fail
# reports success for every step after it.

set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

FAIL=0
FAILED_STEPS=""

run() {
  local name="$1"; shift
  echo
  echo "== ${name} =="
  if "$@"; then
    return 0
  fi
  echo "[FAIL] ${name}"
  FAIL=1
  FAILED_STEPS="${FAILED_STEPS}${name}; "
}

run "gate selftest"     env -u PYTHONPATH python3 scripts/gate.py --selftest
run "book gate"         env -u PYTHONPATH python3 scripts/gate.py --quiet
run "spec set links"    env -u PYTHONPATH python3 scripts/verify-docset.py .
run "base contracts"    env -u PYTHONPATH python3 -m rcf.selftest
run "framework tests"   env -u PYTHONPATH python3 -m unittest discover -s rcf/tests -t . -q
run "review surface"    env -u PYTHONPATH python3 -m unittest discover -s review/tests -t . -q
run "admission surface" env -u PYTHONPATH python3 -m unittest discover -s admission/tests -t . -q
run "in-flight surface" env -u PYTHONPATH python3 -m unittest discover -s online/tests -t . -q
run "attack surface"    env -u PYTHONPATH python3 -m unittest discover -s attack/tests -t . -q
run "drift"             env -u PYTHONPATH python3 -m unittest discover -s drift/tests -t . -q
run "delivery report"   env -u PYTHONPATH python3 scripts/report.py --check

if [ "${1:-}" = "--all" ]; then
  MDBOOK="$(command -v mdbook || true)"
  if [ -z "${MDBOOK}" ]; then
    MDBOOK="$(ls /nix/store/*-mdbook-0.5*/bin/mdbook 2>/dev/null | head -1)"
  fi
  if [ -n "${MDBOOK}" ] && [ -x "${MDBOOK}" ]; then
    run "mdbook build" "${MDBOOK}" build
  else
    echo
    echo "== mdbook build =="
    echo "[SKIP] mdbook not found — the site build was NOT verified by this run"
  fi
fi

echo
if [ "${FAIL}" -ne 0 ]; then
  echo "gate FAILED: ${FAILED_STEPS}"
  exit 1
fi
echo "all checks passed"
