# TICKET-1 (bug)

Bug: a player who marks the same word twice gets the field unmarked again, so a bingo can be lost that way. Marking a word must be idempotent.

## Impact analysis
Marking a word twice must be idempotent: a second mark on an already marked word must not unmark it, so a bingo cannot be lost by a double tap.

- **requirements** REQ-9, REQ-10, REQ-25: Clarify the marking semantics: REQ-10 to state that a mark request is idempotent (marking an already marked word on the player's card leaves the mark set and returns the unchanged state), and tighten the wording of REQ-9/REQ-25 so that removing a mark is only possible through an explicit unmark action (REQ-25), never as a side effect of marking again. No new requirement is needed; the existing must-requirement REQ-10 is the anchor for the fix.
- **design** UC-5, CLS-PlayerSession, design/seq_mark_word.mmd: In UC-5 document that marking is idempotent and unmarking is a separate action. In CLS-PlayerSession specify mark(word) as: set-add semantics that return the resulting marks (no toggle), and keep unmark(word) for explicit removal. Update design/seq_mark_word.mmd with an alternative branch 'word already marked -> marks unchanged, still check bingo' so the design no longer implies a toggle.
- **code** src/app/player_session.py, src/app/game_service.py, src/app/static/app.js: In src/app/player_session.py make PlayerSession.mark(word) idempotent (only add to the marks set; never discard), so a repeated mark cannot clear the field. Verify src/app/game_service.py mark_word keeps validating the word against the card and re-checking/recording bingo on a repeated mark without error. In src/app/static/app.js make sure a tap on an already marked square does not locally toggle the mark off, and that only the explicit unmark action sends an unmark request.
- **tests** test_mark_word_twice_is_idempotent, test_mark_already_marked_word_keeps_marks, src/app/player_session.py: Add regression tests that reproduce the bug: marking the same word twice for the same session yields the same marks and no bingo is lost (e.g. mark the four non-free fields of a row plus the double-marked one, then assert the bingo is still detected and the winner declared). Add an API-level test that repeated mark_word returns success with the mark still set for REQ-10, and keep/adjust the existing unmark test for REQ-25 to prove removal now happens only via unmark_word. Also add a front-end test/assertion that a second tap on a marked square leaves the square marked.
- **deployment** src/app/static/index.html, src/app/static/app.js: No configuration or infrastructure change; only ship the updated static front-end files with the service. Note in the release/changelog that the fix is backward compatible (no API change, in-memory state unaffected per REQ-19) and remind users to hard-reload the web app so the corrected JavaScript is loaded.

## Resolution
✔ requirements updated (RequirementsAgent)

✔ design updated (DesignAgent)

✔ code updated (CoderAgent)

✔ tests updated (TestRunner)

✔ deployment updated (DeployerAgent)

✅ Tests: 69 passed, 0 failed, 0 errors.

Requirements without tests: REQ-18

Design and code are in sync.

**Files changed:** deploy/Dockerfile, deploy/docker-compose.yml, deploy/run.sh, design/classes.mmd, design/index.json, design/rationale.md, design/seq_mark_word.mmd, design/use_cases.mmd, requirements.md, src/app/player_session.py, src/app/static/app.js, src/app/static/index.html, src/app/static/style.css, tests/test_frontend_static.py, tests/test_game_service.py, tests/test_player_session.py
