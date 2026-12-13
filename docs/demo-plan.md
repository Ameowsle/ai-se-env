# Demo plan for 2026-12-14 (12 minutes, strict)

The course wants most of the demo on the phases around code generation: clarifying questions, changing a diagram,
tests running, a maintenance change propagating. It must not hinge on one fragile API key. So the demo mixes short
live calls with the recorded runs in `showcases/`, and every live step can be replayed in mock mode.

## Preparation (the day before)
1. Work on a copy, so the live steps never touch the committed runs:
   `rm -rf .cache/demo-showcases && cp -R showcases .cache/demo-showcases`
2. Start the UI on the copy: `AISE_SHOWCASES_DIR="$PWD/.cache/demo-showcases" PYTHONPATH=src .venv/bin/streamlit run src/aise/ui/app.py`
3. Rehearse the whole flow below once with the real model, pasting the texts from the cheat sheet. Every answer is
   stored in `.cache/llm/`. Then reset the copy (step 1) so the stage starts from the same state.
4. Fallback on stage, in this order:
   - real model;
   - if OpenRouter fails or the shared course budget is used up: restart with `AISE_MOCK=1` in front of the
     command in step 2. The rehearsed answers replay, but only for identical steps: same texts, same order,
     same bug location;
   - the screenshots in `evidence/img/` and the evidence files;
   - a recorded video only if announced beforehand (course rule).
5. The budget is $10 a day for the whole course and resets at 01:00 CET. Rehearse the evening before, not on
   the morning of the presentation.

## Flow
| Time | Showcase | What we do | Live | Model wait |
|---|---|---|---|---|
| 0:00 to 1:00 | slide | What aise is: eight agents propose, only the orchestrator writes, the developer approves every phase; everything carries a trace id (REQ, UC, CLS); checks without the LLM around every agent | | |
| 1:00 to 3:30 | new project `demo-putzplan` | P1: paste the one sentence; the RequirementsAgent asks five questions instead of guessing. Paste the five answers; requirements with assumptions come back. Point at one assumption ("fair" = least-assigned rotation). Approve (the button stays disabled while there are no requirements) | yes | about 3 s and 20 s |
| 3:30 to 5:00 | `1-putzplan` (recorded) | Design tab: use cases, class diagram, one sequence diagram; the review findings the developer accepted or dismissed; the P3 comment that moved the JSON file into its own class (`design/rationale.md`) | no | none |
| 5:00 to 7:30 | `1-putzplan` | Sidebar "Jump to phase": P5. Run tests (134 green, seconds). Tests tab, "Inject a bug": one operator flipped, a test turns red. "Analyse failures": the TestAnalyst names the cause and proposes a fix. "Apply proposed fix": green again. Then show the last mutation check (9 of 10 caught) and say that a generated test found a real bug in generated code (C7) | yes | about 15 s |
| 7:30 to 10:00 | `3-bingo` | Code tab, `src/app/card.py`, "Edit by hand": paste the method from the cheat sheet. Drift, "Check drift": "methods only in code". "Update design from code": the class diagram follows; "Check drift": in sync. Then the recorded bug ticket: impact analysis with its question, the diff, 69 tests green. Trace tab: REQ-10 to UC-5, PlayerSession, `app.js` and its tests. Honest point: 14 of the 16 new tests pass on the buggy code too, the bug was in `app.js` | partly | about 10 s |
| 10:00 to 11:30 | slide | The three showcases side by side (C6 table) and three lessons (below) | | |
| 11:30 to 12:00 | | Buffer | | |

If a live call takes longer than 30 s, say so, switch to the recorded showcase and show the same step there.

To show a generated app running: in P7 of `2-wg-kasse` or `3-bingo` press "Run and open"; the browser opens the app on localhost:8000. It stops with "Stop the app" or when you switch phase or showcase (D42).

Optional, to show that the Docker files work: Deploy tab, "Run Docker check" (D43), about 8 s. Start Docker Desktop before and run the check once, so that the base image is loaded.

## Cheat sheet (paste, do not type: mock mode needs identical text)
- P1 sentence and answers: lines 1 and 2 of the P1 block in `demo/1-putzplan.txt`.
- Bug location in P5: the first candidate, `src/app/chore_cli.py:41` `==` → `!=`. One test turns red (`test_req_21_state_lives_in_the_file_between_runs`); "Undo injected bug" brings back 134 green. Checked on a copy of the final run, without the LLM.
- Hand edit in `card.py`, at the end of class `Card`:
  ```python
      def marked_count(self, marks):
          """How many squares of this card are marked, the free centre included."""
          return sum(self._marked_squares(marks))
  ```
  "Check drift" then reports `Card: methods only in code: marked_count` (checked on a copy, without the LLM).

## Lessons for the last slide
1. **"Done" means little until someone reads it.** Every first run ended with exit code 0, and only the run logs showed what was usable. Bingo's ticket was green with tests that do not test the bug; WG-Kasse's was red because of a wrong test, which the TestAnalyst fixed later (C2).
2. **Context belongs in the prompt, checks belong in a tool.** Tool loops, invalid JSON and an empty impact analysis disappeared once the TestAnalyst and the MaintenanceAgent got everything in their prompt instead of a tool to read files (D37, D38). The tools the agents keep are checks: each agent hands its answer in through a submit tool that checks it and gives it the problems back (D40).
3. **The checks around the LLM carry the reliability.** Design check, code check, drift check, trace and mutation check run without the LLM; every stop in the final runs was an LLM answer. What the checks do not stop is scope: in every ticket an agent changed files nobody asked for, visible only in the ticket's diff.

## Likely questions
- *Is this really a multi-agent system?* Eight agents with their own role, instructions, context and output model; seven of them check their own answer with a tool (the TestAnalyst runs the tests with its fix) and fix what the tool reports. The orchestrator decides which agent runs next and writes the artefacts, on purpose: the developer approves every phase, so the model must not jump ahead (D3, D7, D40).
- *Why DeepSeek?* Course rule: `deepseek/deepseek-v4.1-flash-1017` via OpenRouter only.
- *What does a showcase cost?* 15 to 19 LLM calls, 270k to 500k tokens, about 18 minutes of model time (C6).
- *What if the agent is wrong?* No phase ends without the developer's approval, and a ticket changes nothing until the developer applies it; the checks catch structural errors, the tests and the TestAnalyst catch wrong behaviour; the ticket diff shows every changed line.
- *Would it scale?* Maintenance is the expensive phase, because every agent gets the whole project. A ten times larger project would hit the context limit; the trace graph could give each agent only the traced part (C6).
