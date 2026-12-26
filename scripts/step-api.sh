#!/usr/bin/env bash
# Runs a manual API case one request at a time, on the environment of the module's test cycle, and keeps each request and response.
# Usage: bash scripts/step-api.sh <MODULE> <TC-ID> start          a new run of the case (its data values stay the same until the next start)
#        bash scripts/step-api.sh <MODULE> <TC-ID> GET|POST|PUT|PATCH|DELETE </path> [--data '{"email":"{{DATA-001.email}}"}'] [--header "Name: value"]
#                                 [--token <ROLE>] [--save id=data.id] --step <n>     n: the step of the case this belongs to
#        bash scripts/step-api.sh <MODULE> <TC-ID> stop
# {{DATA-001.email}}, {{DATA-001.secret}}, {{TEST_ADMIN_USER}} and saved names ({{id}}) work in the path, the data and the headers.
# --token ADMIN sends TEST_ADMIN_TOKEN. Evidence: reports/manual/<MODULE>/<TC-ID>/run-<n>/ (passwords and tokens masked).
# On production add --asked-by "<name>" to start: only prod-safe or approved cases run there.
[ $# -ge 3 ] || { sed -n 3,10p "$0"; exit 2; }
. "$(dirname "$0")/_step.sh"
case "$1" in
  start) D=$($PY "$LIB" begin "$MOD" "$TC" api) || { echo "$D"; exit 1; }; echo "Started $TC on ${TEST_ENV:-the default environment}. Evidence: $D" ;;
  stop) $PY "$LIB" end "$TC"; echo "Closed $TC" ;;
  *) MSYS_NO_PATHCONV=1 $PY "$LIB" api "$MOD" "$TC" "$@" ;;   # MSYS_NO_PATHCONV: Git Bash on Windows would turn /v1/x into a Windows path
esac
