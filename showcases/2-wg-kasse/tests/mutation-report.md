**Injected bugs: 8 of 10 caught by the generated tests**

| Bug | Caught | Failing tests |
|---|---|---|
| `src/app/calculators.py:29  share = base_share + (1 if index < remainder else 0)  →  share = base_share - (1 if index < remainder else 0)` | yes | test_req_10_remainder_is_distributed_to_earliest_sharers, test_req_9_amounts_are_stored_as_integer_rappen, test_req_29_concurrent_creates_are_all_stored_and_balances_stay_consistent, test_req_9_shares_are_integers_in_rappen |
| `src/app/calculators.py:47  Balance(flatmate.id, flatmate.name, paid[flatmate.id] - owed[flatmate.id])  →  Balance(flatmate.id, flatmate.name, paid[flatmate.id] + owed[flatmate.id])` | yes | test_req_19_net_balance_is_paid_minus_share, test_req_19_balances_accumulate_over_several_expenses, test_req_11_payer_may_be_a_non_sharer_of_the_expense, test_req_20_sign_of_net_rappen_indicates_owing_or_getting_back |
| `src/app/calculators.py:58  if not debtors or not creditors:  →  if not debtors and not creditors:` | **no** |  |
| `src/app/calculators.py:65  amounts[creditor] -= amount  →  amounts[creditor] += amount` | yes | test_req_22_transfers_bring_every_balance_to_zero[net_values1], test_req_22_transfers_bring_every_balance_to_zero[net_values2], test_req_22_transfers_bring_every_balance_to_zero[net_values3], test_req_23_single_debtor_pays_every_creditor |
| `src/app/expense_app.py:90  if raw is None or isinstance(raw, bool):  →  if raw is None and isinstance(raw, bool):` | yes | test_req_12_invalid_request_is_rejected_with_a_validation_error[overrides1] |
| `src/app/expense_app.py:121  if isinstance(value, float) and value.is_integer():  →  if isinstance(value, float) or value.is_integer():` | yes | test_req_12_invalid_request_is_rejected_with_a_validation_error[overrides6] |
| `src/app/expense_app.py:165  if not isinstance(raw, list) or not raw:  →  if not isinstance(raw, list) and not raw:` | yes | test_req_12_invalid_request_is_rejected_with_a_validation_error[overrides15], test_req_12_invalid_expense_returns_400_json_and_is_not_stored[payload7] |
| `src/app/request_handler.py:42  elif path == "/api/expenses":  →  elif path != "/api/expenses":` | yes | test_req_3_no_authentication_is_required, test_req_14_expenses_endpoint_lists_stored_expenses, test_req_16_delete_existing_expense_returns_204_and_removes_it, test_req_26_all_get_endpoints_answer_with_json |
| `src/app/request_handler.py:139  if candidate != static_root and static_root not in candidate.parents:  →  if candidate == static_root and static_root not in candidate.parents:` | **no** |  |
| `src/app/request_handler.py:161  return unquote(path) or "/"  →  return unquote(path) and "/"` | yes | test_req_4_flatmates_endpoint_returns_id_and_name, test_req_3_no_authentication_is_required, test_req_13_create_expense_returns_201_with_id, test_req_14_expenses_endpoint_lists_stored_expenses |

A bug that no test catches points to a missing or too weak test.
