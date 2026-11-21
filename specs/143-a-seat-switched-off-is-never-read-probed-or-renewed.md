# A seat switched off is never read, probed or renewed

## What
Owner, 17 Nov 2026: rudnik-core is for strangers' machines, where the CLIs it uses are shared with their other tools. Setting up its trial
on a box beside a test box, with `[seats.codex] use = false` in config.toml, rudnik-core still read `~/.codex/auth.json` and ran
`codex --version` at init, seats, add and doctor, and its quota probe would run `codex app-server` against that login (`rudnik/probe.py`).
A Codex login renewed by two programs logs one of them out; a user who said "off" must be able to rely on it.

- "Off" here means config.toml's own `[seats.<name>] use = false`, written by the user, on a seat that logs in through its CLI (its vendor
  row's login kind is `file` or `token`: today codex and claude). found.toml's carried `use = false` for a metered key never told yes is not
  "off" in this sense, and a `key` seat (kimi, deepseek) is left as spec 030 has it: no CLI is run and no login renewed for it, and its own
  door already refuses it with spec 030's words (`rudnik init`), which `tests/test_metered.py` holds.
- An off seat is off everywhere. Detection (`seats.found`, which init, seats, add, doctor, image and every loop tick through `role._seats`
  share) notes it and goes no further: it may look its binary up on PATH, but reads no login file, looks up no token and runs no `--version`.
  keys.env is one shared file (DeepSeek's and Kimi's keys live in it beside Claude's token), so `seats.found` may still read it once for the
  seats that are on; what an off token seat never gets is a lookup of its own token's name (`seats._lookup` / `seats.secret`), from
  detection, `creds` or anywhere else. Its record is `state = "needs"`, `need = "off (config.toml)"`, version unknown: "needs" keeps
  found.toml inside the states report.py already knows, and route, the probe tick and doctor's checks already pass by a seat that is not
  ready. doctor prints it once as `off (config.toml)`, and init's line for it is exactly `<name>: off (config.toml)`, said once (not followed
  by `: off (config.toml)` again).
- Detection never renews a login it found; only a seat that is on, at its own renewal time, renews (the host as the one renewer, as today).
- A direct `call.attempt` on an off seat stops at `creds.door`, before any renewal: it returns `call.Result("refused", "", "off (config.toml)",
  0.0, None)` and nothing runs, so no entry point outside route can renew or run it. creds.door passes a `key` seat on unchanged, so a metered
  key that config.toml switches off is still refused by spec 030's door, in its words.
- A direct `probe.left(<off seat>)` starts nothing for it.
- Two walks in `tests/test_init_config.py` asserted what a seat switched off in config.toml was found as; both need the read this spec
  forbids, and this spec mends exactly these lines, every other line of each walk standing:
  - spec 011's `test_init_routes_by_the_seats_config_toml_switches_off`: its line "Codex is found and written to found.toml as ready"
    becomes: Codex's record in found.toml has state `needs` and need `off (config.toml)` (build and review still held, config.toml untouched).
  - spec 140's `test_init_says_every_seats_answer_as_routing_uses_it_config_toml_included`, its second init (claude and codex off in
    config.toml, deepseek on): the two asserts on codex's line, `need in line["codex"]` and `"config.toml" in line["codex"]`, become
    `line["codex"] == "codex: off (config.toml)"`; claude's line is asserted `== "claude: off (config.toml)"` in place of its `startswith`.
    The first and third inits, deepseek's lines and found.toml's header stand as they are.

## Acceptance
- [x] Test first: in `tests/test_seats_add.py`, with a stand-in `codex` on PATH that records each run and a `~/.codex/auth.json` whose
  reads are recorded, config.toml's `[seats.codex] use = false` makes `init`, `doctor`, one loop tick and one direct `call.attempt` on
  codex run that `codex` zero times and read that file zero times (the attempt ends `refused`, said `off (config.toml)`); with `use` on,
  they do as today. On the kit as it is the stand-in is run and the file read. The walk also calls `probe.left('codex')` directly with Codex
  off (the stand-in `codex` is never started). It then switches off the Claude token seat, a stand-in `claude` on PATH that records each
  run, with `CLAUDE_CODE_OAUTH_TOKEN` in a mode-600 keys.env beside a DeepSeek key, and wraps `seats._lookup` to record each name looked
  up: through `init`, `doctor`, one loop tick and one direct `call.attempt` on claude, `CLAUDE_CODE_OAUTH_TOKEN` is looked up zero times,
  the stand-in `claude` runs zero times, claude's found.toml record is `needs` / `off (config.toml)`, and DeepSeek is still found ready from
  the same keys.env (the file is read for the seats that are on; the walk does not assert keys.env goes unread). With claude on, its token
  is looked up as today.
- [x] The two walks in `tests/test_init_config.py` named above assert the off record and the off line as mended there, and pass;
  `tests/test_metered.py` and `tests/test_probe.py` pass unchanged.
- [x] Bounded growth: `rudnik/` grows by no more than 20 lines. In `tests/test_module_budget.py` the baseline becomes main's count when
  this spec was mended, `RUDNIK_LINES_BEFORE_143 = 9984`, with its comment naming spec 143 and its bar `<= 20` (spec 142's 25 was its own
  allowance and is spent).

17 Nov 2026 (owner's session): the review found the two cases above (probe.left starting Codex; an off token seat's key read); they are in the walk now. Write the walk anew from this text, in the test file below.

17 Nov 2026 (planner): "the token is never read or parsed" asked for keys.env to go unread, which cannot hold: that one file holds every seat's token and key. The bar is now the off seat's own token name never looked up (`seats._lookup`), and keys.env may be read for the seats that are on.

## Files
- rudnik/detect.py
- rudnik/seats.py
- rudnik/probe.py
- rudnik/creds.py
- rudnik/verbs/doctor.py
- rudnik/verbs/init.py
- tests/test_seats_add.py
- tests/test_init_config.py
- tests/test_module_budget.py

## Size
~20 lines
