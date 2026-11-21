# An unfinished stop is finished by the next tick

## Size: ~80 lines

## What
Spec 027's `loop.stop` writes the status, then pushes the order line, then appends the `stop`
record; a push or an append that fails leaves the stop standing but unfinished. After this, the
loop finishes it, and a landing that died after its push stops without losing its folder.

- **Every tick finishes a stop it finds unfinished:** for a feature whose status holds a stop,
  it reads the order line first, as for any feature. When the line no longer carries the claim,
  the feature ends as in spec 026 and no record is written. Otherwise it does steps 2 and 3 of
  `loop.stop`, each only if still owed, so a stop is pushed once and recorded once however many
  ticks it takes. It starts no child.
- **A landing that died after its push.** Spec 026's step 2 keeps the feature and starts its
  landing again, which finds the commit (spec 025, step 1) and costs no call. A third start that
  leaves no record is that step's stop, on this box alone, and its code is `cannot-check`.
- **A landing on `main` that has no record** (its status holds `finishing`, spec 026) has no
  claim left and is not ended. Its stop is step 1 alone, with no claim, and the order is not
  touched; its `stop` record is tried once, a ledger that will not take it is one line on stderr,
  and the stop stands with no record owed (its `landed` record carries the rounds when it comes).

The locked test is a walk under the gate's per-unit bound (tests/conftest.py, 60 s) in the
gate's parallel run.

## Acceptance
- [x] `test_an_unfinished_stop_is_finished_and_a_landed_one_keeps_its_folder`, with the fakes of
  spec 026's walk:
  - a stop made while the remote refuses pushes: the status holds the stop and the order line
    still says `building`; the next tick, with the remote back, pushes `stopped` and writes one
    `stop` record; a stop made while a folder stands where the ledger was: the order line says
    `stopped`, and the tick after the ledger is back writes the one `stop` record, and two more
    ticks write no second record, push nothing and start no child;
  - a landing child that dies with no answer before its push: the step is `landing` again, the
    round is unchanged and `main` has not moved, and the next child lands it;
  - a landing child that dies after its push and before its record, left as in spec 026's
    walk, while a folder stands where the ledger was, so that no record can be written: ticked
    on, exactly three children are started and each dies; then the status holds the stop
    `cannot-check`, with one stderr line for its record, and ten more ticks start no child. The
    folder is kept, the round is unchanged, and the order line is `landed` as pushed. With the
    ledger back, and the stop cleared and `finishing` set to 0 in a hold, the next child
    writes the one `landed` record, and then the folder is gone;
  - a stop of a feature whose order line was taken again under another claim changes nothing on
    the remote and writes no `stop` record.
- [x] `just check` is green.

## Files
- rudnik/loop.py
- tests/test_unfinished_stops.py

## Depends on
- 027-a-failure-costs-a-round-a-wait-costs-none-and-five-rounds-stop
