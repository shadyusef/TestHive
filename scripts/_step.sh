# Sourced by the step scripts (step-web, step-api, step-android): loads the environment of the module's current test cycle.
# The --env of a step script must be that same environment; --asked-by names who asked for a run on production.
. "$(dirname "$0")/_py.sh"
LIB="$(dirname "$0")/lib/manual.py"
MOD="$(printf %s "$1" | tr '[:lower:]' '[:upper:]')"; TC="$2"
case "$MOD" in ""|*[!A-Z0-9]*) echo "Module code: letters and digits only" >&2; exit 2;; esac
case "$TC" in TC-*) case "$TC" in *[!A-Z0-9-]*) echo "Not a case ID: $TC" >&2; exit 2;; esac;; *) echo "The second argument is the case ID (TC-...)" >&2; exit 2;; esac
_CYCLE_ENV=$($PY "$LIB" env "$MOD") || { echo "$_CYCLE_ENV" >&2; exit 2; }
TEST_ENV="$_CYCLE_ENV"
. "$(dirname "$0")/_env.sh"
[ "$_TE" = "$_CYCLE_ENV" ] || { echo "STOPPED: the current cycle of $MOD runs on ${_CYCLE_ENV:-the default .env}, not on $_TE. Start a cycle for $_TE first (a person does this)." >&2; exit 2; }
shift 2
