# 90-the-analysers-plug-in-blocks-only-new-findings's review, after it landed

## What
90-the-analysers-plug-in-blocks-only-new-findings landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | plugins/analysers/rudnik_analysers/__init__.py:153 | Treating every nonzero exit as a crash drops valid blocking findings from configured analysers that use an exit status to signal findings. | Override analysers.ruff.command with ["ruff","check","--output-format","json","--no-fix","--no-cache","{files}"]. A newly added x.py containing an unused import produces valid F401 JSON and normal exit status 1; the judge discards it and returns a could-not-run note instead of a blocking line. | cites: "specs/90-the-analysers-plug-in-blocks-only-new-findings.md: "The user's `[analysers.<tool>]` tables in config.toml lay over it"; "A new finding whose rule is in its tool's `blocks` is a blocking line"." (id 2d2ad0bff629)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_analysers.py:18 basedpyright reportImplicitRelativeImport: Import from `kit` is implicitly relative and will not work if this file is imported as a module Use a relative import from `.kit` instead or specify the full module path: `tests.kit` (id 32ab4448b26a)
tests/test_analysers.py:8 jscpd duplicate: 9 lines (56 tokens) also at tests/test_add.py:12 (id df09a60d8a23)
plugins/analysers/rudnik_analysers/__init__.py:69 ruff TRY003: Avoid specifying long messages outside the exception class (id 9f6d84141e29)
plugins/analysers/rudnik_analysers/__init__.py:100 ruff S603: `subprocess` call: check for execution of untrusted input (id 50ef97398e64)
tests/test_analysers.py:1 ruff INP001: File `tests/test_analysers.py` is part of an implicit namespace package. Add an `__init__.py`. (id 629e8a2306ed)
tests/test_analysers.py:18 ruff E402: Module level import not at top of file (id 44a4d4c17268)
tests/test_analysers.py:86 ruff S607: Starting a process with a partial executable path (id 980951a5d2c9)
tests/test_analysers.py:125 ruff S101: Use of `assert` detected (id 05ce67398c88)
tests/test_analysers.py:184 ruff PT018: Assertion should be broken down into multiple parts (id c71eb0e01a20)
plugins/analysers/rudnik_analysers/__init__.py:100 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'run' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id c69f6c56a97e)
tests/test_analysers.py:12 jscpd duplicate: 7 lines (51 tokens) also at tests/test_beat.py:21
tests/test_analysers.py:12 jscpd duplicate: 7 lines (51 tokens) also at tests/test_build.py:24
tests/test_analysers.py:12 jscpd duplicate: 7 lines (51 tokens) also at tests/test_demo.py:13
tests/test_analysers.py:12 jscpd duplicate: 7 lines (51 tokens) also at tests/test_hand.py:20
tests/test_analysers.py:12 jscpd duplicate: 7 lines (51 tokens) also at tests/test_ledger_contract.py:17
tests/test_analysers.py:12 jscpd duplicate: 7 lines (51 tokens) also at tests/test_readme.py:21
tests/test_analysers.py:12 jscpd duplicate: 7 lines (51 tokens) also at tests/test_report.py:27
tests/test_analysers.py:12 jscpd duplicate: 7 lines (51 tokens) also at tests/test_review.py:16
tests/test_analysers.py:12 jscpd duplicate: 7 lines (51 tokens) also at tests/test_status.py:16
tests/test_analysers.py:12 jscpd duplicate: 7 lines (51 tokens) also at tests/test_steps.py:21
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 90-the-analysers-plug-in-blocks-only-new-findings

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix.

## Files
- plugins/analysers/rudnik_analysers/__init__.py
- tests/test_add.py
- tests/test_analysers.py
- tests/test_beat.py
- tests/test_build.py
- tests/test_demo.py
- tests/test_hand.py
- tests/test_ledger_contract.py
- tests/test_readme.py
- tests/test_report.py
- tests/test_review.py
- tests/test_status.py
- tests/test_steps.py
