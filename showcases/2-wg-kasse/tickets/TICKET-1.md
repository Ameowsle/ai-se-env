# TICKET-1

Design change: move the settle-up computation into its own class SettlementCalculator with a method suggest_transfers(balances) that returns the fewest transfers; the class that computes the balances delegates to it. Update the class and sequence diagrams, the code and the tests.

## Impact analysis
None: the MaintenanceAgent gave no usable answer.

## Discarded by the developer
