# 147 — The module ceiling is the one size rule

## What
`tests/test_module_budget.py` also holds a total for `rudnik/`: `RUDNIK_LINES_BEFORE_143 = 9984` plus 20, asserted at the end of the
one-way-imports test. `rudnik/` holds 10,004 lines on main, exactly the limit, so the next spec that adds a line to `rudnik/` is red for a
reason that is not its own. `docs/design/product.md` says the opposite: the total is a guideline and only the 400-line module ceiling is
checked: "loc was always a guideline", in the owner's words. After this, the module ceiling is the only size check, as the design says.

## Acceptance
- [ ] `rg -n 'RUDNIK_LINES_BEFORE_143|grown' tests/test_module_budget.py` prints nothing and exits 1: the constant, its comment line and
  the `grown` sum and assertion are gone.
- [ ] `pytest tests/test_module_budget.py` passes with both tests under their names today (`test_no_module_passes_its_ceiling`,
  `test_the_core_imports_one_way_and_the_ledger_owns_its_codes`), and `git diff main -- tests/test_module_budget.py` shows only removed
  lines.
- [ ] `just check` passes.

## Files
- tests/test_module_budget.py

## Size
~10 lines removed (measured: line 45 comment, line 46 constant, lines 145-152 the sum and assertion)

## Depends on
-

## Out of scope
The 400-line module ceiling and `tests/module_ceilings.toml` stay as they are; no locked test is added, because the change only removes a check.
