# A Codex session goes on where it was

## What
A role call that resumes a session resumes the one the vendor started (Codex audit, 13 Nov 2026). Today Codex's `session.start` is empty, yet
`role._session` makes up a uuid and later runs `codex exec resume <that uuid>`, an id Codex never saw.

The new way:
- **Vendors that make their own id.** A vendor whose CLI makes its own session id names, in vendors.toml, the pattern that reads the id: `session.id`, whose first group is the id. For Codex it is `'(?m)^session id: (\S+)'`. The pattern is read against the call's **stderr only**, which is where the CLI writes its header. It is never read against stdout, which holds the model's answer, so an id that the model only quotes is never taken. When stderr holds more than one match, the first one wins, because the header comes before anything else.
  - On such a seat the kit makes no id. A start runs `session.start` as written.
  - The id read from the start is kept, and the next call resumes it.
  - A start whose stderr matches nothing leaves no session for that seat: its entry is removed, and the next call is a start again.
  - A resume whose stderr matches nothing keeps the id it resumed.
- **Vendors that take the kit's id.** A vendor whose start takes the kit's id (`{id}` in `session.start`, as Claude does) keeps today's way: the kit makes the uuid and resumes it.
- **How the id comes back.** `call.Result` gains `session: str | None`, the id read. `role` writes it into, or removes it from, the `sessions` dict the caller passed.

**Old ids.** Today's feature status keeps sessions under the key `sessions`, and for Codex those ids are made up. From now on a build round reads and writes the key `session_ids` instead:
- It never reads `sessions`, and it deletes that key the first time it writes the status. Every session saved before this lands therefore starts fresh once: Codex's ids are made up, and nothing marks which ones were.
- The round writes `session_ids` whole, from the dict that `role.ask` returned, instead of merging it into what was held. That way a removal (a start that printed no id) stays removed and is not brought back by the merge.

## Depends on

## Size: ~70 lines

## Acceptance
- [x] In the walk `test_an_outage_moves_the_call_to_the_next_seat_and_a_bad_answer_stays` (tests/test_role.py):
  - A scripted Codex seat whose first call prints `session id: 0199a-x` on stderr is resumed on its second call with `resume 0199a-x`, and no id the kit made appears on either command.
  - A scripted Codex seat whose answer on stdout says `session id: 0199b-y`, with nothing on stderr, is followed by a start, not a resume, and its entry is gone from `sessions`.
  - A scripted seat whose start takes `{id}` is resumed with the id the kit gave it.
- [x] In the walk `test_a_round_builds_in_the_tree_and_its_commit_reaches_the_hosts_repository` (tests/test_build.py), a feature whose status holds `sessions = {"codex": "made-up"}` before the round:
  - its round's command never names `made-up`;
  - after the round the status has no `sessions` key, and has `session_ids` as `role.ask` left it.
- [x] `just check` is green.

## Files
- rudnik/role.py
- rudnik/call.py
- rudnik/build.py
- rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml
- tests/test_role.py
- tests/test_build.py
