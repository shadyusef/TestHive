# Sourced by publish-cases and send-bugs: gives the Azure, Jira, Xray and Zephyr settings of .env to publish.py and to nothing else.
# TEST_* values go along too, only so that a password in a bug's text is noticed before it is sent.
. "$(dirname "$0")/_py.sh"
if [ -f .env ]; then
  eval "$(tr -d '\r' < .env)"
  for _k in $(compgen -v | grep -E '^(AZURE|JIRA|XRAY|ZEPHYR|TEST)_'); do export "$_k"; done
fi
