# TICKET-1 (change_request)

Bug: a player who marks the same word twice gets the field unmarked again, so a bingo can be lost that way. Marking a word must be idempotent.

## Impact analysis
Marking a word twice must not unmark it; marking must be idempotent.

- **requirements** REQ-12: Amend REQ-12 to specify idempotency: 'Marking a word that is already marked shall leave it marked; marking is idempotent. A word is only cleared by an explicit unmark action.' Currently REQ-12 just says the player can mark and unmark, which is what allowed the toggle interpretation.
- **design** UC-4, CLS-BingoCard, design/seq_mark_word.mmd: No new class or UC needed: UC-4 already realizes REQ-12 and BingoCard.mark()/unmark() are already idempotent. Update design/seq_mark_word.mmd (and the UC-4 description) to state that the client sends an explicit desired mark state (mark is idempotent; unmark is a distinct explicit action) rather than toggling. This documents that the player view must not derive 'marked' by flipping the current cell state.
- **code** src/app/static/player.html: Fix the player view tap handler in src/app/static/player.html (and any JS it loads, e.g. /static/player.js). It currently posts marked = !cell.marked, so a second mark of the same word posts marked=false and unmarks the cell. Change it so that activating an unmarked cell always sends marked:true (repeated marks are no-ops on the already idempotent server), and unmarking is only possible through a distinct explicit unmark gesture. Do not toggle based on local optimistic state. Server-side (src/app/bingo_card.py, src/app/game.py, src/app/game_service.py) already implements idempotent mark and needs no change; optionally harden src/app/main.py's bool(body.get('marked')) parsing so a string 'false' cannot be read as true.
- **tests** tests/test_frontend.py::test_req_12_marking_the_same_word_again_keeps_it_marked, tests/test_mark_word.py::test_req_12_marking_again_does_not_lose_a_bingo: Add a front-end regression test that reproduces the bug: activating an already-marked cell in the player view must keep it marked (and must not issue an unmark), so a line in progress is not broken. Add a service-level guard that marking a word that is part of a completed/near-complete line again keeps the mark and preserves the bingo (BingoCard.mark() and the existing test_mark_word.py::test_req_12_marking_twice_keeps_a_single_mark already pass server-side, but this pins the contract). No existing test needs to change.
- **deployment** src/app/static/: No API, config or infrastructure change: the HTTP contract (POST /games/{code}/mark with a marked boolean) is unchanged, so the game service can be rolled normally. Redeploy the static front-end assets (player.html / player.js) together with the service so clients get the idempotent mark handler.

## Resolution
✔ requirements updated (RequirementsAgent)

✔ design updated (DesignAgent)

✔ code updated (CoderAgent)

✔ tests updated (TestRunner)

✔ deployment updated (DeployerAgent)

✅ Tests: 84 passed, 0 failed, 0 errors.

Requirements without tests: REQ-29

Design and code are in sync.

**Files changed:** deploy/Dockerfile, deploy/docker-compose.yml, deploy/run.sh, design/classes.mmd, design/components.mmd, design/index.json, design/rationale.md, design/seq_mark_word.mmd, requirements.md, src/app/main.py, src/app/static/player.html, src/design/seq_mark_word.mmd, tests/test_frontend.py, tests/test_mark_word.py
