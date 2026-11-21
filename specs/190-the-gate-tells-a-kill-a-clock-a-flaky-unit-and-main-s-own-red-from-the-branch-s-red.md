# 190 — The gate tells a kill, a clock, a flaky unit and main's own red from the branch's red

## What
20 Nov 2026: gate.py calls every non-zero exit red, so an out-of-memory kill on a 24 GB box or a timeout costs the feature one of
its three rounds. This spec covers only the kill and the clock. The flaky unit and main's own red are cut to
`201-a-red-unit-is-rerun-alone-and-on-main`, which starts after this lands. After this, in `gate._set_up_and_check`:
- **Killed.** A check whose code is negative, or 128+n with n from 1 to 31, answers `wait - killed the check was killed by signal <n>`.
  A negative code is what `sandbox._spawn`'s `process.wait()` returns on the no-sandbox path (-9 for SIGKILL). 128+n is what a
  container client reports for the same kill. A code the sandbox names by its own constant (`TIMED_OUT`, and any later one for a
  step the kit itself ended) is read by that constant first and never as killed.
- **Twice.** When the status's `gated` record is of the same head and its verdict is `killed`, a second kill answers
  `kit the check was killed twice in a row by signal <n>`. That is the stop `kit`, a new `ledger.STOPS` code, read through a new
  `loop.STOPPING` row `kit` -> `kit`.
- **Out of time.** `sandbox.TIMED_OUT` (124) answers `wait - out-of-time the check ran past its <m> minutes`, in place of today's
  `red out of time ...`.
- `killed` and `out-of-time` are new `ledger.WAITS` codes, each with a `ledger.WAIT_HOURS` clock of 6. These are constants, not
  settings keys. Past the clock, 185's rule stops the feature as `waited`.
- `gate.run`'s record carries the wait's code as its verdict (`killed`, `out-of-time`) and `kit` for the stop, never the bare
  word `wait`. That is how the next gate reads the kill before it. `steps._answer` returns a gate `wait` or `kit` line ahead of
  the review, as it returns `cannot`. No round is spent: a wait runs the gate again on the same head.
- `rudnik/sandbox.py` does not change: the gate reads the code that `sandbox.run` already returns.

## Acceptance
- [x] Test first: extend `test_the_gate_judges_the_branch_merged_with_main_as_it_is_now` in `tests/test_gate.py`, under
      `sandbox = "none"` as the walk runs:
      - A check `kill -9 $$` answers `wait - killed ...`, and its record's verdict is `killed`.
      - With that record in the status, the same check answers `kit ...`.
      - The walk's check that runs past a clock of one second now answers `wait - out-of-time ...`. This is the one existing
        assertion that changes: line 264's `red out of time`.
      Each of the three answers goes through `loop.settle` with the feature at `gated`. The two waits are held under their codes,
      the `kit` stops the feature as `kit`, and the round stays where it was. On the kit as it is, all three are red.
- [x] The suites of the files below are green, and so is `tests/test_waits.py` (185's `set(WAITS) == set(WAIT_HOURS)`).
- [x] Bounded growth: `rudnik/` grows by no more than 25 lines.

## Files
- rudnik/gate.py
- rudnik/ledger.py
- rudnik/loop.py
- rudnik/steps.py
- tests/test_gate.py

## Size
~20 lines in rudnik (the code rule, the second kill, two waits, one stop, one STOPPING row, the verdict word, one `_answer`
condition), ~25 in the walk

## Depends on
- 185-every-turn-is-counted-in-one-ledger-and-every-wait-has-a-clock
