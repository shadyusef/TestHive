#!/usr/bin/env bash
# Lets named cases that create or change data run on production for one day (a person decides, case by case).
# Usage: bash scripts/prod-approve.sh <MODULE> <TC-ID>[,...] --env <name> --by <you> --reason "test account, cleaned up by ..."
# Cases tagged prod-safe in the approved design need no approval. The approvals and every production run are in execution/production.csv.
. "$(dirname "$0")/_py.sh"
$PY "$(dirname "$0")/lib/prod.py" approve "$@"
