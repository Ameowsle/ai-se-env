# Assignment summary

Our own short summary of `Project-Requirements-2026.pdf` (same folder). The PDF is the authority: check it for exact wording before an architectural decision. Dates were marked "to be confirmed" in the PDF.

## The task
Build an environment in which LLM agents accompany a developer through a whole software project. The developer describes what they want; the environment helps turn that into requirements, a UML design, code, tests and a deployment, and later helps maintain it. Code generation must work but earns no credit on its own. The grade comes from what happens before and after it.

Rule for every phase: the developer can see the result, discuss it and change it before the environment moves on.

## Phases
| Phase | The environment must | Easy to miss |
|---|---|---|
| P1 Requirements | Turn a vague description into structured requirements the developer can review, edit and approve | Ask clarifying questions when something is unclear; do not guess |
| P2 Design | Produce UML from the approved requirements: use case, class, sequence or activity, component or deployment | Diagrams are shown to the developer, who can ask why or request an alternative |
| P3 Refinement | Take comments on a diagram and update the design | The change must stay consistent across all diagrams; self review is optional |
| P4 Code | Generate code from the approved design | Not from the original description; classes and calls mirror the diagrams; keep this phase small |
| P5 Testing | Generate tests, run them, report results | Tests come from requirements and design, not only from code; explain failures, propose a fix, re-run |
| P6 Deployment | Generate a way to run the software outside the environment | No cloud needed; artefacts must match the design and actually work |
| P7 Maintenance | Take a change request, bug report or new requirement and propagate it through all artefacts | Detect drift between diagrams and code (e.g. after a hand edit) and offer repair in either direction |

## Showcases
At least three projects of increasing size, each from first description to tested and deployed system plus at least one maintenance change. The larger one should expose the limits of the environment; what fails must be documented, not hidden.

## Grading criteria (equal weight)
| | Criterion | Evidence they expect |
|---|---|---|
| C1 | Phases beyond coding, connected to each other | One showcase end to end in the demo |
| C2 | Artefacts stay aligned under change | One change of each kind: requirement, design, code; show what was updated; report explains how sync works and where it fails |
| C3 | Usability for programmers | Smooth live demo; workflow described from the developer's view |
| C4 | Agent architecture and its documentation | Diagram of agents and artefact flow in report and slides; README in the repo |
| C5 | Developer stays connected to the generated code | Follow one requirement into the design and the code, and back |
| C6 | End to end on three showcases, scalability | Comparison of small, medium, larger; limits explained |
| C7 | Quality of the artefacts | A generated test fails on an injected bug and passes after the fix; commented sample artefacts |

The presentation itself (clarity, timing, live demo, answers) also counts. The individual report is graded separately, with attention to honest reflection on failures and on the limits of AI per phase.

## Deliverables
| What | Who | When | Status |
|---|---|---|---|
| Group composition by email | group | 2026-10-14 | done |
| Presentation with live demo, about 12 minutes plus questions, strict time limit | group | 2026-12-14 | open |
| Code: link to the GitHub repo (environment and showcases) by email | group | 2026-12-16, 23:59 CET | open |
| Final report: PDF, 6 pages, A4, 12 pt, Times | each of us alone | 2026-12-30, 23:59 CET | open |

A recorded video is allowed only as an announced fallback. Most demo time should go to the phases around code generation: clarifying questions, changing a diagram, tests running, a maintenance change propagating.

Grade: 25% participation, 40% project (presentation and demo), 35% individual report.

## Report (individual)
Organised along P1 to P7, including the design choices we made and the ones we changed, then a personal reflection: where agents worked and failed, how requirement and design quality affected code and tests, whether keeping the developer in the loop was worth it, how diagram and code consistency was handled and what broke, which AI tools we used in which mode to build the environment, what we would do differently. Both may describe the same system; the reflection must be each person's own.

## Hints from the instructors
- Free choice of stack, framework and models; the demo must not hinge on one fragile API key.
- Textual UML (Mermaid, PlantUML) is practical because agents can read and write it.
- A chat plus artefact view is enough as interface.
- External actions (render diagrams, run tests, build containers, read files) should be tools or MCP servers the agents can call.
- Guest lecture, 2026-11-16: maintenance is usually ticket based, so the environment should accept tickets for the projects it built. Open design questions to answer deliberately: how much to ask the developer, whether agent and human contributions are distinguishable, which role the AI takes, and when a result is good enough.
