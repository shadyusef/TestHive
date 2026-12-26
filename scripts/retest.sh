#!/usr/bin/env bash
# Retests the failures of the current test cycle: failed tests, and tests of bugs marked fixed (bug.sh status ... Fixed, or cycle.sh fixed).
# Usage: bash scripts/retest.sh web|api|mobile <MODULE> [--target <name>] [--env <name>]
. "$(dirname "$0")/_py.sh"
K="${1:?web|api|mobile}"; MOD="${2:?module}"
case "$K" in web|api|mobile) ;; *) echo "retest.sh: web, api or mobile"; exit 2;; esac
IDS=$($PY "$(dirname "$0")/lib/execute.py" retest "$K" "$MOD") || { echo "$IDS"; exit 1; }
[ -n "$IDS" ] || { echo "RETEST $MOD $K: nothing to retest"; exit 0; }
echo "RETEST $MOD $K: $IDS"
bash "$(dirname "$0")/run-$K.sh" "$MOD" --ids "$IDS" "${@:3}"
