**Injected bugs: 9 of 10 caught by the generated tests**

| Bug | Caught | Failing tests |
|---|---|---|
| `src/app/chore_cli.py:43  if argument == "--file":  →  if argument != "--file":` | yes | test_req_21_state_lives_in_the_file_between_runs |
| `src/app/chore_cli.py:55  if argument == "--file":  →  if argument != "--file":` | yes | test_req_13_file_flag_selects_an_alternative_data_file, test_req_13_file_flag_equals_form, test_req_13_default_path_is_chores_json_in_the_working_directory, test_req_20_unknown_housemate_leaves_the_file_untouched |
| `src/app/chore_cli.py:65  index += 1  →  index -= 1` | yes | (errors) |
| `src/app/chore_cli.py:103  if head == "assign":  →  if head != "assign":` | yes | test_seq_assign_chores_prints_the_week_table, test_seq_assign_reassign_flag_is_accepted, test_seq_show_hall_of_shame_prints_the_table, test_seq_show_history_prints_every_assignment |
| `src/app/chore_cli.py:130  if command == "housemate-remove":  →  if command != "housemate-remove":` | yes | test_req_13_file_flag_equals_form, test_req_13_default_path_is_chores_json_in_the_working_directory, test_req_20_malformed_iso_week_fails_without_change, test_req_20_assign_without_active_housemate_leaves_the_file_untouched |
| `src/app/chore_cli.py:148  if command == "hall-of-shame":  →  if command != "hall-of-shame":` | yes | test_seq_show_hall_of_shame_prints_the_table, test_seq_show_history_prints_every_assignment, test_seq_show_fairness_prints_the_counts |
| `src/app/chore_service.py:133  if assignment.status != STATUS_SKIPPED:  →  if assignment.status == STATUS_SKIPPED:` | yes | test_seq_show_hall_of_shame_prints_the_table, test_req_9_report_skip_records_the_skip, test_req_26_skip_is_accepted_for_a_removed_housemate_and_counted, test_req_2_removal_keeps_history_and_skip_record |
| `src/app/chore_service.py:203  and assignment.housemate_name.strip().lower() == housemate.name.strip().lower()  →  or assignment.housemate_name.strip().lower() == housemate.name.strip().lower()` | yes | test_req_8_mark_done_unknown_assignment_fails_without_change, test_req_9_report_skip_unknown_assignment_fails_without_change |
| `src/app/chore_state.py:51  and _normalize(assignment.chore_name) == chore_key  →  and _normalize(assignment.chore_name) != chore_key` | yes | test_req_6_prefers_housemate_with_fewest_assignments_of_that_chore, test_req_6_counts_are_per_chore, test_req_6_rotation_evens_out_over_many_weeks, test_req_16_every_recorded_status_counts_towards_the_rotation[assigned] |
| `src/app/chore_state.py:67  if stamp > latest:  →  if stamp <= latest:` | **no** |  |

A bug that no test catches points to a missing or too weak test.
