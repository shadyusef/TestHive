#!/usr/bin/env bash
# Runs a manual web case one action at a time in a real browser, on the environment of the module's test cycle, with a screenshot of each.
# Usage: bash scripts/step-web.sh <MODULE> <TC-ID> start [--mobile | --viewport 1280x900] [--lang ar]    a new run in a clean browser
#        bash scripts/step-web.sh <MODULE> <TC-ID> <action> [--step <n>]        n: the step of the case this belongs to
#   open </path>                look                         what is on the page: text, fields, buttons and how to name them
#   click <target>              fill <target> <value>        value: text, DATA-002.mobile, DATA-001.secret, TEST_ADMIN_USER
#   select <target> <option>    check|uncheck <target>       press <key>
#   upload <target> <file>      read <target>                wait <target> [seconds]
#   snap                        back | reload                viewport 390x844
#   offline | online            dialog accept|dismiss        what to do with the next browser question (default: dismiss)
#        bash scripts/step-web.sh <MODULE> <TC-ID> stop
# Target: testid=submit, label=Mobile, role=button:Sign up, text=Welcome, placeholder=..., css=...; add #2 for the second match.
# Evidence: reports/manual/<MODULE>/<TC-ID>/run-<n>/. On production add --asked-by "<name>" to start. Needs: setup --install --web
[ $# -ge 3 ] || { sed -n 3,14p "$0"; exit 2; }
if [ "$3" = start ]; then
  . "$(dirname "$0")/_step.sh"; shift
  [ -d web/node_modules/@playwright/test ] || { echo "Web tools missing. Run: ${TH_CMD:-bash scripts/hive.sh} setup --install --web"; exit 1; }
  [ -n "$BASE_URL" ] || { echo "BASE_URL is not set in this environment"; exit 1; }
  D=$($PY "$LIB" begin "$MOD" "$TC" web) || { echo "$D"; exit 1; }
  node web/step.mjs start "$D" "$@" || { $PY "$LIB" end "$TC"; exit 1; }
else  # the open browser already has the environment's settings
  TC="$2"; shift 2
  MSYS_NO_PATHCONV=1 node web/step.mjs send "$TC" "$@"; RC=$?
  [ "$1" != stop ] || rm -f "reports/manual/.run-${TC//[!A-Z0-9-]/}.json"
  exit $RC
fi
