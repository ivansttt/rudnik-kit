# A metered key waits for a yes and stops at its calls a day

## Size: ~135 lines

## What
After this, a key that is billed by use spends nothing until the user says yes, and never more
than a set number of calls a day. Why calls and not money: a call is the one thing the kit can
count for every vendor. Why a yes: a subscription that runs out costs a wait; a metered key that
runs away costs a bill.

Why both rules live at the door: a rule kept by the router binds only callers that route. A
caller that starts a seat directly, as `doctor` does, would spend without a yes; and steps that
run as separate processes would each count to the limit on their own. So the yes and the count
are checked where every call starts (spec 007), and the count is taken under a lock.

- **The yes.** For each seat found with `metered = true` that has no answer yet, `rudnik init` asks
  `Use <seat> (billed by use), up to 50 calls a day? [y/N]` and writes `use` (true for `y`, false
  for anything else) and `calls_day = 50` in that seat's table of `found.toml`. A later `init`
  carries the answer forward from the old `found.toml` and does not ask again. `--yes` does not
  answer this question: it stays no. The user's `config.toml` can set `use` and `calls_day` for a
  seat and wins.
- **The answer, read in one place.** `quota.answer(seat)` gives the seat's `use` and `calls_day`:
  `found.toml`'s `[seats.<seat>]` with `config.toml`'s `[seats.<seat>]` over it, key by key. The
  door and the route both read it. Today `role._seats` builds a seat from its vendor row, fresh
  discovery and `config.toml` only, so a yes saved by `init` never reaches the route; it now lays
  the seat's `use` and `calls_day` from `quota.answer` over discovery, so a yes in `found.toml`
  with only `calls_day` in `config.toml` routes, and a `use` in `config.toml` still wins.
- **The route.** A metered seat counts as usable only with `use = true` (spec 009's rule 1), so
  the kit plans around a key it may not use. With no answer it is off.
- **The limit.** `calls_day` is a whole number of at least 1: a TOML integer, never a boolean.
  With `use = true` and no `calls_day` anywhere, it is 50. Any other value (0, a negative, 2.5,
  nan, inf, `true`, `"50"`) is not a limit: the door returns `refused` with
  `calls_day for <seat> must be a whole number of at least 1, got <value>: set it in config.toml`,
  before any count is read or written. To stop a key, the user sets `use = false`, not 0.
- **The reservation.** `quota.reserve(seat, limit, now)` takes one of the seat's calls of the
  local day, inside `conf.locked` (spec 004) on the day's count file
  `<state>/quota/<seat>.day.json`, which holds `{"day": "YYYY-MM-DD", "count": N}` (`day` is the
  local date of `now`). No file, or a sound file of an earlier day, counts as 0. It returns
  `None` when the count has reached `limit`; else it writes the count one higher with today's
  day (`conf.write_atomic`) and returns it. A call is reserved before its process starts and is
  not given back, whatever its end: a call that failed was still billed.
  A count file the kit cannot trust (not JSON, not an object, `day` not a `YYYY-MM-DD` date,
  `count` not an integer of at least 0 or a boolean, or a `day` later than today's) makes
  `reserve` raise `quota.Untrusted` (a `ValueError` naming the file) and leaves the file byte
  for byte as it was: calls already spent are never granted again by reading a bad count as 0.
- **The door.** `quota.door(seat, now)` is added to `call.before`. For a seat whose vendor row
  says `metered = true`, in this order:
  - without `use = true` it returns a `refused` result, `no yes for this key: rudnik init`;
  - with a `calls_day` that is not a limit it returns the `refused` result above;
  - with a count file it cannot trust it returns a `refused` result naming the file and
    `fix or remove it`;
  - with no call left to reserve it returns a `quota` result with `until` the next local
    midnight and the words `the day's <N> calls are used`. The role pauses the seat until then
    (spec 010), so `status` shows it and every role moves on like any pause.

  A `refused` result starts no process, and the role moves on without a pause, as for any
  refusal. A seat that is not metered passes untouched and is never counted.
- **The creds walk holds DeepSeek's yes.** `tests/test_creds.py` (spec 014) runs DeepSeek through
  `call.attempt`. On main its `config.toml` holds only `sandbox = "none"` (line 133), and with no yes
  this door is right to refuse DeepSeek. This spec adds `[seats.deepseek]` with `use = true` to that
  one config line, as the user would after `init`, and changes nothing else in the file. The door is
  not bent to let a key with no yes through.
- **The gate's other suites.** A failure in a suite outside ## Files that fails the same way on
  main (as `tests/test_tree.py`'s setup walk did, a JSONDecodeError in spec 020's tree) is not
  this spec's to fix or to stop for.

## Acceptance
- [x] `test_a_metered_key_is_off_until_a_yes_and_pauses_at_its_days_calls`, under the kit's home
  with Claude ready and a DeepSeek key, and fakes for both:
  - `init --yes` asks nothing about the key, writes `use = false`, and prints `build -> held`;
  - `init` with `y` then `y` on stdin writes `use = true` and `calls_day = 50`, and prints
    `review -> deepseek`; a second `init --yes` keeps both values and asks nothing;
  - with that yes only in `found.toml` and `calls_day = 2` the only DeepSeek key in
    `config.toml`, three reviews in a row call DeepSeek twice; the third is `wait`, Claude is
    never the reviewer, and `quota.paused` holds DeepSeek until the next local midnight with the
    reason naming 2 calls;
  - with `use = false` in `config.toml` over the yes in `found.toml`, a review never calls
    DeepSeek;
  - at a `now` past that midnight the count starts again at 1.
- [x] `test_no_caller_and_no_race_gets_past_the_door`:
  - `call.attempt` called directly on the DeepSeek seat with `use = false`, as a caller that
    never asked the router: the state is `refused` and the fake was not started;
  - with `calls_day = 3`, eight processes that each call `call.attempt` on the seat at the same
    moment start the fake exactly three times; the five others end `quota`, and the day's count
    file reads 3;
  - a call that ends `failed` still used one of the day's calls;
  - a Claude seat, not metered, is never counted.
- [x] `test_a_bad_limit_or_a_bad_count_spends_nothing`, DeepSeek with `use = true`:
  - `calls_day` set in `config.toml` to each of 0, -1, 2.5, nan, inf, `true` and `"50"`:
    `call.attempt` is `refused` naming `calls_day`, the fake was not started, and no count file
    is written;
  - with no `calls_day` anywhere and today's count file at 49, one call starts the fake and the
    next is `quota` naming 50 calls;
  - a count file of `not json`, of `{"day": <today>, "count": "x"}`, of
    `{"day": <today>, "count": true}` and of `{"day": <tomorrow>, "count": 0}`: each is
    `refused` naming the file, the fake was not started, and the file's bytes are unchanged;
  - a count file of yesterday at 3 with `calls_day = 3`: the call starts the fake and the file
    reads today at 1.
- [x] `tests/test_creds.py::test_each_call_gets_one_seats_login_in_a_home_that_keeps_none`, as on
  main with the one config line above added, passes.
- [x] `just check` is green.

## Files
- rudnik/verbs/init.py
- rudnik/route.py
- rudnik/role.py
- rudnik/quota.py
- rudnik/call.py
- tests/test_metered.py
- tests/test_creds.py

## Depends on
- 010-an-outage-moves-a-call-and-a-bad-answer-never-does
- 011-init-shows-what-it-found-and-asks-once
