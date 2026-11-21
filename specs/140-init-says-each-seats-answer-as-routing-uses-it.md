# init says each seat's answer as routing uses it, config.toml's yes included

## What
Owner, 17 Nov 2026: rudnik-core is to be installed by strangers from the README alone. In the rehearsal after spec 135 on Arch, `rudnik
init --yes` wrote `use = false` for the DeepSeek key into found.toml while the user's config.toml (spec 135) said `use = true`; routing laid
config.toml over found.toml as designed, and `rudnik doctor` said `ok families: claude builds, deepseek reviews`. But the session read
found.toml's `use = false`, concluded "Reviewer is off", and stopped to ask the owner: the demo never ran.

- `init` ends with one line a seat, the answer routing will use (found.toml with config.toml laid over, `rudnik/verbs/init.py`'s routing
  view `_as_set`): `deepseek: on, billed by use, up to 50 calls a day (config.toml)`, or `deepseek: off: billed by use; say yes in config.toml with
  [seats.deepseek] use = true`. The source of the answer is named when it is config.toml. These lines take the place of today's
  `<seat> needs: ...` lines: a seat that needs a login says it on its own line.
- found.toml's header says it is rewritten by detection and that config.toml's values win, in one comment line. `conf.write_found` writes
  it, so every writer of found.toml (init and `rudnik/image.py`) keeps it.
- The gate's growth bar moves to this spec. `tests/test_module_budget.py` measured `rudnik/` against 138's baseline (9931 lines), and
  139 spent 6 of its 10, so 140 had 4 lines where it needs about 23 (measured: a ruff-formatted draft of the lines above in init.py).
  The constant becomes `RUDNIK_LINES_BEFORE_140 = 9937`, main's count when this spec was written, and the bar becomes 140's own number
  below. That is one number in one place, with no second bar on the same count.

## Acceptance
- [x] Test first: in `tests/test_init_config.py`, `init --yes` with a metered key and config.toml's `[seats.deepseek] use = true` prints
  `deepseek: on` naming config.toml; without config.toml's line it prints the off line with the TOML to add; a detected Claude subscription that config.toml's
  `[seats.claude] use = false` switches off prints `claude: off (config.toml)`; a seat whose CLI is installed but not logged in prints
  its login requirement, and names config.toml when config.toml also switches it off. Every seat found prints exactly one line, and
  found.toml's first line is the comment that config.toml's values win. On the kit as it is it prints none of these.
- [x] Bounded growth: `rudnik/` grows by no more than 25 lines over 9937, its count on main when this spec was written. The gate measures this
  in `tests/test_module_budget.py`, with the constant renamed `RUDNIK_LINES_BEFORE_140 = 9937`, its comment naming 140, and the bar `<= 25`.
  Nothing else in that test changes.

17 Nov 2026 (owner's session): the review found the walk covered metered seats alone; the box above now covers every kind of seat. Write the walk anew from it, all in `tests/test_init_config.py`.

## Files
- rudnik/verbs/init.py
- rudnik/conf.py
- tests/test_init_config.py
- tests/test_module_budget.py

## Size
~25 lines in rudnik/. Measured, not guessed: a ruff-formatted draft of the per-seat line in init.py and the header constant came to +23
(a golfed one to +16). Add 2 lines in tests/test_module_budget.py, plus the walk.
