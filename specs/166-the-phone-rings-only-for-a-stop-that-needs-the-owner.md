# The phone rings only for a stop that needs the owner, and a fault of the machine comes silently

## What
19 Nov 2026, the parity audit: the private kit rings the phone only for what needs its owner
(`lib/core/notify.py`: priority `high` is "needs him"; a machinery stop the fleet fixes is never pushed). rudnik-core's
alerts plug-in sends every message at `Priority: high`: `post` in `plugins/alerts/rudnik_alerts/__init__.py` sets the header
for all of them, and `_message` turns each stop but `by-hand` into one. The walk in `tests/test_alerts_stop.py` pins it today:
a `no-commit` stop reaches the phone with priority `high`. A stop of the machine (`no-commit`, `no-review`, `no-verdict`,
`cannot-check`: a tool, a seat or the gate failed three times in a row, `FAILURES_TO_STOP` in `rudnik/loop.py`) wants a box
mended, not the owner's judgment. A `blocked` stop, a `rounds` stop and a planner question want his judgment on the spec.
On ten boxes, one dead seat stops a feature on each of them, and the phone rings ten times in the night.

This spec supersedes one clause of the landed specs 114-alerts-plug-in-sends-a-stop-once and
102-the-alerts-plug-in-tells-the-phone-of-a-stop: where they send every message with `Priority: high`, each message now
carries the priority this spec gives it. Every other rule of 114 (the queue, the cursor, the lock, the send round, no
redirect, nothing sent blank, `RUDNIK_NO_ALERTS`) stands as it is. 114's line in the walk that asserts the `no-commit`
message carries `high` is the very behaviour this spec changes: the builder rewrites that assertion to `low`. That is the
change the spec asks for, not a weakened test. Spec 169 builds on the priority this spec adds.

The change:
- `_message` gives each message its priority as well: `high` for a `blocked` or `rounds` stop and for a planner question,
  `low` for a stop of the machine. ntfy shows a `low` message in its list and makes no sound. `by-hand` still sends nothing:
  the owner made that stop himself.
- `post(title, body, priority)` sends that priority. `rudnik alerts --test` stays `high`.
- The queue in `state.json` keeps the priority with each message. A queued pair written by the plug-in as it is now is
  sent `high`, so a box that updates with messages still queued sends them all.

## Acceptance
- [x] Test first: extend `test_a_stop_reaches_the_phone_once_and_a_wait_never` in `tests/test_alerts_stop.py`. The
  existing assertion that the new `no-commit` stop's message carries priority `high` becomes `low` (this replaces 114's
  assertion on purpose; see What). The `blocked` and `rounds` messages after the 500 carry `high`. The planner question's
  message carries `high`. The `no-review` message after the 302 carries `low`. A `state.json` whose queue holds a
  `[title, body]` pair from before is sent on the next tick, with priority `high`. On the code as it is the walk fails: the
  `no-commit` message carries `high`.
- [x] `tests/test_alerts_stop.py` and `tests/test_no_alerts_env.py` pass.
- [x] Bounded growth: `plugins/alerts/rudnik_alerts/__init__.py` grows by at most 10 lines over main, and no file under
  `rudnik/` changes. (114's 140-line bar for the package is already passed on main, 145 lines; this bar is the one that
  holds for this change.)

## Files
- plugins/alerts/rudnik_alerts/__init__.py
- tests/test_alerts_stop.py

## Size
~8 lines in plugins/alerts/rudnik_alerts/__init__.py, ~12 in tests/test_alerts_stop.py

## Out of scope
- Editing the text of specs 102 or 114: they are landed; this spec records the one clause it supersedes.
- The planner's mend of a `blocked` stop: a model reads the BLOCKED words, the spec and the plan, and gives one ruling
  through a retry. rudnik-core has no such mend: `rudnik/plan.py` and `rudnik/ticks/plan.py` cut PLAN.md into specs and ask
  questions, and neither reads a stop. The mend would be a new role call that writes the spec on main and retries the
  feature from whichever box holds it (spec 164's lift). That is its own spec, under the core's zero line budget, and it
  sits beside the unclog spec (173). Until it exists, a `blocked` stop rings the phone, as it does now.
- A second quiet retry of `no-review` and `no-verdict`: the loop already retries each failure, and stops on the third in a
  row (`_go_on`, `FAILURES_TO_STOP`). A stop is already that retry's end.
- One message per cause (the kit's `AGAIN`): a burst of stops of the machine now comes silently, so grouping it buys
  little.
