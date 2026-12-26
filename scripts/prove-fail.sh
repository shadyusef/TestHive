#!/usr/bin/env bash
# Proves each written web, API or mobile test can fail: flips its checks one at a time and expects the test to fail.
# Usage: bash scripts/prove-fail.sh web|api|mobile <module> [--ids TC-X-001,...] [--tag smoke] [--env <name>]
# For every check, a temporary copy of the test repeats that check reversed right after it. The copy must fail there; a copy that
# still passes means the check never runs or cannot fail. A case whose checks all fail gets reports/canfail-<ID>.txt
# (check-automation --for-approval needs it). Your tests are not changed. The copies send the same requests again, so run it
# on a test environment only. It does not show that a test checks the right thing: that stays with the review.
. "$(dirname "$0")/_env.sh"
. "$(dirname "$0")/_py.sh"
no_prod "prove-fail (its copies send the same requests again)"
export TH_BASH="$(cygpath -w "$BASH" 2>/dev/null || echo "$BASH")"  # maestro is started through this shell, as run-mobile.sh does
$PY "$(dirname "$0")/lib/prove.py" "$@"
