# Design rationale

- Keep the game service as a single in-memory Python standard-library process, matching the persistence and dependency constraints.
- Separate the local word-list service from the game service so buzzwords come only from local JSON files.
- Generate short join codes from an unambiguous alphabet and issue a host token at creation time.
- Evaluate bingos on the server inside BingoCard so clients cannot claim bingos themselves.
- Use GamePlayer records plus Bingo timestamps to support cumulative bingos and tie-breaking by the latest bingo time.
- Keep game isolation inside Game so another game code cannot reach a player, card, bingo, or leaderboard.

## Change
The host token is now owned by an explicit generator invoked by GameService.create_game before Game.initialize, so REQ-2 has a responsible element and REQ-28 (hosts identified solely by the host token) is realised by that generator. Game.initialize keeps the token so it stays the authority for host-only checks such as close().

## Change
The drift is a single extra public method on Bingo. Adding it to the class diagram keeps the model faithful to the code and leaves every other diagram valid, since sequence diagrams only reference methods that are actually invoked.

## Change
REQ-12 was tightened to state that marking is idempotent, and REQ-29/REQ-30 make the explicit desired mark state a first-class requirement. The server contract already supported this (mark_word carries a boolean marked flag and BingoCard.mark is a no-op on an already marked word), so no class, method signature or new use case is needed. The defect lived in the interaction contract between the player view and the service: the view derived the value by toggling local state. The sequence diagram now fixes the interaction so a repeated activation always sends marked true, unmarking is only reachable through a distinct explicit control, and the server stays the sole authority for cell and bingo state. Assumption: the explicit unmark gesture is a separate control in the player view (for example a long-press or an unmark button) that sends marked false, and the HTTP request shape POST /games/{code}/mark with an explicit boolean stays unchanged, so no API, config or deployment change is required beyond shipping the updated static assets with the service.
