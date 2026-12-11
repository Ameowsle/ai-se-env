**Injected bugs: 7 of 10 caught by the generated tests**

| Bug | Caught | Failing tests |
|---|---|---|
| `src/app/api_router.py:23  if method == "GET":  →  if method != "GET":` | yes | test_req_11_all_required_api_endpoints_are_available, test_req_12_unknown_routes_and_ids_return_404_json[GET-/api/nope-None], test_req_12_invalid_input_returns_400_json[/api/expenses-payload0], test_req_12_invalid_input_returns_400_json[/api/expenses-payload1] |
| `src/app/api_router.py:47  if path == "/api/expenses":  →  if path != "/api/expenses":` | yes | test_req_11_all_required_api_endpoints_are_available, test_req_12_unknown_routes_and_ids_return_404_json[POST-/api/nope-body1], test_req_12_invalid_input_returns_400_json[/api/expenses-payload0], test_req_12_invalid_input_returns_400_json[/api/expenses-payload1] |
| `src/app/config.py:35  host = os.environ.get("FLATSHARE_HOST") or os.environ.get("HOST") or DEFAULT_HOST  →  host = os.environ.get("FLATSHARE_HOST") and os.environ.get("HOST") or DEFAULT_HOST` | **no** |  |
| `src/app/config.py:53  value = args[index + 1] if index + 1 < len(args) else ""  →  value = args[index - 1] if index + 1 < len(args) else ""` | yes | test_req_2_port_and_db_overridable_from_command_line |
| `src/app/expense_repository.py:10  rows = self.db.query(self._select_sql() + " ORDER BY e.date DESC, e.id DESC")  →  rows = self.db.query(self._select_sql() - " ORDER BY e.date DESC, e.id DESC")` | yes | test_req_11_all_required_api_endpoints_are_available, test_req_3_data_survives_reopening_the_sqlite_file, test_req_27_guarded_connection_handles_concurrent_writes, test_req_14_expenses_are_newest_first_by_date_then_creation |
| `src/app/money.py:35  return False  →  return True` | yes | test_req_19_invalid_amount_is_rejected[0], test_req_19_invalid_amount_is_rejected[-1], test_req_13_invalid_expense_is_rejected_with_400[amount-0], test_req_13_invalid_expense_is_rejected_with_400[amount--1] |
| `src/app/request_handler.py:75  if length <= 0:  →  if length > 0:` | **no** |  |
| `src/app/services.py:66  totals[payer_id] = totals.get(payer_id, 0) + expense["amount_rappen"]  →  totals[payer_id] = totals.get(payer_id, 0) - expense["amount_rappen"]` | yes | test_req_27_guarded_connection_handles_concurrent_writes, test_req_17_balances_follow_paid_minus_share_plus_settlements, test_req_26_handles_ten_members_and_hundreds_of_records |
| `src/app/services.py:110  while debtor_index < len(debtors) and creditor_index < len(creditors):  →  while debtor_index >= len(debtors) and creditor_index < len(creditors):` | yes | test_req_18_settle_up_matches_largest_debtor_with_largest_creditor, test_req_18_ties_are_broken_alphabetically |
| `src/app/services.py:129  creditor_index += 1  →  creditor_index -= 1` | **no** |  |

A bug that no test catches points to a missing or too weak test.
