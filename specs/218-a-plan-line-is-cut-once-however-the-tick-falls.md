# A plan line is cut once however the tick falls: the plan tick reads PLAN.md again after its `ps`

## What
21 Nov 2026: the gate is not reliably green. On a fresh clone, `uv run just check` failed on
tests/test_plan_tick.py::test_one_line_in_the_plan_is_cut_built_landed_and_ticked_by_the_loop_alone with `assert 2 == 1`. Run alone
it failed 4 of 14 times on a loaded 6-core machine. The failing line is the walk's `assert _cuts(starts, box.name) == 1` after the
landing: the loop started `rudnik plan <project>` twice for one plan line.

The cause is in the product, not the test. In rudnik/ticks/plan.py, `tick` reads PLAN.md once, at its start
(`text = project.show(name, plan.PLAN)`), and `_cut` decides on that text after it lists the processes under the record's lock
(`loop.ps_listing()`, then `_runs`). A cut that pushes its mark and exits between the read and the listing is found ended (`_runs`
unlinks its record and says False), and `_cut` starts a second cut on the older text, where the line has no mark yet. The cut's
commit was already in the clone's origin/main: `order.commit` sets `refs/remotes/origin/main` to the pushed sha before the cut
exits, so a read after the listing sees the mark. The window is short (`first_line`, `free_slots`, `two_families`, the lock), so
it opens only under load: 12 runs on one core and 15 runs three at a time on two cores did not hit it. Evidence, from copies of
main:
- A 1.5 s sleep put in `_cut` before the listing, with the fake planner answering 0.8 s after it is freed, fails the walk at the
  same line every run. The second cut's cut.log says `no plan line to cut`: it fetched, found the line marked and asked no model.
  So the waste is a process start and a claim commit, not a paid call, but the line is still "cut" twice.
- A log of `_cut` showed the read of PLAN.md is the stale one, not the fetch: the tick after the cut ended read a fresh
  origin/main in `tick`, and only a cut that ends inside `_cut`'s window doubles.
- The walk below, forced through that window by a fake `ps`, fails 3 of 3 at the base with `assert 2 == 1` and passes 50 of 50
  in a row with the change.

The change, in rudnik/ticks/plan.py `_cut`: under the lock, after `listing = loop.ps_listing()`, a cut starts only when
`not _runs(name, record, listing)` and `plan.first_line(project.show(name, plan.PLAN) or "") is not None`. Add one comment line
above it saying why (the plan is read again after the listing: a cut that ended since `tick` read it left its mark in the clone's
origin/main, spec 218, 21 Nov 2026), and add "the plan read again" to `_cut`'s docstring list. The cheap `plan.first_line(text)`
check at the top of `_cut` stays, so a tick with nothing to cut takes no lock and runs no `ps`. No fetch is added. Nothing else in
the product changes.

The test, in tests/test_plan_tick.py, makes the walk go through the window every run instead of by chance:
- `import shutil`.
- A new constant `PS`, beside `BROKEN_PS`, the fake `ps` on the kit's PATH. Text, with `{control}`, `{record}` and `{ps}`
  filled by `str.format`:
  ```
  #!/bin/sh
  if [ -e {control}/release-on-ps ] && ! flock -n {record}.lock true; then
      rm -f {control}/release-on-ps {control}/hold-plan
      pid=$(sed -n 's/.*"pid": *\([0-9]*\).*/\1/p' {record})
      n=0
      while [ -n "$pid" ] && [ $n -lt 600 ] && {ps} -o stat= -p "$pid" | grep -qv Z; do sleep 0.1; n=$((n + 1)); done
  fi
  exec {ps} "$@"
  ```
  (In the Python string the two backslashes in the sed line are doubled.) Armed, only the `ps` the plan tick runs while it holds
  the cut record's lock (`conf.locked` holds a flock on `<record>.lock`) frees the held plan call, waits until the cut's pid is
  gone or a zombie, then lists. Unarmed, or under no lock, it is the real `ps`. `flock` is util-linux's.
- In `_fakes`, after the codex fake: `_script(box.tmp / "bin" / "ps", PS.format(record=shlex.quote(str(_record(box))),
  ps=shlex.quote(shutil.which("ps") or "ps"), **quoted))`. `_record` is the file's existing helper.
- In the walk, the line `(box.control / "hold-plan").unlink()` after the held phase's `assert _cuts(starts, box.name) == 1`
  becomes: a comment (the cut answers and ends between the tick's read of PLAN.md and its `ps`: still one cut),
  `(box.control / "release-on-ps").touch()`, `tick()`, `assert _cuts(starts, box.name) == 1, starts.read_text()`.
Every other assert of the walk stays as it is. tests/test_plan_tick.py's second walk,
`test_a_cut_whose_start_died_before_its_pid_is_found_and_never_doubled`, gets the same fake `ps` from `_fakes`, never armed, and
passes unchanged.

## Acceptance
- [x] `test_one_line_in_the_plan_is_cut_built_landed_and_ticked_by_the_loop_alone` in tests/test_plan_tick.py, with the armed fake
  `ps` above, fails at the base with `assert 2 == 1` on the assert right after the armed `tick()`, and passes with the change.
- [x] `test_a_cut_whose_start_died_before_its_pid_is_found_and_never_doubled` in tests/test_plan_tick.py passes.
- [x] rudnik/ticks/plan.py's `_cut` reads PLAN.md with `project.show` after `loop.ps_listing()` and before `_start`, and calls no
  `project.fetch`.

## Files
- rudnik/ticks/plan.py
- tests/test_plan_tick.py

## Size
+3 lines in rudnik/ticks/plan.py, about +20 in tests/test_plan_tick.py

## Out of scope
- A fetch in the plan tick: the clone's origin/main already holds the cut's commit when the cut exits.
- The second cut's own run (`plan.cut` ending `none`): it already asks no model when the line is marked.
- Any other flaky walk in the gate: each is its own spec.
