# 185 — Every turn is counted in one ledger, and every wait has a clock

## What
20 Nov 2026, the owner: "All features must finish in max 3 loops overall", and no loop may be endless. An audit of every path that
repeats (33 of them) found the counters spread over loop.py and stops.py: `lift` sets the round back to 0, and the waits `remote`,
`one-family` and `no-reviewer` back off with no end (stops.py). `gate-busy` has no producer.

After this there is one mechanism, and every later repeat (186-191) counts through it.

**Turns.** `ledger.CAPS` holds the cap of each kind of turn, and `stops.turn(f, kind, why)` is the only place a turn goes up. The
turn that brings a kind to its cap stops the feature under the kind's own name, a `ledger.STOPS` code. The kinds this spec names,
each with the event that costs one turn:

| kind | cap | one turn is |
|---|---|---|
| `rounds` | 3 | a settle that moves the feature back to building (today's `round` + 1; three rounds, 0 to 2, as spec 181) |
| `no-commit` | 3 | a `failed` at building |
| `no-review` | 3 | a `failed` at gated |
| `no-verdict` | 3 | a `raised` at gated |
| `cannot-check` | 3 | a `failed` at landing |

So `LAST_ROUND` and `FAILURES_TO_STOP` leave loop.py for `ledger.CAPS`; the stops come out the same as today. The four failure
kinds stay "in a row": a settle that moves the step on clears them, as today. `rounds` and every later kind (`moved`, `freed`,
`write`) are cleared by one thing only, a changed spec. `status["round"]` stays the round the records and the board read.
`finishing` and the pidless starts count restarts of one child, not turns, and stay as they are.

**A changed spec.** The source is main: the blob of `specs/<spec>.md` at `origin/main` (`git rev-parse origin/main:specs/<spec>.md`
through `project.git`). `stops.turn` holds it in the status as `spec_blob`. A turn that reads a blob other than the held one clears
the feature's turns (the round to 0, every kind to 0) and then counts its own. A first turn, or one whose read fails, holds what it
read and clears nothing. The builder's checkout is never read for this. So a planner's mend on main gives the feature its turns back.
`lift` (a retry) does not clear turns: it lifts the stop, sets the step to building and keeps the round and every count. A lifted
feature at a cap is stopped again by its next turn of that kind. This supersedes spec 029's "round 0" on a retry.

**Waits.** `ledger.WAIT_HOURS` holds the clock of each `ledger.WAITS` code: `paused` 168 (a weekly seat reset), `one-family` 24,
`no-reviewer` 24, `remote` 6. These are constants, not settings keys. A wait's time is the code's past waits, `waited[<code>]` (the
sum `_end_wait` keeps across restarts), plus the time from this wait's `since` to its `until`. `stops.wait` checks it when a wait
is entered or renewed. Past the code's clock, the feature is stopped as `waited` (a new `ledger.STOPS` code), its why starting with
the wait code (`remote: <why>`), and no wait is held. A wait with no `until` takes its backoff as its `until`. `waited` sums clear
with the turns, on a changed spec. `gate-busy` is deleted from `WAITS`. A past record that names it in a `landed` record's `waited`
(tests/test_report.py) is a past record and stays readable.

## Acceptance
- [x] Test first: extend `test_a_wait_goes_on_by_itself_and_keeps_the_count` in `tests/test_waits.py`. It asserts
      `set(ledger.WAITS) == set(ledger.WAIT_HOURS)` and that `gate-busy` is in neither. Then it walks every `WAITS` code past its
      clock, through `loop.settle` with `wait <until> <code> <why>` whose until lies past the clock, into the stop `waited` naming
      the code. It also walks `remote` with no until, after `waited["remote"]` already holds its clock, into the same stop. On the kit
      as it is, `remote` waits on.
- [x] The same walk asserts `ledger.CAPS` holds the five kinds of the table, each at 3. It drives each kind through `loop.settle`
      with the table's event to its stop under the kind's name, on the third turn. Then it lifts a feature stopped as `rounds` with
      `loop.lift`: the round stays 2, and the next settle back to building stops it as `rounds` again. Then it commits a changed
      `specs/<spec>.md` to the walk's main: the next turn clears the round and the counts and counts 1.
- [x] `tests/test_hand.py::test_a_retry_with_a_note_lifts_a_stop_and_the_builder_reads_the_note`: its retry keeps the round
      (line 262 reads `status.get("round") == 1`, and the comment above says the round is kept). It is the one other line this
      spec changes in a test, for the new rule. No other assertion changes.
- [x] `just check` suites for the files below are green.
- [x] Measure (not a gate): the landing commit states the net line change in `rudnik/`. The aim is about 0: `gate-busy`, the
      loop's own counters and the reset in `lift` go out; `turn` and the clock come in.

## Files
- rudnik/ledger.py
- rudnik/stops.py
- rudnik/loop.py
- tests/test_waits.py
- tests/test_hand.py

## Size
~+10 net lines in rudnik (turn(), the blob read and the clock in; LAST_ROUND, FAILURES_TO_STOP, the reset in lift and gate-busy
out), ~40 in the walk, 2 in test_hand.py
