# A login that ends is renewed, or named

## Size: ~150 lines

## What
After this, every login the kit supports has a whole life: found (spec 006), handed to one call
(spec 014), and here its end. Why it needs a spec: a sandbox's copy of a Codex login cannot renew
itself, by design. If nothing on the host renews the original, every Codex call stops days after
the user last ran the CLI by hand, with nobody told why.

| Login | How long it lasts | What the kit does at its end |
|---|---|---|
| Claude setup token | a year; the token does not say when | the call ends `login`; the seat names its command |
| Codex ChatGPT sign-in | an access token of days; it carries its end | the host's own CLI renews it, three days ahead |
| Kimi, DeepSeek key | until revoked | the call ends `login`; the seat names its variable |

- `rudnik/appserver.py`: `ask(method, params=None, *, timeout=20)` starts the host's `codex
  app-server`, sends the handshake and the one request, and returns its result or `None`. The
  process is ended whatever the answer. The quota probe uses it too (spec 032).
- `creds.expires(seat)` is the end of a `file` login, in epoch seconds: the `exp` of its access
  token, read without checking the signature (the vendor checks it; the kit only reads the time).
  **Unknown is `None`, never an error and never "ended"**: a seat whose login is not `file`, a
  login file that is missing or unreadable, an access token that is opaque or is not three
  dot-separated parts, a payload that is not base64url JSON, no `exp`, or an `exp` that is not a
  number (a bool is not a number) all give `None`. A login with an unknown end is not renewed and
  not stopped: the call runs on it as today, and the logins HEAD accepts (opaque access tokens in
  the existing tests) stay accepted.
- `creds.renew(seat, now)`: when `expires` is known and under three days away, inside
  `conf.locked` (one renewal at a time: a second would spend the refresh token the first has just
  replaced), it reads the file again, and if it is still short asks the CLI `account/read` with
  `refreshToken` true. **The login file is the judge**: the renewal counts when the file's end has
  moved past three days. The kit never reads, sends or stores the refresh token itself.
- **When it runs**: before the call that needs it. `creds.door(seat, now)` is added to
  `call.before` (spec 007). For a `file` login with a known end it calls `renew`. A renewal that
  fails with time left changes nothing, and the call runs on the login it has. A login past its
  end, which the CLI could not renew, returns a `login` result whose `said` is
  `seats.relogin(seat)`, and no process starts. There is no timer and no service: a box that makes
  no call needs no login.
- **How to log in again is the vendor's, not the seat's readiness.** `seats.relogin(name)` returns
  one line from the vendor table's `login`, whatever the seat's state: `token`: run `<make>` and
  put its token in keys.env as `<name>=<token>`; `file`: run `<make>` (it writes `<path>`); `key`:
  put `<make>` in keys.env as `<name>=<key>`; `""` for a seat with no table or a table with
  problems. `_token_need` and `_file_need` use the same words for their ask. `Seat.need` is
  unchanged: it stays `""` for a seat whose credential fields are present, so an expired token
  never makes a usable seat unroutable, and `found.toml` keeps its fields.
- **An end the kit cannot see** (a Claude token after its year, a revoked key) arrives as the
  vendor's own words. The tables' `logged_out` expressions cover them, so the call ends `login`.
  `role._pause` writes `seats.relogin(seat)` as the pause's `why` for a `login` result (falling
  back to `said` only when it is `""`), the seat is paused (spec 008), and the role moves on. The
  later `status` and `doctor` (spec 031) print that `why`.
- **The end is shown, not stored.** `Seat` gains no field; `found.toml` and `init` are untouched.
  `rudnik seats` (rudnik/verbs/seats.py) calls `creds.expires(name)` for each seat and appends
  `  login ends in <N> days` (days, rounded to the nearest whole day) when it is known and under fourteen days,
  and nothing when it is `None` or further off.

## Acceptance
- [x] `test_a_codex_login_near_its_end_is_renewed_by_the_hosts_cli_before_the_call`, with a fake
  `codex` that speaks the app-server's messages and, asked `account/read` with `refreshToken`
  true, rewrites `auth.json` with an access token that ends in ten days:
  - with a login that ends in two days, a call through `call.attempt` first renews it; the
    sandbox's copy holds the new access token and no refresh token; the fake server has exited;
  - with a login that ends in nine days, no server is started;
  - two calls at once start one renewal;
  - a server that never answers, with two days left: the call runs on the old token, and the
    next call asks again;
  - the refresh token appears in no log, no result and no file but the host's own.
- [x] `test_a_login_whose_end_is_unknown_runs_as_it_is`: for an access token `"opaque"`, one of
  two parts, one whose payload is not JSON, one with no `exp`, and one with `exp` `"soon"`:
  `creds.expires` returns `None` without raising, no server is started, the call through
  `call.attempt` runs the fake model, and `rudnik seats` prints no `login ends` for it.
- [x] `test_a_login_that_ended_stops_the_call_and_names_its_command`:
  - a Codex login past its end, with a server that cannot renew: the state is `login`, the fake
    model was not started, and `said` names `codex login`; `seats.found()` still has the seat
    `ready` with `need` `""`;
  - a fake `claude` that exits 1 with the words of an ended token, with `CLAUDE_CODE_OAUTH_TOKEN`
    set (so its `need` is `""`): `role.ask` ends that attempt `login`, pauses the seat with a
    `why` naming `claude setup-token` and `keys.env`, and moves to the next seat;
  - `rudnik seats` says `login ends in 2 days` for the short Codex login, and nothing for Claude;
  - `rudnik init --yes` writes a `found.toml` with no `expires` key.
- [x] `just check` is green.

## Files
- rudnik/appserver.py
- rudnik/creds.py
- rudnik/call.py
- rudnik/seats.py
- rudnik/role.py
- rudnik/verbs/seats.py
- tests/test_login.py

## Depends on
- 010-an-outage-moves-a-call-and-a-bad-answer-never-does
- 014-a-call-gets-one-credential-in-a-home-of-its-own
