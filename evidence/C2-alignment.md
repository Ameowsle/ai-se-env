# C2: artefacts stay aligned under change

> Earlier runs by Amelia on 2026-12-11, before the final runs. The showcases in `showcases/` are the final runs; the artefacts of these earlier runs are in the history of PR #19 (commit 203b4ca).

Date: 2026-12-11. Model: DeepSeek v4.1 Flash via OpenRouter. Each showcase was produced with the demo runner
(`PYTHONPATH=src python -m aise.runner demo/<showcase>.txt --fresh`); every step and reply is in
`showcases/<showcase>/run-log.md`, every ticket in `showcases/<showcase>/tickets/`.

Three kinds of change, one per showcase: a design change (WG-Kasse), a hand edit of the code plus a bug ticket
(Bingo), a new requirement (Putzplan).

## WG-Kasse: a design change
Ticket (run-log step 24): "move the settle-up computation into its own class SettlementCalculator with a method
suggest_transfers(balances) ...".

- Impact analysis: the MaintenanceAgent named the design (`classes.mmd`, `seq_view_settle_up_suggestions.mmd`,
  `CLS-SettlementCalculator`, `CLS-BalanceCalculator`), the code (`calculators.py`, `expense_app.py`) and three
  test files, and stated that no requirement changes because the behaviour stays the same.
- Apply (step 25): DesignAgent, CoderAgent and TesterAgent ran in that order. 9 files changed, listed in
  `tickets/TICKET-1.md`; the full diff is `tickets/TICKET-1.diff` (694 lines).
- Afterwards: 211 tests passed, 0 failed; the drift check reported "Design and code are in sync".

## Bingo: a hand edit of the code, then a bug ticket
Hand edit (step 19): the runner adds `Bingo.reset_marks()` to `src/app/bingo_card.py`, as a developer would in the
Code tab.

- Drift (step 20): "Bingo: methods only in code: reset_marks". Found by plain code (class diagram against the AST).
- Repair (step 21, "Update design from code"): the DesignAgent added `+reset_marks()` to `design/classes.mmd` and
  changed no sequence diagram, because nothing calls the method. Design check passed, drift check: in sync.

Bug ticket (step 23): "a player who marks the same word twice gets the field unmarked again ... Marking a word must
be idempotent."

- Impact analysis: the MaintenanceAgent found that the server was already idempotent (`BingoCard.mark()` uses a set,
  an existing test passes) and that the bug was in the front end, which sends `marked = !cell.marked`. It proposed
  to sharpen REQ-12, update `seq_mark_word.mmd`, fix `player.html` and add two regression tests.
- Apply (step 24): requirement, design, front end, tests and deployment changed; 84 tests passed; design and code in
  sync. Diff: `tickets/TICKET-1.diff` (1197 lines).
- Trace after the ticket: REQ-12 → UC-4, CLS-BingoCard, CLS-GameService → `bingo_card.py`, `game_service.py` →
  4 tests `test_req_12_*`, two of them new.

## Putzplan: a new requirement
Ticket (step 26): "a flatmate can swap their chore with another flatmate once per week; both flatmates are named in
the command, and the swap is shown in the weekly table."

- Impact analysis: requirements, use case diagram (a new UC-9), classes, CLI, state and store code, tests and
  deployment, plus five questions the ticket left open (one swap per person or per household, all chores or one,
  past weeks, skipped chores, fairness).
- The developer's answer (step 27) went to the same ticket, which was analysed again (D27).
- Apply (step 28): RequirementsAgent, DesignAgent, CoderAgent, TesterAgent and DeployerAgent in that order. The
  requirements grew from 34 to 40 (REQ-35 `swap NAME NAME [WEEK]` and five rules; REQ-7, REQ-26 and REQ-31
  were changed to include swaps), a new sequence diagram
  `seq_swap_chores.mmd`, 22 files changed, diff `tickets/TICKET-1.diff` (1489 lines).
- Afterwards: 108 tests passed, design check passed, design and code in sync.

## What did not work
- Bingo: the CoderAgent also returned `design/seq_mark_word.mmd`, which the orchestrator wrote to `src/design/`.
  Fixed on the same day: the code step now ignores files of other phases and says so. The stray file was removed.
- Bingo: the fixed file `player.html` is not in the trace graph, because only Python files carry `# Implements:`
  links.
- Putzplan, first full run before the fixes of D37 and D38: the ticket changed no file at all, because the MaintenanceAgent
  returned an empty analysis. See `docs/report-notes.md` (P7).
