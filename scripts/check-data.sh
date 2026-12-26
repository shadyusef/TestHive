#!/usr/bin/env bash
# Checks the shared test data files: same IDs in every environment, known rules, no passwords or tokens.
# Usage: bash scripts/check-data.sh      (test-data/<env>.csv, one file per environment; format in docs/FORMATS.md)
. "$(dirname "$0")/_py.sh"
$PY "$(dirname "$0")/lib/data.py" check
