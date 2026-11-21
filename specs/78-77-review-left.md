# 77-podman-end-uses-zero-stop-grace's review, after it landed

## What
77-podman-end-uses-zero-stop-grace landed on its last build with a green gate; its review named one defect (owner, 13 Nov 2026: "ship any feature in max 3 builds", a defect left becomes its own spec). Replanned 15 Nov 2026: that defect is wrong, so this spec answers it and changes no behaviour.

The defect, id fc303a69889c (justfile:46, "real-only selections exit 1 instead of 0"), quotes a version of spec 77 that main no longer has. Spec 77 on main owns the runner rule and says a real-only selection prints the two lines, invokes no pytest and exits 1, because the installed kit honours the refusal line only on a run that exits 1 (on exit 0 it calls unproven() with every named unit and fails the gate for the dropped real unit). The justfile and `tests/test_real_recipes.py::test_just_real_runs_the_real_suite_and_check_leaves_it_out` already match spec 77. Do not change the justfile, its exit status or that test's exit-1 expectations. Answer the defect in the commit message with the line `NOTE-WRONG: fc303a69889c: spec 77 on main requires exit 1 for a real-only selection; the kit reads the refusal line only on exit 1, and exit 0 would fail the gate for the dropped real unit.`

The analysers' notes, no red, answered the same way:
- `tests/test_sandbox_edges.py:153` ruff PT018 (id 2bf1c2bfe393) is right: in `test_end_removes_the_container_with_no_stop_grace`, split `assert listings and all(...)` into `assert listings, calls` and `assert all(name in " ".join(call) for call in listings), calls`. Same check, no weaker.
- ruff S101 in tests/test_real_recipes.py (ids 509bec835df8, 981af9a4450e, 87dea897f403, 0ab76452cafa, 98c071e75c31, 8ce9421d0c56, 6c9dbe463ef9, df3eb1b11d75, 9a14780b0f48, bb57e67837e0, ce723f9b872b, ea1ff57f755f, 65420f2674b5, bcbc78c89383, ca7a876c82fc): a `NOTE-WRONG: <id>: assert is how pytest states a check; this is a test file` line for each.
- ruff S603 (04791e477b64) and S607 (90a4abc81ece) at tests/test_real_recipes.py:41-42: a `NOTE-WRONG` line for each: the argv is the fixed `["just", recipe]` with a recipe name from the test itself, and resolving `just` and the stand-in `python3` through PATH is what the walk tests.
- Change nothing else in tests/test_real_recipes.py.

## Depends on
- 77-podman-end-uses-zero-stop-grace

## Size
~5 lines: one assert split in two, and the commit message's answers.

## Acceptance
- [ ] The justfile is unchanged and `tests/test_real_recipes.py::test_just_real_runs_the_real_suite_and_check_leaves_it_out` still expects exit 1 for real-only and mixed selections and passes; the commit message carries the `NOTE-WRONG: fc303a69889c: ...` line above.
- [ ] `tests/test_sandbox_edges.py::test_end_removes_the_container_with_no_stop_grace` checks listings with two separate asserts (PT018, id 2bf1c2bfe393) and passes.
- [ ] The commit message carries a `NOTE-WRONG` line for each S101, S603 and S607 id listed above.
- [ ] Suites `tests/test_sandbox_edges.py` and `tests/test_real_recipes.py` are green.

## Files
- tests/test_sandbox_edges.py
- tests/test_real_recipes.py
