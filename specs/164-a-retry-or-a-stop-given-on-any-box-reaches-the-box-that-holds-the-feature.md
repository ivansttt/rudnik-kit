# A retry or a stop given on any box reaches the box that holds the feature

## What
19 Nov 2026, the parity audit (gap rank 1, W9 and W10), checked the same day against main e4556b2. A team runs about ten boxes
with no controller box, and the owner sits at one of them. A stop on any other box cannot be acted on from where he sits:
- `rudnik retry <spec> <note>`, given on a box that does not hold the feature, goes through `rudnik/verbs/retry.py`'s `_release`.
  It refuses with "{spec} is held by {box}: a note cannot travel there". Without a note, `_release` puts the line back to `ready`,
  so another box builds the spec again from round 0 and the holder's branch and rounds are thrown away.
- `rudnik stop <spec>` refuses unless this box holds the feature (`rudnik/verbs/stop.py`: "{spec} is not built on {box}").

The fleet kit lets either verb come from any box: the note reaches the holder as a ruling. The order line is already how every box
talks to every other box, so the hand travels on that line too. A stop is always written status first and line second (`stops.stop`,
spec 027). That means a line reading `stopped` under the holder's claim, while the holder's status has no stop, can only be a stop
given on another box. A retry cannot be carried by the line alone in the same way: a line reading `building` under a status that has
a stop is spec 62's stop whose push failed, and the holder pushes that stop again. So a retry given elsewhere needs a line word of
its own.

A `retry` line under a status with no stop means one of two things. Either a stop given elsewhere was retried before the holder ever
applied it, or the holder already lifted the retry and its push back to `building` failed. The holder does not need to tell them
apart, because it does the same thing for both. It ends any child, lifts the status so that running it twice gives the same result,
and pushes `building`. No child starts while the line reads `retry`, so the second case has no child to end. In the first case, the
running child is ended and the feature starts again at round 0 with the note: the stop and the retry are both carried out.

The change:
- `rudnik/order.py`: a held line gets a third state, `<box> retry <claim> [note...]`.
  - `_spec_words` and `HELD` know the new state.
  - `Order.retry(spec, claim, note)` turns a `stopped` line into `retry`.
  - `Order.resume` takes a line reading `stopped` or `retry` back to `building`.
  - `Order.release` stays: `tests/test_order.py` walks it, and `rudnik/plan.py` has its own `_release`. Only the retry verb stops
    calling it.
  - One predicate, `moving(words)`, means "a building line, or a retry not yet applied". `Order.free` uses it, and so do the two
    copies of the building test in `rudnik/ticks/beat.py` (`_silent` and `_free`). A retry given to a box that has gone silent is
    then freed to `ready`, as `_release` did for a dead box before.
- `rudnik/verbs/retry.py`: `_release` becomes `_given`. It runs the same check (the line reads `stopped`) and calls the same
  `order.change`, but writes `lines.retry(spec, claim, note)`, with or without a note. The refusal goes.
  - The holder's own retry stays as it is: line first, then status.
  - Its in-hold lift and `_resume` move to `rudnik/stops.py` as `lift(f, note)` and `resume(spec, claim)`, which the verb calls.
    In one hold, `lift` does the following:
    - It appends the note to `rulings` unless the note is empty or `rulings` already ends with it.
    - It drops `stopped`, and sets round 0 and step `building`.
    - It moves any `child` to `ending`, as a stop by hand does.
    Run twice, `lift` leaves the status as one run left it.
- `rudnik/verbs/stop.py`: when this box does not hold the feature under the line's claim and the line reads `building`, the verb
  pushes `lines.stop(spec, why, claim)` under the line's box and claim. That covers both a status here under an older claim and no
  status at all. The verb refuses only when the line holds no box or reads anything else. "is not built on" and "is no longer this
  box's" go.
- `rudnik/stops.py`: a new `given(f, words, stopped)` handles two cases, and `rudnik/loop.py`'s `_one` calls it just before its
  `stopped is not None` branch. When `given` acts, `_one` returns for that feature on that tick, so no child starts.
  - Line `stopped`, status not stopped: `stop(f, "by-hand", <the line's why>)`, then `end_ending(f)`.
  - Line `retry`, whether or not the status has a stop: `lift(f, note)`, then `end_ending(f)`, then `resume` pushes the line back to
    `building`. The status is written first. A tick that dies before the push, or a push that fails, leaves the line reading
    `retry`, and the next tick does the same three steps again with the same result.

19 Nov 2026, after three builds: the branch is right. Its two last gates went red on spec 174's line, not on this change (mended
on main at 1912cbb), and the review's two defects are fixed on the branch (b7f0a66: a retry reaches the holder past a stale status here;
a received stop ends the child though its record fails). Build on from the branch.

## Acceptance
- [x] Test first: extend `test_a_retry_of_what_this_box_does_not_hold_is_refused_or_released` in `tests/test_hand.py`.
  - `box.hand("retry", elsewhere, *NOTE.split())` returns 0, and the line reads `[OTHER_BOX, "retry", OTHER_CLAIM, *NOTE.split()]`.
    The bare retry that sent `elsewhere` back to `ready` goes from the test.
  - `box.hand("stop", lost, "from", "here")` returns 0, and the line reads `[OTHER_BOX, "stopped", OTHER_CLAIM, "from", "here"]`.
  - The holder's side: `box.set_line` sets `building`'s line to `[BOX, "stopped", claim, "stopped", "afar"]`. After the next tick,
    that feature's status has `stopped.code == "by-hand"` and `why == "stopped afar"`, with no `child` and no `ending`.
  - `box.set_line` then sets the line to `[BOX, "retry", claim, *NOTE.split()]`. After the next tick, the status has no `stopped`,
    `rulings == [NOTE]`, round 0 and step `building`, and the line reads `[BOX, "building", claim]`.
  - Run twice, the lift does nothing more: `box.set_line` sets the line to `[BOX, "retry", claim, *NOTE.split()]` again. After the
    next tick, `rulings == [NOTE]`, round 0, step `building`, and the line reads `[BOX, "building", claim]`.
  - On the kit as it is, the first retry is refused naming `OTHER_BOX`.
- [x] `tests/test_stop_by_hand.py::test_stop_by_hand_ends_the_child_and_no_tick_starts_another` follows the new stop. The block that
  sets `taken`'s line to `[OTHER_BOX, "building", OTHER_CLAIM]` now expects the following:
  - `stop` returns 0, and the line reads `[OTHER_BOX, "stopped", OTHER_CLAIM, *WHY.split()]`.
  - `taken`'s status here is unchanged and `box.records(taken, "stop") == []`, because the stop is the holder's to apply.
  - The later check on `taken`'s line expects that same stopped line.
  Nothing else in that test changes.
- [x] `rg -n 'cannot travel|def _release|is not built on|is no longer this box' rudnik/verbs` prints nothing.
- [x] `tests/test_hand.py`, `tests/test_beat.py`, `tests/test_stop_by_hand.py`, `tests/test_unfinished_stops.py`,
  `tests/test_order.py` and `tests/test_module_budget.py` pass.
- [x] Bounded growth: the six `rudnik/` files grow by no more than 35 lines together (`git diff --numstat main -- rudnik | awk
  '{s+=$1-$2} END {exit s>35}'`). `rudnik/` is already at the cap (10004 = `RUDNIK_LINES_BEFORE_143` 9984 + 20, every file
  counted), so `RUDNIK_LINES_BEFORE_143` in `tests/test_module_budget.py` rises by exactly this spec's growth in `rudnik/`, with a
  dated comment: "owner 19 Nov 2026: parity, a hand given on any box reaches the holder (164)".

## Files
- rudnik/order.py
- rudnik/stops.py
- rudnik/loop.py
- rudnik/verbs/retry.py
- rudnik/verbs/stop.py
- rudnik/ticks/beat.py
- tests/test_hand.py
- tests/test_stop_by_hand.py
- tests/test_module_budget.py

## Size
~50 lines added, ~20 deleted (`_release` and its refusal, the stop refusals, beat's two building tests, retry.py's lift moved
out); ~30 lines in tests/test_hand.py and ~6 changed in tests/test_stop_by_hand.py. There are nine files, counting the budget test.
Each verb writes the new line word, the holder reads it, the beat frees it when the holder is gone, and one existing test asserted the
old refusal.

## Out of scope
- `release`, `forget` and `hold` from the audit's S1. In the kit, release and hold are project verbs (placement, rank 5's spec).
  Forget is an edit to `specs/ORDER.md` that any clone can push. None of them needs the holder to act. `Order.release` stays for them
  and for `tests/test_order.py`.
- A `retry` line lasts one tick, and nothing is changed for it to be shown. During that tick, `rudnik status` on another box leaves it
  out of its counts and the board shows it as "working".
- A stop given elsewhere to a box that is gone stays `stopped`, as every stop on a dead box does today.
- A stop given elsewhere and retried before the holder applied it leaves no `stop` record. The holder only sees the retry.
