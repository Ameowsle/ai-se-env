# Design rationale

- The game service is split into GameService (HTTP JSON endpoints), Game (round state, join code, host token, winner, leaderboard), PlayerSession (nickname, card, marks) and Card (5x5 build, contains, bingo test), so each class matches one responsibility and each sequence call maps to a real method.
- The class holding a player is named PlayerSession, not Player, because Player is the UML actor and the exact class name must stay unambiguous in the sequence diagrams.
- Re-entering the same join code and nickname is handled by Game.find_player before any new session is created, which gives REQ-24 for free without accounts.
- Authoritative bingo checking lives in Card.is_bingo and is triggered by Game.check_bingo from the mark request, while Game.record_bingo sets the winner and ends the round once (REQ-11, REQ-12).
- The front end is not modelled as a class: it is JavaScript in the browser, so it appears as an actor (Player, Host) in the sequences and as the Browser component in the deployment view, polling get_state once per second to satisfy REQ-15, REQ-16 and the two-second winner visibility of REQ-13.
- WordListService is kept as a thin class of the game service (reading JSON files, no API key) so REQ-6 and REQ-20 are visible in both the class and the component diagram; all state stays in memory, which satisfies REQ-19.

## Change
The review finding is applied with one guard instead of two: Game.is_running() returns status == 'running', and mark_word / unmark_word call it right after find_player, before any mark is stored. record_bingo(session) sets status to finished and then appends the winner to the leaderboard, so the first verified bingo (REQ-12) closes the round for everyone and every later mark or unmark is answered with a readable error instead of another bingo. The same guard rejects marks in closed games, which keeps REQ-23 consistent, and it makes the old can_unmark() check redundant: the only situation it protected against was 'bingo already declared for this player', which now coincides with a finished round. Removing it keeps the class diagram as small as the requirements allow and leaves one authoritative place - the round status - that decides whether marks are still accepted.

## Change
- Only diff between design and code is the added Card.reset_marks(), so only design/classes.mmd changes; the five sequence diagrams still reference methods that all exist and are unchanged.
- reset_marks() is not called by GameService, Game or PlayerSession and returns None, so it realizes no requirement and needs no use case or sequence diagram; adding one would invent behaviour the code does not have.
- Marks are reset by creating a fresh PlayerSession/Card on restart or rejoin, not by this method, so the in-memory semantics of REQ-19 and the rejoin rule of REQ-24 are untouched.

## Change
- The bug was a semantic ambiguity, not a missing operation: the design said mark(word) without stating add-only behaviour. Fixing it in the class note, in UC-5 and in the mark sequence keeps the API unchanged (REQ-18) and the state in memory (REQ-19).
- Idempotency is implemented in PlayerSession.mark as a set add that returns the resulting marks; only unmark removes a mark, which is the single path required by REQ-9 and REQ-25.
- A repeated mark still goes through Game.check_bingo and, if it completes a line, Game.record_bingo: the front end may retry a mark after a lost response, so a retry must be able to trigger REQ-11/REQ-12 instead of being silently ignored.
- Game.is_running() remains the only status guard, so a finished or closed round still rejects every mark before the session is touched.
- No new class or use case: the existing UC-5 and PlayerSession carry the clarified semantics, which keeps the design as simple as the requirements allow.
