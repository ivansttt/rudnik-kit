# 181 — A feature gets three build rounds, not five

## What
20 Nov 2026: the owner's rule for the live fleet is "All features must finish in max 3 loops overall". The live kit's build ceiling
is 3. rudnik-core still allows five rounds (`LAST_ROUND = 4` in `rudnik/loop.py`, rounds 0 to 4), so a feature the reviewers keep
sending back costs five builds and five reviews before anyone is told. After this, `LAST_ROUND = 2`: three rounds, 0 to 2. An answer
that costs a round at round 2 starts no round 3. It stops the feature with the code `rounds`, the round left at 2, with the same
stop words, order line and ledger row as today.

**This spec supersedes one clause of the landed spec 027-a-failure-costs-a-round-a-wait-costs-none-and-five-rounds-stop:** its
"Five rounds, exactly" bullet (rounds 0 to 4, the stop at round 4) and the walk line that asserts it. Now there are three rounds,
0 to 2, and the stop comes at round 2. Every other rule of 027 stands as it is. That includes this one: when the answer that would
cost a round is also the third failure in a row, the failure's code is the stop's, not `rounds`. `_go_on` already checks the
failure count before the round count, so three builds that commit nothing still stop as `no-commit` at round 2, as
`test_a_stop_names_its_cause` asserts today. That assertion stays as it is. Spec 027's text is not edited: it is landed, and this
spec records the clause it replaces. The 027 walk lines that assert round 4 are the behaviour this spec changes. The builder
rewrites them to round 2. That is the change the spec asks for, not a weakened test.

## Acceptance
- [x] Test first: extend `test_a_stop_names_its_cause` in `tests/test_stops.py`. Its `red x` walk at `gated` now runs rounds 0 to 2
  with `building` between, and the third `red x` stops as `rounds` at round 2: the status, the stop record and the ledger row
  all say round 2, and the order line names `red x`. On the kit as it is, round 3 still builds, so this fails before the change.
  The walk's existing `no-commit` at round 2 assertion is unchanged and passes.
- [x] Every doc, comment or docstring that says five rounds, a fifth or a sixth round, or rounds 0 to 4 (the `LAST_ROUND`
  comment and `_go_on`'s docstring in `rudnik/loop.py`, the module docstring and the walk comment in `tests/test_stops.py`)
  says three rounds, the third, the fourth, or rounds 0 to 2.
- [x] Bounded growth: `rudnik/` does not grow.

## Files
- rudnik/loop.py
- tests/test_stops.py

## Size
1 line and 2 comment lines in rudnik, ~5 in the walk

## Out of scope
- Planner asks: spec 182.
- Editing the text of spec 027: it is landed. This spec records the clause it supersedes.
