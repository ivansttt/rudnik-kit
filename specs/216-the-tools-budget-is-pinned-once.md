# The tools/ line budget is pinned once, in test_module_budget.py

## What
20 Nov 2026: main's gate is red on tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems. That walk keeps its
own copy of the tools/ budget, `TOOLS_BOUND, MODULE_CEILING = 1637 + 110, 400` (line 162), and asserts it near line 4135. Spec 195 and spec 199
raised the bound in tests/test_module_budget.py to 1867 and left this copy at 1747, so tools/ (1867 lines) fails here. Both checks already
live in tests/test_module_budget.py's `test_no_module_passes_its_ceiling`: the sum bound, and `_breaches(ROOT / "tools", ...)` for the
400-line ceiling. A second copy of a number every grant bumps goes stale with each grant, so it goes.

The change, deletions only, in tests/test_rehearse.py:
- line 162, `TOOLS_BOUND, MODULE_CEILING = 1637 + 110, 400`;
- in the walk, the `sizes` dict and the two asserts that read it (`sum(sizes.values()) <= TOOLS_BOUND` and the `MODULE_CEILING` one);
- the walk's comment above them is cut to its privacy half: "Spec 174: the repository passes its own privacy walk (no 10.x address,
  dated lead-in or private spec number outside specs/), as tests/test_privacy.py runs it."
The privacy walk after them stays as it is. Nothing is added to any file, and no other file changes. The tester writes no new test.

## Acceptance
- [ ] tests/test_rehearse.py names neither `TOOLS_BOUND` nor `MODULE_CEILING`, and
  `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems` and tests/test_module_budget.py pass on it.

## Files
- tests/test_rehearse.py

## Size
-15 lines

## Out of scope
- tests/test_module_budget.py and tests/test_privacy.py: their bound of 1867 is already right.
