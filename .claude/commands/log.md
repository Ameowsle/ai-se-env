---
description: Record this session's decisions, observations and AI usage for the reports
---
Review what was done in this session (conversation and `git diff` / recent commits) and update the report documentation as described in CLAUDE.md, section "Documentation duty":

1. `docs/decisions.md`: add a `Dn` entry for every design or architecture decision made or changed. Mark replaced decisions `superseded by Dn`.
2. `docs/report-notes.md`: add dated observations under the matching phase P1 to P7 (what the agents did well or badly, limits, failures, evidence).
3. `docs/ai-log.md`: add one row per task done with an AI assistant (date, who, tool + mode, task, worked / failed).
4. `docs/architecture.md`: update if agents, tools or data flow changed.
5. `evidence/`: if something now proves a grading criterion, add or update its file and the row in `evidence/README.md`.

Only record what actually happened. If you do not know who worked on something or why a choice was made, ask instead of guessing. Show a short summary of what you added.
