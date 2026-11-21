# 025-a-green-reviewed-branch-lands-on-main-as-fetched's review, after it landed

## What
025-a-green-reviewed-branch-lands-on-main-as-fetched landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | rudnik/land.py:80 | Recovery rejects a valid landing containing two identical Branch-Commit trailers, although the spec requires presence rather than uniqueness. | After a crash, origin/main contains a first-parent commit with subject `Land <spec>`, second parent H, the required landed order line, and two identical `Branch-Commit: H` trailers. Git returns both trailers, so this equality fails; land answers moved and retains the feature folder instead of recovering the landing. | cites: "specs/025-a-green-reviewed-branch-lands-on-main-as-fetched.md: "counts as this feature's landing only when all of these hold"; "it carries the trailer `Branch-Commit: <head>`"; "Then the feature landed before a crash: it goes on at step 7 with that commit."" (id 28852f88fe03)

### The trailer rule, made exact
In step 1 (**Found again**) of spec 025, "it carries the trailer `Branch-Commit: <head>`" means:
- the commit carries at least one `Branch-Commit` trailer, and
- every `Branch-Commit` trailer it carries has the value exactly `<head>` (the full head, one line, nothing before or after it, no continuation line).

So the same `Branch-Commit: <head>` trailer written twice (or more) is still this feature's landing, when the other three conditions hold. A commit with any `Branch-Commit` value that is not exactly `<head>` (another head, `<head> extra`, a continuation line, a trailing separator) is still not a landing, even beside a trailer that is exactly `<head>`. Every case in `test_a_lookalike_landing_is_no_landing_and_breaks_nothing` stays rejected as it is now, the case "a second trailer beside the head's" (`Branch-Commit: other` with `Branch-Commit: <head>`) among them. Trailers with other keys play no part.

Fix the flaw where the code compares the whole trailer block with one expected string: split the `Branch-Commit` values and check the rule above. Do not weaken or drop a lookalike case.

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_land.py:24 basedpyright reportImplicitRelativeImport: Import from `kit` is implicitly relative and will not work if this file is imported as a module Use a relative import from `.kit` instead or specify the full module path: `tests.kit` (id dfaaa084529f)
rudnik/land.py:55 ruff TRY003: Avoid specifying long messages outside the exception class (id b06790ecb658)
rudnik/land.py:222 ruff S603: `subprocess` call: check for execution of untrusted input
rudnik/land.py:223 ruff S607: Starting a process with a partial executable path
tests/test_land.py:1 ruff INP001: File `tests/test_land.py` is part of an implicit namespace package. Add an `__init__.py`. (id 1e2814b61b05)
tests/test_land.py:24 ruff E402: Module level import not at top of file (id 802830306889)
tests/test_land.py:48 ruff S101: Use of `assert` detected (id 57779163a8bf)
tests/test_land.py:228 ruff PLR2004: Magic value used in comparison, consider replacing `12` with a constant variable (id 03a108f6e0c2)
tests/test_land.py:228 ruff PT018: Assertion should be broken down into multiple parts (id 1845931e301c)
tests/test_land_edges.py:64 ruff SLF001: Private member accessed: `_commit` (id 80fd630924e7)
tests/test_land.py:25 basedpyright reportImplicitRelativeImport: Import from `test_steps` is implicitly relative and will not work if this file is imported as a module Use a relative import from `.test_steps` instead or specify the full module path: `tests.test_steps` (id c91e817c41ec)
rudnik/land.py:60 ruff TRY003: Avoid specifying long messages outside the exception class (id ef02d9455308)
rudnik/land.py:72 ruff TRY003: Avoid specifying long messages outside the exception class (id 03fbc028147b)
rudnik/land.py:114 ruff TRY003: Avoid specifying long messages outside the exception class (id fdf0756a9461)
rudnik/land.py:119 ruff TRY003: Avoid specifying long messages outside the exception class (id baaee85d5603)
rudnik/land.py:235 ruff S603: `subprocess` call: check for execution of untrusted input (id ced8acd4224e)
rudnik/land.py:236 ruff S607: Starting a process with a partial executable path (id 67e797b6b4aa)
rudnik/land.py:252 ruff TRY003: Avoid specifying long messages outside the exception class (id e8149ace06bd)
tests/test_land.py:25 ruff E402: Module level import not at top of file (id 80a2cf96fcc3)
tests/test_land.py:27 ruff E402: Module level import not at top of file (id 041a9d1999e7)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 025-a-green-reviewed-branch-lands-on-main-as-fetched

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix.
- [x] A landing commit on `origin/main` that carries `Branch-Commit: <head>` twice, with subject `Land <spec>`, second parent `<head>` and the order line `<spec> landed <short>`, is recovered: `land.land(f)` goes on at step 7 with that commit, the same as a landing with one trailer. This is shown in the existing recovery walk, with no new test function.
- [x] Every case of `test_a_lookalike_landing_is_no_landing_and_breaks_nothing` still passes unchanged, "a second trailer beside the head's" among them. A conflicting `Branch-Commit` value next to `Branch-Commit: <head>` still means the commit is not a landing.

## Files
- rudnik/land.py
- tests/test_land.py
- tests/test_land_edges.py
