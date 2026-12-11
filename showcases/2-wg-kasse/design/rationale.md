# Design rationale



## Change
- REQ-10 speaks of an ordering, so the ordering became an explicit operation, order_sharers, instead of an implicit assumption inside split.
- Sorting by flatmate id is deterministic, stable across restarts and matches the roster order the UI shows, so a user can predict which sharer gets the extra Rappen.
- split now documents its contract as a map sharer_id to share_rappen, which makes the sum-equals-amount guarantee checkable and keeps the caller from depending on list position.
- Calculation stays pure and derived on read (no stored balances), so REQ-21 and REQ-25 keep holding without extra write paths.
- No other diagram or element changes, because the class name, the collaborators and the API shape are untouched.

## Change
- REQ-22/23/24 describe one cohesive algorithm with no dependency on expense storage, so it gets its own class SettlementCalculator and BalanceCalculator shrinks to the per-flatmate net computation (REQ-19/20/21).
- The two computations stay separate pure steps: calculate_balances(flatmates, expenses) then suggest_transfers(balances), so the settle-up logic can be unit-tested on hand-made Balance lists without a database (tests/test_settlement_calculator.py).
- BalanceCalculator.suggest_transfers is kept as a thin delegation to SettlementCalculator so existing callers and tests keep working, exactly as the impact analysis asks; the sequence diagram shows ExpenseApp calling SettlementCalculator directly so there is only one path used in production.
- ExpenseApp wires a single SettlementCalculator instance into BalanceCalculator, so no state is duplicated and no database write is added, leaving REQ-25 and REQ-29 untouched.
- Assumption: the Transfer model and the JSON shape of the settle-up response stay unchanged, so only the class and sequence diagrams plus the code and tests move, and no requirement or other diagram changes.
- Assumption: the HTTP layer (RequestHandler) is unchanged, hence components.mmd, seq_create_expense, seq_delete_expense, seq_select_current_user, seq_view_expenses and seq_view_balances are untouched.
