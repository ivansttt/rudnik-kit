# A spent seat is paused until the time it named

## Size: ~90 lines

## What
After this, a seat that says its plan is spent is left alone until the reset time in its own words.
Why read the time: asking a spent weekly plan again every hour until Monday is a hundred pointless
calls and a kit that looks broken all weekend. Waiting exactly once costs nothing.

`rudnik/quota.py`, its files under `conf.state_dir()/quota/`:
- `reset_in(said, now)` returns the seconds until the reset the text names, or `None`. It reads:
  a clock time with a zone (`resets 7pm (UTC)`, `resets at 3pm`: the next such time);
  an ISO timestamp (`resets 2026-09-11T14:00:00Z`); a span (`try again in 2 hours 14 minutes`,
  `Resets in 136h`); and `retry-after: 900`. A result over eight days is a misread and is `None`.
- `pause(seat, state, said, now, until=None)` writes `<seat>.pause.json` with `until`, `state` and
  `why`, atomically. An `until` the caller knows wins. Else, for `quota`: `reset_in`, else one
  hour. For `throttled`: one minute. For `login`: ten minutes, and the caller passes the seat's
  `need` as `said` (spec 006): the command that makes the one login the kit supports, and where
  its token goes. So `status` names the command, and a login that ended is tried again by
  itself, minutes after the user made a new one.
- `paused(now)` returns `{seat: (until, why)}` for the pauses still running, and removes a file
  whose time has passed.
- `note(seat, left, resets, unit)` and `readings(now)` keep what a probe measured (spec 032):
  `<seat>.left.json`, read back only while younger than ten minutes. With no reading a seat is
  simply absent: unknown is not out.

## Acceptance
- [x] `test_a_pause_lasts_until_the_time_the_vendor_named`, under the kit's home, with `now` fixed:
  - `reset_in` gives the right seconds for each of the five phrasings above, `None` for a text
    with no time, and `None` for a text that names a time thirty days away;
  - `pause("claude", "quota", "…resets 7pm (UTC)", now)` then `paused(now)` holds `claude` with an
    `until` at the next 19:00 UTC; `paused` one second after `until` is empty and the file is gone;
  - a `quota` pause whose words name no time lasts one hour, and a `throttled` one a minute; a
    `quota` pause given `until` lasts until then, whatever its words say;
  - a `login` pause lasts ten minutes and its `why` is the `need` it was given;
  - `note("codex", 0.4, now + 3600, "window")` then `readings(now)` holds it, and `readings` eleven
    minutes later is empty.
- [x] `just check` is green.

## Files
- rudnik/quota.py
- tests/test_quota.py

## Depends on
- 004-configuration-is-what-was-found-and-what-you-set
