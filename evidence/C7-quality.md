# C7: quality of the generated artefacts

Date: 2026-12-11. Model: DeepSeek v4.1 Flash. Produced with the demo runner; the steps are in
`showcases/<showcase>/run-log.md`, the mutation reports in `showcases/<showcase>/tests/mutation-report.md`.

C7 asks for a generated test that fails on an injected bug and passes after the fix. The bug injector
(`tools/mutation.py`, D26) flips one operator in the generated code, without an LLM. Since D35 a bug counts as caught
only if a test fails that passed on the unchanged code.

## A real bug in generated code (Bingo, steps 11 to 13)
- The TesterAgent's tests found a real defect of the CoderAgent: 73 passed, 8 failed.
- The TestAnalyst (step 12) named the cause: in `game.py` the attribute `self.leaderboard` hides the method
  `leaderboard()`, so the leaderboard endpoint fails with a `TypeError`. It proposed a rename.
- After "Apply proposed fix": 81 passed, 0 failed.

## An injected bug (WG-Kasse, steps 15 to 17)
- Injected in `src/app/calculators.py` line 28: `index < remainder` → `index >= remainder` (who gets the extra Rappen
  when an amount does not divide evenly).
- 74 of 179 tests failed, among them `test_req_10_remainder_is_distributed_to_earliest_sharers`.
- The TestAnalyst found the inverted condition and proposed the one-character fix; after it, 179 passed.

## An injected bug (Putzplan, steps 17 to 19)
- Injected in `src/app/cli.py` line 49: `command == "add-housemate"` → `command != "add-housemate"`.
- 32 of 89 tests failed. The TestAnalyst named the inverted dispatch; after its fix, 89 passed.

## How many injected bugs the tests catch ("Try 10 bugs")
| Showcase | Caught | Not caught |
|---|---|---|
| Putzplan | 8 of 10 | `cli.py:190` (empty data path), `store.py:134` (default of `active` when a saved housemate has none) |
| WG-Kasse | 8 of 10 | `calculators.py:58` (`or` → `and` in the guard for no debtors or creditors); `request_handler.py:139`, the check that keeps file requests inside the static folder |
| Bingo | 10 of 10 | none |

The WG-Kasse gaps are concrete findings about the tests: no generated test sends a path outside the static folder,
so a broken path traversal guard would go unnoticed.

## What did not work
- First full run, before D33 and D35: the TestAnalyst returned an empty cause, and "10 of 10 caught" counted two
  tests that had failed before any bug was injected. Both fixed on 2026-12-11, see `docs/decisions.md`.
- Only operator flips are injected; missing logic is not simulated.
