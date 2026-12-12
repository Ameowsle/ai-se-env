#!/usr/bin/env bash
# Non-Docker alternative: start the Lecture Bingo game service from the project root.
#
#   ./deploy/run.sh                 # server on http://0.0.0.0:8000
#   BINGO_PORT=9000 ./deploy/run.sh # server on http://0.0.0.0:9000
#   ./deploy/run.sh --port 9000     # extra arguments are passed through to main.py
#
# Configuration is read from environment variables; the app uses the Python standard
# library only, so there is nothing to install (no requirements.txt).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." >/dev/null 2>&1 && pwd)"
cd "${PROJECT_ROOT}"

export PYTHONPATH=src
export BINGO_HOST="${BINGO_HOST:-0.0.0.0}"
export BINGO_PORT="${BINGO_PORT:-8000}"

if [ ! -d "${PROJECT_ROOT}/data/wordlists" ]; then
  echo "warning: data/wordlists is missing - the topic list will be empty." >&2
fi

# Arguments are appended after the defaults, so an explicit --host/--port wins.
exec python3 src/app/main.py --host "${BINGO_HOST}" --port "${BINGO_PORT}" "$@"
