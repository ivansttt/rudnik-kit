# No ready seat is not called one family

## What
19 Nov 2026, the README-only install: Claude Code and Codex were both installed, neither had a login yet (`state = "needs"`), and
init, doctor, demo and status all said `one family here: ... add deepseek`. There were two families on the box and no ready seat.
`route.why_none()` (`rudnik/route.py`, `def why_none`) counts the families of ready seats (`_families`, through `_on`). With none
ready, `len(_families(seats)) < FAMILIES_FOR_REVIEW` holds, so it gives the one-family line, and `second()` names a family to add,
not the logins the box is missing.

The change: in `why_none()`, when `_families(seats)` is empty, the code stays `one-family` (its callers in `rudnik/verbs/` and
`tests/test_waits.py` read it), but the line says no seat is ready yet and that `rudnik seats` names what each one needs. The line
does not name a family to add. With one family ready, the line stays as it is.

## Acceptance
- [ ] Test first: extend `test_an_empty_route_says_why` in `tests/test_route_why.py`, through its local helper `why(...)` (which
  wraps `route.why_none` and checks it against `route.choices`). On a box of `claude` and `codex` (`_box("claude", "codex")`) with
  both seats set to `state = "needs"`, `why("build", ...)` gives code `one-family`, and its line holds `rudnik seats` and neither
  `one family here` nor `DEEPSEEK_API_KEY`. On the kit as it is, the line says `one family here` and names DeepSeek's key. The
  walk's Claude-alone case still names `DEEPSEEK_API_KEY`.
- [ ] Bounded growth: `rudnik/` grows by no more than 4 lines.

## Files
- rudnik/route.py
- tests/test_route_why.py

## Size
~4 lines in `why_none`
