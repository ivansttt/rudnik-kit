# 213 — Main is ruff clean again

## What
20 Nov 2026: main's own gate is red. `tests/test_conf.py::test_a_contributor_finds_the_project_named_and_ruff_clean_on_a_fresh_checkout`
runs `ruff check --no-cache .`, and ruff (0.17.6, the gate image's) reports PLW1510 in `tests/test_plugins_skipped.py`: `_rudnik`'s
`subprocess.run` has no explicit `check` argument. Every landing on rudnik-core is refused until main passes again.

The change: `_rudnik` in `tests/test_plugins_skipped.py` passes `check=False` (the walk reads the return code itself). Nothing else changes.

The lock does not hold this spec, and no new test is written. Every file under `tests/` is a test path (`build._is_test`). The lock locks every test in a file it names, and each one must be red on main. Both tests in `tests/test_plugins_skipped.py` are green on main, and only one of the two in `tests/test_conf.py` is red, so no lock can be cut for this spec. Its check is the walk main already has: `tests/test_conf.py`'s ruff walk is red on main today and goes green with this line. So ## Files names no test path (`- -`), and the one edited file is named here in What. The builder edits `tests/test_plugins_skipped.py`, which no lock holds, and adds no test and no other file.

## Acceptance
- [ ] `tests/test_plugins_skipped.py`'s `_rudnik` calls `subprocess.run(..., check=False, ...)`, and `ruff check --no-cache .` reports
  nothing. `tests/test_conf.py` and `tests/test_plugins_skipped.py` pass.
- [ ] The branch changes only the `_rudnik` call in `tests/test_plugins_skipped.py`: `git diff --stat origin/main` names that one file, and its tests are unchanged.

## Files
- -

## Size: ~1 lines

## Depends on
- -

## Out of scope
- Pinning ruff's version: the walk checks that a fresh checkout is clean with the ruff a contributor gets.
- A `per-file-ignores` or a global ignore of PLW1510: `tests/test_conf.py` refuses `per-file-ignores`, and the fix is the explicit argument.
- A new locked test: `tests/test_conf.py`'s ruff walk is the check for this spec.
