# TICKET-1 (new_requirement)

New requirement: a flatmate can swap their chore with another flatmate once per week; both flatmates are named in the command, and the swap is shown in the weekly table.

## Impact analysis
Add a weekly chore-swap command: a flatmate can swap their chore with another flatmate, both named in the command, at most once per week, and the swap is reflected in the weekly table. Requirements, use cases, design classes and sequences, service/CLI/code, tests and deployment docs must be updated in that order.

- **requirements** REQ-27: Add a new must requirement: a CLI command `swap <housemate_a> <housemate_b>` that exchanges the two named housemates' current-week chore assignments, allowed at most once per housemate per ISO week, exits non-zero with an error and leaves the JSON file unchanged for unknown/removed housemates, housemates without a current-week assignment, or when either housemate already swapped this week, and persists the swap so the weekly table shows the new pairing. Extend REQ-7 wording (weekly table shows the swapped pairing) and state in REQ-5/REQ-14 that the swap modifies the stored current-week assignments rather than re-planning; extend REQ-11 to persist the swap bookkeeping (swapped flag/timestamp per housemate per ISO week) and REQ-20 for the new error cases. Consider whether to relax REQ-6/REQ-16 or note that swaps are an explicit exception to the fairness rotation.
- **design** UC-12, CLS-ChoreService, CLS-ChoreState, CLS-Assignment, CLS-ChoreCli, design/use_cases.mmd, design/classes.mmd, design/seq_swap_chores.mmd, design/seq_show_assignments.mmd: Add UC-12 'Swap two housemates' chores for current week' realizing the new REQ; add a `swap_chores(housemate_a, housemate_b)` operation to CLS-ChoreService, a `swapped_this_week(housemate_name, iso_week)` / `record_swap(...)` helper (or `swapped_at`) on CLS-ChoreState, and a `swapped_at`/`swap_marker` attribute on CLS-Assignment; wire a new CLI verb in CLS-ChoreCli; update the class diagram relations and add a sequence diagram `seq_swap_chores.mmd` (resolve path → load/ensure state → validate both names, active status, current-week assignments, once-per-week limit → exchange housemates on the two assignments → save → print table) and extend seq_show_assignments.mmd so the weekly table reflects the swap. Document the persisted representation of the once-per-week limit (JSON field) in the design.
- **code** src/app/chore_cli.py, src/app/chore_service.py, src/app/chore_state.py, src/app/assignment.py, src/app/state_store.py, src/app/errors.py, src/app/main.py: Add the `swap` subcommand parsing/validation in src/app/chore_cli.py and dispatch in src/app/main.py; implement ChoreService.swap_chores(...) with the validations and error messages; add swap bookkeeping to ChoreState (per-housemate/per-ISO-week swap marker, serialized by state_store.py) and, if the marker lives on the assignment, to src/app/assignment.py; add specific error types/messages in src/app/errors.py; keep atomic save via the existing StateStore so the JSON file is only written on success. AssignmentPlanner stays untouched because the swap edits existing assignments rather than re-planning.
- **tests** tests/test_swap_chores.py, tests/test_chore_cli.py, tests/test_chore_service.py, tests/test_show_assignments.py, tests/test_state_store.py: Add tests covering: successful swap updates both current-week assignments and is visible in the assignments table; swap rejected and JSON file byte-identical when a housemate is unknown, removed, has no current-week assignment, both name the same housemate, when there are no current-week assignments, and on a second swap by either housemate in the same ISO week; swap allowed again after the ISO week changes; swap marker survives load/save round-trip; non-zero exit code and stderr message on every rejection.
- **deployment** README.md, CHANGELOG.md: Document the new `swap` command in the CLI usage section and note the new once-per-week JSON field/state-version implication (possible migration note for existing chores.json files, since ensure_initialized must tolerate files without the swap marker), and add a changelog entry.

## Resolution
✔ requirements updated (RequirementsAgent)

✔ design updated (DesignAgent)

✔ code updated (CoderAgent)

✔ tests updated (TesterAgent)

✔ deployment updated (DeployerAgent)

✅ Tests: 134 passed, 0 failed, 0 errors.

Design and code are in sync.

**Files changed:** deploy/Dockerfile, deploy/run.sh, design/classes.mmd, design/index.json, design/rationale.md, design/seq_assign_chores.mmd, design/seq_show_assignments.mmd, design/seq_show_fairness.mmd, design/seq_swap_chores.mmd, design/use_cases.mmd, requirements.md, src/app/assignment.py, src/app/chore_cli.py, src/app/chore_service.py, src/app/chore_state.py, src/app/state_store.py, tests/test_storage.py, tests/test_swap_chores.py
