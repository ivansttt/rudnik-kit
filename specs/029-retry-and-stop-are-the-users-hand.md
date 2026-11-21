# `retry` is the user's hand on a stop

## Size: ~75 lines

## What
After this, the user has one command that lifts a stop, and a stop is lifted one way only. Why a
note: a stop usually means the spec left something open, and the user's one sentence is what
settles it. Both the builder and the reviewer must read it, or the reviewer sends back what the
user allowed. (The builder's and the reviewer's prompts already open with `status["rulings"]`,
specs 021 and 023; this spec only writes them.)

`rudnik retry <spec> [note...]`:
- For a stopped feature this box holds: the order line is brought to `<box> building <claim>`
  with the feature's claim (spec 016) in one `order.change`: `Order.resume(spec, claim)` when it
  reads `stopped` under that claim; nothing, and nothing pushed, when it reads `building` under
  that claim already (the stop's own push failed, or an earlier `retry` pushed and then failed
  before its status write). Then, in one hold: the note is appended to `status["rulings"]`, the
  stop is cleared, the round count returns to 0 and the step is `building`. `status["authors"]`
  is kept: a retry does not make a family that wrote the branch fit to review it. Every step is
  safe to do again, so a `retry` that failed half-way is finished by the next `retry`.
- **Except a landing already on `main`** (stopped with `finishing` in its status, spec 026):
  only its `landed` record is owed, so no claim is asked for and the remote is not touched. In
  one hold the stop is cleared and `finishing` returns to 0. The step stays `landing` and the
  round count is kept, because the record will hold it. The next tick starts the landing
  again, and it writes the record. Nothing is built or reviewed again, so a note is refused.
- For any other feature whose order line no longer carries its claim, nothing is changed on
  the remote and `retry` is refused, saying who holds the spec now.
- For a spec stopped in the order that this box does not hold: its line returns to `ready`
  (`Order.release` with the claim the line shows), for any box to take. A note cannot travel that
  way and is refused, with the box that holds it named.
- A spec that is not stopped is refused, saying what state it is in.

A spec is named `<spec>`, or `<project>/<spec>` when two projects hold one name; a name two
projects hold is refused with both listed. That lookup is one function in
`rudnik/verbs/retry.py`, so a later verb on a feature imports it rather than writing its own. To
withdraw a spec for good, the user changes its order line to `withdrawn` on `main`; the loop ends
its feature at the next tick (spec 026).

## Acceptance
- [x] `test_a_retry_with_a_note_lifts_a_stop_and_the_builder_reads_the_note`, continuing spec 027's
  walk at a feature stopped as blocked:
  - `retry <spec> use the old parser` puts the order line back to `<box> building` with the same
    claim and clears the stop; at the next ticks the builder's prompt opens with `use the old
    parser`, and the reviewer's prompt holds it too;
  - the round count started again at 0, and `status["authors"]` still holds the builder's family;
  - a key a running child added to the status in a hold, between `retry` reading and writing, is
    still there;
  - a feature stopped in its status whose order line still reads `<box> building <claim>` (the
    stop's push failed): the walk makes this state by writing the stop into the feature's status
    in one hold, as `loop.stop` does, and pushing nothing, and runs no tick before the `retry`
    (a tick would push the stop, spec 027). `retry` pushes nothing (the remote's head is
    unchanged), clears the stop, and the next tick starts the builder;
  - a landing stopped after its push for want of its record, as in spec 027's walk: `retry
    <spec>` leaves the remote's line `landed` and writes nothing to the order; the status holds
    no stop, `finishing` 0, the step `landing` and the round it had; the next tick's child
    writes the record, the ledger holds exactly one `landed` record of its claim, and the
    folder is gone;
  - `retry` of a spec that is building is refused, naming its state;
  - `retry` of a spec stopped with no feature here sets its line to `ready`; with a note it is
    refused;
  - with the order line taken by another box under a new claim, `retry` is refused, and the
    remote's line is unchanged;
  - a name that two projects hold is refused with both `<project>/<spec>` forms.
- [x] `just check` is green.

## Files
- rudnik/verbs/retry.py
- tests/test_hand.py

## Depends on
- 027-a-failure-costs-a-round-a-wait-costs-none-and-five-rounds-stop
