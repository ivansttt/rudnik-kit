# A role goes to the best usable seat of another family

## Size: ~70 lines

## What
After this, one pure function answers "who does this job now?" from the seats a box has. This is
the kit's multi-model rule in one place: **a branch is reviewed by a family that never had write
access to it, or it is not reviewed.** There is no last resort and no switch. The owner decided it:
a review by the builder's own family, however it is marked, is not the review the kit promises.
Why pure: the same function serves the builder, the reviewer, `init`, `doctor` and `status`, and a
table of cases can test it with no model.

`rudnik/roles.toml` ranks the seats for each role, one plain reason a line:
- `build = ["claude", "codex", "kimi", "deepseek"]`
- `review = ["codex", "kimi", "deepseek", "claude"]`
- `plan = ["claude", "codex", "kimi", "deepseek"]`
- `second = ["deepseek", "kimi", "codex", "claude"]`: the cheapest way to add a family, first.

A `[roles]` table in the user's configuration replaces a list whole.

`route.choices(role, seats, ranks, *, authors=(), paused=(), left={}, reserve=0.2)` returns the
seats to try, in order, each a `Choice(seat, model, family)`. `authors` is every family that was
ever let write to the branch (spec 021). A real review always passes the branch's authors; an
empty `authors` means no family has written yet and excludes no one.
1. **Usable**: in the role's list, `ready`, not in `paused`, not switched off (`use = false`), and
   for `build` a seat that `writes`. The model is the vendor table's id for the role.
2. **A review** goes only to a usable seat whose family is not in `authors`. With none, the list
   is empty: the review waits.
3. **A build** goes only to a seat that leaves the branch a reviewer: some seat of the review list
   that is `ready` and switched on, paused or not, whose family is neither in `authors` nor the
   builder's own. A pause ends by itself, so a paused reviewer counts; a missing one does not. So a
   box with one family builds nothing, and a builder never falls back onto the family of the
   branch's only reviewer.
4. **The reserve**: a seat whose `left` is known and under `reserve` moves behind the others. A
   seat with no reading stays where it is.

Why an empty list is empty, and which second family to add, is the next spec
(`45-an-empty-route-says-why`); this one returns the list only.

## Acceptance
- [x] `test_a_role_goes_to_the_best_usable_seat_of_another_family`, on plain dictionaries:
  - Claude alone: `build` is empty; `review` with authors `anthropic` (the only branch Claude
    could have) is empty;
  - Claude and Codex: `build` is Claude then Codex; `review` with authors `anthropic` is Codex
    alone;
  - Claude and a DeepSeek key: `review` with authors `anthropic` is DeepSeek alone; with the key
    switched off, `build` is empty;
  - Claude and Codex, Claude paused, no authors yet: `build` is Codex (Claude will review);
  - Claude and Codex, Claude paused, authors `anthropic`: `build` is empty; with Kimi ready as
    well, `build` is Codex;
  - authors `anthropic` and `openai` with only those two families: `review` is empty; with Kimi
    ready, `review` is Kimi alone;
  - Codex with `left` 0.1 and Kimi with no reading, no authors: `review` is Kimi then Codex;
  - a seat in state `needs` is never returned; a `[roles]` list given as `ranks` is followed;
  - with two families and every seat paused the list is empty.
- [ ] `just check` is green, the analysers included (every test argument and fixture typed).

## Files
- rudnik/roles.toml
- rudnik/route.py
- tests/test_route.py

## Depends on
- 006-seats-are-found-not-listed
