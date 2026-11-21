# 035-a-plan-line-is-cut-into-specs-or-one-question's review, after it landed

## What
035-a-plan-line-is-cut-into-specs-or-one-question landed on its last build with a green gate. Its review still named one defect (owner, 13 Nov 2026: "ship any feature in max 3 builds", a defect left becomes its own spec). Fix it, and every case of its flaw:

BUG | rudnik/plan.py:442 | The text-only search accepts another plan item after the claimed line changes, committing the answer instead of returning lost. | PLAN.md contains `## Desktop\n- [ ] add export\n## Mobile\n- [ ] add export\n`. While the planner answers for Desktop, the user changes its line to `- [ ] add CSV export` and leaves the claim alone. mine() accepts the unchanged Mobile line, so land() marks that line with specs generated for Desktop. | cites spec 035: "The `cutting` line still carries this run's claim, and the plan line is still as it was read. Else nothing is committed and the run answers `lost`". (id d3a9433a87e5)

The flaw: `_Run` uses the line's text alone as its identity, and identical text can stand in more than one place. The fix is one identity rule, used everywhere `_Run` finds its line again (`mine`, and so `land` for both specs and a question):
- When `take` reads the line, it records three things: the line's text, the heading the line sits under (`_heading`), and the line's place as occurrence k of n among `_open_lines` with that same text.
- `mine` finds the line only when the plan on the main it lands on still has exactly n open lines with that text, and the k-th of them sits under the recorded heading. In every other case it raises `order.Lost`, so nothing is committed and the run answers `lost`.
- Adding lines, paragraphs, or open lines with other text above the line still finds it where it now stands. The locked tests in tests/test_plan_moved.py (moved paragraph for both specs and a question, the dead claim, and an open line added above) must pass unchanged with this rule.

The locked tests are the spec. Do not edit tests/test_plan_moved.py; it is not in ## Files. Put the new test in tests/test_plan.py, using its helpers (`_project`, `_first`, `_fake`, `_show`). The test builds the Desktop/Mobile plan above, changes the Desktop line while the model answers, and asserts three things: `cut` answers `lost`, the Mobile line carries no `<!-- spec` mark, and no spec file was written. Add a second case that changes the Desktop line and gets a question answer, with the same outcome.

The analysers' notes on these files (TRY003, S603/S607 on the git call, S101/PLR2004/SLF001/INP001/E402 and reportImplicitRelativeImport in tests, vulture on `_sources_opened`) are not red. Leave them unless your change touches the line. Where you judge one wrong, answer it in the commit message as `NOTE-WRONG: <id>: <why>` (spec 1253).

## Depends on
- 035-a-plan-line-is-cut-into-specs-or-one-question

## Size
~60 lines

## Acceptance
- [ ] A claimed line whose text is duplicated elsewhere in PLAN.md, and that changes while the model answers, makes `cut` answer `lost` and commit nothing, for both a specs answer and a question answer. tests/test_plan.py shows it, and the test fails on main before the fix.
- [ ] tests/test_plan_moved.py passes unchanged, and so do tests/test_plan.py and tests/test_plan_verb.py.

## Files
- rudnik/plan.py
- tests/test_plan.py
