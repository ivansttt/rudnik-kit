# Several seats of one vendor

## Size: ~90 lines
Bounded growth: the core does not change; the workers plug-in grows by at most 90 lines.

## What
Re-cut by 110-split-pyproject-toml (chain split): whatever this spec adds to plugins/workers/pyproject.toml goes into plugins/workers/pyproject.toml.d/106-several-seats-of-one-vendor.toml, a new file; that is the file the text below means.
After this, a user with two or more subscriptions of one vendor adds each as a seat of its own with one command, and the kit moves
a call to the next seat of that vendor when one runs out. The core already moves a call on a quota answer and pauses the seat to
its reset (spec 010); what it lacks is a way to name a second login of one vendor. Ported from the private kit's seats. Its proven
rules: each seat's login is a file or variable of its own, found on the box, not a list kept elsewhere (4 Nov 2026: a list on
one box kept five boxes on spent seats overnight); a seat that ran out is skipped until its reset, read from the vendor's own
words; seats of one vendor are one family, so a reviewer is never a second seat of the builder's vendor.

- The workers plug-in gains a `rudnik.verbs` entry point `seat`.
- `rudnik seat add <vendor> <name>`: `<vendor>` is a vendor of the seat table (`seats.table()`) whose login kind is `token` or
  `key`; `<name>` matches `^[a-z][a-z0-9]*(-[a-z0-9]+)*$` (lowercase letters and digits in parts joined by `-`, first character a
  letter, so `claude-2` is a good name) and is not already a key of `seats.table()`. It writes to config.toml, as the core writes it
  (`conf.dump`, `conf.write_atomic`, under `conf.locked`):
  - `[vendors.<name>]`: the vendor's table copied, with `login.kind = "key"` and `login.name = <VAR>_<NAME>` (`<VAR>` the vendor
    login's variable, `<NAME>` the seat name upper-cased with `-` as `_`), and for a `token` vendor `env.<VAR> = "{key}"` added,
    so the CLI finds the seat's own token under its usual name and the seat is listed only when that token is here; and one
    marker key `seat_of = "<vendor>"` (the seat parser reads only the keys it knows, so the marker changes nothing else). The
    marker is how the verb knows a table is its own.
  - `[roles]`: each role list of `route.load_ranks()` that names `<vendor>`, with `<name>` right after it (a `[roles]` list
    replaces the shipped one whole, so every such list is written).
  It prints the vendor's `login.make` command and one line: `put its token in <keys.env path> as <VAR>_<NAME>`, and exits 0.
- A `file` vendor is refused with exit 2 and one line: `a second seat of <vendor> needs a login home of its own, which the kit
  cannot carry yet`. A name in use, an unknown vendor, or a bad name is refused with exit 2 and one line.
- `rudnik seat remove <name>`: only a seat this verb added is removed, that is a `[vendors.<name>]` table in config.toml that
  carries the `seat_of` marker and whose name is not a shipped vendor (`vendors.load()`). It takes out that table and removes
  `<name>` from every `[roles]` list in config.toml that names it, leaving every other list and table as it was. Any other name
  (absent, shipped, or a user's own `[vendors]` table without the marker) is refused with exit 2 and one line, and config.toml
  is not written.

## Acceptance
- [x] Test first: `tests/test_seats_add.py::test_a_second_seat_of_one_vendor_takes_the_call_when_the_first_runs_out`, the plug-in
  installed with `kit.plugin("workers", ...)`, the kit's scripted `claude`. After `rudnik seat add claude claude-2` and the two
  tokens in keys.env, `seats.found()` lists `claude` and `claude-2` with family `anthropic`; a `build` call whose first seat
  answers the vendor's quota words is answered by `claude-2`, whose CLI saw `claude-2`'s token as `CLAUDE_CODE_OAUTH_TOKEN`; and
  `claude` is paused. `rudnik seat add codex codex-2` exits 2. `rudnik seat remove claude` exits 2 and leaves config.toml as it
  was. After `rudnik seat remove claude-2`, config.toml has no `[vendors.claude-2]` and no role list names `claude-2`. On the code
  as it is the walk fails.
- [x] `just check` is green.

## Files
- plugins/workers/pyproject.toml.d/106-several-seats-of-one-vendor.toml
- plugins/workers/rudnik_workers/seat.py
- tests/test_seats_add.py

## Depends on
- 104-an-idle-box-answers-a-gate-part
