#!/usr/bin/env bash
# Non-Docker alternative: run the flatmate expense app locally with plain Python 3.
# Usage: ./deploy/run.sh            -> starts the server on http://127.0.0.1:8000/
#        PORT=9000 ./deploy/run.sh  -> starts the server on http://127.0.0.1:9000/
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_ROOT}"

export PYTHONPATH="${PROJECT_ROOT}/src${PYTHONPATH:+:${PYTHONPATH}}"
export PORT="${PORT:-8000}"
if [ -z "${EXPENSE_DB:-}" ]; then
  export EXPENSE_DB="${PROJECT_ROOT}/expenses.db"
fi

exec python3 src/app/main.py "$@"
