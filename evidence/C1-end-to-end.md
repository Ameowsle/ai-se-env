# C1 Phases beyond coding: Putzplan-Roulette from one sentence to a maintained release

- **Date:** 2026-12-11, third real run of `demo/1-putzplan.txt` (started 16:20 CET, resumed at step 15 at 16:38 CET), model `deepseek/deepseek-v4.1-flash-1017` via OpenRouter.
- **Showcase:** `showcases/1-putzplan`, a command-line tool that assigns flat-share chores fairly every week, with a hall of shame.
- **Produced by:** `PYTHONPATH=src .venv/bin/python -m aise.runner demo/1-putzplan.txt --fresh`, then `--from 15` (see "What did not work"). The runner types the developer's messages and presses the same buttons as the UI; every reply is in `showcases/1-putzplan/run-log.md`. No artefact was written by hand.

## What happened, phase by phase

| Step | Phase | What the developer did | What came back | Time |
|---|---|---|---|---|
| 1 | P1 | One sentence: "a small command-line tool for our flat share that assigns cleaning chores fairly every week, with a hall of shame" | No requirements yet: five questions (how housemates and chores are defined, what "fair" means, where the state lives, how a skip is reported, which commands and output) | 3 s |
| 2 | P1 | Answered the five questions in one message | 26 requirements and 8 assumptions to check, e.g. "fair" as least-assigned rotation with ties broken by longest time since the last assignment, idempotent weekly assignment, `chores.json` in the working directory | 19 s |
| 3 | P1 | Corrected one assumption (removed housemates keep their history and hall-of-shame record) | REQ-2 became a soft delete, REQ-6 excludes removed housemates from balancing, REQ-24 to REQ-26 added (re-adding a removed name, empty flat share, reports for removed housemates) | 19 s |
| 4 | P1 | Approve | | |
| 5 | P2 | Generate the design | 11 use cases, 8 classes, 11 sequence diagrams (one per command), a component view; design check passed | 64 s |
| 6 | P2 | "Why did you choose these classes? Is there a simpler alternative?" | An explanation ("the six classes", there are eight) and a simpler alternative (fold the planner and the state into the service) with its cost; a question does not change the design | 3 s |
| 7 | P2 | Review | 11 findings (4 high), e.g. the `--file` option reaches no class, a removed housemate cannot be re-activated, skipped assignments have no status | 79 s |
| 8 | P2 | Accept finding 1 | `--file` wired from the CLI through the service to the store, a new sequence diagram for it, 14 diagrams updated; design check passed | 72 s |
| 10 | P3 | "Keep reading and writing the JSON file in a class of its own, so that the rotation can be tested without files." | A `StateStore` port with `JsonStateStore` as its implementation, injected into the service; an in-memory test store in the component view | 47 s |
| 12 | P4 | Generate the code | 12 files, 759 lines, standard library only; code check passed at the first attempt (parses, every file linked, matches the class diagram) | 129 s |
| 14 | P5 | Generate and run the tests | 88 test functions (104 test cases) in 8 files; 103 passed, 1 failed: `test_req_21_state_lives_in_the_file_between_runs` | 97 s |
| 15 | P5 | Analyse | Cause found in the code: `ChoreCli.run` always set the data path to its default `chores.json`, overwriting the store the test had injected, so the state went to the project folder. A complete fixed `chore_cli.py` | 121 s |
| 16 | P5 | Apply the fix | Applied, tests re-run: 104 passed (the orchestrator keeps a fix only if the tests get better) | 1 s |
| 17 to 19 | P5 | Inject a bug (no LLM), analyse, apply the fix | `if argument == "--file"` → `!=` in `chore_cli.py`; 1 test fails; the TestAnalyst names the inverted check; after its fix 104 passed (details in C7) | 16 s |
| 21 | P5 | Mutation check, 10 bugs (no LLM) | 9 of 10 caught; the survivor is in the "longest time since last assignment" tie-break | 129 s |
| 23, 24 | P6 | Generate the deployment, start the app | `deploy/Dockerfile` and `deploy/run.sh` (no compose file: one component); deployment check passed; `deploy/run.sh` ran and exited 0, printing the usage | 18 s |
| 26 | P7 | Ticket: "a flatmate can swap their chore with another flatmate once per week; both flatmates are named in the command, and the swap is shown in the weekly table" | Impact analysis: a new REQ-27, wording changes to REQ-5, REQ-7, REQ-11, REQ-14, REQ-20; UC-12 and a `seq_swap_chores` diagram; the classes and files to change; the tests to add; plus six questions (per housemate or per pair? only the current week? what if a chore is already done?) | 8 s |
| 27 | P7 | Apply the ticket | Requirements, design, code, tests and deployment updated in that order (5 LLM calls); 134 passed, 0 failed; drift check: in sync | 421 s |
| 28 | P7 | Drift check (no LLM) | Design and code are in sync | |

## Result
| | |
|---|---|
| requirements | 28 (26 from P1, REQ-27 and REQ-28 from the ticket) |
| use cases, classes, diagrams | 12, 9, 16 |
| source files, lines of code | 12, 905 (standard library only) |
| tests | 134 cases from 116 test functions, all passing; 107 functions linked to a requirement |
| deployment | `deploy/Dockerfile`, `deploy/run.sh`, started successfully |
| LLM | 19 calls, 497k tokens, 18.5 minutes of model time; the developer typed 6 messages |

The ticket diff is `showcases/1-putzplan/tickets/TICKET-1.diff` (1736 lines, 18 files); C2 discusses it.

## The deployment runs in Docker
"Run Docker check" (D43) on the generated `deploy/` files of the three showcases, 2026-12-12, Docker 29.6, files unchanged:

| Showcase | Started from | Result |
|---|---|---|
| Putzplan | `Dockerfile` | the container ran and exited with code 0 (command-line app, prints its help) |
| WG-Kasse | `docker-compose.yml` | `GET /` on container port 8000: HTTP 200 |
| Bingo | `docker-compose.yml` | `GET /api/topics`, its own health check, on container port 8000: HTTP 200 |

![The Docker check in the Deploy tab](img/wg-kasse-docker-check.jpg)

## What did not work
1. **The first attempt stopped in P5.** At step 15 the TestAnalyst called its `read_file` tool until the turn limit (`MaxTurnsExceeded`). In WG-Kasse the same agent answered with text that was not the expected JSON. Both agents with tools had failed before (empty answers, placeholders). We removed the TestAnalyst's tool and put the files into its prompt (D37), then resumed the same run at step 15; steps 1 to 14 were not repeated. `run-log.md` keeps both attempts.
2. **The run log said "0 LLM calls"** for the failed step although it took 27 s: failed calls were not logged. They are now, with their error (D37).
3. **The ticket's questions were not answered.** The MaintenanceAgent asked six good questions; the script applied the ticket right away, so the agents chose the answers themselves (per housemate, current week only, removed housemates rejected). They are written down as testable rules in REQ-27, and REQ-28 was added without being asked for. A developer in the UI would answer first; the tool does not insist.
4. **Small inaccuracies:** the DesignAgent spoke of "the six classes" when there were eight; the stray `chores.json` in the showcase folder was written by the CLI bug before the TestAnalyst's fix; 9 test functions are named after sequence diagrams (`test_seq_...`) and are not linked to a requirement.

## Earlier run: P1 to P3 with DeepSeek

> Earlier runs by Amelia on 2026-12-04, before the final runs. The showcases in `showcases/` are the final runs; the artefacts of these earlier runs are in the history of PR #19 (commit 203b4ca).

Status: a first development run of P1 to P3 (below). The full showcase run P1 to P7 with the demo runner follows.

### P1 to P3 with DeepSeek, 2026-12-04

- **Project:** Putzplan-Roulette (development run for issue 1, not yet the showcase run of issue 8).
- **Model:** `deepseek/deepseek-v4.1-flash-1017` via OpenRouter, no mock mode. 11 calls, 10 answered, 1 failed.
- **Artefacts:** the run folder is kept on Amelia's machine in `.cache/runs/2026-12-04-issue-1/` (not in git until
  issue 14 has decided the showcases). Look at it with
  `AISE_SHOWCASES_DIR=.cache/runs/2026-12-04-issue-1 AISE_MOCK=1 streamlit run src/aise/ui/app.py`.
- **How:** the steps below were sent through `Orchestrator.send()`, `approve()`, `review_design()` and
  `accept_finding()`, the same calls the UI makes. Rendering was checked with Mermaid 11.4.1 in a browser.

#### Steps and results

| # | Phase | Developer action | Time | Result |
|---|---|---|---|---|
| 1 | P1 | "I want a Putzplan-Roulette for my flat share: it assigns the chores fairly every week and has a hall of shame." | 4 s | 5 clarifying questions (interface, meaning of fair, hall of shame, storage, trigger), no requirements yet |
| 2 | P1 | Answers: Python command line tool, random draw spread evenly, missed chores counted when the next week is drawn, one JSON file, manual trigger | 48 s | 34 requirements (REQ-1 to REQ-34) and 7 explicit assumptions |
| 3 | P1 | Approve | | Phase P2 |
| 4 | P2 | "Create the design for these requirements." | 171 s | 11 diagrams: use cases, classes, components, 8 sequence diagrams. 8 use cases, 8 classes. Design check passed, no correction needed |
| 5 | P2 | "Why did you split the draw into DrawService and WeekPlanner instead of one class?" | 3 s | Answer with reasons tied to requirement ids. No design file changed (checksums) |
| 6 | P2 | "Is there an alternative with domain classes for week, chore and flatmate instead of passing a state object to every service?" | not recorded | Alternative described with trade-offs and the diagrams it would touch. No design file changed |
| 7 | P2 | "Yes, apply the full version." | 44 s | 9 diagrams changed, 4 service classes replaced by Plan, Flatmate, Chore, Week, Assignment. Design check passed |
| 8 | P2 | Approve | | Phase P3 |
| 9 | P3 | "Rename the class WeekPlanner to ChoreAllocator." | 25 s | Class diagram, component diagram, the one sequence diagram that uses the class and the element changed together. Old name left only in the rationale text |
| 10 | P3 | Review design | 568 s | **Failed:** `ModelBehaviorError: Invalid JSON when parsing model output`, shown as a message in the chat |
| 11 | P3 | Review design (again) | 22 s | 11 findings (4 high, 3 medium, 4 low) |
| 12 | P3 | Accept finding 2 (removing a chore must delete its assignment in the current week) | 42 s | `Week.remove_assignment` added to the class diagram and called in `seq_manage_chores`. 10 findings left open |
| 13 | P3 | Check design, after the rule from "What did not work" was added | 0 s | 1 problem: the semicolon in `seq_draw_week` |
| 14 | P3 | "Fix the problem that the design check reports." | 48 s | Semicolon removed, design check passed |

End state: 34 requirements, 8 use cases, 9 classes, 11 diagrams. No requirement without a design element
(trace graph). All 11 diagrams render in the Diagrams tab.

![Class diagram and open review findings in the Diagrams tab](img/c1-p3-class-diagram-and-findings.jpg)
![Component and sequence diagram in the Diagrams tab](img/c1-p2-components-and-sequence.jpg)

#### What did not work

1. **A diagram that passed our check did not render.** After step 12 the DesignAgent wrote a note with a
   semicolon. Mermaid reads a semicolon in a sequence diagram as the end of the statement, so `seq_draw_week`
   showed "Syntax error". Our rule-based check said "passed". Found by parsing all 44 diagram versions of the run
   with the real Mermaid parser: 43 rendered, 1 did not. Fixed: new rule in `tools/design_check.py`, a line in
   the DesignAgent instructions, offline test `test_semicolon_in_sequence_text_is_reported`.
2. **The Diagrams tab showed "Syntax error" for 9 of 11 valid diagrams.** Streamlit builds all tabs at once.
   Inside the hidden tab the frame has no size and Mermaid fails on class and sequence diagrams. Flowcharts
   survived, which is why the scripted tests never showed it. Fixed in the UI rework (D30): a diagram is
   drawn once its frame is visible. Checked in the browser, not by an offline test.
3. **One review call ran 568 seconds and returned invalid JSON.** The message was readable, but there is no
   timeout and no retry. The second attempt took 22 seconds. Open, belongs to issue 2.
4. **The automatic correction never ran with the real model.** The check passed on every first answer. The one
   time a correction was needed (item 1), the check missed the problem. The correction loop is still only tested
   with scripted answers.
5. **The agent's own summary is not reliable.** In step 14 it wrote "No other change", but two more diagrams had
   changed (quotes around labels, renamed node ids). The list of changed diagrams that the orchestrator computes
   from the files showed all three. In step 6 it spoke of nine sequence diagrams, there are eight.
6. **"Covered" means claimed, not shown.** Our check found every requirement realized by an element. The
   DesignReviewer found four groups (REQ-7, REQ-17, REQ-25/26, REQ-31) that an element claims but no modelled
   call supports.
7. **The rationale file goes stale.** A change adds a section, so the first section still explains classes that
   no longer exist (FlatmateService, DrawService, WeekPlanner).
8. **34 requirements for a small command line tool** is a lot to read and approve. Diagrams of this size are
   hard to read in the fixed frame of the Diagrams tab.

#### Sample artefacts (end state)

Class diagram:

```mermaid
classDiagram
  class PutzplanCLI {
    +run(argv)
    +print_usage()
    +print_error(message)
  }
  class StateStore {
    +load(path)
    +save(path, plan)
  }
  class Plan {
    +add_flatmate(name)
    +remove_flatmate(name)
    +add_chore(name)
    +remove_chore(name)
    +flatmate_names()
    +chore_names()
    +current_week()
    +closed_weeks()
    +close_current_week()
    +start_week(assignments)
  }
  class Flatmate {
    +name
    +matches(name)
  }
  class Chore {
    +name
    +matches(name)
  }
  class Week {
    +number
    +created_at
    +assignments
    +has_pending_chores()
    +missed_chores()
    +mark_done(chore_name)
    +remove_assignment(chore_name)
  }
  class Assignment {
    +chore_name
    +flatmate_name
    +done
  }
  class ChoreAllocator {
    +assign(flatmates, chores)
  }
  class ReportService {
    +hall_of_shame(plan)
    +history(plan)
  }
  Plan o-- "0..*" Flatmate
  Plan o-- "0..*" Chore
  Plan o-- "0..1" Week
  Week *-- "0..*" Assignment
```

Sequence diagram for managing chores, with the accepted review finding (the `opt` block):

```mermaid
sequenceDiagram
  actor Flatmate
  participant PutzplanCLI
  participant StateStore
  participant Plan
  participant Week
  Flatmate->>PutzplanCLI: run(['add-chore', 'Kitchen'])
  PutzplanCLI->>StateStore: load('putzplan.json')
  StateStore-->>PutzplanCLI: plan
  alt add chore
    PutzplanCLI->>Plan: add_chore('Kitchen')
    Plan-->>PutzplanCLI: accepted or empty/duplicate error
    PutzplanCLI->>StateStore: save('putzplan.json', plan)
    StateStore-->>PutzplanCLI: saved
  else remove chore
    PutzplanCLI->>Plan: remove_chore('Kitchen')
    opt chore is assigned in the current week
      Plan->>Week: remove_assignment('Kitchen')
      Week-->>Plan: assignment deleted, not counted as missed
    end
    Plan-->>PutzplanCLI: removed or unknown-chore error
    PutzplanCLI->>StateStore: save('putzplan.json', plan)
    StateStore-->>PutzplanCLI: saved
  else list chores
    PutzplanCLI->>Plan: chore_names()
    Plan-->>PutzplanCLI: names in list order
  end
  PutzplanCLI-->>Flatmate: stdout result and exit status
```
