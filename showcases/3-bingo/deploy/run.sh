#!/usr/bin/env bash
# Implements: REQ-19, REQ-20, REQ-21, REQ-25
# Non-Docker alternative: run the single deployable component straight from the source tree.
# The game service starts the word-list service in-process and serves the static web front end
# (player view and host view), so one process is all that is needed.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_ROOT}"

# Package lives in src/, so the app is started as "python -m src.app.main" from the project root.
export PYTHONPATH="src${PYTHONPATH:+:${PYTHONPATH}}"

# Configuration stays in environment variables (all optional, defaults shown).
export BIND_HOST="${BIND_HOST:-0.0.0.0}"
export CLIENT_HOST="${CLIENT_HOST:-127.0.0.1}"
export GAME_PORT="${GAME_PORT:-8000}"
export WORD_LIST_PORT="${WORD_LIST_PORT:-8001}"

echo "Starting Buzzword Bingo from ${PROJECT_ROOT}: game service on http://${BIND_HOST}:${GAME_PORT} (word-list service on port ${WORD_LIST_PORT})" >&2

echo "  host view:   http://localhost:${GAME_PORT}/host" >&2
echo "  player view: http://localhost:${GAME_PORT}/player" >&2

if [ -n "${PYTHON_BIN:-}" ]; then
  :
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python3"
else
  PYTHON_BIN="python"
fi

# Run command of the CoderAgent, forwarding any extra arguments.
exec "${PYTHON_BIN}" -m src.app.main "$@"
