# The tools/ line budget is pinned once, in test_module_budget.py (216 again, the gate its lock)

## What
20 Nov 2026: main's gate is red on tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems. That walk keeps its
own copy of the tools/ budget, `TOOLS_BOUND, MODULE_CEILING = 1637 + 110, 400` (line 162), and asserts it near line 4135. Spec 195 and spec 199
raised the bound in tests/test_module_budget.py to 1867 and left this copy at 1747, so tools/ (1867 lines) fails here. Both checks already
live in tests/test_module_budget.py's `test_no_module_passes_its_ceiling`: the sum bound, and `_breaches(ROOT / "tools", ...)` for the
400-line ceiling. A second copy of a number every grant bumps goes stale with each grant, so it goes.

The change, deletions only, in tests/test_rehearse.py:
- lines 161-162, the comment `# Spec 174: tools/*.* may hold spec 150's bound, 1637, and this spec's +110; no module passes the ceiling.`
  and `TOOLS_BOUND, MODULE_CEILING = 1637 + 110, 400` under it;
- in the walk (near line 4132), the `sizes` dict and the two asserts that read it (`sum(sizes.values()) <= TOOLS_BOUND` and the
  `MODULE_CEILING` one);
- the walk's comment above them (near line 4129) is cut to its privacy half: "Spec 174: the repository passes its own privacy walk (no 10.x
  address, dated lead-in or private spec number outside specs/), as tests/test_privacy.py runs it."
The privacy walk after them (`walked = subprocess.run(...)` and its assert) stays as it is. Nothing is added to any file, and no other file
changes. The tester writes no new test.

216 stopped at 3 builds: its lock named the rehearse walk, the one file the change edits, and a builder may never change a locked path. This
spec has no locked test. The deletion is in the very walk that is red on main, so the gate itself is its lock: the rehearse walk and
test_module_budget.py both pass once the lines are gone. The tester writes no test (the gate box is exempt). The builder edits
tests/test_rehearse.py alone, starting fresh from main: 216's branch is not on main or its remote, and the change is small enough to make
again from the list above.

## Acceptance
- [x] `just check` passes.

## Files
- tests/test_rehearse.py

## Size
-17 lines

## Out of scope
- tests/test_module_budget.py and tests/test_privacy.py: their bound of 1867 is already right.
- Any work from branch 216-the-tools-budget-is-pinned-once: it is not on main, so nothing waits on it.
