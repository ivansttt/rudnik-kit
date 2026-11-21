# What a seat has left is measured

## Size: ~110 lines

## What
This spec adds nothing to rudnik/vendors.toml.d/. codex, kimi and deepseek already belong to the 006 fragment, and `vendors.load()` refuses a vendor named twice (spec 43), so a fragment cannot extend them. A probe's settings live in `rudnik/probe.py` itself instead.
After this, the kit knows how much of its plan a seat has left before it routes a job there, where
the vendor says so. A seat near its reserve steps behind the others, so the user's own sessions
keep their share. Why only where the vendor says so: a probe goes through the vendor's own CLI or
a documented API with the user's key. The owner decided it for v1: no subscription login is
lifted out of a CLI's store or shown to any endpoint by the kit, so a Claude subscription seat
reads `unknown`.

`rudnik/probe.py` holds `READERS`, one row a vendor: the name of one of its three readers and, for an HTTP reader, its default URL. A seat's `probe_url` under `[seats.<name>]` in `config.toml` replaces that URL. `role.seats_here()` already merges `[seats.<name>]` over the seat, so no new settings file is needed. The three readers:
- `codex-app-server` (codex): `appserver.ask("account/rateLimits/read")` (spec 015) through the host's own
  CLI. It reads each window's used percent and reset time. No model call is made.
- `kimi-usages` (kimi): the usage endpoint of the Kimi coding API, with the key as bearer token. It reads each window's
  used ratio and reset time.
- `deepseek-balance` (deepseek): the balance endpoint, with the key. A balance has no window, so the reading
  is money left. It has unit `money`, `money` the balance and `left` None. An account the vendor calls unavailable reads `left` 0.

`probe.left(seat)` returns `{"left": 0..1 or None, "resets": epoch or None, "unit": "window" or
"money", "money": number or None}`, or `None`. With several windows, the one with the least left
counts. All of these give `None`, which means unknown and never out: a seat with no row in `READERS` (Claude), a reader that fails, and an answer off its shape. An unknown seat is used until it says it is out, and is then paused
until the time it named (spec 008).

A probe is no model call and costs nothing, so it does not pass the door of spec 007. A metered
key with no yes is still not probed: nothing of it is used before the yes (spec 030).

`rudnik/ticks/probe.py` is the loop's part (spec 026). Once a tick, it reads every ready seat (in `role.seats_here()` and not in `quota.paused`) whose last
reading in `quota.readings` is older than ten minutes. It keeps a reading with `quota.note(seat, left, resets, "window")` (spec 008) only when `left` and `resets` are both numbers. A money reading or an unknown is not kept: `quota.note` and `Reading` hold a window share only, and routing on a balance is not this spec's. `role.ask` already reads `quota.readings` into `route.choices(..., left=...)`, so a kept reading reaches routing with no change outside ## Files. A key never appears in a log or a reading.

## Acceptance
- [x] `test_a_reading_comes_from_the_vendors_own_cli_or_api_and_a_failure_is_unknown`:
  - a fake `codex` on PATH that speaks the app-server's three messages and answers 80 % and 35 % used gives
    `left` 0.2 with the first window's reset; the fake has exited when `left` returns;
  - a fake that never answers gives `None` within its clock;
  - a local HTTP server standing in for Kimi's endpoint (`[seats.kimi] probe_url` in
    `config.toml`) answering used ratios 0.1 and 0.6 gives `left` 0.4, and the request carried the
    key as its bearer token;
  - a local server standing in for DeepSeek's (`[seats.deepseek] probe_url`, `use = true`) answering a balance gives unit `money` with the balance in `money`; answering an unavailable account gives `left` 0; answering garbage gives `None`;
  - `claude` gives `None`, and no process or request was made for it: nothing read its token;
  - a DeepSeek key with `use = false` gives `None` and the server saw no request.
- [x] `test_a_seat_under_its_reserve_steps_behind_after_a_tick`: after one tick of `rudnik/ticks/probe.py`
  with Codex at 10 % left and Kimi ready, `quota.readings` holds Codex's reading, and
  `route.choices("review", ...)` built from it puts Kimi first; a second tick within ten minutes
  starts no reader.
- [x] `just check` is green.

## Files
- rudnik/probe.py
- rudnik/ticks/probe.py
- tests/test_probe.py

## Depends on
- 015-a-login-that-ends-is-renewed-or-named
- 026-the-loop-takes-a-ready-spec-and-moves-it-one-step-a-tick
- 030-a-metered-key-waits-for-a-yes-and-stops-at-its-calls-a-day
