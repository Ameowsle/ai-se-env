# C6 End to end and scalability: three showcases side by side

- **Date:** 2026-12-11. The final real run of each showcase, model `deepseek/deepseek-v4.1-flash-1017`, plus what the two earlier rounds of the same day showed.
- **Produced by:** `PYTHONPATH=src .venv/bin/python -m aise.runner demo/<showcase>.txt --fresh` (resumed with `--from <step>` where noted). The numbers are the summary tables at the end of each `showcases/<showcase>/run-log.md` and `llm_calls.jsonl` (one line per LLM call).

## The final runs
| | Putzplan (small) | WG-Kasse (medium) | Bingo (larger) |
|---|---|---|---|
| What it is | CLI, JSON file | web front end, JSON API with `http.server`, SQLite | real-time web game: game service, word lists, polling front end |
| Run | 3rd, 16:20 CET | 3rd, 16:04 CET | 2nd, 15:35 CET |
| Reached | P7, all 28 steps | P7, all 26 steps | P7, all 24 steps |
| Requirements / use cases | 28 / 12 | 27 / 10 | 25 / 8 |
| Classes / diagrams | 9 / 16 | 15 / 9 | 5 / 9 |
| Source files / lines | 12 / 905 | 18 / 1527 | 10 / 1487 |
| Tests (functions / cases), passing | 116 / 134, all | 63 / 108, all (107 after the ticket; the wrong test was fixed later, C2) | 69 / 69, all |
| Mutation check (recorded run, P5) | 9 of 10 caught | 7 of 10 | 7 of 10 |
| Mutation check (final showcase, stricter rule D46) | 8 of 10 | 7 of 9, 1 not counted | 7 of 10 |
| Ticket | new requirement: applied, 134 green | design change: applied at the second attempt, 107 of 108 green | bug: applied, 69 green |
| LLM calls / tokens | 19 / 497k | 19 / 496k | 15 / 270k |
| Model time | 18.5 min | 17.8 min | 18.9 min |
| Slowest single call | CoderAgent in the ticket, 249 s | TesterAgent, 303 s (117k output tokens) | DesignAgent, 620 s |
| Manual interventions | resumed once at step 15 after D37 | resumed twice at step 16 (the second time after D37); the first ticket discarded and steps 24 to 26 run again after D38 | none |

Line counts include the front-end files (D36). Bingo's run happened before D36; its 1487 lines were counted afterwards from the same files.

## Where the LLM work goes
| Phase | Putzplan tokens | WG-Kasse tokens | Bingo tokens |
|---|---|---|---|
| P1 Requirements | 11k | 7k | 7k |
| P2/P3 Design | 96k | 72k | 33k |
| P4 Code | 33k | 67k | 32k |
| P5 Testing | 106k | 160k | 55k |
| P6 Deployment | 18k | 18k | 16k |
| P7 one ticket | 233k | 173k (22k of it the empty first ticket) | 127k |

## What we see
1. **"Larger" is not larger in code.** Bingo (meant as the largest) has the fewest classes and about as many lines as WG-Kasse; Putzplan, the smallest idea, got 9 classes and 16 diagrams. The size of the result depends as much on how much the agents elaborate (12 assumptions in Bingo's P1, 11 sequence diagrams in Putzplan's P2) as on the problem.
2. **Maintenance is the expensive phase.** One ticket cost about half of Putzplan's and Bingo's tokens (233k of 497k, 127k of 270k) and a third of WG-Kasse's, because every agent on the way (requirements, design, code, tests, deployment) gets the whole project in its prompt. This grows with the project: the CoderAgent's ticket call alone read 36k tokens for 905 lines of code. How much the agents rewrite matters as much: for WG-Kasse's refactoring the CoderAgent wrote 6k tokens in 14 s, for Putzplan's new command 61k tokens in 249 s. We expect a project ten times larger to run into the model's context limit this way; the agents would then need only the traced part of the project, which the trace graph could provide.
3. **Single calls are slow and unpredictable.** One design call took 620 s, one test generation 303 s with 117k output tokens. Nothing in the UI shows progress during such a call (C3).
4. **The deterministic checks scale, the LLM does not.** Design check, code check, drift check, trace and mutation check take seconds on all three projects (the mutation check, which runs the suite ten times, about two minutes); every problem that stopped a run was an LLM answer (see below).

## What broke, round by round
| Round | Putzplan | WG-Kasse | Bingo | What we changed |
|---|---|---|---|---|
| 1st, 14:38 CET | P1 asked questions three times; the script approved 0 requirements; everything after built on nothing | the code correction crashed ("Event loop is closed"); the TestAnalyst's fix "placeholder" broke the suite, then the mutation check reported 10 of 10 caught; the ticket left 21 failing tests | an empty P1 answer plus one invented German requirement; the "design" was a claim-submission system | D32 to D34 |
| 2nd, 15:14 CET | through P7, but the ticket analysis was "..." placeholders | 1 requirement for 5 numbered answers; stopped correctly at P5 (no tests) | through P7 (the run in this table) | D35; two defects in our own checks found |
| 3rd, 16:04 CET | P1 to P4 clean, stopped at the TestAnalyst (tool loop); after D37 through P7 | P1 to P4 clean, stopped at the TestAnalyst (invalid JSON, twice, also on resume); after D37 through P7, but the ticket got an empty impact analysis; after D38 through | not run again | D37 (resumed), then D38 for the ticket |

Every round ended with exit code 0 or with a clean stop; only reading `run-log.md` showed whether the run was usable. Each round cost one to two hours of diagnosis and fixes in our tool, not in the generated projects.
