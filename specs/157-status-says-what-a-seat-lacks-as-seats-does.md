# Status says what a seat lacks as seats does

## What
19 Nov 2026, the publish audit, reproduced the same day on main cb1b2fd: with no Claude token, `rudnik status` prints
"seat claude (anthropic): needs no token: run `claude setup-token` and put its token in ...", which reads as "needs no token", the
opposite of what it means. `rudnik/verbs/status.py`'s `_seat` writes `f"needs {seat['need']}"`, and every need `rudnik/seats.py`
writes already says what is missing: "no token: ...", "no login it can use: ...", "chmod 600 ...: group or others can read it",
"the claude CLI (this key runs through it)", "off (config.toml)". Put after "needs", most of them read wrong. `rudnik seats`
prints the same need with nothing before it (`seat.need or seat.state`), and reads right.

The change: `_seat` shows the need as it is, as `rudnik seats` does: `state = seat["need"]`. One line.

## Acceptance
- [x] Test first: extend `test_status_puts_the_users_stops_first_and_explains_every_wait` in `tests/test_status.py`. At its end, with
  `CLAUDE_CODE_OAUTH_TOKEN` taken out of the environment, status prints a line holding `seat claude` and `no token:`, and no line
  holds `needs no`. On the kit as it is, the claude line reads `needs no token:`.
- [x] `tests/test_status.py` and `tests/test_seats.py` pass.
- [x] Bounded growth: `rudnik/verbs/status.py` does not grow.

## Files
- rudnik/verbs/status.py
- tests/test_status.py

## Size
1 line in rudnik/verbs/status.py, ~5 in tests/test_status.py

## Out of scope
The need texts themselves: they read right on their own, and `rudnik seats`, `doctor` and `init` print them so.
