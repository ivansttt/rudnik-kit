# The board shows the plan, every box and every seat

## Size: ~200 lines
Bounded growth: the core does not change; the board plug-in grows by at most 200 lines, its page one file.

## What
After this, `rudnik board` serves one page on the box: each project's plan with its progress, every spec's state, every box and
every seat, refreshed by itself. Ported from the private kit's board. Its proven rules: the board holds no truth of its own and
reads the remote (the order, the plan, the cards); only the owner's things are drawn (27 Oct 2026: "remove from webapp anything
that is not for my eyes"); one state colour system for every feature (25 Sep and 2 Oct 2026); the page asks every 5 s and the
server answers 304 when nothing changed (3 Nov 2026); it listens on the loopback address only and has no login of its own.

- The board plug-in gains a `rudnik.verbs` entry point `board`.
- **The snapshot** (`rudnik board --json` prints it once and exits 0): one object, `at` and `projects`, one entry a project of
  `project.projects()`, each read from origin/main after one fetch and from the card refs fetched beside it. An entry has
  `project` (its name), `stale` (false on a good read) and:
  - `plan`: each line of `PLAN.md` that is a box (`- [ ] ` or `- [x] `), with `text` (the line, its `<!-- spec ... -->` marks
    taken out), `done` (its box is ticked), `specs` (the specs its marks name, withdrawn ones left out), and `landed` (how many
    of those `specs` the order says landed). The done share is `landed` of `len(specs)`; a line with no specs has `landed` 0 and
    the page shows its tick alone, never a share.
  - `specs`: each spec line of the order in file order but a `withdrawn` one (a withdrawn spec is not the owner's to follow and
    has no row): `spec`, `state` (one of the five below), `box` (or null), `step` and `round` from that box's card when it names
    the spec (else null);
  - `boxes`: each card: `box`, `kit`, `machine`, `features`, `silent` (true when its `at` is over 300 s old, as a beat is), and
    `seats` as the card has them.
- **One state colour system**, the same word on every row, from the order line and the holding box's card:
  - `done`: the order says `landed`;
  - `not started`: the order says `ready`, or `stopped` and the holding box's card names the spec with `stopped` `by-hand`;
  - `needs you`: the order says `stopped` and no card says `by-hand` for it (the order line carries a why, not a code, so a
    missing card, a card that does not name the spec, or one with any other code or none all read `needs you`);
  - `waiting`: the order says `building` and the card names the spec with a `wait` code;
  - `working`: the order says `building` otherwise (no card, or a card with no wait).
  Each word has one colour, defined once in the page.
- **The page** (`rudnik board [--port N]`, default 8787): `GET /` is one HTML file with its style and a short script; the script
  asks `GET /board.json` every 5 s with `If-None-Match`, and the server answers `304` when the snapshot's ETag (a hash of its
  JSON without `at`) is unchanged. A project is a card with its plan lines (each with its done share when it names specs) and
  its spec rows; then one column a box with its seats (a paused seat shows its kind and time left) and its features. Any other
  path is 404 and every method but GET is 405. It binds `127.0.0.1` only; the module's docstring says to reach it through a
  tunnel or a private network of the user's own.
- The snapshot is read again at most every 5 s however many pages ask. A project whose fetch or read fails keeps its last
  entry with `stale: true`; with no last entry (the first read, or `--json`, which reads once) its entry is its `project`,
  `stale: true` and empty `plan`, `specs` and `boxes`. A failed read is never a 5xx and never a non-zero exit; the page marks a
  stale project.

## Acceptance
- [x] Test first: extend `tests/test_board.py::test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` with
  a PLAN.md holding a marked line whose spec landed, one whose spec is building, and an unmarked line, and an order with a
  stopped spec and a withdrawn one. The walk checks that `rudnik board --json` gives the first line `landed` 1 of 1 specs, the
  unmarked line `landed` 0 and no specs, and both boxes with their seats; that the building spec's row has the step from its
  box's card and `working`, the stopped one `needs you`, and the withdrawn one no row; and, with the server started on a free
  port in a thread, that `GET /` is 200 HTML, `GET /board.json` is 200 with an ETag, the same request with `If-None-Match` is
  304, and `POST /` is 405. On the code as it is the new cases fail.
- [x] `just check` is green.

16 Nov 2026: the three builds that reached the ceiling were stopped by main's own red tests (test_loop's walk over 60 s, test_privacy, test_rehearse under the gate's load), fixed on main at c9d6ac4. The spec's work stands as written.

## Files
- plugins/board/pyproject.toml
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- tests/test_board.py

## Depends on
- 100-each-box-publishes-its-card
