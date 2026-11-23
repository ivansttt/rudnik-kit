# The board page holds a project and lifts its hold: `rudnik hold`'s own main through the token POST

## What
Spec 259 added `rudnik hold <project> [why...]` and `rudnik hold <project> --off`: the project's one `hold <why>` line in the
order on main, which every box's take reads through `take.held`, so no box starts a new spec of it. The board page shows a
held project's ready rows as `held` (their `held` reason reads `the project's hold: <why>`), but it cannot hold a project or
lift a hold. With this change each project's heading on the page says `held: <why>` with an `unhold` button when the order
holds it, and a `hold` button (asking why) when it does not. Both POST the token body of spec 256 (`{"spec": <project>,
"words": ...}`) and call `hold.main` itself: no second way to write the hold line.

In plugins/board/rudnik_board/__init__.py:
- The import `from rudnik.verbs import doctor, note, reject, retry, stop, withdraw` gains `hold`.
- Directly after the last `ACTIONS` addition of spec 256, a comment and one more addition (`ruff format` wraps it):
```
# A project held on every box, and the hold lifted (spec 278): `rudnik hold <project> [why...]` and `... --off`.
ACTIONS.update({"/hold": (hold.main, "held"), "/unhold": (lambda args: hold.main([*args[:1], "--off"]), "lifted the hold on")})
```
  `/unhold` ignores any words: its args are the project and `--off`. The page's words reach `hold.main` the way every
  word verb's do: spec 256's shared `_args` splits them at white space, and `hold.main` joins them with one space, as it
  joins `rudnik hold`'s own argv. So a why with tabs, newlines or runs of spaces lands as one normalized printable line
  (`_args` is not changed, and the page cannot reach `hold.main`'s printable-line refusal; that refusal stays the CLI's).
  The refusal the page can reach, a project `rudnik status` does not list, comes back as 409 with its words, as every
  action's does.
- `entry` reads the order once into `lines = order.read(project.main(name))` (`specs = lines.specs()` as before), and its
  table gains `"hold": lines.holding()`: the hold's why (`""` for a bare `hold`), None when the project is not held.
  `snapshot`'s empty stale entry is not changed: it has no `hold` key, because its order could not be read.

In plugins/board/rudnik_board/page.html:
- `WORDS` gains `hold: "Why hold this project on every box? (may be empty)"`, with the comment
  `// a project's hold and its lifting (spec 278)` on its line, and directly below it one line: a project whose table has
  no `hold` key (a stale entry whose order was never read) gets neither button nor words, since its hold is unknown; a
  string `hold` is held; null is not held:
```
const holding = p => p.hold === undefined ? [] : typeof p.hold === "string" ? [" held" + (p.hold ? ": " + p.hold : "") + " ", act("unhold", p.project)] : [" ", act("hold", p.project)];
```
  A stale entry that kept its last good table keeps that table's `hold`, shown under the page's `(stale)` mark as every
  other field of it is; the button still calls `hold.main`, which reads the live order.
- `project(p)`'s heading `el("h2", p.project)` becomes `el("h2", p.project, "", holding(p))`.

## Acceptance
- [x] `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` (tests/test_board.py), inside the page
  server's block directly before the comment `# The page asks the question with the line's own words ...` and its GET /:
  a local `project_now()` returns the one project's table of a fresh GET /board.json. Before any hold it has the key `hold`
  and it is None.
- [x] Same walk: POST `/hold` (the walk's `act("hold", token, name="not-a-project", words="late")`) is 409 and the remote's
  main does not move. `act("hold", token, name=a.name, words="the release\n  goes out")` is 200; the first line of main's
  specs/ORDER.md is `hold the release goes out` (the newline and the run of spaces normalized to one space);
  `project_now()["hold"]` is `"the release goes out"`; and LANDED's row (sent back to ready by spec 256's reject earlier
  in the walk) has `held` equal to `"the project's hold: the release goes out"`.
- [x] Same walk: `act("unhold", token, name=a.name)` is 200; the first line of main's ORDER no longer starts `hold`; and
  `project_now()["hold"]` is None.
- [x] Same walk, the page: the GET / that holds `"/answer"` also holds `act("unhold", p.project)` and
  `p.hold === undefined ? []`.
- [x] The walk's bound on the board's module and page gains ` + 10` at the end of main's sum, its comment naming spec
  278 (the trial made the module +8 and the page +2 after `ruff format`).
- [x] tests/test_board.py passes, and every earlier assert of the walk holds unchanged.

## Inputs
- what: a POST body from the page the box serves: `spec` (the project's name as /board.json gives it) and `words` (the
  owner's why from a prompt, may be empty, split at white space by `_args`); at most 4096 bytes, as for every board POST
- from: the owner, through the page and its token; the order on the project's origin/main

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- tests/test_board.py

## Depends on
269-the-board-asks-yours-to-judge
# Not for its output: the same board files and the walk's bound line.

## Size
+8 in the board's module, +2 in the page, about +30 in the walk. A trial build on main after 259 passed `just check`
(467 tests). The diff only grows: a verb the page could not give.

## Out of scope
- A box's pause (`rudnik pause`) from the page: a pause is one box's own file, and the page runs on one box; pausing the box
  that serves the page is `rudnik pause` there. Spec 260 shows a paused box on its card.
- A hold until a date or a landing: spec 259's out of scope.
- A 409 for a why that is not one printable line from the page: `_args` normalizes every word verb's words (spec 256),
  and changing it would change note, reject and withdraw too.
