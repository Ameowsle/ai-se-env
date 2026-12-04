# Report notes

Raw material for the individual reports (6 pages, organised along P1 to P7, then reflection). Add observations as they happen, with date and evidence (commit, screenshot, file). Failures are as valuable as successes: the report is graded on honest reflection.

## Per phase

### P1 Requirements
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

### P5 Testing

### P6 Deployment

### P7 Maintenance and consistency
- 2026-12-04, found by review before any real ticket run: the ticket resolution logged "design updated" even when the DesignAgent only answered and changed nothing, and the MaintenanceAgent could no longer see the tests behind a source file after D19. The log now states "design NOT changed" and remaining check problems; the agent's trace tool uses `impact` (D22). Both are tested offline only.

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
