# Sourced by the run scripts: loads the settings of one environment. TEST_ENV or --env on the command line wins over the one in .env.
#   No environment named, or the one .env names itself (TEST_ENV=staging) without a .env.staging: .env holds its settings.
#   Any other environment: .env.<name>. Its addresses, app and TEST_* values must all be in that file: a value .env has and .env.<name>
#   has not stops the run, so a test never reaches one environment with another's settings. Tool settings (BrowserStack, device IDs) are shared.
# Only the addresses and the TEST_* values reach the tests (exported); other keys stay in this shell (run-mobile passes its own).
# --asked-by "<name>": who asked for a run on production (needed there; see scripts/lib/prod.py).
_TE="$TEST_ENV"; _A=()  # --env <name> is the same as TEST_ENV=<name>; it is removed from the script's arguments here
while [ $# -gt 0 ]; do case "$1" in --env) _TE="${2:?environment name}"; shift 2;; --asked-by) TH_ASKED_BY="${2:?name}"; shift 2;; *) _A+=("$1"); shift;; esac; done
set -- "${_A[@]}"
_keys() { tr -d '\r' < "$1" | sed -n 's/^\(export \)\{0,1\}\([A-Za-z_][A-Za-z0-9_]*\)=\(.*\)$/\2 \3/p'; }  # "KEY value" lines
_of_env() { case "$1" in TEST_ENV|TEST_ID_ATTRIBUTE) return 1;; BASE_URL|API_BASE_URL|APP_ID|IOS_APP_ID|APP_FILE|IOS_APP_FILE|TEST_*) return 0;; esac; return 1; }  # belongs to one environment
TEST_ENV=""; PRODUCTION=""
[ -f .env ] && eval "$(tr -d '\r' < .env)"
_OWN="$TEST_ENV"; TEST_ENV="${_TE:-$TEST_ENV}"
case "$TEST_ENV" in *[!A-Za-z0-9._-]*|.*) echo "TEST_ENV may only use letters, digits, . _ - (got: $TEST_ENV)" >&2; exit 1;; esac
if [ -n "$TEST_ENV" ] && [ -f ".env.$TEST_ENV" ]; then
  if [ -f .env ]; then
    _HAS=" $(_keys ".env.$TEST_ENV" | cut -d' ' -f1 | tr '\n' ' ')"; _MISS=""
    while read -r _k _v; do _of_env "$_k" && [ -n "$_v" ] && [ "$_v" != change-me ] && case "$_HAS" in *" $_k "*) ;; *) _MISS="$_MISS $_k";; esac; done < <(_keys .env)
    [ -z "$_MISS" ] || { echo "STOPPED: .env.$TEST_ENV does not have:$_MISS. A person adds each one there (empty, KEY=, when $TEST_ENV has none): values of another environment are never used." >&2; exit 2; }
  fi
  PRODUCTION=""; eval "$(tr -d '\r' < ".env.$TEST_ENV")"; TEST_ENV="${_TE:-$_OWN}"
elif [ -n "$TEST_ENV" ] && [ -f .env ] && [ "$TEST_ENV" != "$_OWN" ]; then
  echo "STOPPED: there is no .env.$TEST_ENV. A person creates it from templates/env.example with the settings of $TEST_ENV." >&2; exit 2
fi
[ "$TEST_USER_PASSWORD" = change-me ] && TEST_USER_PASSWORD=""  # the template's placeholder
# Production: by its name, by PRODUCTION=yes in its file, or because it has the address of a production file.
TH_PROD=""
_prod_name() { case "$(printf %s "$1" | tr '[:upper:]' '[:lower:]')" in prod|prod[-_.]*|production|production[-_.]*|live|live[-_.]*|prd) return 0;; esac; return 1; }
{ _prod_name "$TEST_ENV" || case "$PRODUCTION" in yes|true|1) true;; *) false;; esac; } && TH_PROD=1
for _f in .env.*; do
  [ -z "$TH_PROD" ] && [ -f "$_f" ] && _prod_name "${_f#.env.}" || continue
  while read -r _k _v; do _v="${_v#[\"\']}"; _v="${_v%[\"\']}"; case "$_k" in BASE_URL|API_BASE_URL) [ -n "$_v" ] && [ "${_v%/}" = "$(eval "printf %s \"\${$_k%/}\"")" ] && TH_PROD=1;; esac; done < <(_keys "$_f")
done
export TH_PROD TH_ASKED_BY
for _k in BASE_URL API_BASE_URL APP_ID IOS_APP_ID $(compgen -v TEST_); do export "$_k"; done
# prod_cases <kind> <module> <tag> <ids>: on production, sets IDS to the only cases that may run there and clears TAG; stops when none may.
prod_cases() {
  [ -n "$TH_PROD" ] || return 0
  . "$(dirname "$0")/_py.sh"
  IDS=$($PY "$(dirname "$0")/lib/prod.py" cases "$@") || exit 2
  TAG=""; echo "PRODUCTION ($TEST_ENV), asked for by $TH_ASKED_BY: only $IDS" >&2
}
no_prod() { [ -z "$TH_PROD" ] || { echo "STOPPED: $1 never runs on production ($TEST_ENV)." >&2; exit 2; }; }
