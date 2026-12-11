#!/usr/bin/env bash
#
# Non-Docker entry point. Run it from anywhere; it locates the project root,
# puts src/ on PYTHONPATH and forwards every argument to the CLI.
#
#   ./deploy/run.sh housemate add Alice
#   ./deploy/run.sh assign --file data/my.json
#   ./deploy/run.sh swap Alice Bob
#   ./deploy/run.sh            # prints this help and exits 0

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_ROOT}"

export PYTHONPATH="src${PYTHONPATH:+:${PYTHONPATH}}"

print_help() {
    cat <<'EOF'
Usage: deploy/run.sh <command> [options]

Housemates:
  housemate add NAME            add (or reactivate) a housemate
  housemate remove NAME         soft-delete a housemate, keeping their history

Chores:
  chore add NAME                add a chore
  chore remove NAME             remove a chore that has no assignment history

Rotation:
  assign [--reassign]           assign every chore for the current ISO week
  assignments                   show the current ISO week assignments
  swap HOUSEMATE_A HOUSEMATE_B  exchange two housemates' current-week chores
                                (at most one swap per housemate per ISO week)
  done HOUSEMATE CHORE ISO_WEEK mark an assignment as done
  skip HOUSEMATE CHORE ISO_WEEK report that a chore was skipped

Reports:
  hall-of-shame                 housemates with at least one skip
  history                       full assignment history
  fairness                      per-chore assignment counts per active housemate

Options:
  --file PATH                   JSON data file (default: chores.json in the
                                current working directory)
  -h, --help                    show this help and exit

Examples:
  deploy/run.sh housemate add Alice
  deploy/run.sh chore add Kitchen
  deploy/run.sh assign
  deploy/run.sh swap Alice Bob
  deploy/run.sh done Alice Kitchen 2025-W01 --file data/my.json
EOF
}

if [ "$#" -eq 0 ]; then
    print_help
    exit 0
fi

case "$1" in
    -h|--help|help)
        print_help
        exit 0
        ;;
esac

exec python3 src/app/main.py "$@"
