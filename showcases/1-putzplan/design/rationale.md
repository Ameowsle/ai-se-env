# Design rationale

- FlatShareCLI is a thin command dispatcher and plain-text presenter so the application stays a local, non-GUI CLI.
- FlatShareState owns validation, active-entity filtering, week lookup, and skip rules, keeping commands consistent and atomic.
- AssignmentGenerator implements deterministic ISO-week rotation using only active housemates and chores, with fair per-week load balancing.
- StateStore centralizes the single flatshare.json file, startup creation, atomic saves, and error handling without overwriting invalid data.
- WeekLabel isolates ISO-8601 YYYY-Www parsing and current-week selection.
- HallOfShameReport is display-only and builds all-time skips including inactive housemates, without affecting future assignments.

## Change
The finding is applied with one global epoch instead of per-entity active_since. REQ-12 restarts rotation for every chore whenever either active set changes, so a single active_set_version on the aggregate is the exact marker: it is persisted in flatshare.json, bumped by every add, remove and reactivate, and copied onto each generated Assignment. history is now defined precisely as the assignments whose active_set_version equals the current one, which FlatShareState returns from history_for_active_set(); the generator therefore never sees rotation credit from before the most recent set change, and a reactivated housemate enters the rotation with a clean slate (REQ-34) while all older assignments stay in the file untouched (REQ-18, REQ-26). Per-entity active_since was rejected as redundant: it would only matter if chores rotated on staggered per-entity clocks, which REQ-12 does not ask for.

## Change
The developer accepted keeping persistence in its own class, so the existing structure is confirmed rather than simplified. StateStore is the only unit that touches the data file, AssignmentGenerator stays pure in-memory, and FlatShareState keeps the invariants. This is what makes REQ-14 testable without a filesystem while REQ-7, REQ-8, REQ-29 and REQ-30 stay in one place.

## Change
- SwapRecord stores one participation record per week for the two housemates, which enforces at most one swap per housemate per ISO week.
- FlatShareState owns the swap transaction so validation, assignment exchange, skip movement, and swap persistence happen before any save.
- Swap does not bump active_set_version because REQ-38 keeps the active-set version and REQ-40 wants post-swap owners to feed the existing rotation history.
- Assignment and SkipRecord expose reassign so owner changes stay on the value objects, while the CLI only renders the resulting sorted table.
