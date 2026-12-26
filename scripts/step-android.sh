#!/usr/bin/env bash
# Runs a manual Android case one action at a time on the connected phone or emulator, on the environment of the module's test cycle.
# Usage: bash scripts/step-android.sh <MODULE> <TC-ID> start [<package>]     a new run: clears the app's data and starts it (default: APP_ID)
#        bash scripts/step-android.sh <MODULE> <TC-ID> <action> [--step <n>]     n: the step of the case this belongs to
#   snap <name>                 screenshot and what is on the screen (the evidence; tap finds its target on the last one)
#   tap <id|text>               type <value>       text, DATA-002.mobile, DATA-001.secret, TEST_ADMIN_USER (ASCII only)
#   back                        scroll [up|down]   open [<package>]     starts the app without clearing its data
#   install <file.apk>          installs over the current app and keeps its data (update cases)
#        bash scripts/step-android.sh <MODULE> <TC-ID> stop
# Evidence: reports/manual/<MODULE>/<TC-ID>/run-<n>/. On production add --asked-by "<name>" to start.
[ $# -ge 3 ] || { sed -n 3,10p "$0"; exit 2; }
. "$(dirname "$0")/_step.sh"
CMD="$1"; shift; STEP=""; A=()
while [ $# -gt 0 ]; do case "$1" in --step) STEP="${2:?step number}"; shift 2;; *) A+=("$1"); shift;; esac; done
ex() { bash "$(dirname "$0")/explore-android.sh" "$MOD" "$@"; }
if [ "$CMD" = start ]; then
  P="${A[0]:-$APP_ID}"; [ -n "$P" ] || { echo "Which app? start <package>, or APP_ID in the environment's settings"; exit 1; }
  D=$($PY "$LIB" begin "$MOD" "$TC" android) || { echo "$D"; exit 1; }
  export TH_ANDROID_OUT="$D"; ex launch "$P" || { $PY "$LIB" end "$TC"; exit 1; }
  $PY "$LIB" log "$TC" android "" "start $P" "app data cleared" ""; echo "Evidence: $D"; exit 0
fi
[ "$CMD" = stop ] && { $PY "$LIB" end "$TC"; echo "Closed $TC"; exit 0; }
D=$($PY "$LIB" dir "$TC" android) || { echo "$D"; exit 1; }; export TH_ANDROID_OUT="$D"
SHOWN="${A[*]}"; FILE=""
case "$CMD" in
  type) V=$($PY "$LIB" value "$TC" android "${A[0]:?value}") || { echo "$V"; exit 1; }; A=("$V");;
  open) A=("${A[0]:-$APP_ID}");;
  snap|tap|back|scroll|install) ;;
  *) echo "Unknown action: $CMD"; exit 2;;
esac
OUTPUT=$(ex "$CMD" "${A[@]}" 2>&1); RC=$?; echo "$OUTPUT"
[ "$CMD" = snap ] && FILE=$(cd "$D" && ls ./*.png 2>/dev/null | tail -1 | sed 's#^\./##')
R="done"; [ $RC = 0 ] || R="did not work"
$PY "$LIB" log "$TC" android "$STEP" "$CMD $SHOWN" "$R" "$FILE"
exit $RC
