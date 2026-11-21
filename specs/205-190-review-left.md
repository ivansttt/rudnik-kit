# 190-the-gate-tells-a-kill-a-clock-a-flaky-unit-and-main-s-own-red-from-the-branch-s-red's review, after it landed

## What
190-the-gate-tells-a-kill-a-clock-a-flaky-unit-and-main-s-own-red-from-the-branch-s-red landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, add one test of your own for the defect, beside the locked walk in the same file, that fails on main; never change the locked walk (spec 1877). Run the checks, commit:
BUG | docs/plugins.md.d/103-a-plug-in-runs-the-gates-check.md:9 | The sentence stating that an unrecognized runner line answers `raised` unless it is “a wait the gate's check gave” [^r103-6][^r103-7] incorrectly claims that wait provenance is validated. | In the cited tracked source rudnik/gate.py:163, `known = first in ("green", "red", "cannot") or line.startswith(WAITING)` accepts any matching prefix. A runner that never calls check and returns `wait - killed fabricated` is accepted as a wait rather than answering `raised`; the cited exception-formatting passage does not support the documented restriction. | cites: "[^r103-6]: rudnik/gate.py "raised runner {who}: {cli.one_line(cli.fault(err))}"; [^r103-7]: rudnik/loop.py "no-verdict"" (id ab1ac6fd3144)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_gate.py:266 basedpyright reportOptionalSubscript: Object of type "None" is not subscriptable (id ca2bac36fb0d)
tests/test_gate.py:17 jscpd duplicate: 8 lines (52 tokens) also at tests/test_workers_spread.py:27 (id ec31b82fb232)
tests/test_gate.py:171 lizard CCN: test_the_gate_judges_the_branch_merged_with_main_as_it_is_now has cyclomatic complexity 18, over 15 (id 27dacbb730fe)
tests/test_gate.py:24 ruff E402: Module level import not at top of file (id f8ce785323ed)
tests/test_gate.py:280 ruff PT018: Assertion should be broken down into multiple parts (id c1adfdf85b44)
tests/test_gate.py:691 ruff SLF001: Private member accessed: `_run_by` (id c73f4f7037f5)
rudnik/gate.py:58 semgrep opt.analysers.semgrep-learned.python.python-truthiness-instead-of-none-check: Optional value tested for truthiness instead of `is not None`; None and empty values are treated the same. (id e65d4285f15e)
rudnik/gate.py:229 semgrep opt.analysers.semgrep-learned.sql.sql-adjacent-strings-not-concatenated: Adjacent string literals are not concatenated (id 1838ced3e302)
rudnik/ledger.py:34 semgrep opt.analysers.semgrep-learned.sql.sql-config-dict-defaults-overwritten: Config defaults for individual keys are stored as entries in one shared config dict. A user who overrides the dict with a single key replaces the whole dict and silently drops the other keys' defaults. (id 62217057484a)
tests/test_gate.py:288 semgrep opt.analysers.semgrep-learned.python.python-reassignment-uses-wrong-source-variable: `held` was already computed from `"wait"` above, but is reassigned here by transforming `"wait"` directly instead of the derived value `held`, silently discarding the earlier computation. (id ed8744742428)
tests/test_gate.py:681 semgrep opt.analysers.semgrep-learned.sql.sql-value-exceeds-column-length: String constant longer than the String(16)/VARCHAR(16) column it is persisted into. (id 3e38b1faa4f1)
tests/test_gate.py:682 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 6964c0e4803f)
tests/test_gate.py:286 basedpyright reportOptionalSubscript: Object of type "None" is not subscriptable (id 98711d0865e2)
tests/test_gate.py:286 basedpyright reportOptionalSubscript: Object of type "None" is not subscriptable (id 98711d0865e2)
tests/test_gate.py:297 basedpyright reportOptionalSubscript: Object of type "None" is not subscriptable (id 15c689a88e51)
tests/test_workers_spread.py:27 jscpd duplicate: 8 lines (52 tokens) also at tests/test_gate.py:17 (id 32deea970072)
tests/test_gate.py:286 ruff PT018: Assertion should be broken down into multiple parts (id 356035b8197f)
tests/test_gate.py:289 ruff PT018: Assertion should be broken down into multiple parts (id c842ff319e68)
tests/test_gate.py:299 ruff PT018: Assertion should be broken down into multiple parts (id f9b3bc218433)
rudnik/gate.py:163 semgrep opt.analysers.semgrep-learned.python.python-truthiness-instead-of-none-check: Optional value tested for truthiness instead of `is not None`; None and empty values are treated the same. (id 9be7c1776876)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 190-the-gate-tells-a-kill-a-clock-a-flaky-unit-and-main-s-own-red-from-the-branch-s-red

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, shown by a test that fails on main before the fix; one you find wrong, by a test that walks its path and holds on main (spec 2015: a commit line alone answers nothing).

## Files
- docs/plugins.md.d/103-a-plug-in-runs-the-gates-check.md
- rudnik/gate.py
- rudnik/ledger.py
- tests/test_gate.py
- tests/test_workers_spread.py
