# TICKET-2 (change_request)

Design change: move the settle-up computation into its own class SettlementCalculator with a method suggest_transfers(balances) that returns the fewest transfers; the class that computes the balances delegates to it. Update the class and sequence diagrams, the code and the tests.

## Impact analysis
Extract settle-up computation into SettlementCalculator and delegate from the balance-owning class

- **requirements** REQ-18, UC-7: No requirement text needs to change if 'fewest transfers' means the existing REQ-18 greedy result (≤ n−1 transfers). REQ-18 and UC-7 stay valid. If 'fewest transfers' means an optimal minimum-cardinality matching, REQ-18 must be changed first, because the current requirement prescribes deterministic greedy matching.
- **design** CLS-SettlementCalculator, CLS-BalanceService, CLS-SettleUpService, CLS-ApiRouter, UC-7: Update design: add CLS-SettlementCalculator with suggest_transfers(balances); make CLS-BalanceService hold a SettlementCalculator and expose a suggest_transfers()/settle_up() method that delegates with balances(). Either keep CLS-SettleUpService as a thin façade calling BalanceService.suggest_transfers(), or remove CLS-SettleUpService and update CLS-ApiRouter to call BalanceService.suggest_transfers(). Add CLS-SettlementCalculator to the traceability matrix as realizing REQ-18.
- **design** design/classes.mmd, design/components.mmd, design/seq_view_dashboard.mmd: Update the class diagram with the new class and relationships (BalanceService --> SettlementCalculator; SettleUpService --> BalanceService if retained). Update components.mmd to include SettlementCalculator in the services group. Update only seq_view_dashboard.mmd: add participant SettlementCalculator and show BalanceService delegating suggest_transfers(balances) to it, returning transfers to SettleUpService/ApiRouter.
- **code** src/app/settlement_calculator.py, src/app/services.py, src/app/app_server.py, src/app/api_router.py, CLS-SettlementCalculator, CLS-BalanceService, CLS-SettleUpService: Add src/app/settlement_calculator.py containing the greedy settle-up logic moved out of SettleUpService. Update src/app/services.py: SettlementCalculator.suggest_transfers(balances) owns the computation; BalanceService delegates to it; SettleUpService either delegates to BalanceService or is removed. Update src/app/app_server.py to instantiate and inject SettlementCalculator. Update src/app/api_router.py only if SettleUpService is removed or its public method changes; GET /api/settle-up must keep the same response shape.
- **tests** REQ-18, test_req_18_no_transfers_when_balances_are_zero, test_req_18_settle_up_matches_largest_debtor_with_largest_creditor, test_req_18_ties_are_broken_alphabetically: Update the REQ-18 tests to target SettlementCalculator.suggest_transfers(balances) or to assert that the service/balance class delegates correctly. Add focused tests such as test_req_18_settlement_calculator_returns_at_most_n_minus_one_transfers, test_req_18_settlement_calculator_leaves_all_balances_zero, and test_req_18_balance_service_delegates_to_settlement_calculator. Update wiring tests that construct BalanceService/SettleUpService/AppServer.
- **deployment** REQ-1, REQ-2, REQ-3, REQ-27: No deployment artefact change: no schema migration, no new dependency, no port/command change, no API contract change. Ship the new src/app/settlement_calculator.py module with the existing src/app tree and restart the same Python 3 process.

## Resolution
⚠️ requirements NOT changed: the RequirementsAgent changed no file in requirements.md. It answered: TICKET-2 is a design/code refactoring with no requirement-level behaviour change, so all 27 requirements stay exactly as they were (IDs stable, no text edits, no new IDs). REQ-18 and UC-7 remain valid…

✔ design updated (DesignAgent)

✔ code updated (CoderAgent)

✔ tests updated (TesterAgent)

✔ deployment updated (DeployerAgent)

❌ Tests: 107 passed, 1 failed, 0 errors.

Failing: test_req_18_settle_up_endpoint_uses_calculator_transfer_shape

Design and code are in sync.

**Files changed:** deploy/Dockerfile, deploy/docker-compose.yml, deploy/run.sh, design/classes.mmd, design/components.mmd, design/index.json, design/rationale.md, design/seq_view_dashboard.mmd, src/app/api_router.py, src/app/app_server.py, src/app/services.py, src/app/settlement_calculator.py, tests/test_api_and_frontend.py, tests/test_data_and_money.py, tests/test_expenses_and_settlements.py
