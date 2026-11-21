# A claim no beat ever named is freed after five minutes

## What
19 Nov 2026, the rollout review: `ticks/beat.py` frees a claim only when its box's newest beat *naming that claim* is five minutes
old ("a claim no beat names is never freed"). A box takes a spec by pushing its claim to main, then names it in a beat later in the same
tick. If a box loses power or network between those two pushes, it leaves a `building` line that no beat will ever name, so no box ever
frees it and the spec waits forever without telling anyone. A home that lost its state folder and came back beats without the claim, with
the same result. If the owner stops and retries such a claim before anything frees it, its line becomes `retry`, and that line is just as
stuck. On ten office boxes that get unplugged, rebooted for updates and moved, this window will be hit. A live box names its claim within
one tick of taking it, so a claim still unnamed five minutes after a box first saw it has no holder.

The change:
- `rudnik/ticks/beat.py`: `_silent` also returns the claim of every moving line (`order.moving`: building or retry, the same lines the
  named rule judges and `Order.free` frees) when no beat names that claim and this home first saw it unnamed at least
  `SILENT_AFTER_SECONDS` ago.
- "First seen" is a JSON object `{claim: at}` (`at` in epoch seconds) in `unnamed.json` in the same folder as `beat.json`
  (`conf.state_dir() / name`). It is read and written under `conf.locked` on that file. A missing file or bad JSON reads as `{}`. Each
  tick sets a newly unnamed claim to now and prunes the map to the claims still unnamed on a moving line.
- The docstring's "never freed" sentence is replaced with this rule and the date.

## Acceptance
- [x] Test first: extend `test_a_second_box_takes_its_own_spec_and_frees_a_silent_boxs` in `tests/test_beat.py`, after
  `_two_boxes_and_a_silent_one` returns. Leave the helper as it is, because the second test reuses it. The helper already asserts that
  `THIRD` (a box that never beat) and `FOURTH` (a claim a's beats never name) stay through b's ticks. Then: the user sets `FOURTH` to
  `a retry <UNNAMED_CLAIM> again` with `world.set_line`. Each tick is a new process, so the test moves b's clock the same way it already
  aged a's beat: it rewrites every `at` in b's `unnamed.json` (`b.state() / b.name / "unnamed.json"`) to `time.time() - STALE_SECONDS`.
  b's next tick sets `THIRD` and `FOURTH` back to `ready` and adds exactly one new b `freed` record for each, carrying its claim. On the
  kit as it is, neither is ever freed.
- [x] `tests/test_beat.py` and `tests/test_module_budget.py` pass.
- [x] Bounded growth: `rudnik/` grows by no more than 16 lines. `RUDNIK_LINES_BEFORE_143` in `tests/test_module_budget.py` rises by
  exactly this spec's growth in `rudnik/`, with a dated comment: "19 Nov 2026: a claim no beat ever named is freed (173)".

## Files
- rudnik/ticks/beat.py
- tests/test_beat.py
- tests/test_module_budget.py

## Depends on
- 168-a-project-added-for-every-box-reaches-every-box (both raise the budget in tests/test_module_budget.py)

## Size
~14 lines in beat.py, ~12 in the test, 2 in the budget test
