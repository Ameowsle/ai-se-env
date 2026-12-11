# C1: phases beyond coding

Status: a first development run of P1 to P3 (below). The full showcase run P1 to P7 with the demo runner follows.

## P1 to P3 with DeepSeek, 2026-12-04

- **Project:** Putzplan-Roulette (development run for issue 1, not yet the showcase run of issue 8).
- **Model:** `deepseek/deepseek-v4.1-flash-1017` via OpenRouter, no mock mode. 11 calls, 10 answered, 1 failed.
- **Artefacts:** the run folder is kept on Amelia's machine in `.cache/runs/2026-12-04-issue-1/` (not in git until
  issue 14 has decided the showcases). Look at it with
  `AISE_SHOWCASES_DIR=.cache/runs/2026-12-04-issue-1 AISE_MOCK=1 streamlit run src/aise/ui/app.py`.
- **How:** the steps below were sent through `Orchestrator.send()`, `approve()`, `review_design()` and
  `accept_finding()`, the same calls the UI makes. Rendering was checked with Mermaid 11.4.1 in a browser.

### Steps and results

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

### What did not work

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

### Sample artefacts (end state)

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
