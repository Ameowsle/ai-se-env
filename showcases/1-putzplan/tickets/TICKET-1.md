# TICKET-1 (change_request)

New requirement: a flatmate can swap their chore with another flatmate once per week; both flatmates are named in the command, and the swap is shown in the weekly table.

Developer: The command is swap NAME NAME [WEEK], the current ISO week by default. It exchanges all chores of the two flatmates in that week. Each flatmate takes part in at most one swap per week. A skipped status travels with the chore. Fairness counts follow the swap.

## Impact analysis
Add a weekly chore-swap command and persist swap participation/history so swaps are reflected in the weekly table, skip ownership, and future fairness/rotation.

- **requirements** REQ-35, REQ-36, REQ-37, REQ-38, REQ-39, REQ-40, REQ-7, REQ-26, REQ-31: Add new functional requirements and amend persistence/validation requirements:
- REQ-35: provide CLI command `swap NAME NAME [WEEK]`, defaulting to the current ISO week, exchanging all chores assigned to the two named active housemates in that week.
- REQ-36: reject a swap unless both names identify distinct active housemates, the target week already has assignments, and both housemates have at least one assignment in that week.
- REQ-37: each housemate may participate in at most one swap per ISO week; swap participation must be persisted.
- REQ-38: a valid swap exchanges all assignment rows between the two housemates in the week without changing the week label, chore set, or active_set_version; the weekly table shows the new owners.
- REQ-39: a skip record attached to a swapped chore travels with the chore to the new housemate for that week; duplicate-skip rules still apply, and the hall of shame reflects moved skips.
- REQ-40: future fairness/rotation uses post-swap assignment owners as history; a swap does not alter other weeks.
- Amend REQ-7 and REQ-26 so swap records are part of the single JSON state and retain history.
- Amend REQ-31 so unknown/inactive/distinct-name/no-assignment/duplicate-participant swap failures exit non-zero, report plain text, and leave state unchanged.
- **design** UC-9, CLS-SwapRecord, CLS-FlatShareCLI, CLS-FlatShareState, CLS-StateStore, CLS-Assignment, CLS-SkipRecord, CLS-AssignmentGenerator, CLS-WeekLabel, CLS-FlatShareError: Update design models and diagrams:
- design/use_cases.mmd: add UC-9 `Swap weekly chores`; link User to UC-9.
- design/classes.mmd: add `SwapRecord` with week_label and the two housemate names; add FlatShareState methods such as `swap_chores(housemate_a, housemate_b, week_label)` and swap-participation lookup; add `FlatShareState *-- SwapRecord`; note that swaps do not bump active_set_version but do change assignment history.
- design/seq_swap_chores.mmd: add a sequence diagram for CLI load -> week parse/default -> state validation -> exchange assignments -> move skips -> save -> render weekly table. On validation failure, no save and non-zero exit.
- design/seq_generate_assignments.mmd: update the history note so post-swap assignment owners are the history used for fairness/rotation.
- Design elements: add UC-9 realizing REQ-35..REQ-40; add CLS-SwapRecord realizing REQ-7 and REQ-37; update CLS-FlatShareCLI for REQ-35, CLS-FlatShareState for REQ-35..REQ-40, CLS-StateStore for REQ-7/REQ-26 with swap records, CLS-Assignment for REQ-38/REQ-40, CLS-SkipRecord for REQ-39, CLS-AssignmentGenerator for REQ-40, CLS-WeekLabel for REQ-35 default week, and CLS-FlatShareError for extended REQ-31.
- **code** src/app/models.py, src/app/state.py, src/app/store.py, src/app/cli.py, src/app/generator.py, src/app/__init__.py, src/app/main.py: Implement the swap flow:
- src/app/models.py: add `SwapRecord`.
- src/app/state.py: add a `swaps` collection; add `swap_chores(...)` with validation for distinct/active housemates, existing week assignments, at least one assignment per side, and no prior participation in that week; exchange all matching `Assignment.housemate_name` values; move matching `SkipRecord.housemate_name` values with the exchanged chores; append a `SwapRecord`; do not bump `active_set_version`.
- src/app/store.py: serialize/deserialize `swaps`; load old files without a `swaps` key as an empty list.
- src/app/cli.py: add `swap NAME NAME [WEEK]` to usage/help and dispatch; parse explicit week or default to current ISO week; call `swap_chores`; save; print the sorted weekly assignment table.
- src/app/generator.py: update rotation/fairness calculation to use the post-swap `housemate_name` in assignment history, so a swap affects subsequent fairness/rotation.
- src/app/__init__.py and src/app/main.py: import/export `SwapRecord` consistently.
- src/app/report.py, src/app/errors.py, src/app/week_label.py: no direct change expected; report sees moved skip records and week parsing is reused.
- **tests** tests/test_cli.py, tests/test_state.py, tests/test_store.py, tests/test_generator.py, tests/test_report.py: Add tests for the new requirements and update existing schema/rotation assertions:
- tests/test_cli.py: `test_req_35_swap_cli_explicit_and_current_iso_week`, `test_req_35_swap_prints_sorted_weekly_table`, `test_req_36_swap_exchanges_all_chores_between_active_housemates`, `test_req_36_swap_requires_existing_week_assignments`, `test_req_37_second_swap_by_either_housemate_in_week_is_rejected`, `test_req_38_skip_status_moves_with_swapped_chore`, `test_req_39_future_generation_uses_post_swap_fairness`, `test_req_31_swap_unknown_inactive_or_duplicate_names_exits_nonzero_and_preserves_state`.
- tests/test_state.py: state-level tests for REQ-35..REQ-40, including exchange of all chores, no active_set_version bump, once-per-week participation, and skip movement.
- tests/test_store.py: update `test_req_7_store_round_trips_all_state_in_one_json_file` for the `swaps` field; add `test_req_7_old_data_file_without_swaps_loads_as_empty` and a swap-record round-trip test; include swaps in history retention coverage.
- tests/test_generator.py: add `test_req_40_post_swap_history_changes_next_rotation`; update existing REQ-12/REQ-13/REQ-14 rotation fixtures if the generator now derives rotation from assignment owners.
- tests/test_report.py: add coverage that a moved skip is reported under the new housemate after a swap.
- Update any existing CLI usage assertion or JSON schema fixture that enumerates commands/state keys.
- **deployment** : No new deployment infrastructure is required for this local CLI. Ship the updated package/entry point and release notes/help text for `swap`; keep the JSON schema additive and backward-compatible so existing flatshare.json files without `swaps` load as empty swap history.

## Resolution
✔ requirements updated (RequirementsAgent)

✔ design updated (DesignAgent)

✔ code updated (CoderAgent)

✔ tests updated (TestRunner)

✔ deployment updated (DeployerAgent)

✅ Tests: 108 passed, 0 failed, 0 errors.

Design and code are in sync.

**Files changed:** deploy/Dockerfile, deploy/docker-compose.yml, deploy/run.sh, design/classes.mmd, design/index.json, design/rationale.md, design/seq_generate_assignments.mmd, design/seq_swap_chores.mmd, design/use_cases.mmd, requirements.md, src/app/__init__.py, src/app/cli.py, src/app/generator.py, src/app/main.py, src/app/models.py, src/app/state.py, src/app/store.py, tests/test_cli.py, tests/test_generator.py, tests/test_report.py, tests/test_store.py, tests/test_swap.py
