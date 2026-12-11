# TICKET-1 (change_request)

Design change: move the settle-up computation into its own class SettlementCalculator with a method suggest_transfers(balances) that returns the fewest transfers; the class that computes the balances delegates to it. Update the class and sequence diagrams, the code and the tests.

## Impact analysis
Pure refactoring/design change: extract the settle-up algorithm out of BalanceCalculator into a new SettlementCalculator class (suggest_transfers(balances)); BalanceCalculator keeps computing balances and delegates the transfer suggestion to SettlementCalculator. Behaviour and all requirement-level guarantees (REQ-22/23/24) are unchanged, so requirements stay as they are; the class diagram, the settle-up sequence diagram, the design-element traceability, the code in src/app/calculators.py (+ wiring in src/app/expense_app.py) and the settle-up tests must be realigned.

- **design** design/classes.mmd, design/seq_view_settle_up_suggestions.mmd, CLS-SettlementCalculator, CLS-BalanceCalculator: Add a new class CLS-SettlementCalculator with the operation suggest_transfers(balances) (returns the minimal list of Transfer, delegates nothing) and its explanatory note (repeatedly match largest debt against largest credit, transfer the smaller amount, at most non-zero-balance-count minus one transfers, sum equals sum of positive balances); remove suggest_transfers from CLS-BalanceCalculator and record there that BalanceCalculator keeps calculate_balances(flatmates, expenses) and delegates the transfer suggestion to SettlementCalculator. Add the SettlementCalculator participant and the ExpenseApp->SettlementCalculator and BalanceCalculator/SettlementCalculator->SettlementCalculator calls to design/seq_view_settle_up_suggestions.mmd (calculate_balances first, then suggest_transfers on the new class). Update the design-element traceability: CLS-SettlementCalculator realizes REQ-22, REQ-23, REQ-24; CLS-BalanceCalculator now realizes only REQ-19, REQ-20, REQ-21. No change to the requirements, since REQ-22/23/24 describe behaviour that is preserved verbatim.
- **code** src/app/calculators.py, src/app/expense_app.py: In src/app/calculators.py move the body of BalanceCalculator.suggest_transfers unchanged into a new class SettlementCalculator.suggest_transfers(balances); keep the Transfer import there. Reduce BalanceCalculator.suggest_transfers to a thin delegation (e.g. return self._settlement_calculator.suggest_transfers(balances)) and let BalanceCalculator accept an optional SettlementCalculator in its constructor (defaulting to a new one) so existing callers keep working. In src/app/expense_app.py construct the SettlementCalculator once and wire it into the BalanceCalculator (get_settle_up may keep calling the delegating BalanceCalculator.suggest_transfers or call the SettlementCalculator directly, but only one of the two ways). No change to models.py, database.py or request_handler.py; the HTTP API responses are unchanged.
- **tests** tests/test_settlement_calculator.py, tests/test_balance_calculator.py, tests/test_expense_app.py: Add a new tests/test_settlement_calculator.py that drives SettlementCalculator directly and carries the settle-up expectations: test_req_23_largest_debt_is_matched_with_largest_credit, test_req_23_at_most_nonzero_minus_one_transfers, test_req_23_single_debtor_pays_every_creditor, test_req_24_all_balances_zero_means_no_transfers, test_req_24_transfer_sum_equals_sum_of_positive_balances, test_req_24_zero_balance_flatmates_never_appear, test_req_22_transfers_bring_every_balance_to_zero. Move the corresponding REQ-22/23/24 tests out of tests/test_balance_calculator.py, leaving there the REQ-19/20 balance tests plus one delegation test proving BalanceCalculator.suggest_transfers forwards to an injected SettlementCalculator (e.g. with a spy). Keep tests/test_expense_app.py::test_req_21_deleting_an_expense_updates_every_balance and add/adjust an end-to-end settle-up test so the ExpenseApp wiring of the new class is covered.

## Resolution
✔ design updated (DesignAgent)

✔ code updated (CoderAgent)

✔ tests updated (TestRunner)

✅ Tests: 211 passed, 0 failed, 0 errors.

Requirements without tests: REQ-1, REQ-2, REQ-6, REQ-17, REQ-30, REQ-31

Design and code are in sync.

**Files changed:** design/classes.mmd, design/index.json, design/rationale.md, design/seq_view_settle_up_suggestions.mmd, src/app/calculators.py, src/app/expense_app.py, tests/test_balance_calculator.py, tests/test_expense_app.py, tests/test_settlement_calculator.py
