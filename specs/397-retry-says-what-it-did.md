# 397 — retry says what it did

## What
`rudnik retry <spec> [note...]` prints nothing when it works (`rudnik/verbs/retry.py::main`, all three ways out). Where
the spec is held by another box its line reads `retry` at once, but where this box holds it the line goes back to
`building` and nothing tells a retry that was recorded from one that was lost; a person or a session that sees no answer
sends it again. A verb that changed something says what it changed.

After this change `main` prints one line to stdout before each `return 0`, and nothing else moves:

- the stop was lifted here (`stops.lift`): `<spec>: retried on <box>: its stop is lifted, and this box takes it up at its next tick`
- the retry travelled on the spec's line to the box that holds it (`travel`): `<spec>: retry written on its line for <box>:
  that box lifts its stop at its next tick`, `<box>` the holder's name from the line
- only the landed record was owed (`_finish`): `<spec>: on main already: this box writes its landed record at its next tick`

The words say only that the stop is lifted, never that the spec builds again: a stop at `gated` with a `stops.REGATE`
code stays at `gated` and only runs the gate again (spec 368, `stops.lift`), and the line words must hold for it too.

With a note, the first two end in `, with your note` (the third takes no note and refuses one, as today). `<box>` in the
first is `stops.BOX`. `travel` itself prints nothing: other verbs hand through it. A refusal stays a refusal on stderr with
no line on stdout.

## Acceptance
- [x] Test first: the existing walk `tests/test_stop_by_hand.py::test_stop_by_hand_ends_the_child_and_no_tick_starts_another`
  goes on; no new test. Its `retry` of the spec stopped here now also reads stdout, which is exactly
  `<spec>: retried on <box>: its stop is lifted, and this box takes it up at its next tick` and a newline, with the walk's
  own spec and box. After the walk's last look at the spec another box holds stopped, it runs `retry` on that spec with the
  note `try the other way`: the exit code is 0, stdout is exactly `<spec>: retry written on its line for <other box>: that
  box lifts its stop at its next tick, with your note` and a newline, and the spec's line reads the other box, `retry`, its
  claim and the note's four words `try`, `the`, `other`, `way`. It fails at the base (stdout is empty), then passes.
- [x] tests/test_stop_by_hand.py and tests/test_hand.py pass.

## Inputs
- what: the retry verb's three ways out, and the walk that stops and retries by hand
- from: rudnik/verbs/retry.py, tests/test_stop_by_hand.py

## Files
- rudnik/verbs/retry.py
- tests/test_stop_by_hand.py
- tests/grants/397-retry-says-what-it-did.txt

## Depends on
-

## Size
~8 lines of code, ~12 of test.

## Out of scope
What `stop`, `note` and `withdraw` print. The board's words for a retried spec. Any change to the order's lines. Telling
a regate from a rebuild in the printed line.
