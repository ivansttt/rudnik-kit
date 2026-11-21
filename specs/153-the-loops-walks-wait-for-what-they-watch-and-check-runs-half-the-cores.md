# The loop's walks wait for what they watch, and check runs half the cores

## What
19 Nov 2026, the publish audit: `just check` failed for a stranger on a busy box, and passed on the next run. Reproduced the same
day in a clean clone of main 4ff7bf0. With `-n 6` on 6 cores under a load of about 19, five units failed and one passed, every
failure on a wall-clock deadline in the test, not in the kit: `tests/test_stop_by_hand.py:96` (both tests), `tests/test_loop.py:673`,
and `tests/test_stops.py:363` and `:532`; `test_a_stop_names_its_cause` took 75 s. A serial run on the same box still failed
`test_stop_by_hand.py:96` and `test_loop.py:627`. On one core it fails every time:
`FLEET_UNIT_SECONDS=900 taskset -c 0 python3 -m pytest -q -n 6 tests/test_stops.py tests/test_stop_by_hand.py tests/test_loop.py`
fails `test_stop_by_hand.py:96` twice, `test_loop.py:627`, and `test_stops.py:275` (`settle`) twice.

The deadlines are each test's own guess at how long a step takes: `_until(what, seconds, step)` in `tests/test_loop.py` with 5 or
20 s, four inline `deadline = time.monotonic() + N` loops there (lines 480, 625, 658 and 856: 60, 30, 20 and 25 s),
`SETTLE_SECONDS = 30` and `WALK_SECONDS = 45` in `tests/test_stops.py`, `WAIT_SECONDS = 10` in `tests/test_stop_by_hand.py`. Under
load a step takes longer and the guess fails a unit whose code is right. The one bound a unit has is already `tests/conftest.py`'s
`BOUND` (`FLEET_UNIT_SECONDS`, 60 by default). The check recipe adds the load: `-n auto` starts a worker per core, and each of these
units starts a loop process, its step children and the fakes.

`_until` is imported beyond these three files: `tests/test_plan_tick.py` (lines 242, 295, 308, 312, 392, 406),
`tests/test_unfinished_stops.py` (192, 199, with `PUSH_SECONDS = 20`), `tests/test_loop_in_process.py` (107) and
`tests/test_beat.py` (381) pass it seconds too, positionally, so they change with it. (`tests/test_workers_parts.py` has its own
`_until(what: str, met, tell)`, not this one; it stays.)

The `justfile` header (lines 1-23) is the second part: it is about `FLEET_ONLY`, "the kit's tests.REFUSED line" and the "floor
check", words a stranger does not have, and its line on workers changes here anyway.

The lock is one test, in `tests/test_real_recipes.py`. The code this spec changes in the walks is itself test code: `_until` lives in
`tests/test_loop.py` and every walk file changes. A locked unit in any of the walk files freezes the very file the build must change,
so the test session writes nothing in `tests/test_loop.py`, `tests/test_stops.py`, `tests/test_stop_by_hand.py`,
`tests/test_plan_tick.py`, `tests/test_unfinished_stops.py`, `tests/test_loop_in_process.py` or `tests/test_beat.py`, and adds no
new unit to them. The walks are proved by the one-core run by hand and by the `rg` box below.

The change:
- `tests/test_loop.py`: `_until(what, step=None)` waits until `what()` holds, doing `step` between looks. It takes no seconds: it
  gives up, returning False, only after conftest's `BOUND`, when the unit has failed its bound anyway. The four inline deadline loops
  become `_until` calls, their per-tick asserts moved into the step they pass; every other call drops its number.
- Every other caller of `tests/test_loop.py`'s `_until` drops its number and keeps its step: `_until(p, 30, tick)` becomes
  `_until(p, tick)`, `_until(p, 20)` becomes `_until(p)`. In `tests/test_unfinished_stops.py` `PUSH_SECONDS` goes with them.
- `tests/test_stops.py` and `tests/test_stop_by_hand.py` import `_until` from `tests/test_loop.py` beside what they import from it now.
- `tests/test_stops.py`: `settle()` is `_until` on `not self.busy()`, and the walks at lines 361 and 527 are `_until(..., box.step)`.
  `SETTLE_SECONDS` and `WALK_SECONDS` go.
- `tests/test_stop_by_hand.py`: `_running()` and `_ended()` wait with `_until`. `WAIT_SECONDS` goes.
- `justfile`, the check recipe: with `PYTEST_XDIST_AUTO_NUM_WORKERS` set (the gate sets it to its share of the cores), `-n auto` as
  now; without it, `-n` half the cores the process may run on, at least 1, counted as
  `python3 -c 'import os; print(max(1, len(os.sched_getaffinity(0)) // 2))'` -- the affinity set, which `taskset` narrows and
  `OMP_NUM_THREADS` does not, so not `nproc`, which honours `OMP_NUM_THREADS` and `OMP_THREAD_LIMIT`.
- The header becomes at most 6 lines: what `check`, `real`, `fmt`, `rehearse` and `plugins-md` do, that `RUDNIK_ONLY` (or
  `FLEET_ONLY`) names the units `check` runs, and that the refusal of a named `tests/real` unit is spec 77's. The recipes' own
  comments stay.

19 Nov 2026, after three builds: two of them went to the lock freezing `tests/test_loop.py`, whose `_until` the build must edit. The
planner's mend (135d081) locks the recipe test alone; build on from the branch as it stands.

## Acceptance
- [x] Test first: extend `test_just_real_runs_the_real_suite_and_check_leaves_it_out` in `tests/test_real_recipes.py`, the only
  locked test of this spec. `PYTEST_XDIST_AUTO_NUM_WORKERS` joins the names `_pytest` takes out of the environment (`NAMING`).
  `just check` with no unit named passes `-n` and `str(max(1, len(os.sched_getaffinity(0)) // 2))` to pytest, also with
  `OMP_NUM_THREADS=1` set; with `PYTEST_XDIST_AUTO_NUM_WORKERS=3` it passes `-n auto`. On the kit as it is, the first case passes
  `-n auto`.
- [x] By hand, not a locked test: the five units named above pass the one-core run above on this box (the gate has no `taskset`
  share to give), three runs in a row; on the kit as it is, they fail every run on their deadlines. No unit is added to the walk
  files for this.
- [x] `rg -n 'deadline|SETTLE_SECONDS|WALK_SECONDS|WAIT_SECONDS|PUSH_SECONDS' tests/test_loop.py tests/test_stops.py tests/test_stop_by_hand.py tests/test_unfinished_stops.py`
  prints only `_until`'s own guard, and `rg -n '_until\([^)]*, [0-9A-Z_]+[,)]' tests/test_plan_tick.py tests/test_loop_in_process.py tests/test_beat.py tests/test_unfinished_stops.py` prints nothing.
- [x] `tests/test_loop.py`, `tests/test_stops.py`, `tests/test_stop_by_hand.py`, `tests/test_plan_tick.py`,
  `tests/test_unfinished_stops.py`, `tests/test_loop_in_process.py` and `tests/test_beat.py` pass in `just check`, each unit under
  the conftest's 60 s.
- [x] Bounded growth: the test files named in ## Files shrink together, and the justfile shrinks by at least 12 lines.

## Files
- justfile
- tests/test_loop.py
- tests/test_stops.py
- tests/test_stop_by_hand.py
- tests/test_real_recipes.py
- tests/test_plan_tick.py
- tests/test_unfinished_stops.py
- tests/test_loop_in_process.py
- tests/test_beat.py

## Size
~40 lines removed across the three walks, ~17 from the justfile header, ~2 in the check recipe, ~10 in tests/test_real_recipes.py,
10 call sites changed in place across test_plan_tick, test_unfinished_stops, test_loop_in_process and test_beat (one line each, one
constant removed)

## Out of scope
The fakes' own hold loops (`n -lt 300`, a 30 s cap a fake gives itself) and the tick's `timeout=TICK_SECONDS` are bounds on a process
that hangs, not guesses at a step. `tests/kit.py` gains no helper: `_until` stays where the others already import from.
`tests/test_workers_parts.py`'s own `_until` is a different helper and stays as it is. A unit test of `_until` itself: it is a
helper in a file this spec changes, and the lock cannot hold a file the build must edit.
