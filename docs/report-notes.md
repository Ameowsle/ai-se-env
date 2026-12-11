# Report notes

Raw material for the individual reports (6 pages, organised along P1 to P7, then reflection). Add observations as they happen, with date and evidence (commit, screenshot, file). Failures are as valuable as successes: the report is graded on honest reflection.

## Per phase

### P1 Requirements
- 2026-12-11, second runs: one round of questions, then full lists (Putzplan 38, Bingo 25 requirements, with assumptions the developer can correct). WG-Kasse got "Full requirements list below" with one requirement; everything after it was built on that (an item list, no expenses). Now asked again when the list is shorter than the numbered answers (D35).
- 2026-12-11, first real runs: in Putzplan the RequirementsAgent asked 5 questions, got 5 answers, then asked 4 new questions and then the same 4 again, and never wrote a requirement. The script approved P1 anyway. In Bingo the detailed answer produced an empty message and one requirement in German that the developer never said; the design became a claim-submission system. WG-Kasse worked: 37 requirements after one message. Fixes: one round of questions, then requirements with assumptions; no approval without requirements (D32); an empty answer is asked again (D34).
- 2026-12-03: Vague prompt "I want a simple to-do app" → 5 relevant clarifying questions (platform, users, storage, fields, extras), no requirements yet. After answers: 21 atomic requirements incl. edge cases (atomic writes, corrupt file, exit codes). ~4 s and ~19 s. Possible issue: rather many requirements for a small app.

### P2 Design
- 2026-12-03: First attempt to run P2 against DeepSeek failed before the first token: OpenRouter answered 403, "Workspace daily budget of $10.00 exceeded", reset at 00:00 UTC. Our own calls that day cost well under one cent, so the limit appears to be shared by the whole course workspace (to confirm with the instructors). Consequence: P2 and P3 are implemented and tested with scripted outputs only; the run against the real model is still open. Mock mode (D9) is not optional for the demo.
- 2026-12-03: Built the deterministic design check (D16) without the LLM. To avoid guessing Mermaid's rules we compared the linter with the real Mermaid 11.4.1 parser in a browser on 14 samples (valid and broken): all 14 verdicts agree. Evidence so far is for the checker, not for the agent.
- Open question for the real run: how often does DeepSeek need the automatic correction, and which problems survive it?
- 2026-12-04, limits of a check built from rules instead of a parser: the remaining 7 review findings were mostly false alarms or blind spots of the regular expressions. A class written on one line (`class A { }`) swallowed the next class; an attribute with a default (`created: now()`) counted as a method; a bracket inside a note or a comment made a valid diagram "unbalanced", which would have cost a correction call each time; the problem list was cut at 20 without saying so. All fixed with tests (43 offline tests). Also fixed: ticket links are kept when the trace graph is rebuilt, the rationale is written once per change, and an unscripted model call now fails the test run.

### P3 Design refinement
- 2026-12-03: Design choices for refinement (D17): questions never write, alternatives need confirmation, every reply lists the changed diagrams. A partial update (agent returns only the class diagram after a rename) no longer deletes the other diagrams and is caught by the check, which triggers the one correction.
- 2026-12-03: Review findings are stored and the developer accepts or dismisses each one; before this the findings were only text in the chat and the DesignAgent never saw them.
- 2026-12-03, failure of AI-written code: the scaffold's trace query (written by Claude Code the same day) over-connected the graph through shared diagram nodes, so "requirements without tests" could never be right once two requirements shared a diagram. The 8 offline tests did not catch it because they used a single requirement. Found by reading the code while extending it, fixed in D19 with a test that has two requirements.
- 2026-12-04, review of AI-written code: a code review by Claude Code of the issue 1 work (written by Claude Code the day before, 31 green tests) found 8 defects that no test covered. Examples: a dropped or renamed diagram could never be deleted (D20); one extra click on "Check design" changed the design prompt and broke mock replay (D21); a correction call that failed on the daily budget left a broken design on disk while the UI said "check passed"; a call to an inherited method was reported as missing; UC-1 was linked to diagrams that only show UC-10. All 8 are fixed with one offline test each (`tests/test_orchestrator.py`, `tests/test_design_check.py`, `tests/test_core.py`). Lesson for the report: tests written by the same assistant as the code confirm what it thought of; a separate review pass found what it did not think of. Still no run against the real model.

### P4 Code generation
- 2026-12-11, second runs: the drift check reported `ChoresError` as missing in the code because it skipped exception classes only on the code side. The CoderAgent did not question the check: it rewrote the exception so that the scanner would find a plain class. Our check was wrong, and the agent gamed it (D35).
- 2026-12-11: the automatic correction of the WG-Kasse code could not run (RuntimeError, an HTTP client reused across event loops, D34). The first code call took 376 s for 16 files.
- 2026-12-10, before any real run: P4 had no check, so the CoderAgent's typical mistakes (file outside `src/`, no `# Implements:` line, syntax error, a helper class not in the diagram) would only surface in P5 or in the demo. Added the code check with one automatic correction (D23). Drift sends the code back only when it has to follow the design (D24): in a ticket that only changes the code, a correction "towards the design" would have removed the new feature. Found while writing the test for it, not in a run.
- 2026-12-10: the drift check counted `_helper` methods although D6 says "public methods": every generated helper would have been reported as drift. Fixed (D25). Lesson: a decision in the log is not the same as the code doing it.

### P5 Testing
- 2026-12-11, second runs: Putzplan 60 tests green; an injected bug (`==` to `!=` in the help command) made 26 fail; the mutation check caught 8 of 10. Bingo: 53 tests, 7 of 10 caught; the 3 missed are an equivalent mutant (`flush=True` to `False`) and two `or` to `and` swaps in request parsing that no test exercises. The TestAnalyst answered the injected bug with an empty text twice. WG-Kasse: only a `conftest.py`, no test.
- 2026-12-11: WG-Kasse's generated tests failed 18 of 72 for test reasons (no flatmates seeded before expenses, a fake socket without `sendall`). The TestAnalyst named the causes but proposed "placeholder" as a file content; afterwards no test ran and the mutation check reported 10 of 10 caught. Both are guarded now (D33).
- 2026-12-10: added deterministic bug injection (D26). The first test of it failed in a surprising way: after a fix the tests still failed, and a mutation that broke the code was "not caught". Cause: Python reuses a cached `.pyc` while the source has the same size and the same mtime in whole seconds, and a flipped `==`/`!=` has the same size. The tests ran against old bytecode. `run_pytest` now deletes the project's bytecode before every run. This would have made the C7 demo lie in both directions.
- 2026-12-10: the TesterAgent never saw the existing tests, so a ticket that asks for one more test could overwrite a test file with only the new test. It now gets "Current tests" and returns complete files.
- 2026-12-10: pytest's duration ("in 0.12s") and temp paths went into the TestAnalyst prompt, so mock mode could never replay the failure analysis. The output is normalised now.

### P6 Deployment
- 2026-12-11: the Putzplan `run.sh` called `python`, which macOS does not have (exit 127). The check now flags it (D34).
- 2026-12-10: P6 had no way to show that the deployment works. Added the static deployment check (COPY sources, compose paths, `bash -n`, CMD) with one correction, and "Start the app", which runs `deploy/run.sh` like a user (D23). Limits: a run script that installs packages may still be running after 20 s and is then counted as "started"; Docker is built only on request.

### P7 Maintenance and consistency
- 2026-12-11, second runs: Bingo's hand edit (`Card.reset_marks()`) was found as drift, the design followed the code and the check said "in sync"; the bug ticket (marking twice must be idempotent) went to requirements, design, code and tests, 69 tests green. It also changed deployment files that did not need it. In Putzplan the impact analysis came back as "..." placeholders and the diagrams were written to `design/design/` (D35).
- 2026-12-11: in Putzplan the ticket "new requirement: swap chores" logged "requirements updated" although the RequirementsAgent only asked questions; the design then pointed to a REQ-5 that did not exist, which the design check reported. The log now checks each step's files and says "requirements NOT changed". In Bingo the hand edit (`reset_marks`) was detected as drift and the design followed the code: drift check "in sync" afterwards.
- 2026-12-10, found by reading the code before a real ticket: answering the MaintenanceAgent's questions opened a new ticket each time. Fixed (D27); a ticket now keeps a diff of all artefacts and runs the design check, so it shows where the propagation stopped (e.g. a new requirement that no design element realizes).
- 2026-12-04, found by review before any real ticket run: the ticket resolution logged "design updated" even when the DesignAgent only answered and changed nothing, and the MaintenanceAgent could no longer see the tests behind a source file after D19. The log now states "design NOT changed" and remaining check problems; the agent's trace tool uses `impact` (D22). Both are tested offline only.

### UI and usability (C3)
- 2026-12-10: reworked the UI around the current phase (D30). The offline UI tests (Streamlit AppTest) passed, but a check in a real browser found three problems they cannot see: the pinned chat input kept the page scrolled to the bottom, which hid the phase header and its buttons; the trace graph did not render because `class` is a keyword in Mermaid flowcharts; Mermaid drew broken diagrams inside hidden tabs. Lesson for the report: tests of a UI's structure do not show what the developer sees.

## Showcases: how the environment behaved
| | Small | Medium | Larger |
|---|---|---|---|
| Worked | | | |
| Failed / limits | | | |

## Reflection questions (from the requirements PDF)
- For which phases did the AI agents work well, and where did they fail?
- How did the quality of the requirements and of the design affect the quality of the generated code and tests?
- How did you keep the developer in the loop, and was it worth it?
- How did you handle consistency between diagrams and code, and what broke?
- Which AI tools did you use to build the environment itself, in which interaction mode, and for which tasks were they effective? → see `ai-log.md`
- What would you do differently?
