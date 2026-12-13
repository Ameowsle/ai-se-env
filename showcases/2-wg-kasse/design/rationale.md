# Design rationale

Keep the class diagram as the single source of truth: every solid message in a sequence diagram must be a declared method, so the start sequence uses build_server() instead of an undeclared serve_forever().
The request loop belongs to http.server's HTTPServer, so it is documented as a note rather than modelled as a method of AppServer.
No new class or method is needed; the rest of the design already satisfies the requirement coverage check (REQ-1 to REQ-27).

## Change
- REQ-19 needs the same money rules as expenses (positive amount, Rappen, date defaulting to today), so SettlementService reuses Money instead of duplicating parsing logic.
- The amount check runs before any database access, so an invalid amount fails fast with 400 and never touches the repositories.
- The date default is expressed as a note: it is a local decision inside create_settlement(payload) and not a call to another class, so no phantom method is introduced.
- The class diagram stays the single source of truth: every solid message in seq_record_settlement (create_settlement, valid_amount, to_rappen, get_member, insert_settlement) exists as a declared method.

## Change
- TICKET-2 moves the greedy settle-up computation out of the service facade into a pure class SettlementCalculator, so the algorithm is testable on a plain balances list without repositories or database.
- BalanceService owns the balances, so it is the natural owner of the delegation point: suggest_transfers() takes no arguments, derives balances() and passes them to the calculator.
- SettleUpService is removed instead of kept as a second facade: it would only forward to BalanceService.suggest_transfers(), and the requirements are equally served with one class less. ApiRouter talks to BalanceService directly and GET /api/settle-up keeps its response shape.
- 'Fewest transfers' is interpreted as the existing REQ-18 greedy result (at most n-1 transfers, all balances zero), so no requirement text changes and the algorithm stays deterministic.
- No new module dependency, no schema change and no port/command change, so the component and start-up diagrams stay as they are.

## Change
- REQ-13 requires rejecting unknown member IDs, and REQ-9 requires the payer to be a participant, so the lookup must cover payer + all participants, not one id.
- MemberRepository.get_members(member_ids) returns only the rows it found; comparing the count with the requested ids detects every unknown id in one query instead of N queries.
- get_member(member_id) is kept because seq_record_settlement validates the two settlement parties individually.
- The unknown-id check runs before Money.split() and before insert_expense(), so nothing is written for a rejected payload (no partial expense rows).
- No other diagram changes: the component diagram and the remaining sequences already reference classes and methods that still exist.
