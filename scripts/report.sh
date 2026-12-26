#!/usr/bin/env bash
# The test reports of a module (stage 6): Manual, Automated and Final, interactive HTML in the Allure style, and the Go / No-go decision.
# Usage: bash scripts/report.sh <MODULE>                     the three reports of the approved cycle (starts the stage): reports/<MODULE>-report.html
#                                                             (final), <MODULE>-manual-report.html, <MODULE>-automated-report.html
#        bash scripts/report.sh manual|automated <MODULE>    one of them from the current cycle, also before it is approved
#        bash scripts/report.sh decide <MODULE> Go|No-go --reason "..." --by <you>  the release decision (a person; Go is refused with an open Blocker)
#        bash scripts/report.sh check <MODULE> [--for-approval]
# Manual and Automated need Allure (setup --install; Node 22.18 or newer).
. "$(dirname "$0")/_py.sh"
case "${1:-}" in decide|check|manual|automated) C="$1"; shift; $PY "$(dirname "$0")/lib/report.py" "$C" "$@";; ""|-*) sed -n 3,7p "$0"; exit 2;; *) $PY "$(dirname "$0")/lib/report.py" build "$@";; esac
