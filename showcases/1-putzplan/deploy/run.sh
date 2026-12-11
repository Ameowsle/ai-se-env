#!/usr/bin/env bash
# Non-Docker launcher for the FlatShare CLI (REQ-1, REQ-28, REQ-32).
# Runs from the project root, sets PYTHONPATH=src and forwards all arguments
# to the app's run command ("python -m app.main").
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_ROOT}"

export PYTHONPATH="src${PYTHONPATH:+:${PYTHONPATH}}"

PYTHON_BIN="${PYTHON_BIN:-}"
if [ -z "${PYTHON_BIN}" ]; then
  if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  elif command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
  else
    echo "Error: no python3 or python interpreter found on PATH" >&2
    exit 1
  fi
fi

# A command-line app invoked without arguments shows its --help and exits 0.
if [ "$#" -eq 0 ]; then
  set -- --help
fi

exec "${PYTHON_BIN}" -m app.main "$@"
