# 187 — A freed claim keeps its count, and the third free stops the line

## What
20 Nov 2026: the beat (`rudnik/ticks/beat.py`) frees a silent box's claim to a bare `ready`. Nothing bounds how many times that can happen, so a spec whose holders keep dying is taken and freed for ever. After this, the count of frees lives on the spec's own order line, because the order is the only thing every box shares. The box that frees a claim has no ledger or status for the dead holder's feature, so the count cannot live in a ledger turn or in a round.

- When the beat frees a claim, the line becomes `<spec> ready freed <n>`. Here n is one more than the count the freed line carried, or 1 when it carried none.
- A take of `ready freed <n>` keeps the count on the line: `<spec> <box> building <claim> freed <n>`. `Order.take` and `take._first_ready` treat such a line as ready.
- When n would reach 3 (`order.FREES = 3`), the line is not freed. It becomes `<spec> <dead box> stopped <claim> freed 3`, which is a stop the owner sees on the board. If the dead box comes back, it reads that stop through `stops.given` as it reads any stop given on another box.
- `Order.free(claims)` keeps its behaviour for its other callers: a bare `ready`, no count. `tests/test_order.py` and `tests/test_land.py` pin that and are not edited. The counting is a separate path, which only the beat's free uses.
- `Order.specs` reads `ready freed <n>` and a building line with `freed <n>` after its claim. `verbs/status.py` `_kind` counts `ready freed <n>` as ready, not as `freed`.
- A stop, a retry or a resume rewrites the held line as today and drops the count. The owner has acted, so the count starts again.

The rounds are not carried from one box to the next. They are local status, and three frees of at most three rounds each already bound the line. The rule about a box whose own beat is stale is split off to `198-a-box-back-from-sleep-frees-nothing-on-its-first-tick`.

## Acceptance
- [x] Test first: extend `test_a_second_box_takes_its_own_spec_and_frees_a_silent_boxs` in `tests/test_beat.py`.
  - The line b frees reads `ready freed 1`.
  - A line set to `<box> building <claim> freed 1` and freed by b reads `ready freed 2`.
  - A line set to `freed 2` and freed by b reads `<box> stopped <claim> freed 3`, and b logs one `freed` record for it.
  - A take of a `ready freed 1` line writes `<box> building <claim> freed 1`.
  - On the kit as it is, the freed line reads a bare `ready`, so this fails before the change.
  - The walk's helper `_two_boxes_and_a_silent_one` and `test_a_first_sighting_that_is_not_a_finite_time_reads_as_now` assert `["ready"]` for a line the beat freed. Those assertions now read `["ready", "freed", "1"]`. That is the change this spec makes, not a weakened test.
- [x] Bounded growth: `rudnik/` grows by no more than 10 lines. `RUDNIK_LINES_BEFORE_143` in `tests/test_module_budget.py` is raised by the measured growth, with one comment line like the ones above it.

## Files
- rudnik/order.py
- rudnik/ticks/beat.py
- rudnik/take.py
- rudnik/verbs/status.py
- tests/test_beat.py
- tests/test_module_budget.py

## Size
~8 lines in rudnik: about 6 in order.py (two shapes in `_spec_words`, the carry in `take`, the counting free), 1 in take.py, 1 in status.py and beat's call. About 14 lines in the walk.
