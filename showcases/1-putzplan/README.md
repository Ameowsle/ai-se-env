# putzplan

Generated with aise. This file is written from the project's artefacts after every step; edit the artefacts, not this file.

## What it is

What the developer asked for:

> I want a small command-line tool for our flat share that assigns cleaning chores fairly every week, with a hall of shame for people who skip their tasks.

## Start

Run these commands from this folder.

- Without Docker: `./deploy/run.sh`
- With Docker: `docker build -f deploy/Dockerfile -t putzplan .` and then `docker run --rm -it putzplan`
- From the source: `PYTHONPATH=src python src/app/main.py`

## Tests

`PYTHONPATH=src python -m pytest -q tests`

Last run in aise: 134 passed, 0 failing, 134 in all.

## Requirements

Requirements verified: 28 of 28

| Id | Priority | Status | Requirement |
|---|---|---|---|
| REQ-1 | must | verified | The system shall provide a CLI command to add a housemate with a name, and shall reject duplicate names case-insensitively. |
| REQ-2 | must | verified | The system shall provide a CLI command to remove a housemate by name as a soft delete: the housemate is marked as removed (with the removal … |
| REQ-3 | must | verified | The system shall provide a CLI command to add a chore with a name, and shall reject duplicate chore names case-insensitively. |
| REQ-4 | must | verified | The system shall provide a CLI command to remove a chore by name, and shall refuse the removal if the chore appears in the assignment … |
| REQ-5 | must | verified | The system shall provide a CLI command that assigns every chore to exactly one active housemate for the current ISO week (Monday to … |
| REQ-6 | must | verified | The system shall assign each chore to the active housemate who has been assigned that chore the fewest times in the stored history, … |
| REQ-7 | must | verified | The system shall print the current week's assignments as a plain text table with one row per chore showing the ISO week, chore name and … |
| REQ-8 | must | verified | The system shall provide a CLI command to mark an assignment as done for a given housemate, chore and ISO week, and shall record the … |
| REQ-9 | must | verified | The system shall provide a CLI command to manually report that a housemate skipped a given chore in a given ISO week, and shall record the … |
| REQ-10 | must | verified | The system shall provide a CLI command that prints the hall of shame as a plain text table listing each housemate with at least one … |
| REQ-11 | must | verified | The system shall persist housemates (with their active/removed status), chores and the full history of assignments, completions and skips … |
| REQ-12 | must | verified | The system shall create the JSON file with an empty initial structure if it does not exist when a command is run. |
| REQ-13 | should | verified | The system shall accept a CLI flag to use a JSON file path other than the default `chores.json` in the working directory. |
| REQ-14 | should | verified | The system shall, when the assignment command is run again in an ISO week that already has assignments, print the existing assignments … |
| REQ-15 | should | verified | The system shall accept an explicit re-assign flag on the assignment command that discards the current week's assignments and creates new … |
| REQ-16 | should | verified | The system shall count a skipped chore toward the housemate's assignment count for that chore, so that a skip does not change the long-term … |
| REQ-17 | should | verified | The system shall provide a CLI command that prints the full history as a plain text table with one row per assignment showing ISO week, … |
| REQ-18 | should | verified | The system shall interpret ISO weeks as Monday-to-Sunday and derive the ISO week number and ISO year (including the year-boundary weeks … |
| REQ-19 | could | verified | The system shall provide a CLI command that prints the per-chore assignment counts per active housemate as a plain text table, so the … |
| REQ-20 | must | verified | The system shall exit with a non-zero exit code and print an error message to stderr for every invalid command, unknown housemate, unknown … |
| REQ-21 | should | verified | The system shall keep CLI commands usable without arguments being remembered between runs, i.e. all state lives in the JSON file and never … |
| REQ-22 | should | verified | The system shall write the JSON file atomically (write to a temporary file, then rename) so that an interrupted command does not corrupt … |
| REQ-23 | could | verified | The system shall complete any single command within 1 second for histories of up to 10,000 assignment entries. |
| REQ-24 | should | verified | The system shall, when a name matching a previously removed housemate is added again (case-insensitively), reactivate that existing record … |
| REQ-25 | must | verified | The system shall refuse to run the assignment command and print an error with a non-zero exit code, without modifying the JSON file, when … |
| REQ-26 | should | verified | The system shall accept the done and skip commands for a removed housemate, so that completions and skips for already recorded assignments … |
| REQ-27 | must | verified | The system shall provide a CLI command `swap <housemate_a> <housemate_b>` that exchanges the two named housemates' current-week chore … |
| REQ-28 | should | verified | The system shall treat the swap as an explicit, user-initiated exception to the fairness rotation: the selection rule of REQ-6 and the … |

The full text is in [requirements.md](requirements.md).

## Folders

- `requirements.md`: the requirements, numbered REQ-1, REQ-2, …
- `design/`: Mermaid diagrams (use cases, classes, sequences) and the design index
- `src/`: the code; every file names the requirements it implements in `# Implements:`
- `tests/`: pytest tests named `test_req_<n>_…` after the requirement they test
- `deploy/`: start script and Docker files
- `tickets/`: maintenance tickets with their impact analysis and diff
- `trace.json`: the trace from each requirement to design, code and tests
