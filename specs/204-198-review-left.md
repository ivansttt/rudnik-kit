# 198-a-box-back-from-sleep-frees-nothing-on-its-first-tick's review, after it landed

## What
198-a-box-back-from-sleep-frees-nothing-on-its-first-tick landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, add one test of your own for the defect, beside the locked walk in the same file, that fails on main; never change the locked walk (spec 1877). Run the checks, commit:
BUG | rudnik/ticks/beat.py:35 | Publishing a fresh last-tick before resetting sightings lets an overlapping tick free an unnamed claim immediately after sleep. | Start with last-tick and an unnamed claim's sighting both ten minutes old. Tick A fetches successfully, writes last-tick, then pauses before _silent. Tick B starts, reads A's fresh last-tick, fetches successfully and runs _unnamed_long before A; it retains the ten-minute-old sighting and frees the claim instead of restarting its five-minute observation period. | cites: "specs/198-a-box-back-from-sleep-frees-nothing-on-its-first-tick.md: "Every sighting in `unnamed.json` starts again at now." and "A claim no beat names is freed five minutes after the new sighting."" (id 799aff3dcf31)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_beat.py:423 ruff PT018: Assertion should be broken down into multiple parts (id 07907f608665)
rudnik/ticks/beat.py:28 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 151b575a97ef)
rudnik/ticks/beat.py:35 semgrep opt.analysers.semgrep-learned.sql.sql-adjacent-strings-not-concatenated: Adjacent string literals are not concatenated (id 330d488d9942)
rudnik/ticks/beat.py:171 semgrep opt.analysers.semgrep-learned.python.python-truthiness-instead-of-none-check: Optional value tested for truthiness instead of `is not None`; None and empty values are treated the same. (id 7a1e24f14c67)
tests/test_beat.py:409 semgrep opt.analysers.semgrep-learned.sql.sql-partial-output-assertion: Assert the exact expected output instead of substring membership (id 60eda004a33d)
tests/test_beat.py:416 semgrep opt.analysers.semgrep-learned.python.python-reassignment-uses-wrong-source-variable: `_` was already computed from `"-C"` above, but is reassigned here by transforming `"-C"` directly instead of the derived value `_`, silently discarding the earlier computation.
tests/test_beat.py:425 semgrep opt.analysers.semgrep-learned.python.python-int-only-check-misses-float: Numeric check tests only int, missing floats and other numerics (id 14d3fed3f5fa)
tests/test_beat.py:425 ruff PT018: Assertion should be broken down into multiple parts (id b95f99ee62e1)
rudnik/ticks/beat.py:171 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 3be811fd8bd0)
tests/test_beat.py:401 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 1ed8bda1cbc3)
tests/test_beat.py:402 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 691b44127352)
tests/test_beat.py:408 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id e18c8382c334)
tests/test_beat.py:408 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id e18c8382c334)
tests/test_beat.py:411 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id f0af8982677f)
tests/test_beat.py:412 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 6a819e5cd742)
tests/test_beat.py:416 semgrep opt.analysers.semgrep-learned.python.python-reassignment-uses-wrong-source-variable: `_` was already computed from `"origin"` above, but is reassigned here by transforming `"origin"` directly instead of the derived value `_`, silently discarding the earlier computation.
tests/test_beat.py:416 semgrep opt.analysers.semgrep-learned.python.python-reassignment-uses-wrong-source-variable: `_` was already computed from `"remote"` above, but is reassigned here by transforming `"remote"` directly instead of the derived value `_`, silently discarding the earlier computation.
tests/test_beat.py:416 semgrep opt.analysers.semgrep-learned.python.python-reassignment-uses-wrong-source-variable: `_` was already computed from `"set-url"` above, but is reassigned here by transforming `"set-url"` directly instead of the derived value `_`, silently discarding the earlier computation.
tests/test_beat.py:416 semgrep opt.analysers.semgrep-learned.python.python-reassignment-uses-wrong-source-variable: `_` was already computed from `clone` above, but is reassigned here by transforming `clone` directly instead of the derived value `_`, silently discarding the earlier computation. (id 82b3772f1fde)
tests/test_beat.py:422 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 83aba7a7c6f5)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 198-a-box-back-from-sleep-frees-nothing-on-its-first-tick

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, shown by a test that fails on main before the fix; one you find wrong, by a test that walks its path and holds on main (spec 2015: a commit line alone answers nothing).

## Files
- rudnik/ticks/beat.py
- tests/test_beat.py
