# C7 Artefact quality: injected bugs, mutation checks and our own critique

- **Date:** 2026-12-11. Third real runs of Putzplan and WG-Kasse (resumed at the analysis step after D37), second real run of Bingo; model `deepseek/deepseek-v4.1-flash-1017`.
- **Produced by:** the demo scripts (`inject-bug`, `analyse`, `fix`, `mutation 10` in P5; see `showcases/*/run-log.md`). Injected bugs and mutants are made by `src/aise/tools/mutation.py` without the LLM: one flipped operator in the generated code. The mutation reports are `showcases/*/tests/mutation-report.md`.

## 1 A bug the generated tests found by themselves · Putzplan, steps 14 to 16
Before any bug was injected, 1 of 104 generated tests failed: `test_req_21_state_lives_in_the_file_between_runs`. The TestAnalyst (121 s) found the cause in the code, not in the test: `ChoreCli.run` always set the data path to its default `chores.json` and so overwrote the store the test had injected; the state went to the project folder (the stray `showcases/1-putzplan/chores.json` is that file). Its fix, a complete new `chore_cli.py`, was applied by the orchestrator and kept because the tests got better: **104 passed**. A real bug in generated code, found by a generated test, explained and fixed by an agent.

## 2 Injected bugs
| | Putzplan (steps 17 to 19) | WG-Kasse (steps 15 to 17) |
|---|---|---|
| Bug | `chore_cli.py:43` `if argument == "--file":` → `!=` | `api_router.py:23` `if method == "GET":` → `!=` |
| Tests that catch it | 1 of 104: `test_req_21_state_lives_in_the_file_between_runs` | 13 of 102, e.g. `test_req_11_all_required_api_endpoints_are_available`, `test_req_12_unknown_routes_and_ids_return_404_json` |
| TestAnalyst | "`_has_file_argument` returns True for almost every argv, so every run calls `set_data_path("chores.json")`" (14 s) | "The method check in ApiRouter.dispatch is inverted: every request whose method is not GET is sent to route_get, while every GET falls through to a 405" (8 s) |
| Fix applied, re-run | 104 passed | 102 passed |

Both analyses name the exact line and the mechanism, in the words of the code. In both runs the analyst's fix repaired the injected bug itself, so the following `undo-bug` step had nothing left to undo.

## 3 Mutation checks (10 mutants each, no LLM)
| Showcase | Caught | Not caught | Why not |
|---|---|---|---|
| Putzplan | 9 | `chore_state.py:67` `if stamp > latest` → `<=` | The tie-break "longest time since the last assignment" (REQ-6) is never decisive in a test. |
| WG-Kasse | 7 | `services.py:129` `creditor_index += 1` → `-= 1` (settle-up); `request_handler.py:75` `if length <= 0` → `>`; `config.py:35` `or` → `and` for the host variable | The settle-up tests use two creditors, and Python's index -1 is then the same element as index 1: the mutant is wrong but indistinguishable. No test sends a request through the HTTP handler. |
| Bingo | 7 | `main.py:62` and `main.py:106` `or` → `and`; `main.py:179` `flush=True` → `False` | No test starts the HTTP server (the last one is harmless). The trace shows the same gap: REQ-18, the HTTP JSON API, is the one requirement without a test. |

**One cause is ours.** The TesterAgent's instructions say "Tests need no network and no running server: test the classes behind a server directly" (`src/aise/agents/tester.py`). That keeps the tests fast and offline, and it is why the entry layer (HTTP handler, server `main.py`) is where mutants survive in both web showcases.

## 4 Our critique of the artefacts

### Bingo: Requirements
- Good: 25 single "shall" sentences with type, priority and id; the agent asked five questions once, then turned twelve open points into assumptions the developer can correct (for example "Join codes are 6 characters ...", "Joining stays open until the first bingo").
- REQ-12 and REQ-14 contradict each other: the first bingo ends the round, yet the leaderboard lists "the winning players in the order their bingos were verified". It can only ever hold one name. The RequirementsAgent did not see it; the DesignReviewer did (finding 3, severity high), and the run left it open.
- REQ-23 names "starting" a game as a host action, but no requirement, use case or method starts a game (review finding 7).
- REQ-13 ("within two seconds on their phone") and REQ-22 ("within 500 ms at the target load") are measurable only end to end and under load. Both got tests that cannot check them (below).

### Bingo: Diagrams
- The design check passed and the class diagram matches the code exactly (drift check: in sync), but the reviewer found 4 high findings: marks after the end of the round (accepted and applied), a join signature that contradicts the open flow, the leaderboard contradiction, and no design element for the front end. Three high findings stayed open, because the script (like a hurried developer) accepted only the first.
- The front end is not in the class diagram, so REQ-15 and REQ-17 are realized by no class, and the trace reached `app.js` only after D36.

### Bingo: Tests
- **69 green tests, but the ones for the bug ticket do not reproduce the bug.** We put the 69 tests after TICKET-1 on the code before TICKET-1 (`patch -R` with `tickets/TICKET-1.diff`): 67 pass, 2 fail. 14 of the 16 tests the ticket added pass on the buggy version, among them all 10 new tests named for REQ-10 such as `test_req_10_repeated_mark_cannot_lose_a_bingo`: the server's `mark` was already idempotent, the bug was in `app.js`. Only two regex checks on the JavaScript source (`test_req_9_second_tap_on_a_marked_square_does_not_remove_the_mark`, `test_req_25_frontend_has_an_explicit_unmark_action`) fail on the old code; they read the source and never run it, and they are skipped when the static files are missing.
- **Non-functional tests that test nothing non-functional.** `test_req_22_poll_request_answers_within_500_ms` calls `get_state` once, in process, with one player, and asserts `< 0.5 s`. `test_req_13_other_players_see_winner_in_poll_state` measures the same in-process call against "two seconds on their phone". Neither has load, HTTP, polling or a browser.
- **Mutation check: 7 of 10 caught.** The three survivors are all in `src/app/main.py`, the HTTP layer: `parsed.path or "/"` → `and`, the nickname default `or` → `and`, and `flush=True` → `flush=False` (equivalent for the tests, it only changes buffering). No test starts the HTTP server, which is also why the trace lists REQ-18 (HTTP JSON API) as the one requirement without a test. Two tools, one gap.

### Putzplan and WG-Kasse
- **Requirements, good:** questions first, then complete lists with assumptions (C1). WG-Kasse turned "the fewest transfers" into an honest assumption: the greedy algorithm needs at most n-1 transfers, "a globally minimal number of transfers is not guaranteed in pathological cases".
- **Requirements, wrong:** WG-Kasse's assumptions say "No automated test suite, deployment setup, HTTPS, backups or export features are part of v1", in a tool whose P5 and P6 generate exactly those. The RequirementsAgent does not know the process it is part of.
- **Design reviews are useful and mostly ignored.** Putzplan's reviewer found 4 high findings (e.g. a removed housemate cannot be re-activated, skipped assignments have no status), WG-Kasse's 3 (e.g. an expense and its shares are written in several statements without a transaction). The scripts accepted one finding each; the code generators covered some of the rest on their own (Putzplan's `Assignment` got a status, its tests check re-activation), but nobody checks which.
- **Tests, naming:** 9 of Putzplan's 116 test functions are named after sequence diagrams (`test_seq_assign_chores_prints_the_week_table`); they test useful flows but are invisible in the trace, which links tests by `test_req_<n>_`.

## What did not work
1. **The TestAnalyst failed in every earlier round:** a fix that was the text "placeholder" (round 1, the suite went to 0/0/0 and the mutation check said 10/10), an empty answer twice (round 2), a tool loop and invalid JSON (round 3, first attempt). Each time the orchestrator caught it (D33 rollback, D34/D35 empty-answer checks, D37 no tools); the results above are from the attempt after D37.
2. **A fix is a whole file.** The analyst returns complete files; the orchestrator keeps them only if the tests get better, but a rewritten file can change more than the bug. We did not review each fix line by line.
3. **A mutation score is a lower bound on weakness, not proof of strength:** Bingo's 7 of 10 says nothing about the bug that was really reported later (the front end), because mutants are made only in Python files.

## Earlier runs: quality of the generated artefacts

> Earlier runs by Amelia on 2026-12-11, before the final runs. The showcases in `showcases/` are the final runs; the artefacts of these earlier runs are in the history of PR #19 (commit 203b4ca).

Date: 2026-12-11. Model: DeepSeek v4.1 Flash. Produced with the demo runner; the steps are in
`showcases/<showcase>/run-log.md`, the mutation reports in `showcases/<showcase>/tests/mutation-report.md`.

C7 asks for a generated test that fails on an injected bug and passes after the fix. The bug injector
(`tools/mutation.py`, D26) flips one operator in the generated code, without an LLM. Since D33 a bug counts as caught
only if a test fails that passed on the unchanged code.

### A real bug in generated code (Bingo, steps 11 to 13)
- The TesterAgent's tests found a real defect of the CoderAgent: 73 passed, 8 failed.
- The TestAnalyst (step 12) named the cause: in `game.py` the attribute `self.leaderboard` hides the method
  `leaderboard()`, so the leaderboard endpoint fails with a `TypeError`. It proposed a rename.
- After "Apply proposed fix": 81 passed, 0 failed.

### An injected bug (WG-Kasse, steps 15 to 17)
- Injected in `src/app/calculators.py` line 28: `index < remainder` → `index >= remainder` (who gets the extra Rappen
  when an amount does not divide evenly).
- 74 of 179 tests failed, among them `test_req_10_remainder_is_distributed_to_earliest_sharers`.
- The TestAnalyst found the inverted condition and proposed the one-character fix; after it, 179 passed.

### An injected bug (Putzplan, steps 17 to 19)
- Injected in `src/app/cli.py` line 49: `command == "add-housemate"` → `command != "add-housemate"`.
- 32 of 89 tests failed. The TestAnalyst named the inverted dispatch; after its fix, 89 passed.

### How many injected bugs the tests catch ("Try 10 bugs")
| Showcase | Caught | Not caught |
|---|---|---|
| Putzplan | 8 of 10 | `cli.py:190` (empty data path), `store.py:134` (default of `active` when a saved housemate has none) |
| WG-Kasse | 8 of 10 | `calculators.py:58` (`or` → `and` in the guard for no debtors or creditors); `request_handler.py:139`, the check that keeps file requests inside the static folder |
| Bingo | 10 of 10 | none |

The WG-Kasse gaps are concrete findings about the tests: no generated test sends a path outside the static folder,
so a broken path traversal guard would go unnoticed.

### What did not work
- First full run, before D33, D37 and D38: the TestAnalyst returned an empty cause, and "10 of 10 caught" counted two
  tests that had failed before any bug was injected. Both fixed on 2026-12-11, see `docs/decisions.md`.
- Only operator flips are injected; missing logic is not simulated.
