# The planner reads a path and a size one way

## What
`plan.check` compares the paths specs name after one normalisation (`./a.py`, `a.py` and `x/../a.py` are one path), so two specs of one
answer, or one beside an open spec, never claim the same file under two spellings; and it reads `## Size` through `spec.size`, so a size
it cannot read (`## Size: nonsense`) is a fault naming the spec, not a spec with no bound (Codex audit, 13 Nov 2026).

## Depends on

## Size: ~15 lines

## Acceptance
- [x] In the walk `test_a_spec_past_the_bounds_and_an_answer_off_its_shape_are_faults` (tests/test_plan_check.py): an answer naming
  `./rudnik/a.py` while an open spec names `rudnik/a.py` is a fault naming both; a spec whose size reads `nonsense` is a fault naming it.
- [x] `just check` is green.

## Files
- rudnik/plan.py
- tests/test_plan_check.py
