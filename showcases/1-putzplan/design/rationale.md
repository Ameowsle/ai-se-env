# Design rationale

- ChoreCli is deliberately thin: it parses CLI input, prints tables/errors, and delegates all state changes to ChoreService.
- ChoreService centralizes validation, soft-delete rules, persistence orchestration, and row generation so every command shares the same error behavior.
- AssignmentPlanner isolates ISO-week handling and the fairness rule (fewest prior assignments, oldest last assignment, then name).
- JsonStateStore owns loading, initialization, atomic save, and alternate-path support; no command state lives only in process memory.
- Housemate, Chore, Assignment, and ChoreState keep removed housemates and historical assignments intact while still exposing active-only helper queries.

## Change
- The --file flag stays a CLI concern: ChoreCli resolves the path only after the command line is validated, then pushes it down through ChoreService.set_data_path(path) to JsonStateStore.set_path(path), so no service or planner ever reads the option itself.
- ChoreService keeps the single dependency on JsonStateStore; ChoreCli does not construct or touch the store, which preserves the thin-CLI split and keeps every state read/write behind one seam.
- File creation is a shown step inside load(): ensure_initialized() runs only after the path is configured, i.e. after CLI syntax validation, so an invalid or malformed command exits before any file access.
- Semantic validation (unknown housemate/chore, no active housemate, history-protected chore) still happens on the loaded state, so existing file content is never modified on a rejected command; a missing file may only be created for an otherwise well-formed command, as REQ-12 requires.
- All ambiguous or invalid outcomes terminate in the same error path (print_error + non-zero exit), which keeps REQ-20 behaviour identical across commands.

## Change
JSON reading and writing stays in one class, now behind a small StateStore port, so ChoreService and AssignmentPlanner can be tested against an in-memory state while JsonStateStore remains the single owner of file I/O, initialization and atomic rename.

## Change
- The swap is a pure edit of the stored current-week assignments: AssignmentPlanner is untouched, so the fairness rule (fewest counts, oldest last assignment, then name) stays exactly as approved (REQ-6/REQ-16/REQ-28).
- The once-per-week limit is bookkeeping, not domain data of a single assignment, so it lives in ChoreState keyed by housemate + ISO week and is serialized inside the JSON state; ensure_initialized/from_dict tolerate files without it, so old chores.json files keep working.
- All swap rejections (unknown/removed housemate, same name twice, no current-week assignment, already swapped) happen before any save, so the atomic StateStore.save is called only on success and the JSON file stays byte-identical on error (REQ-20).
- Because the swap rewrites the housemate on the assignments, the weekly table, the fairness counts and the skip counts automatically attribute that week to the post-swap holders; no extra query code is needed.
- ChoreService keeps orchestration and error messages, ChoreCli stays a thin parser/printer, and the new command needs no new component.

## Change
- Reactivation is behaviour of the housemate record, so it lives on Housemate as reactivate() (clearing the removed status/timestamp) next to mark_removed(timestamp); the history and skip data remain untouched.
- ChoreService decides reactivate-versus-create after ChoreState.find_housemate(name) returns a removed record, which keeps the REQ-24 policy in the service and the state lookup in the state object.
- The class diagram gained a ChoreService -> Housemate association labelled with mark_removed(timestamp), reactivate() so both soft-delete directions are visible.
- Nothing else changed: the JSON schema, swap bookkeeping, fairness planning and CLI port stay as approved, so only these two diagrams needed editing.
