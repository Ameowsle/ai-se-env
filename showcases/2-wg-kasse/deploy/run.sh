#!/usr/bin/env bash
# Non-Docker alternative: starts the flat-share server from the project root.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

export PYTHONPATH="src"

# App configuration comes from environment variables (overridable by CLI flags):
#   FLATSHARE_HOST (default 127.0.0.1), FLATSHARE_PORT (default 8000),
#   FLATSHARE_DB   (default src/app/data.db)
export FLATSHARE_HOST="${FLATSHARE_HOST:-127.0.0.1}"
export FLATSHARE_PORT="${FLATSHARE_PORT:-8000}"

# Extra arguments (e.g. --port 8080, --db /tmp/data.db) are passed straight through.
exec python3 src/app/main.py "$@"
