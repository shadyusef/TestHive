#!/usr/bin/env bash
# Results of cases run by hand: an agent proposes them with evidence, a person confirms each one; only then they count in the cycle.
# Usage: bash scripts/manual-result.sh todo <MODULE>        the manual cases still to run, in order
#        bash scripts/manual-result.sh propose <MODULE> <TC-ID> Passed|Failed|Blocked|"Left to a person" --version "..." --actual "what was seen" [--step <n>] [--inconsistent | --once "why"] [--note "..."]
#        bash scripts/manual-result.sh list <MODULE>        the proposed results that wait for a person
#        bash scripts/manual-result.sh confirm <MODULE> <TC-ID>[,...] --by <you> [--bug BUG-<MODULE>-<NNN>] [--result Passed|Failed|Blocked --note "why it differs"]
#        bash scripts/manual-result.sh reject <MODULE> <TC-ID> --by <you> --note "what to run again"
#        bash scripts/manual-result.sh observe <MODULE> "what was noticed" [--case <TC-ID>] [--evidence <file>]
. "$(dirname "$0")/_py.sh"
case "${1:-}" in todo|propose|list|confirm|reject|observe) $PY "$(dirname "$0")/lib/manual.py" "$@";; *) sed -n 3,8p "$0"; exit 2;; esac
