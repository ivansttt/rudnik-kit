# `stop` ends a feature by hand

## Size: ~90 lines

## What
After this, the user can stop a feature by hand. No tick can start a successor to the child the
stop ends, and no failure can leave that child running with nothing on the box that knows it.
The stop comes first and the child is ended after it. If the child were ended first, a tick
between the two could see a finished child and start the next step before the stop was written.

`rudnik stop <spec> [why...]` stops the feature first, then ends its child:
- `loop.stop` with the code `by-hand` and the reason given (or `stopped by hand`) does not drop
  the child record. In the same hold that writes the stop, it moves the record from `child` to
  `ending`. This needs the claim like every stop (spec 027). Its other callers and their codes
  keep today's behaviour: the record is dropped.
- The verb ends the child in a `finally` around `loop.stop`, so a push or a ledger append that
  raises still ends it. It reads `ending` from the status and calls `loop.end` with that
  record. `loop.end` ends that child and the container it left (spec 026). Its other callers
  pass the status's `child`, as today. Once `loop.end` returns, `ending` is removed in a hold.
  If `loop.end` raises, `ending` stays in the status, the verb exits non-zero with the error,
  and the stop stands.
- `ending` is never lost. A tick that finds a stop standing ends an `ending` child before it
  finishes publishing the stop (`_unfinished`). A second `stop <spec>` does the same, and so
  does `_not_mine`. A tick never starts a child while `ending` is in the status.
- `loop._start` spawns the child inside one hold. That hold checks for a stop (a stopped
  feature is never spawned) and records `{"pid": pid, "starting": starts}` with no `lstart`.
  If Popen raises, the record stays `{"starting": starts}`, as it does today.
- A record with a pid and no `lstart` is a partly adopted child. `_live` counts it as alive
  when its pid is listed, is no zombie, and its command line ends with
  ` step <project> <spec>`. Only one `rudnik step` of a spec runs on a box, so that names the
  child. `loop.end` ends a record of this kind, whether it came from `child` or from `ending`.
- `_adopt` adds `lstart` in a hold, to the record already there, and only while the status
  holds no stop and its `child` still carries that pid. If the stop has taken the record,
  adoption writes nothing, so a late adoption never brings back a child record after a stop.
- With the order line taken by another box under a new claim, `stop` is refused before any
  hold, saying who holds the spec now. The remote and the status are not touched.

`stop` names the spec the way `retry` does: `<spec>`, or `<project>/<spec>` when two projects
hold one name. It imports the lookup from `rudnik/verbs/retry.py` (spec
029-retry-and-stop-are-the-users-hand) and writes no lookup of its own.

## Acceptance
- [x] `test_stop_by_hand_ends_the_child_and_no_tick_starts_another`, from a feature building
  under its claim with its child running:
  - `stop <spec> wrong idea` ends the child, and the order line reads `<spec> <box> stopped
    <claim> wrong idea`; the ledger holds one `stop` record with the code `by-hand`, and the
    status holds no `child` and no `ending`;
  - a tick after it starts no child, and no `rudnik step` of the spec is left running;
  - `retry <spec>` then lifts that stop and the next tick starts the builder;
  - with the order line taken by another box under a new claim, `stop` is refused, and the
    remote's line is unchanged;
  - a name that two projects hold is refused with both `<project>/<spec>` forms.
- [x] `test_stop_by_hand_ends_the_child_when_publishing_fails_or_adoption_is_late`:
  - with the remote unreachable, `stop <spec>` exits non-zero, yet the child is ended and the
    stop stands; a tick once the remote is back pushes the stopped line, writes the one `stop`
    record, and starts no child;
  - with `ending` left in the status over a running `rudnik step` of the spec, a tick ends that
    child and removes `ending`;
  - with a child whose record holds its pid and no `lstart`, `stop <spec>` ends it, and an
    `_adopt` of that pid after the stop leaves the status with no `child`.
- [x] `just check` is green.

## Files
- rudnik/verbs/stop.py
- rudnik/loop.py
- tests/test_stop_by_hand.py

## Depends on
- 029-retry-and-stop-are-the-users-hand
