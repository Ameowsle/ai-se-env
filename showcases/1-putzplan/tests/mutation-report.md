**Injected bugs: 8 of 10 caught by the generated tests**

| Bug | Caught | Failing tests |
|---|---|---|
| `src/app/cli.py:49  if command == "add-housemate":  →  if command != "add-housemate":` | yes | test_req_1_cli_is_plain_text_and_needs_no_gui, test_req_2_add_housemate_cli, test_req_3_remove_housemate_cli_preserves_history_and_excludes_future_weeks, test_req_4_add_chore_cli |
| `src/app/cli.py:59  if command == "skip":  →  if command != "skip":` | yes | test_req_3_remove_housemate_cli_preserves_history_and_excludes_future_weeks, test_req_5_remove_chore_cli_preserves_history_and_excludes_future_weeks, test_req_6_reactivating_housemate_via_add_preserves_history, test_req_6_reactivating_chore_via_add_preserves_history |
| `src/app/cli.py:101  if len(args) > 1:  →  if len(args) <= 1:` | yes | test_req_3_remove_housemate_cli_preserves_history_and_excludes_future_weeks, test_req_5_remove_chore_cli_preserves_history_and_excludes_future_weeks, test_req_6_reactivating_housemate_via_add_preserves_history, test_req_6_reactivating_chore_via_add_preserves_history |
| `src/app/cli.py:175  if data_path == "":  →  if data_path != "":` | yes | test_req_2_add_housemate_cli, test_req_3_remove_housemate_cli_preserves_history_and_excludes_future_weeks, test_req_4_add_chore_cli, test_req_5_remove_chore_cli_preserves_history_and_excludes_future_weeks |
| `src/app/cli.py:190  if data_path == "":  →  if data_path != "":` | **no** |  |
| `src/app/generator.py:16  if assignment.active_set_version == active_set_version:  →  if assignment.active_set_version != active_set_version:` | yes | test_req_12_rotation_covers_each_housemate_once_per_chore_per_cycle, test_req_33_inactive_housemate_occupies_no_rotation_slot_and_no_load, test_req_34_reactivation_starts_rotation_without_old_credit, test_req_25_recorded_skips_do_not_change_future_assignments |
| `src/app/models.py:23  self.active = True  →  self.active = False` | yes | test_req_6_reactivating_chore_via_add_preserves_history, test_seq_add_chore_reactivates_existing, test_req_6_reactivate_chore_preserves_identity_and_history |
| `src/app/state.py:112  if candidate.week_label != week_text:  →  if candidate.week_label == week_text:` | yes | test_req_3_remove_housemate_cli_preserves_history_and_excludes_future_weeks, test_req_5_remove_chore_cli_preserves_history_and_excludes_future_weeks, test_req_6_reactivating_housemate_via_add_preserves_history, test_req_6_reactivating_chore_via_add_preserves_history |
| `src/app/state.py:163  if assignment.active_set_version == self.active_set_version  →  if assignment.active_set_version != self.active_set_version` | yes | test_req_12_rotation_covers_each_housemate_once_per_chore_per_cycle, test_req_33_inactive_housemate_occupies_no_rotation_slot_and_no_load, test_req_34_reactivation_starts_rotation_without_old_credit, test_req_25_recorded_skips_do_not_change_future_assignments |
| `src/app/store.py:134  housemates.append(Housemate(name, bool(item.get("active", True))))  →  housemates.append(Housemate(name, bool(item.get("active", False))))` | **no** |  |

A bug that no test catches points to a missing or too weak test.
