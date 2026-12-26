#!/usr/bin/env bash
# Sends the open bugs of a module to Azure Boards or Jira with their evidence, or writes a file those tools import.
# Usage: bash scripts/send-bugs.sh <MODULE> --to azure|jira --preview                  what would be sent, and its code; sends nothing
#        bash scripts/send-bugs.sh <MODULE> --to azure|jira --send --preview <code> --approved-by "<name>"    sends that preview
#        bash scripts/send-bugs.sh <MODULE> --to azure|jira --export                   writes reports/export/<MODULE>-bugs-<target>.csv
#        bash scripts/send-bugs.sh <MODULE> --to azure|jira --link <file>              after an import: reads the new keys from an export of the tool
# Options: --only BUG-<MODULE>-<NNN>[,...]  --area "Project\Area" (Azure; needed in a file)  --priority <1-4, or a Jira name>  --type <Jira issue type>
# The link is kept in the External column of reports/bugs.csv; a linked bug is never sent again. Settings: AZURE_*, JIRA_* in .env.
[ $# -ge 3 ] || { sed -n 3,8p "$0"; exit 2; }
. "$(dirname "$0")/_accounts.sh"
$PY "$(dirname "$0")/lib/publish.py" bugs "$@"
