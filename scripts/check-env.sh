#!/usr/bin/env bash
# Checks that an environment is ready for testing: settings, addresses, app, accounts and the data a module's cases need.
# Usage: bash scripts/check-env.sh [<MODULE>] [--env <name>]      Ends with ENV READY, or ENV NOT READY and why. Prints names, never values of secrets.
. "$(dirname "$0")/_env.sh"
. "$(dirname "$0")/_py.sh"
$PY "$(dirname "$0")/lib/data.py" env "$@"
