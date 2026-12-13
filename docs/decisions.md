# Design decisions

Every design decision about the environment, including the ones we changed later. The final report must explain "the design choices you made and the ones you changed along the way", so entries are never deleted: a changed decision gets `Status: superseded by Dn`.

Format: **Dn Title** · Date · Status, then Context / Decision / Why / Consequences.

---

**D1 Own orchestration with the OpenAI Agents SDK** · 2026-12-03 · accepted, refined by D40
- Context: We need a multi-agent system, not "a fixed script with a few prompts" (C4).
- Decision: Own orchestrator + agents built with the OpenAI Agents SDK. Coding agents like Codex or Claude Code are not the core of the environment.
- Why: We can explain every agent, tool and handoff. The SDK is model agnostic (any OpenAI-compatible endpoint) and supports structured outputs and tools.
- Consequences: More own code than wrapping an existing coding agent.

**D2 LLM: DeepSeek v4.1 Flash via OpenRouter** · 2026-12-03 · accepted
- Context: Course disabled the OpenAI keys and provides one OpenRouter key per group with a daily budget.
- Decision: `deepseek/deepseek-v4.1-flash-1017` for all agents.
- Why: Allowed model, 1M context, tool calls and structured outputs, very cheap.
- Consequences: Daily limit can stop development or the demo → D9 (cache + mock mode).

**D3 Agents propose, the orchestrator persists** · 2026-12-03 · accepted
- Decision: Agents return Pydantic objects (structured output). Only the orchestrator writes files and updates the trace graph.
- Why: Deterministic, testable without LLM, every write passes one place where traceability is maintained.
- Consequences: Agents cannot freely edit files; tool use is limited to reading (`read_file`, `trace`) and running tests.

**D4 UML in Mermaid** · 2026-12-03 · accepted
- Why: Text that agents can read and write, rendered directly in the UI, diffable in git.
- Consequences: Mermaid has no native use case diagram → approximated with a flowchart.

**D5 Traceability through IDs and code annotations** · 2026-12-03 · accepted
- Decision: `REQ-n`, `UC-n`, `CLS-Name`, `# Implements:` comments, test names `test_req_<n>_*`. The trace graph is rebuilt from these annotations after every change.
- Why: Hand edits by the developer are picked up automatically (C2, C5).
- Consequences: Relies on the LLM keeping the annotations; missing ones show up as "requirements without tests/classes".

**D6 Deterministic drift detection** · 2026-12-03 · accepted
- Decision: Class diagram vs. Python AST is compared by plain code, not by an LLM.
- Why: Reliable and explainable; the LLM is only used to repair drift, in the direction the developer chooses.
- Consequences: Only classes and public methods, only Python.

**D7 Developer stays in control: approval gate and clarifying questions** · 2026-12-03 · accepted
- Context: Guest lecture 16.11.: "how much do you ask back to the user" and "who decides what is good enough" are design decisions.
- Decision: Every phase ends only on *Approve*. The RequirementsAgent asks up to 5 questions when something changes the design and makes minor assumptions explicit instead of asking.
- Why: Counters vibe coding (C5); the developer decides what is good enough, not the agent.
- Consequences: Slower than full automation; more clicks in the demo.

**D8 Role of the AI: assistant that proposes** · 2026-12-03 · accepted
- Context: Guest lecture: every tool implicitly gives the AI a role (peer, subordinate, expert).
- Decision: Agents propose and explain (rationale, review findings, impact analysis); the developer accepts, edits or rejects.
- Consequences: The UI always shows the agent name and its reasoning next to the artefact.

**D9 Cache every LLM answer, replay in mock mode** · 2026-12-03 · accepted
- Why: Daily budget (D2) and "the demo must not depend on a single fragile API key" (requirements PDF).
- Consequences: Replay only works for the exact same sequence of inputs.

**D10 Attribution: agents as git authors** · 2026-12-03 · accepted (opt-in)
- Context: Guest lecture: can you tell in a commit whether the developer or an agent wrote the code?
- Decision: With `AISE_AUTOCOMMIT=1`, approved artefacts are committed with the producing agent as author and `Approved-by: developer`.
- Consequences: Hand edits by the developer appear as normal commits, so the history shows who wrote what.

**D11 Ticket-based maintenance with impact analysis** · 2026-12-03 · accepted
- Context: Guest lecture: maintenance is usually ticket based; how much the human is involved is a design decision.
- Decision: A ticket first produces an impact analysis (which artefacts change, in which order). Nothing changes until the developer clicks *Apply ticket*; then requirements → design → code → tests → deployment are updated, tests and drift check run.
- Consequences: Mixed human/AI process instead of full automation.

**D12 Streamlit UI** · 2026-12-03 · accepted
- Why: Chat + artefact tabs in pure Python, fast to build; a polished UI is secondary per the requirements.

**D13 Showcases chosen to cover one kind of change each** · 2026-12-03 · accepted (medium chosen in D31)
- Context: C2 asks for one change of each kind (requirement, design, code). C6 asks for three projects of increasing size; the larger one should expose limits.
- Decision: small = Putzplan-Roulette (CLI, requirement change, live demo); medium = tbd (design change); larger = Buzzword-Bingo Live (real time, several services; hand edit detected as drift, plus a bug ticket).
- Why: Vague, everyday descriptions force the RequirementsAgent to ask questions; the three maintenance changes together cover C2 instead of repeating the same kind three times.
- Consequences: The generated bingo app must work without an API key (fixed word list), LLM-generated cards are optional.

**D14 Evidence index per grading criterion** · 2026-12-03 · accepted
- Decision: `evidence/README.md` lists, per criterion C1 to C7, what we show, where, and whether it is done. Evidence files are only created from real runs.
- Why: With 11 days left we build towards what can be shown; the index doubles as checklist for demo and report.

**D15 Issues, branches and CI for our own work** · 2026-12-03 · accepted
- Decision: One GitHub issue per task with a criterion label, branch per issue, pull request, GitHub Actions runs the offline tests on every push.
- Why: Two people work in parallel with AI assistants that change many files; issues split the work, CI catches breakage, the history shows who did what for the reports.
- Consequences: Slight overhead; tiny fixes may go straight to `main`.

**D16 Design check in plain code, one automatic correction, then a warning** · 2026-12-03 · accepted, refined by D40
- Context: LLM-written Mermaid often fails to render or contradicts itself across diagrams (C7), and P3 demands that a change stays consistent across all diagrams.
- Decision: After every design change `tools/design_check.py` checks Mermaid structure, that every sequence participant is an actor or a class, that every call in a sequence diagram is a method of the class diagram, and that every requirement is realized. Problems go back to the DesignAgent exactly once. What remains is shown to the developer, who may ask for a fix or approve anyway.
- Why: Deterministic and explainable; one retry bounds cost and time; the developer, not the agent, decides what is good enough (D7).
- Consequences: The Mermaid check is a set of rules, not a parser (validated against Mermaid 11.4.1 on 14 samples); other syntax errors only show in the browser. The strict participant rule may reject sensible diagrams with helper participants.

**D17 A question never changes the design** · 2026-12-03 · accepted
- Context: P2 requires that the developer can ask why or request an alternative. An LLM that returns the full design with every answer can change it by accident.
- Decision: The DesignAgent labels its output `create`, `update` or `answer`. For `answer` the orchestrator writes nothing, whatever the agent returned. An alternative is described first and applied only after the developer confirms. Every reply lists the diagrams that changed.
- Consequences: Relies on the agent classifying the request correctly; a wrong `answer` is harmless, a wrong `update` is visible in the list of changed diagrams.

**D18 `design/index.json` next to the Mermaid files** · 2026-12-03 · accepted
- Decision: The Mermaid files stay the design the developer reads and edits. `index.json` adds what Mermaid cannot hold: the kind of each diagram and the use cases and classes with the requirements they realize.
- Why: The check and the trace graph need this information on disk, not only in the agent's last answer.

**D19 Trace queries follow link direction** · 2026-12-03 · accepted, refines D5
- Context: The first trace query walked links in both directions transitively. Two requirements shown in the same class diagram then counted as related, and a requirement without a test was reported as covered.
- Decision: `downstream` (requirement to class to file, requirement to test) and `upstream` (file to class to requirement). Coverage uses downstream only.
- Consequences: From a source file the Trace tab shows its classes and requirements, not sibling tests.

**D20 A diagram is deleted only when the agent names it** · 2026-12-04 · accepted, refines D17
- Context: An update may return only the diagrams it touched, so the orchestrator keeps the others (D17). A code review showed the downside: a dropped or renamed diagram stayed on disk and failed the design check forever.
- Decision: `DesignResult.removed` lists the ids of diagrams to delete. Nothing else is deleted on an update.
- Why: A diagram that is missing from a partial answer must not be read as "delete it".
- Consequences: Relies on the agent filling `removed`; a forgotten id shows up as a stale diagram in the next check.

**D21 The DesignAgent sees only its own conversation with the developer** · 2026-12-04 · accepted, refines D9 and D17
- Context: The design prompt contains the recent chat so that "yes, do that" works. Results of buttons (check, review, approve, dismiss) were part of it, so one extra click changed the prompt, and mock mode (D9) found no cached answer.
- Decision: The history holds only what the developer typed and what the DesignAgent answered.
- Consequences: A typed "apply finding 2" has no context; review findings are accepted with their button. Replay still needs the same typed messages in the same order.

**D22 A separate trace query for maintenance** · 2026-12-04 · accepted, refines D19
- Context: With directional queries (D19) a source file no longer led to its tests, so the MaintenanceAgent could leave tests out of an impact analysis.
- Decision: `impact(id)` goes up to the requirements behind a node and takes everything below them. The Trace tab and the coverage queries keep the strict `trace`.
- Consequences: Two queries to explain instead of one. A class that realizes several requirements pulls in the tests of all of them, which is intended.

**D23 Code and deployment get the same check-and-correct-once loop as the design** · 2026-12-10 · accepted, extends D16, refined by D40
- Context: P4 to P6 had no check at all. Typical LLM mistakes (a file without `# Implements:`, a syntax error, a `COPY requirements.txt` of a file that does not exist) would only show up later, or in the demo.
- Decision: After P4 a plain-code check runs: the code parses, every file has an `# Implements:` line, and the code matches the class diagram. After P6: every `COPY` source and compose path exists, `run.sh` parses (`bash -n`), the Dockerfile has a `CMD`. Problems go back to the agent once; the rest is a warning. "Start the app" runs `deploy/run.sh` (exit 0, or still running after 20 s for a server).
- Why: Same pattern as D16, so one sentence explains all three phases. Running the app is the only real proof that a deployment "works" (P6).
- Consequences: At most one extra LLM call per phase. Docker images are built only on request (`Build Docker image`), because Docker may not be installed.

**D24 Drift follows the design in P4, but the developer picks the direction in P7** · 2026-12-10 · accepted, refines D6
- Context: With D23 the code check would send drift back to the CoderAgent. In a ticket that changes only the code, that would undo the change instead of updating the diagram.
- Decision: Drift is a code-check problem only when the code has to follow the design: in P4, after "Update code from design", and in a ticket that changed the design first. Otherwise drift is reported with the two repair buttons.
- Consequences: A ticket whose impact analysis leaves out the design ends with visible drift, which is honest and shows where propagation stopped.

**D25 Drift compares public names only** · 2026-12-10 · accepted, refines D6
- Context: D6 says "classes and public methods", but the code also counted `_helper` methods, so any generated helper would show as drift. Exception classes are rarely in a class diagram.
- Decision: Methods and classes whose name starts with `_`, and classes derived from `...Error`/`...Exception`, are ignored on both sides.
- Consequences: A private method shown in the diagram (`-validate()`) is not checked.

**D26 Injected bugs as a deterministic tool (C7)** · 2026-12-10 · accepted
- Context: C7 asks for "a generated test failing on an injected bug and passing after the fix". Editing code by hand during the demo is slow and error prone.
- Decision: `tools/mutation.py` flips one operator or constant in the code (`<` to `>=`, `True` to `False`, ...), in place, so comments stay. "Inject a bug" keeps the bug and runs the tests, so the TestAnalyst can explain it and propose a fix (P5 loop). "Try 10 bugs" runs the tests against 10 bugs spread over the code, one at a time, and writes `tests/mutation-report.md`: a quality number per showcase for C6/C7.
- Why: Deterministic, explainable in two sentences, no LLM cost. A bug that no test catches is a concrete finding about test quality.
- Consequences: Only operator-level bugs. Found on the way: Python trusts a cached `.pyc` while size and mtime (whole seconds) match, which a flipped `==`/`!=` has, so the old code was tested. `run_pytest` now deletes the project's bytecode before each run.

**D27 A message to a pending ticket answers it** · 2026-12-10 · accepted, refines D11
- Context: Every message in P7 opened a new ticket, so answering the MaintenanceAgent's questions created TICKET-2.
- Decision: While a ticket is pending, a message is appended as `Developer: ...` and the same ticket is analysed again. A ticket can also be discarded. Applying a ticket stores `tickets/TICKET-n.diff` (all artefacts before and after) and runs the design check, so a new requirement that no design element realizes is reported.
- Consequences: To open a second ticket, apply or discard the first.

**D28 One-click actions and a demo runner with the same fixed texts** · 2026-12-10 · accepted, refines D9 and D21
- Context: Mock replay (D9) needs the exact same prompts. Typed variants ("go", "generate code please") break it; three showcases by hand cost time we do not have.
- Decision: The UI's main action per phase sends a fixed text (`QUICK` in `orchestrator.py`). `python -m aise.runner demo/<showcase>.txt` drives the orchestrator with one developer step per line (`say ...`, `approve`, `inject-bug`, ...), through the same methods as the UI. Every step, reply, duration and LLM call goes to `showcases/<name>/run-log.md`, a summary to `stats.json`; it stops at an error and resumes with `--from N`. `--fresh` moves the old folder to `.cache/old-showcases/`.
- Why: Reproducible showcases, a recorded cache for the mock-mode fallback, and raw evidence for C1, C2, C6, C7.
- Consequences: Scripted answers are written before the questions are known; when the agent asks something else, the answer may not fit. That is visible in the log and part of the evaluation.

**D29 Log every LLM call; retry once on an unparsable answer** · 2026-12-10 · accepted
- Decision: `_run` appends agent, phase, seconds and tokens to `showcases/<name>/llm_calls.jsonl`. When the answer does not fit the output model (`ModelBehaviorError`) it asks once more. Error messages say what to do (budget used up, key missing, step not recorded).
- Why: C6 asks how the environment behaves as projects grow; calls, time and tokens per showcase answer that with numbers.

**D30 UI built around the current phase** · 2026-12-10 · accepted, refines D12
- Context: Trying the UI ourselves (C3): actions sat in the sidebar, the artefact for the current phase had to be searched, code and diagrams could not be edited in the UI, and the chat of all phases mixed together.
- Decision: A phase stepper and a header with the agent in charge and one sentence on what to do; the actions of the phase above the chat (drift repair in a "Drift" popover); the matching artefact tab opens by itself; the chat shows the current phase (toggle for all). Code and Mermaid can be edited in place (logged as "Hand edit"). Trace tab: a traceability matrix, a graph of the selected node, and the code of its classes and tests. Tickets show their diff; the Tests tab shows per-test results with their requirement and the bug tools. A browser check found three problems the offline UI tests could not see: a chat input pinned to the bottom kept the page scrolled down and hid the header; `class` is a keyword in Mermaid flowcharts, so the trace graph did not render; Mermaid drew broken diagrams in hidden tabs. All three fixed.
- Consequences: `.streamlit/config.toml` sets the theme. Mermaid still comes from a CDN, so diagrams need network.

**D31 Medium showcase: WG-Kasse** · 2026-12-10 · proposed, to be confirmed by both of us
- Context: D13 left the medium showcase open; the assignment suggests "an expense tracker with a database and a web front end".
- Decision: WG-Kasse, shared expenses of a flat share: web front end, JSON API with `http.server`, SQLite, settle-up with the fewest transfers. Its maintenance change is a design change (extract a `SettlementCalculator`).
- Why: Fits the flat-share theme of the small showcase, has several components and persistent data, and a design change that has to reach code and tests (C2).

**D32 A phase is approved only when its artefact exists** · 2026-12-11 · accepted
- Context: First real runs (2026-12-11). In Putzplan the RequirementsAgent answered three times with questions only; the script approved P1 anyway, so the design, code and tests were built on no requirements and the run "succeeded" without showing anything.
- Decision: `approve` refuses a phase without its artefact (P1 requirements, P2/P3 a class diagram, P4 code, P5 tests, P6 deployment files) and says why. The UI disables the Approve button and shows the reason; the runner stops at a refused approval. The RequirementsAgent now asks one round of questions only, then writes the full list and turns open points into assumptions the developer can correct.
- Why: The developer approves every phase (D4); an approval of nothing is no approval. Asking forever is as unhelpful as guessing.

**D33 The orchestrator checks a fix before keeping it; bugs go only into green tests** · 2026-12-11 · accepted, refines D26
- Context: In WG-Kasse the TestAnalyst proposed `expenses.py` with the content "placeholder". After the fix not a single test ran (pytest could not import the conftest), and the report said "0 passed, 0 failed, 0 errors". The mutation check then counted all 10 bugs as "caught", because every run failed anyway.
- Decision: A fix is applied, tested and undone when fewer tests pass than before or nothing runs any more. pytest's exit code is kept: when no test ran, the report counts an error and says why (e.g. "pytest could not start (exit code 4): ModuleNotFoundError ..."). "Inject a bug" and the mutation check first run the tests and refuse unless they are green. The TestAnalyst now gets the code and the failing test files in its prompt.
- Why: Agents propose, the orchestrator checks (D2). A quality number from a broken suite is worse than none.

**D34 One HTTP client per agent run; an empty answer is asked again once** · 2026-12-11 · accepted, refines D29
- Context: The automatic code correction in WG-Kasse failed with `RuntimeError`, and each run ended with "Event loop is closed". Each agent call runs in its own event loop (`asyncio.run`), but the correction reused the agent, and with it an HTTP client bound to the previous, closed loop. In Bingo, DeepSeek answered the detailed P1 message with an empty message and one invented requirement in German ("Kein KI-/Claim-Check"); the design that followed was a claim-submission system.
- Decision: `_run` gives every run a fresh model from `llm.model_session()` and closes its client when the run ends. An answer of the RequirementsAgent, TestAnalyst, DesignReviewer or MaintenanceAgent whose `message` (or `cause`) is empty is asked once more; tokens of both calls are logged. Answers that carry files (code, tests, design) are not repeated for an empty message: they are long and costly.
- Why: Both failures are invisible in offline tests with stand-in agents; they only showed with the real model.
- Consequences: A deployment script that calls `python` failed on macOS (exit 127). The deployment check now flags `python` in shell scripts and the DeployerAgent is told to use `python3`.

**D35 Answers are checked for completeness and placeholders; two checks of our own were wrong** · 2026-12-11 · accepted, refines D33 and D34
- Context: Second real runs, with D32 to D34. Putzplan and Bingo went through P1 to P7. WG-Kasse got "Full requirements list below" with one requirement for five numbered answers, built an item list instead of an expense tracker, and stopped correctly at P5 because the TesterAgent returned only a `conftest.py`. Other answers held placeholders: an impact analysis made of "..." and "REQ-...", a TestAnalyst answer without text. Two defects were ours: a diagram id echoed as a path ("design/classes.mmd") was written to `design/design/classes.mmd.mmd`, and the drift check skipped exception classes in the code but not in the diagram, so it reported "ChoresError only in design". The CoderAgent then rewrote `ChoresError` as `class ChoresError:` re-bound with `type()` to pass the check, instead of questioning it.
- Decision: P1 asks once more when the list has fewer requirements than the developer's message has numbered points. P5 asks once more when no `tests/test_*.py` file has a test function; the TestAnalyst is not called when pytest collected nothing. "...", "placeholder", "TODO" count as empty (D34); a placeholder impact analysis is not kept as a plan and a ticket without analysis cannot be applied. Diagram ids are normalised to the file name. An exception class drawn in the diagram and defined in the code is in sync.
- Why: Checks that catch a broken answer and ask once are cheap; an answer that only looks complete costs a whole run. A wrong check is worse than none: the agent optimises for passing it.

**D36 Front-end files are part of the trace and of the size** · 2026-12-11 · accepted, refines D29
- Context: Writing the C5 evidence for Bingo. The bug of its ticket (a second tap unmarked a word) was in `src/app/static/app.js`, which the ticket fixed, but the trace of REQ-10 did not show that file: only `# Implements:` comments in `.py` files were read. The generated `app.js`, `index.html` and `style.css` carried their own `// Implements:`, `<!-- Implements: -->` and `/* Implements: */` comments, so the information was there. The size of a showcase also counted Python only (Bingo: 569 instead of 1487 lines).
- Decision: `Implements:` is read in any of these comment forms, in `.py`, `.js`, `.ts`, `.html`, `.css` and similar source files under `src/`, and only ids (REQ-n, UC-n, CLS-Name) are taken from it. The size of a showcase counts the same files.
- Why: A trace that hides the file where the bug was cannot connect the developer to the code (C5).

**D37 The TestAnalyst gets no tool; failed LLM calls are counted** · 2026-12-11 · accepted, refines D33 and D34; tools refined by D40
- Context: Third real runs, with D32 to D36. Putzplan and WG-Kasse went through P1 to P4 cleanly (26 and 27 requirements, 104 and 102 tests) and both stopped at the first TestAnalyst call in P5. In Putzplan, one generated test failed and the analyst called its `read_file` tool until the turn limit (`MaxTurnsExceeded`, 12 turns). In WG-Kasse, after the injected bug, its answer was not the expected JSON, twice (`ModelBehaviorError`), and again when the step was resumed. In the second runs the same agent had answered with an empty text. The TestAnalyst and the MaintenanceAgent are the only agents with both a tool and a structured answer, and the analyst already got the code and the failing tests in its prompt (D33). The run log said "0 LLM call(s)" for these steps although they ran for 20 s: only successful calls were logged.
- Decision: The TestAnalyst has no tool; its prompt has the pytest output (shortened to 15,000 characters, start and end), the code, the failing test files and the conftest files. Every LLM call is logged, a failed one with its error and the tokens it used ("failed LLM calls" in the size table), and the model's raw answers of a failed run are kept in `.cache/llm/failed/` to see why it failed.
- Why: The simplest change that removes both failure modes: no tool, no loop. The MaintenanceAgent keeps its tools for now: its impact analysis worked in three of four runs and needs the trace.

**D38 The MaintenanceAgent gets no tools; agents see the front-end code** · 2026-12-11 · accepted, refines D37; tools refined by D40
- Context: Third real runs, resumed with D37. Putzplan finished all 28 steps, including the new-requirement ticket. WG-Kasse finished P5 and P6, but its design-change ticket (extract a `SettlementCalculator`) got no usable impact analysis, even when asked twice, so nothing was changed. The MaintenanceAgent was the last agent with tools (`read_file`, `trace`) and a structured answer; it had failed the same way in the second Putzplan run (placeholders). Looking at its prompt we also found that the code section of every agent prompt held `.py` files only: no agent ever saw `app.js`, which explains why the Bingo ticket rewrote the whole front end (347 lines out, 549 in) to fix one function.
- Decision: The MaintenanceAgent has no tools. Its prompt holds the ticket, the requirements, the design, all source files and the traceability matrix (per requirement: design elements, files, test names). The code section of every agent prompt holds all source files of D36, not only Python.
- Why: Same reason as D37, and an agent can only change code it has seen.
- Consequences: Prompts of projects with a front end change, so their recorded P4 to P7 answers no longer replay in mock mode; the UI still shows their state.

**D39 A ticket is linked to what it created** · 2026-12-11 · accepted, refines D25
- Context: Writing C2 and C5. The trace links a ticket to the ids its impact analysis names, but only to ids that exist at analysis time. So the trace did not know that REQ-27 of Putzplan came from TICKET-1, and the Bingo ticket had no link to `app.js`, the file it fixed.
- Decision: After a ticket is applied, it is also linked to everything that is new in the trace (requirements, use cases, classes, files, tests) and to every source file it changed.
- Why: "Where did this requirement come from?" is a question the trace should answer (C5).

**D40 Agents check their own answer with a submit tool** · 2026-12-11 · accepted, refines D1, D16, D23, D37 and D38
- Context: After D37 and D38 no agent had a tool any more: each agent was one LLM call with a structured answer, and the orchestrator called every check. That worked in the final runs, but it comes close to "a fixed script with a few prompts in it" (C4), and the course hint asks for external actions as tools that the agents call. The two failures behind D37 and D38 were specific: an agent that explored with `read_file` until the turn limit, and a structured answer next to a tool that did not parse or came back empty.
- Decision: Every agent that produces an artefact (Requirements, Design, Coder, Tester, TestAnalyst, Deployer, Maintenance) hands its answer in through one tool, `submit_<artefact>`, whose parameters are its output model (`agents/selfcheck.py`). The tool runs the deterministic check of the phase on the proposal, in memory or in a temporary copy of the project (`Workspace.sandbox`), and returns the problems; the TestAnalyst's tool runs the tests with its fix. The agent may hand in twice; the run ends after an accepted answer or the second one, without another model call (`tool_use_behavior`, `tool_choice=required`). The tool writes nothing: the orchestrator writes the last answer and checks it again (D3). There are no read tools and no structured output next to the tool. If the run gives no usable answer (an error, plain text, an empty answer), the agent answers without a tool as before and the orchestrator corrects once (D16, D23). `AISE_SELF_CHECK=0` switches the tools off. The DesignReviewer keeps no tool: it produces no artefact.
- Why: The agent sees the result of the check and decides how to fix it, which is what a tool is for (C4); the check itself stays plain code (D6, D16). The budget is the same as before, at most two checked answers per artefact, so cost and time do not grow. The fallback keeps the state of the final runs one switch away, three days before the demo.
- Consequences: Tested offline in the real Agents SDK loop with a stand-in model (12 tests), and with DeepSeek in one Putzplan run from P1 to P7 (2026-12-11, after D41): DeepSeek accepted `tool_choice=required`, every agent handed in through its tool (17 self-checks), and every first answer passed, so a second answer was never needed in a real run yet; the TestAnalyst's two fixes were tested in a copy before the developer saw them. The TesterAgent's check also asks for `test_req_<n>_` names (WG-Kasse: 63 of 108 tests linked to a requirement) and for tests that pytest can collect and start; a failing assertion is not a problem, it may have found a bug. Self-checked answers are cached separately (`*-checked.json`), so recorded runs without self-checks still replay in mock mode. The orchestrator still decides which agent runs next: no handoffs.

**D41 pytest runs with the project as its root** · 2026-12-11 · accepted, fixes D33
- Context: First real run with D40 (Putzplan in `.cache/d40-showcases/`): "Analyse failures" stopped with "ValueError: Path escapes the workspace: /cache/d40-showcases/1-putzplan/tests/test_week.py". pytest looks for a configuration above the folder it runs in, found our own `pyproject.toml` and made the repository its root, so every test file was reported relative to the repository. Under `showcases/` that gave `showcases/1-putzplan/tests/...`, a path that does not exist in the project: in all earlier real runs the TestAnalyst got none of the failing test files D33 promised it (only the conftest files), and the Tests tab named files that do not exist. Under `.cache/`, where the demo plan puts its copy of the showcases, the dot of `.cache` made it an absolute path and the analysis crashed. The offline tests could not see it: their projects live in a temporary folder with no configuration above.
- Decision: `run_pytest` gives pytest an empty configuration and the project as its root (`-c`, `--rootdir`). The analysis takes only failing test files that exist in the project, so a report from before this fix does not stop it.
- Consequences: pytest output names `tests/...` instead of `showcases/<name>/tests/...`, so recorded TestAnalyst answers from older runs do not replay in mock mode; the rehearsal before the demo records new ones. An offline test runs a project inside `.cache/` below a `pyproject.toml` with a pytest section.

**D42 "Run and open" keeps the generated app running for the developer** · 2026-12-11 · accepted, extends D23
- Context: Trying P6 ourselves: "Start the app" ran `deploy/run.sh` and reported "still running after 20 s", but localhost:8000 showed nothing, because the smoke test stops the app after 20 s by design (D23). A developer who wants to click through the generated app had to start it in a terminal.
- Decision: Next to the smoke test, P6 and P7 have "Run and open": the UI starts `deploy/run.sh` in the background (`deploy_check.start_live`), waits until the app answers on its port (a URL it prints, or the port from the run script, the compose file or the Dockerfile), shows the link and opens it in the browser. "Stop the app" stops it with everything it started. The app also stops when the developer switches showcase or phase and when aise ends, so no forgotten server keeps its port. If the port is taken and the run script sets it with a variable (`FLATSHARE_PORT="${FLATSHARE_PORT:-8000}"`), the app gets a free port instead. A command-line app simply ends; its output is shown.
- Why: The developer should see the software they built without leaving the environment (C3), and in the demo a finished showcase can be shown running from P7 without a jump back to P6. Only the UI and the deployment tool change: no agent, no prompt, so recorded runs still replay in mock mode.
- Consequences: The app runs as a child of the UI process, one per showcase. `AISE_OPEN_BROWSER=0` keeps the browser closed (the UI tests use it).

**D43 Docker check: build, start, ask over HTTP, remove** · 2026-12-12 · accepted, extends D23 and D42
- Context: P6 generated a Dockerfile and a compose file, but nothing ever started them: the static check reads them, "Build Docker image" stops after the build, and the smoke test runs `deploy/run.sh` outside Docker and counts "still running after 20 s" as started, also for a server that answers nothing. Another group of the course starts its stack in Docker and asks the health URLs; we took the idea, not the code.
- Decision: "Run Docker check" in the Deploy tab (P6 and P7, `tools/docker_check.py`, no LLM) builds the images, starts the stack with Docker Compose, asks the app over HTTP until it answers (at most 45 s), keeps the end of the container log, and removes everything again. It asks the path of the stack's own health check, else `/`. Without a compose file the Dockerfile becomes a stack of one service with its `EXPOSE` port (or the port of D42). A stack without a port is a command-line app and passes when its container ends with exit code 0. The check runs on a copy of the project and isolates the stack: own Compose project, free host ports, no fixed container, image or volume names, no restart policy.
- Why: Only a request shows that a server works. An open port does not, because Docker opens it before the app listens. The isolation lets the check run next to a started app on port 8000 and keeps it away from the developer's own containers, images and data. No agent and no prompt changed, so recorded runs still replay in mock mode.
- Consequences: The result is information for the developer, not a gate, and does not go back to the DeployerAgent. If Docker is missing or not running, the tab says so and the check does not count as failed. The button is not shown in P1, because the P1 chat is part of the RequirementsAgent's prompt. The smoke test, "Build Docker image" and "Run and open" are unchanged.

**D44 Generated code runs without our API key** · 2026-12-12 · accepted, extends D23 and D41
- Context: The generated tests (`run_pytest`), the smoke test and "Run and open" started the generated code with our whole environment, so `OPENROUTER_API_KEY` and our `AISE_*` settings were readable by code a model wrote. A generated test or run script could print the key into a log or send it anywhere.
- Decision: `tools/testing.clean_env` builds the environment for every process that runs generated code: ours without variables starting with `OPENROUTER_`, `AISE_`, `OPENAI_` or `ANTHROPIC_`. `run_pytest`, `smoke_run`, `start_live` and every `docker` call of the Docker check use it: Compose fills `${OPENROUTER_API_KEY}` and a bare `- OPENROUTER_API_KEY` from its own environment, so a compose file the model wrote could otherwise pass our key into a container. The Docker check also strips host access from the stack (host network, PID and IPC namespace, privileges, bind mounts outside the copy of the project).
- Why: Code from a model is untrusted input. The key costs money and is shared by the whole course, so the cheapest safe rule is that generated code never sees it.
- Consequences: A generated project that needs its own key must read it from a variable with another name, which the developer sets. An offline test runs a generated test and a run script that fail if they can see the key.

**D45 An update keeps every requirement the developer did not name** · 2026-12-12 · accepted, refines D35
- Context: In a ticket run with the real model ("the target can also be a percentage"), the RequirementsAgent returned only the changed REQ-1 instead of the complete list, and the orchestrator wrote that list: 30 of 31 requirements were gone, and requirements.md held REQ-1 twice. Design, code and tests were still updated, so the run looked successful apart from 15 red tests. The instructions ask for the complete list, but no code checked it, and every test name `test_req_<n>` depends on the ids staying.
- Decision: `submit_requirements` reports current requirements that the answer leaves out although the developer's message (in a ticket: the instruction with the impact analysis) does not name their id, so the agent can hand in the complete list. Whatever answer is kept, the orchestrator merges it by id with the current list: a requirement the answer dropped without being named stays, a duplicated id keeps its last entry, and the reply says which requirements were kept.
- Why: Losing requirements silently breaks the trace and every later phase. Keeping them is safe, because the developer sees the list and can still remove one by naming its id or editing requirements.md.
- Consequences: Removing a requirement needs its id in the message ("remove REQ-3"); a sentence like "drop the export feature" leaves the old requirement in place, with the warning. An offline test reproduces the run.

**D46 Comparisons move their boundary; only a failed test counts as caught** · 2026-12-12 · accepted, refines D26 and D33
- Context: The mutation check flipped `<` to `>=`, which any test of a typical value catches, and it counted every run that was not green as caught, also a timeout or tests that could not even be collected. Both made the score look better than the tests are.
- Decision: A comparison moves its boundary by one: `<` to `<=`, `<=` to `<`, `>` to `>=`, `>=` to `>`; the other swaps stay. A bug counts as caught only when the tests ran and at least one failed (`mutation.verdict`). A timeout or a run in which pytest collected nothing is "not counted" and shown apart: "8 of 9 caught (1 more not counted ...)".
- Why: The score is our evidence for test quality (C7), so it must not be easier to reach than real bugs are to find. Off-by-one at an edge is the typical bug that generated tests of typical values miss.
- Consequences: The same tests score lower. Rerun on copies of the final showcases: Putzplan 8 of 10 (before 9), Bingo 7 of 10 (unchanged); WG-Kasse needs green tests first, since its ticket left one wrong test (after that test was fixed: 7 of 9, 1 not counted). The committed reports in `showcases/` keep the old scoring until a showcase is run again. The demo's injected bug (`==` to `!=`) is unchanged. Checked again when merging: Putzplan's final code scores 8 of 10 with the old rule too; the 9 of 10 was measured in P5, before the ticket changed the code, so the difference comes from the code and not from the new rule.

**D47 One target platform for every agent; declared gaps do not count as verified** · 2026-12-12 · accepted, refines D5 and D26
- Context: Bad inputs with the real model (2026-12-12): for "An iPhone app in Swift" the RequirementsAgent asked about GPS metrics and iOS versions, and for "Mach mir eine App" followed by "Egal, entscheide du" it chose a React and TypeScript app with localStorage. The DesignAgent and the CoderAgent then built Python anyway; one file said in a docstring "localStorage in the browser (here: a local JSON file)". All 55 tests passed, so the trace showed REQ-1 "runs entirely in the browser" as covered by passing tests, and nobody was warned.
- Decision: `agents/platform.PLATFORM` says what aise can build (Python 3, standard library, a command-line program or a local web app with a Python server, files or SQLite) and ends the instructions of the Requirements, Design, Coder, Tester and Deployer agents. The RequirementsAgent names a request outside it and asks for a buildable form. The CoderAgent returns `deviations` and the TesterAgent `gaps`: a requirement id and a reason each. The orchestrator shows them in the reply and keeps them in the state. `verification()` gives each requirement one verdict: verified (it has tests and all pass), failing, no test, partly tested (a declared test gap) or not met (a declared deviation). "Requirements verified: X of N" follows every test run and is in `stats.json`.
- Why: A green test says only that the test passed, not that the requirement is met. An agent that knows the limits can say so early, and a gap it declares is evidence instead of a hidden comment.
- Consequences: Rerun of the two inputs: the iPhone request is named as not buildable and the agent offers a local web app or a command-line program; "Egal, entscheide du" now leads to a local Python web app with SQLite. Recorded answers without the new fields still replay (the fields default to empty). Gaps were first replaced by each code or test generation; D50 changed that, a gap now stays until the agent resolves it.

**D48 An approved phase goes out of date when what it is built from changes** · 2026-12-12 · accepted, refines D2 and D25
- Context: An approval stayed forever. After the developer went back and edited the requirements or the design, or edited a file by hand, the later phases kept their check mark, although their artefacts were built from the old version. The brief asks that the developer approve every phase, which means little if the approval no longer fits what is on disk.
- Decision: Each phase has inputs (`UPSTREAM`): the design is built from the requirements, the code from the requirements and the design, the tests from those and the code, the deployment from the design and the code. When a phase is approved, and whenever its agent writes its artefact anew, the orchestrator stores a fingerprint of its inputs (`state.basis`). `stale_phases()` lists the approved phases whose inputs no longer match. The phase strip marks them with ⚠ instead of ✓, a warning under it names them, and `stats.json` counts them. Approving the phase again, or generating its artefact again, makes it current.
- Why: Alignment under change (C2) needs to say what is no longer aligned. A fingerprint of the files is plain code and also catches hand edits and ticket steps that changed one artefact but not the ones built from it.
- Consequences: Out of date is information, not a block: the developer decides whether to regenerate or to approve again. A ticket that changes the code but not the deployment leaves P6 out of date, which is what it should show. Showcases approved before this change have no fingerprints and show nothing until a phase is approved again.

**D49 Every functional must requirement needs a test before the tests are accepted** · 2026-12-12 · accepted, refines D40
- Context: In the real runs, requirements without any test were listed only after the tests had run ("Requirements without tests: REQ-2", "REQ-27, REQ-28"), so the TesterAgent never learned about them and the developer approved P5 with untested must requirements.
- Decision: `submit_tests` also reports every functional requirement with priority must that no test named `test_req_<n>_<what>` covers, in the proposal together with the tests already on disk. The agent can add the missing tests in its second answer. Should and could requirements and non-functional requirements are not required to have a test.
- Why: A must requirement without a test cannot be verified at all; asking the agent while it writes the tests is the cheapest moment, and the budget stays at two checked answers.
- Consequences: The check uses only test names, like the trace (D5): a test with the right name that tests something else still counts. What is left after the second answer is shown as before.

**D50 A declared gap stays until the agent says it is resolved** · 2026-12-12 · accepted, fixes D47
- Context: Found while merging D47: every answer of the CoderAgent or TesterAgent replaced the list of declared gaps. After a small change ("rename a variable") the agent has no reason to declare an old gap again, so the gap was gone and the requirement counted as verified although nothing about it had changed.
- Decision: A gap stays until the agent names its id in the new field `resolved`; a gap declared again gets the new reason. The prompt lists the current gaps ("Declared gaps"), only if there are any.
- Why: The same rule as for diagrams (`removed`) and requirements (D45): what an answer does not mention stays. Forgetting to resolve a gap makes the count too low, which the developer sees; losing one made it too high, which nobody sees.
- Consequences: Without gaps the prompts are unchanged, so recorded runs still replay. The developer can end a gap by telling the agent that the requirement is met now.

**D51 A dark UI that shows who works, what to decide and the steps behind each answer** · 2026-12-12 · accepted, refines D3 and D40
- Context: The UI showed the phase as a row of pills, the agent in charge as one heading and every action as a plain button. Which agents had run, what the checks said and what the developer had to decide next was spread over the tabs, and an answer in the chat did not show which model runs were behind it.
- Decision: `ui/look.py` builds the look from the orchestrator's state, `ui/app.py` uses it: a dark theme (violet accent, warm glow, Geist for the interface, Source Serif 4 for headings, Geist Mono only for code, line icons instead of emojis); a phase stepper with a line and, under each phase, the agents that work in it; a compact decision card that says in one sentence what to do next, with the deterministic check results of the phase as chips, the actions and a highlighted Approve button (the guide text is a tooltip, a disabled button looks disabled); an agent map, shown on request with a switch in the sidebar, with the orchestrator as an orb and a light line to each of the eight agents (the one in charge glows, the others show their runs, time and tokens from `llm_calls.jsonl`); a hint in the empty requirements tab that the description goes into the chat; under each answer the steps behind it. For the steps, `ChatMessage.steps` keeps the LLM runs logged since the last chat message (agent, time, tokens, self-check submissions, error), and mock mode adds a "replayed" step. Mermaid and the trace graph use dark colours.
- Why: Usability (C3) and transparency: the developer sees at a glance which agent is in charge, what the checks found and what to decide, and can open the steps of an answer instead of trusting it. The agent map also shows the architecture (C4) in the live demo. Labels and flows of the buttons stay the same, so the UI tests and the rehearsed mock replay still work.
- Consequences: A first try showed the agent map always; it repeated the stepper and pushed the chat down, so it is now off by default, and the agents stand under their phase in the stepper. The card's phase title repeated the stepper and was replaced by the next step. Emojis and the monospace labels looked out of place and were replaced. In a first test the chat input was below the screen, so a small script fits the chat box to the window (stepper, card, chat and input on one screen) and the chat takes half the width; the approval card is left out while it has nothing to offer (P1 before the first requirement); the requirements are shown to read, and the editor with its Save button only after 'Edit requirements by hand', because Save was mistaken for Approve. A developer typed `req-1 …` into the empty requirements editor, hence the hint. Steps exist only for answers given after this change; the recorded showcases show none. The UI is still Streamlit: the map is HTML and CSS, no 3D. Fonts come from Google Fonts; offline, the browser falls back to system fonts.

**D52 A failing check is red, but approval remains a developer decision** · 2026-12-13 · accepted, refines D51
- Context: The decision card could say "Ready" while a test, drift or design check had failed.
- Decision: Build the badge after the phase chips. Missing requirements show "Your turn"; a red check shows "Checks failing – review before approving"; stale earlier phases stay orange; otherwise the badge is ready. Docker-not-running is neutral, while Docker or application failures are red. The 1280 px layout shrinks phase steps and tab gaps, and the Trace and Tests tabs add clearer presentation.
- Why: Failing evidence should be visible at a glance, without turning a warning into an automatic approval lock.
- Consequences: A red check can coexist with an enabled Approve button. This is intentional: the developer reviews the evidence and decides whether to approve or fix it.

**D53 A ticket is applied one artefact at a time** · 2026-12-13 · accepted, refines D27
- Context: "Apply ticket" ran the RequirementsAgent, DesignAgent, CoderAgent, TesterAgent and DeployerAgent in one go. The developer saw the result only at the end, although every other phase waits for the developer's approval before the next one starts.
- Decision: The ticket's plan is the artefacts its impact analysis names, in the order of the phases. "Apply <artefact>" (`apply_ticket_step`) runs one agent and says which files it changed; the developer checks them and applies the next step. After the last step the ticket closes as before: design check, tests, drift check, trace links, diff. "Discard ticket" undoes every step already applied: the files, the trace graph and the checks it changed are set back to how they were before the first step. While steps are applied, a new chat message does not analyse the ticket again. "Apply all steps" (`apply_ticket`, and the `apply` step of the demo scripts) still runs every step left at once.
- Why: Developer control (C1, C3): a change is approved where it is made, phase by phase, like the first pass through P1 to P6. Undo makes rejecting a step cheap.
- Consequences: The agents get the same prompts in the same order in both ways, so recorded runs still replay. The project as it was before the first step is kept in `.state.json` until the ticket is closed or discarded.

**D54 The generated project gets a README written by plain code** · 2026-12-13 · accepted
- Context: A generated project had requirements, design, code, tests and deployment, but nothing that told a reader how to start it or what it is. That was only in the chat (the DeployerAgent's "how to run") and in the comments of `deploy/run.sh`.
- Decision: `Orchestrator.readme()` writes `README.md` in the project folder after every action, as soon as there are requirements: what the developer asked for (the first message of P1), how to start it (`deploy/run.sh`, Docker Compose or the Dockerfile, the run command of the CoderAgent, the DeployerAgent's `how_to_run`, now kept in the state), how to run the tests and the result of the last run, each requirement with its priority and verification status (D47), and what each folder holds.
- Why: The project should be usable without aise (C6), and a reader of the submission sees each showcase's state at a glance. Plain code, not an agent: the facts are already in the artefacts, it costs no LLM call, it cannot invent a command, and it never goes out of date.
- Consequences: The README is not an artefact of a ticket and is not sent to any agent, so prompts and recorded runs are unchanged. A hand edit of it is overwritten at the next step; the header says so.

