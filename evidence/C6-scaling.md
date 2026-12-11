# C6: three showcases end to end

Date: 2026-12-11. Model: DeepSeek v4.1 Flash. Each showcase was produced from scratch by the demo runner with one
script of developer steps (`demo/<showcase>.txt`), P1 to P7, without any manual step in between. The numbers come
from `showcases/<showcase>/stats.json`, the steps from `run-log.md`, every LLM call from `llm_calls.jsonl`.

| | Putzplan (small) | WG-Kasse (medium) | Bingo (larger) |
|---|---|---|---|
| Kind of project | CLI, JSON file | web front end, JSON API, SQLite | real time game for a lecture, host and player views |
| Developer steps in the script | 29 | 26 | 24 |
| Requirements | 40 | 32 | 30 |
| Use cases / classes / diagrams | 9 / 12 / 12 | 6 / 11 / 9 | 6 / 10 / 9 |
| Source files / lines of code | 10 / 1183 | 9 / 773 | 11 / 935 |
| Tests passing at the end | 108 of 108 | 211 of 211 | 84 of 84 |
| Injected bugs caught | 8 of 10 | 8 of 10 | 10 of 10 |
| Maintenance change | new requirement | design change | hand edit (drift) and bug ticket |
| LLM calls / model time / tokens | 19 / 21 min / 505 k | 14 / 9 min / 286 k | 16 / 12 min / 375 k |

## Observations
- Size follows the conversation, not the label: Putzplan ends largest because its ticket added a feature with six
  requirements. The planned "larger" Bingo is not much bigger in code; its services are small.
- Tokens grow with the code, because the code goes into the prompts of the CoderAgent, TesterAgent, TestAnalyst
  and MaintenanceAgent (D33). The longest single step was the Putzplan ticket: 391 s, 5 LLM calls.
- Manual interventions: none inside a run. Between runs we fixed our environment (D33 to D35 and the review
  findings in `docs/report-notes.md`); the Putzplan showcase was produced again after those fixes.

## What did not work
- The first full Putzplan run (before the fixes) stopped being useful in P5: empty failure analyses, a ticket that
  changed nothing. The second run (2026-12-11, also before the last fixes) had a false drift warning for a
  constructor and a failed automatic correction. Both are recorded in `docs/report-notes.md`.
- Three runs in parallel made single calls up to five times slower (116 s instead of 17 s for one requirements
  step), so the model times above depend on the load of the provider.
