#!/usr/bin/env bash
# Puts the approved test cases of a module in Azure Test Plans or Jira (Xray, Zephyr), or writes a file those tools import.
# Usage: bash scripts/publish-cases.sh <MODULE> --to azure|xray|zephyr --preview         what would be sent, and its code; sends nothing
#        bash scripts/publish-cases.sh <MODULE> --to azure|xray|zephyr --publish --preview <code> --approved-by "<name>"    sends that preview
#        bash scripts/publish-cases.sh <MODULE> --to azure|xray|zephyr|csv --export      writes test-cases/export/<MODULE>/<target>-v<n>.csv
#        bash scripts/publish-cases.sh <MODULE> --to azure|xray|zephyr --link <file>     after an import: reads the new IDs from an export of the tool
# Options: --only <TC-ID>[,...]  --overwrite <TC-ID>[,...] (a person chose TestHive's text over a change there)  --again (the first file was never imported)
#          Azure: --area "Project\Area" --assigned-to <user> (both needed in a file) --plan <id> --suite <id>   Zephyr: --folder-id <id>   files: --folder <name>
# Give the preview and the publish the same options. Settings: AZURE_*, JIRA_*, XRAY_*, ZEPHYR_* in .env (templates/env.example).
[ $# -ge 3 ] || { sed -n 3,9p "$0"; exit 2; }
. "$(dirname "$0")/_accounts.sh"
$PY "$(dirname "$0")/lib/publish.py" cases "$@"
