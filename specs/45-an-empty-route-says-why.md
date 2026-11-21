# An empty route says why

## Size: ~55 lines

## What
After this, when `route.choices` (spec 009) returns an empty list, one pure function explains why with a
code and one line, and suggests the cheapest family to add to the box. `init`, `doctor`, `status` and
the loop print these lines; none of them works out the reason on its own.

`route.why_none(role, seats, ranks, *, authors=(), paused=(), left={}, reserve=0.2)` takes the
same arguments as `route.choices`. It returns `None` when that list is not empty. Otherwise it
returns `(code, line)`. The codes are checked in this order, and the first that holds wins:
- `one-family`: the seats that are `ready` and switched on come from fewer than two families. The
  line says that nothing is built and nothing lands without a reviewer of another family, and
  includes `route.second(seats, ranks)`.
- `paused`: every usable seat is paused. The line names the earliest return.
- `no-reviewer`: two families are here, but each had write access to this branch, or the builder
  that may go on is paused. The line names the seat it waits for.

`route.second(seats, ranks)` takes the `second` list (`rudnik/roles.toml`, or the user's `[roles]`)
and finds the first vendor whose family the box lacks. It returns one line built only from that
vendor's table in `rudnik/vendors.toml.d`:
- the vendor's name and its `family`;
- when `metered = true`, that a review costs cents because it is billed by use;
- how to log in, taken from `[<vendor>.login]`: for kind `key` or `token`, the variable named by
  `name` (`DEEPSEEK_API_KEY`, `KIMI_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`); for kind `file`, which
  has no variable, its `make` command (`codex login`).

No vendor table gets a new key. When every family on the list is already here, `second` returns the
empty string.

## Acceptance
- [x] `test_an_empty_route_says_why`, on plain dictionaries:
  - Claude alone: `why_none` for `build`, and for `review` with authors `anthropic`, is
    `one-family`, and its line names `DEEPSEEK_API_KEY`;
  - Claude and a DeepSeek key switched off: `build` gives `one-family`;
  - Claude and Codex, Claude paused, authors `anthropic`: `build` gives `no-reviewer`, its line
    naming Claude's return;
  - authors `anthropic` and `openai` with only those two families: `review` gives `no-reviewer`;
  - two families and every seat paused: `paused`, its line naming the earliest return;
  - Claude and Codex, no authors: `why_none` for `build` is `None`;
  - `second` with Claude and DeepSeek names Kimi and `KIMI_API_KEY`; with Claude, DeepSeek and Kimi
    it names Codex and `codex login`; with all four families it is empty.
- [x] `just check` is green, the analysers included (every test argument and fixture typed).

## Files
- rudnik/route.py
- tests/test_route_why.py

## Depends on
- 009-a-role-goes-to-the-best-usable-seat-of-another-family
