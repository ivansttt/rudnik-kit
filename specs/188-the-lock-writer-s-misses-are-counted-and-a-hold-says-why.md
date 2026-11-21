# 188 — The lock writer's misses are counted, and a hold says why

## What
20 Nov 2026: today, when the lock plug-in's test writer answers anything other than `ok`, `_written` raises `_Wait`. Nothing is counted, so the next tick asks the model again, with no cap. The lock already has a cap of its own. `_refuse` keeps a count in the spec's REFUSED file, and at `REFUSALS_TO_STOP` (3) `hold` answers "lock refused three times: …; rudnik lock <name>/<spec> --again". `tick` never asks the writer about a spec held that way. A writer's miss goes through that same counter. When `role.ask` answers a state other than `ok` or `wait` (for example `failed`), the lock raises `_Refusal("the writer answered <state>")` instead of `_Wait`. The third miss holds the line, and no fourth call is made until `rudnik lock <name>/<spec> --again`. A `wait` answer means no seat was free, so it stays uncounted, as it is now. No feature exists before the take, so no feature is stopped and ORDER is not touched. The ready line stays `ready` and is held.

The hold's reason also shows. take.py gets one public `held(name, each) -> str | None`. It returns the first hold plug-in's answer as "<package>: <answer>", or a plug-in's fault the same way `_Pass` words it. `_first_ready` takes a spec only when `held` is None. In `rudnik status`, `_not_started` (rudnik/verbs/status.py) gets the project name. When a ready line is held and nothing else explains the wait, it prints "held by <package>: <answer>" instead of "starts when a slot is free". The `after …` and `shares …` reasons come first, as they do now. The board's card is out of scope and follows in its own spec.

## Acceptance
- [x] Test first: extend `test_a_specs_tests_are_written_first_proved_red_and_the_build_starts_from_them` in `tests/test_lock.py`. A ready tested spec whose writer answers `failed` on three ticks is held with "lock refused three times: the writer answered failed". A fourth tick makes no fourth writer call. `rudnik status` prints that spec's ready line with "held by" and the lock's reason. After `rudnik lock <name>/<spec> --again`, the writer is asked again. The walk's existing `wait` case still counts nothing. On the kit as it is, the fourth tick asks the writer again and status says "starts when a slot is free".
- [x] Bounded growth: `rudnik/` and `plugins/lock/` grow by no more than 15 lines together.

## Files
- plugins/lock/rudnik_lock/__init__.py
- rudnik/take.py
- rudnik/verbs/status.py
- tests/test_lock.py

## Size
~12 lines in rudnik and the lock plug-in, ~25 in the walk
