# Each box publishes its card

## Size: ~115 lines
Bounded growth: the core does not change; the board plug-in package is at most 130 lines after this spec.

## What
After this, every box with the board plug-in keeps a card on each project's remote: what the box is, its seats and their pauses,
and each of its features' step. It is the first half of the board: a controller page can then show every box and every seat,
not only its own. The beats cannot carry it: a box beats only while it holds a feature, and a beat names claims, nothing more.
Ported from the private kit, whose board holds no truth of its own and reads each box's heartbeat from the remote; its rule that
only what is the owner's to see is drawn (27 Oct 2026) starts here: a card carries codes and numbers, never a tool's words.

- **The package.** `plugins/board/`, laid out as spec 90 says: distribution `rudnik-board`, a `rudnik.ticks` entry point
  `board`. Its own state is `<state folder>/board/`, which holds the box's card id (made once, eight hex, as the beat id is).
- **The card** is the ref `refs/rudnik/card/<box>-<id>` on the project's remote: an empty-tree commit with no parent, force
  pushed, its message one JSON object:
  - `box`, `id`, `at` (epoch seconds), `kit` (`declared_version()`);
  - `machine`: `os`, `cores`, `ram_gb`, `wsl` from the found table (`conf.found()["machine"]`, null when absent), and `gpu` as a
    code, never the found text: `none` or `render` when the found value is that word, `nvidia` for any other string (the
    nvidia-smi line spec 005 stores, read as `sandbox.py` reads it), null when absent;
  - `seats`: one object a seat that `role.seats_here(versions=False)` lists: `name`, `family`, `state` (`ready`, `needs` or
    `off` when switched off), `paused` (the pause's kind from `quota.pauses`, or null), `until` (epoch seconds, or null), `left`
    (the reading's share left from `quota.readings`, or null);
  - `features`: one object a feature of this project on this box: `spec`, `claim` (the claim of its newest take record, eight
    hex, as the beat finds it; null when none), `step`, `round`, `wait` (the wait's code, or null), `until`, `stopped` (the
    stop's code, or null). The claim is what ties an entry to the order's line, so two boxes sharing a hostname (spec 033) or
    two successive holders of one spec are never mistaken for each other.
  No `why`, no `need`, no path, no tool's output and no model's words: the codes are the core's fixed words, safe to send
  (docs/plugins.md).
- **How often.** At most once a minute for each project (a stamp a project in the state folder). A push that fails is one stderr
  line; the next minute pushes again. The card is pushed whether or not the box holds a feature.

## Acceptance
- [x] Test first: `tests/test_board.py::test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats`, the plug-in
  installed with `kit.plugin("board", ...)`, two homes on the test kit's remote, one with a feature and a paused seat, its found
  table's `gpu` an nvidia-smi line. The walk checks that after a tick of each home the remote holds two card refs; that the
  paused seat's card entry has its kind and `until`; that the feature's entry has its step, round and the claim its order line
  carries; that the card's `gpu` is `nvidia`; that no card message holds the pause's `why` text, the feature's stop `why` or
  the found gpu line; and that a second tick within the minute pushes nothing. On the code as it is the walk fails.
- [x] `just check` is green.

## Files
- plugins/board/pyproject.toml
- plugins/board/rudnik_board/__init__.py
- tests/test_board.py

## Depends on
- 90-the-analysers-plug-in-blocks-only-new-findings
