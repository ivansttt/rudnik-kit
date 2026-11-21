# A wait goes on by itself and is counted by its time

## Size: ~80 lines

## What
Spec 027 stops a feature whose own work cannot go on. After this, the loop also handles what is
nobody's job: an account is out, the remote is down, the gate is busy. That is a **wait**: the
feature stays at its step and goes on by itself. Why: a kit that stops for every outage needs a
person all day. A wait has a code, as a stop has, for the same reason: what leaves the box
(spec 042) carries codes and never text.

- **`loop.settle(f, answer)`** takes one more row, at any step: `wait <until> <code> <why>`:
  the step runs again at `<until>`. No round is counted.
- **`<until>` has three forms**, the ones the producers already write: `-` (no time, from
  either), whole Unix seconds (rudnik/review.py), and UTC ISO `YYYY-MM-DDTHH:MM:SSZ`
  (rudnik/build.py). The two timed forms name the same moment the same way. Anything else is
  read as `-`: a malformed time is a wait with no time and takes the backoff below, never a
  failure and never a raise.
- **`loop.WAITS`** is the list of wait codes: `paused`, `one-family`, `no-reviewer`, `remote`,
  `gate-busy`. A code outside it raises.
- **`loop.wait(f, code, why, until=None)`** sets the wait and the moment it began, `since`. A new
  code is one `wait` record in the ledger; the same code again is none.
- **The backoff of a wait with no time.** It is kept in the status as the length of the last
  untimed wait. The first untimed wait lasts 30 seconds and each next one doubles, up to ten
  minutes. A timed wait neither advances nor resets it; a change of code does not reset it. Any
  row of `settle` that is not a wait (the next step, a failure, a stop) clears it, so a feature
  that left a step and came back to it, or moved on, starts again at 30 seconds.
- **A wait changes no count.** At any step and of any length, a wait leaves
  `status["failures"]` and `status["round"]` as they were: an outage between two failures does
  not make them less in a row.
- **A wait is counted when it ends, by the time that really passed.** When the tick starts the
  step again, or a stop comes first, the seconds since `since` are added to
  `status["waited"][<code>]`, in the same hold. Two waits with one code are one sum. `until` is
  only when the kit meant to look again: a box that was off, or a loop that did not run, makes
  the wait longer, and the count says so. The status is a file, so the count outlives a restart;
  the landing writes it into its record before the folder goes (spec 025).

The locked test is a walk under the gate's per-unit bound (tests/conftest.py, 60 s) in the
gate's parallel run: drive `settle` and `loop.wait` directly, with a clock the test sets, where
the box needs no child; it starts at most five children in all.

## Acceptance
- [x] `test_a_wait_goes_on_by_itself_and_keeps_the_count`, with the fakes of spec 026's walk:
  - a builder child that commits nothing, waits `paused`, commits nothing, waits, and commits
    nothing stops as `no-commit` at round 2: a wait keeps the count;
  - quota words from a builder child give a wait with the vendor's time and the code `paused`,
    one `wait` record over three ticks, and no stop; once the time has passed, the next tick
    starts the step again;
  - that tick came 90 seconds after the wait began, where `until` had named 60:
    `status["waited"]` holds `paused` with 90; a second wait with the same code, 40 seconds
    long and counted by a loop that is a new process, makes it 130 and writes no second record;
  - the rows `wait <unix seconds> no-reviewer x` and `wait <the same moment as ISO Z> remote x`
    set the same `until`; `wait soon remote x` is a wait with no time;
  - waits with no time last 30 and then 60 seconds, a timed wait between them changing neither;
    after a non-wait row of `settle`, the next one lasts 30 again;
  - `loop.wait(f, "nonsense", ...)` raises.
- [x] `just check` is green.

## Files
- rudnik/loop.py
- tests/test_waits.py

## Depends on
- 027-a-failure-costs-a-round-a-wait-costs-none-and-five-rounds-stop
