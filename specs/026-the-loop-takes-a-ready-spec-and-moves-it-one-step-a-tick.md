# The loop takes a ready spec and moves it one step a tick

## Size: ~180 lines

## What
After this, `rudnik run` builds: a ready spec on the remote is taken, built, gated, reviewed and
landed with nobody watching. This is the first installable core. Why a tick that never waits: a
model call takes minutes and a gate up to an hour, and a loop that waits on one feature serves no
other.

A feature is at one step: `building`, `gated`, `landing`. Each step runs as a child process,
`rudnik step <project> <spec>`, which calls the step's function and writes its one-line answer to
`work/step.result`, atomically:
- `building` runs `build.round` (spec 021);
- `gated` runs `steps.judge`, the gate and the review side by side (spec 024);
- `landing` runs `land.land` (spec 025). **A landing that lands writes no answer:** `land.land`
  writes the `landed` record and removes the whole folder, `work` with it, and the child then
  exits. A folder that is gone is a feature ended; the loop needs nothing more. A landing that
  does not land (`moved`, `lost`, `wait`) writes its answer like any other step.

Starting a child removes the last answer first. A child that ended with no answer is read as the
answer `failed the step died`.

**Which process is the child.** When the loop starts a child it records, in a hold, its pid and
its start time as `ps -o lstart= -p <pid>` gives it. A recorded pid names the child only when `ps`
lists that pid, not as a zombie (state `Z`), with the recorded start time. Anything else, a pid
gone, a zombie, a pid that names another process after an exit or a reboot, is a child that has
ended: its answer is read and nothing is ever signalled. When `ps` itself fails, the tick touches
nothing of that feature, signals nothing, and says one line on stderr. Each tick first reaps
(`waitpid`, no wait) every child this loop process started that has exited.

`loop.tick(project)`:
1. Fetch the project. A folder under `features/` with no status (a start that died midway) is
   removed.
2. **Still mine?** A feature whose order line no longer carries the feature's claim
   (`status["claim"]`, spec 016) has its child ended (`loop.end`) and its folder removed: the
   spec was withdrawn, landed, freed, taken again by another box or by this box's own name, or
   never taken (a take whose push was refused or never sent, step 5). The loop writes nothing to
   the order for it. A child that answers `lost` ends the same way.
   **A take that lost its record.** A feature that is still mine and whose claim has no `take`
   record in the ledger gets that one record now: its push was accepted and the process died
   before it wrote it.
   **Except its own landing.** A landing's push takes the claim off the line, and its child can
   die before it wrote the `landed` record. So a feature whose head (`status["head"]`)
   `origin/main` holds under the trailer `Branch-Commit: <head>` (spec 025, step 1) is kept. A
   child of it that still runs is left alone. Otherwise its landing is started again, whatever
   the last child left: `land.land` finds the commit, writes the record once and removes the
   folder. Removing it here would lose the one copy of its rounds, families and waits.
   **Three times, then it stops.** Each such start is first counted in `status["finishing"]`,
   in a hold. When the third child has ended and the folder is still there, the feature is
   stopped on this box alone: the stop is written in the status, the folder is kept, and the
   order is left alone, since its line says `landed` and that is true. No later tick starts a
   child for it: a record that cannot be written is not tried every 20 seconds for ever.
3. For each other feature this box holds: a running child is left alone. A finished child's
   answer moves the feature. On the happy path: `built` goes to `gated` and `green` to
   `landing`. Any other answer is spec 027's; until then it stops the feature with the answer as
   the reason. A feature with no child gets its step's child started, in its own process group.
   Every change of a status here (the step, the pid) is made in a hold (spec 019), so the loop
   never writes over what a child or `retry` wrote.
4. Only one `gated` child runs on a box at a time. The others wait and their status says so.
5. **Take.** While the box holds fewer features than `limits.slots`, and a builder could start
   or is only paused (`route.why_none` for `build` is not `one-family`, spec 009), it takes the
   first `ready` spec whose `## Depends on` have all landed and whose `## Files` share no path
   with a spec any box is building. The folder comes first: `feature.start` at `origin/main` as
   fetched, with a new claim. Then the take is `order.change` with that claim (spec 016). A take
   the remote refused removes the folder; one it accepted writes one `take` record of the claim
   in the ledger, and the next tick starts its child. A process that dies anywhere in between
   leaves a folder that step 2 judges by its line: kept and given its `take` record when the
   line carries its claim, removed when it does not. A box with one family takes nothing: work
   that cannot be reviewed cannot land, so no quota is spent on it.
6. Then every module of the package `rudnik.ticks` runs its `tick(project)`. One that raises is one
   line on stderr, and the tick goes on. The package starts empty: later specs each add a file.

`rudnik run` ticks every project every 20 seconds. `rudnik run --once` ticks once and returns.
Trouble in one project is one line on stderr and never ends the loop. Children outlive the loop:
after a restart the next tick finds them by their pid and start time, or by their answer.

`loop.end(f)` is the one way a child is ended. A child's group is not all of it: a model call
(`call._run`) and a gate's run (`sandbox._spawn`) each start a session of their own, and with
`sandbox = "none"` `sandbox.sweep()` ends nothing. So when the recorded pid names the child (the
rule above), `loop.end` first freezes its tree: STOP to the child's group, then from one
`ps -A -o pid=,ppid=,pgid=` listing STOP to the group of every process descended from it,
repeated until a listing finds no new group (a stopped process forks no more). Then every one of
those groups gets KILL, and `loop.end` waits, ten seconds at most, until `ps` lists none of their
processes but zombies; then `sandbox.sweep()` ends the containers left (spec 012). When the pid
does not name the child, nothing is signalled and only the sweep runs. A tree still there after
ten seconds raises: the tick says one line and keeps the folder. A killed child runs no exit of
its own, so whoever ends it does that, before the folder goes or anyone builds there again.

## Acceptance
- [x] `test_a_ready_spec_is_taken_built_gated_reviewed_and_landed_with_nobody_watching`, with no
  sandbox, a project whose check is `test -f feature.txt`, one ready spec, a fake `claude` that
  commits `feature.txt` and a fake `codex` that answers no findings. `run --once` is called until
  the order says `landed` and the feature folder is gone, sixty seconds at most:
  - the order line passes through `<box> building <claim>` to `landed`;
  - the remote's `main` holds the `Land` commit with `Built-By` Claude's model and `Reviewed-By`
    Codex's;
  - the ledger holds a take, then a build call, then a gate and a review in either order, then a
    landing;
  - no feature folder is left, and within five seconds no child process runs;
  - a module added to a folder on `rudnik.ticks.__path__` was called once a tick, and one that
    raises left one stderr line and stopped nothing.
- [x] `test_a_spec_waits_for_what_it_depends_on_for_a_file_it_shares_and_for_a_second_family`:
  - with slots 2 and three ready specs, where the second depends on the first and the third names
    a file of the first, one tick takes the first alone; after the first lands, the next tick
    takes both others;
  - then the first is left as a landing child killed after its push and before its record
    leaves it (its folder put back as before the landing, with a dead pid, and its `landed`
    record cut from the ledger, as in spec 025's walk): its order line says `landed` and
    carries no claim. The next `run --once`, a new process, does not discard it: ticked on,
    the ledger holds exactly one `landed` record of its claim, with its commit, round count,
    authors and reviewer, and at no tick was the folder gone while the record was missing;
  - a feature whose order line is changed to `withdrawn` on the remote while its fake `claude`
    sleeps is gone after the next tick, and no process of that `claude` is left; so is one whose
    line carries another claim under this box's own name; neither tick wrote to the order;
  - a feature whose status names the test's own pid with another start time is read as a child
    that ended, and the test process gets no signal;
  - a take whose `take` record is cut from the ledger after its push was accepted gets exactly
    one `take` record of its claim from the next tick, and is built;
  - with the `codex` seat removed, a tick takes nothing, calls no model, and the order line
    stays `ready`.
- [x] `just check` is green.

## Files
- rudnik/loop.py
- rudnik/ticks/__init__.py
- rudnik/verbs/run.py
- rudnik/verbs/step.py
- tests/test_loop.py

## Depends on
- 021-a-build-round-records-every-family-it-lets-write
- 025-a-green-reviewed-branch-lands-on-main-as-fetched
