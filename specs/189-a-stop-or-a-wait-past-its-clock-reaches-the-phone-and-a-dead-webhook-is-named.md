# 189 — A stop or a wait past its clock reaches the phone, and a dead webhook is named

## What
20 Nov 2026: alerts never send a wait, so a remote that is down for days stays silent. A webhook that keeps failing also blocks the
alerts queue, and nothing says so. After this, the `waited` stop (185) is sent once, like every stop. The alerts plug-in sends every
stop whose code is not `by-hand`, so once 185 lands, `waited` needs no new code here. This spec only proves it.

A dead webhook is counted in the plug-in's own `state.json`: `fails` sits next to `cursor` and `queue`, and `fleet.kept` keeps the
fleet part as it is now. A send that is not taken adds one. A send that is taken sets it to 0. When `fails` reaches 3, `tick` makes no
send until a new message is queued. A new stop or a new planner question clears `fails` to 0, and the queue is tried again, oldest
first, as it is now.

The dead webhook is named by the plug-in's own verb, not by `rudnik status`. `tests/test_module_budget.py` holds `rudnik/` at
10215 + 20 lines, and main is already exactly at that bar. So `rudnik/` does not grow. Bare `rudnik alerts` prints
`alerts: unsent <n>` (n is the queue's length) while `fails` is 3 or more. Otherwise it prints `alerts: <n> queued`.
`rudnik alerts --test` stays as it is. Any other argument is refused with `usage: rudnik alerts [--test]`.

## Acceptance
- [x] Test first: extend `test_a_stop_reaches_the_phone_once_and_a_wait_never` in `tests/test_alerts_stop.py`. A `waited` stop record (`code="waited"`, why `remote: <why>`) is sent once, titled `<project>: <spec> stopped (waited)`. Set the webhook to answer 500. After three ticks with a message queued, bare `rudnik alerts` prints `alerts: unsent 1`, and a fourth tick makes no request. Then a new stop is logged and the server answers 200 again: the next tick sends both messages, oldest first, and `rudnik alerts` prints `alerts: 0 queued`. On the kit as it is, the fourth tick sends again, and bare `rudnik alerts` is refused.
- [x] Bounded growth: `rudnik/` does not grow at all (`tests/test_module_budget.py` stays green), and `plugins/alerts/` grows by no more than 15 lines.

## Files
- plugins/alerts/rudnik_alerts/__init__.py
- tests/test_alerts_stop.py

## Size
~12 lines in the plug-in, ~20 in the walk

## Depends on
- 185-every-turn-is-counted-in-one-ledger-and-every-wait-has-a-clock
