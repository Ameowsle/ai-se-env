---
description: Run a showcase through the environment and record how it behaved
argument-hint: <showcase folder name>
---
Help me run the showcase `$ARGUMENTS` through the environment (P1 to P7) and record how the environment behaved.

1. Check `showcases/$ARGUMENTS/` and `.state.json` to see which phase it is in.
2. Remind me what to do next in the UI (`streamlit run src/aise/ui/app.py`) and what evidence to capture (screenshot, generated artefact) for the presentation and report.
3. After each phase I report back, add the observations to `docs/report-notes.md` (phase section and the showcase comparison table). Note failures honestly.
