# C3 Usability: the developer's path through the UI

- **Date:** 2026-12-11. Screenshots of the second real Bingo run (`showcases/3-bingo`, run started 15:35 CET, DeepSeek v4.1 flash), opened in the UI afterwards.
- **How the screenshots were made:** `AISE_MOCK=1 streamlit run src/aise/ui/app.py`, showcase `3-bingo`, "Jump to phase" in the sidebar for each phase. Mock mode replays the recorded answers, so the screens show what the run produced; no screenshot is of hand-made artefacts.

## The path
Every phase has the same screen: the phase stepper on top, the agent in charge with one sentence on what to do, the phase's actions as buttons, the chat of the phase on the left and its artefact on the right. The artefact tab of the phase opens by itself.

| Phase | What the developer does | Screenshot |
|---|---|---|
| empty project | types a sentence; **Approve** is disabled until requirements exist and says why | [new-project-approve-disabled.png](img/new-project-approve-disabled.png) |
| P1 Requirements | answers the agent's questions once; gets 25 requirements plus 12 assumptions to correct; can edit `requirements.md` in place | [bingo-p1.png](img/bingo-p1.png) |
| P2 Design | reads the diagrams; "Review" lists findings with **Accept and apply** / **Dismiss** each | [bingo-p2.png](img/bingo-p2.png), [bingo-design-review.png](img/bingo-design-review.png) |
| P4 Code | the code check result (parses, every file linked, matches the class diagram); files and their `Implements:` line in the Code tab | |
| P5 Testing | per-test results with their requirement; inject a bug, run the mutation check, let the TestAnalyst explain a failure | [bingo-p5.png](img/bingo-p5.png) |
| P6 Deployment | the deployment check, then **Start the app** runs `deploy/run.sh` and shows its output; **Run Docker check** starts the container and asks the app (D43) | [bingo-p6.png](img/bingo-p6.png), [wg-kasse-docker-check.jpg](img/wg-kasse-docker-check.jpg) |
| P7 Maintenance | pastes a ticket, reads the impact analysis, applies it one artefact at a time (**Apply requirements**, **Apply design**, …) or **Discard ticket** to undo it (D53); the Tickets tab keeps the analysis and the diff; **Drift** compares code and class diagram | [bingo-p7.png](img/bingo-p7.png), [bingo-ticket.png](img/bingo-ticket.png) |
| any phase | the Trace tab follows a requirement to its code and tests (C5) | [bingo-trace-REQ-10.png](img/bingo-trace-REQ-10.png) |

![P1 after one round of questions](img/bingo-p1.png)

![The empty project: Approve is disabled and says why](img/new-project-approve-disabled.png)

In this run the developer typed three messages (the idea, the answers to the questions, the ticket) and pressed buttons for the rest: 24 steps in 19 minutes, 10 of them in one design call (step 4, 620 s).

## What we changed after using it ourselves
- **2026-12-10 (D30):** the actions moved from the sidebar to the phase they belong to; a stepper and a one-sentence guide per phase; the artefact tab opens by itself; code, requirements and diagrams can be edited in place (logged as "Hand edit" and picked up by the trace and the drift check); a traceability matrix and a graph in the Trace tab; ticket diffs; per-test results. A browser check found three bugs the offline UI tests could not see: a chat input pinned to the bottom hid the header, `class` is a Mermaid keyword so the trace graph did not render, Mermaid drew broken diagrams in hidden tabs.
- **2026-12-11 (D32), after the first real runs:** Approve is disabled while the phase has no artefact, with the reason as tooltip. Before, Putzplan was approved with 0 requirements and the run built a design on nothing.
- **2026-12-11 (D33, D35):** the UI says why no test ran ("pytest could not start (exit code 4): ...") instead of showing "0 passed, 0 failed, 0 errors", and a fix that makes the tests worse is undone with a message.

## What did not work
1. **Long waits without feedback.** The Bingo design took 620 s in one LLM call; the UI shows a spinner and nothing else. The developer cannot tell a slow model from a hung one.
2. **Open review findings are easy to forget.** The run accepted finding 1 and approved the design with three findings of severity "high" still open (the front end has no design element, the join signature contradicts the open flow, the leaderboard contradicts "the first bingo ends the round"). In P7 they are still listed with **Accept** buttons ([bingo-design-review.png](img/bingo-design-review.png)); nothing asks about them at approval.
3. **The primary button does not follow the state.** In P5, with 69 green tests, "Generate tests" is still the highlighted action; the sensible next step is Approve.
4. **Diagrams need network.** Mermaid is loaded from a CDN. Without it (or behind a proxy that blocks it) every diagram shows as source text; we had to serve Mermaid from a local copy to take these screenshots.
5. **Small things:** the tests table cuts off the file column at 1500 px; a ticket apply lists "✔ updated" per artefact in the chat, the actual changes are only in the Tickets tab.
