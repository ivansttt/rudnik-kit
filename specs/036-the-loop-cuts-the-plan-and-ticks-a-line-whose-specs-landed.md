# The loop cuts the plan, and ticks a line whose specs landed

## Size: ~70 lines

## What
After this, the whole path runs from one sentence: the user pushes a line to `PLAN.md`, and the
running loop cuts it, builds it, lands it and ticks the line. Nobody runs `rudnik plan` by hand.
Why the tick only starts a child: cutting is a model call of minutes, and a tick never waits.

`ticks/plan.py`, the loop's part (spec 026), once a tick for each project:
1. **Cut.** When `PLAN.md` on `main` has a line to cut (spec 035's rule 1), the box has a free
   slot, two families are here (the rule of spec 026's take: a box that can land nothing plans
   nothing), and no cut of this project runs here (the rule below), it starts
   `rudnik plan <project>` as a child, in its own process group. One cut a project at a time.
2. **Tick.** A plan line whose mark names specs that have all landed, and that still reads
   `- [ ]`, becomes `- [x]`, in one `order.commit`. Nothing else of the line changes.

**Which process is the cut.** The cut's record is the file `cut` in the project's state folder
(`conf.state_dir() / <project>`), read and written only under `conf.locked` on that file, and the
whole of step 1, from reading the record to writing it after the start, is made under that one
lock. The record is written before the child exists: `{"starting": true}` first, then the
`Popen`, then `{"pid": <pid>, "lstart": <ps -o lstart= of it>}`. So a loop that dies anywhere in
a start leaves a record, never a running cut with none. A tick reads the record so, before any
cut, with one `ps -A -ww -o pid=,stat=,lstart=,args=` listing (spec 026's rule of the child):
- **no record:** no cut runs; step 1 may start one.
- **a pid and start time:** the cut runs while `ps` lists that pid, not as a zombie, with that
  start time. Anything else is a cut that ended: the record is removed, nothing is signalled,
  and step 1 may start one in this same tick.
- **`starting`, no pid** (a start that died between the record and the pid, or before the
  `Popen`): a live process, not a zombie, whose command line ends with ` plan <project>` is that
  cut; its pid and start time are written as the record, and no cut is started. No such process:
  the start never ran or has ended, the record is removed and step 1 may start one.
- **a record that is not one of these** (empty, cut short, not JSON): read as `starting`.
- **`ps` fails:** the tick starts no cut for that project, removes nothing and says one line on
  stderr. Step 2 still runs.
Each tick first reaps (`waitpid`, no wait) every cut child this loop process started that has
exited. Two cuts that still meet, from two boxes or a record lost by hand, are spec 035's: its
`cutting` line lets one run commit and ends the other.

A project with no `PLAN.md` gets neither: its specs are written by hand, and the loop builds them.

## Acceptance
- [x] `test_one_line_in_the_plan_is_cut_built_landed_and_ticked_by_the_loop_alone`, with no
  sandbox, a project whose check is `test -f feature.txt`, a `PLAN.md` with one feature line, an
  empty order, and fakes: Claude answers the plan role with one spec, then builds it; Codex finds
  nothing. `run --once` is called until the plan line is ticked, ninety seconds at most:
  - the remote's `main` holds the spec file, a `Land` commit, the order line `landed`, and the
    plan line as `- [x] <the same words> <!-- spec 001-<slug> -->`;
  - while the cut's child ran, a tick started no second cut;
  - with slots 1 and a feature building, a new plan line is not cut until the slot is free;
  - with the `codex` seat removed, a new plan line is not cut and no model is called;
  - a project with no `PLAN.md` runs its ticks with no error line and no commit.
- [x] `test_a_cut_whose_start_died_before_its_pid_is_found_and_never_doubled`, with no sandbox
  and a `PLAN.md` line to cut, the record `cut` written by hand, `run --once` each time:
  - `{"starting": true}` and a live process whose command line ends with ` plan <project>` (a script
    the test starts as `<tmp>/rudnik plan <project>`, which sleeps): no cut is started and the record then holds
    that process's pid and start time; once the test ends it, the next tick starts one cut;
  - `{"starting": true}` and no such process: the tick removes the record and starts one cut;
  - a pid that names a live process with another start time, and a record cut short: each is
    read as ended or as `starting` by the rules above, and one cut is started;
  - with a `ps` that exits non-zero on the `PATH`: no cut is started, the record is unchanged,
    and stderr has one line.
- [x] `just check` is green.

## Files
- rudnik/ticks/plan.py
- tests/test_plan_tick.py

## Depends on
- 027-a-failure-costs-a-round-a-wait-costs-none-and-five-rounds-stop
- 035-a-plan-line-is-cut-into-specs-or-one-question
