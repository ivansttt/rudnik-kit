# 298-rudnik-push-in-a-clone-finds-its-project's review, after it landed

## What
298-rudnik-push-in-a-clone-finds-its-project landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, add one test of your own for the defect, beside the locked walk in the same file, that fails on main; never change the locked walk (spec 1877). Run the checks, commit:
BUG | rudnik/verbs/push.py:113 | Splitting Git's output into lines truncates valid origin paths containing a newline, preventing selection of their held project. | With rudnik-demo and toy held, configure the clone's local remote.origin.url as '/srv/team\narchive/toy', where \n is a literal newline in the parent directory's name. add._name returns 'toy', but splitlines() separates the URL into two records, discards 'archive/toy', and causes push to refuse instead of selecting toy. | cites: "specs/298-rudnik-push-in-a-clone-finds-its-project.md: "run in a git clone whose remote.origin.url ends in the name of a project this box holds (the name rudnik add gives a url: add._name), pushes that project, as if it were named."" (id 81834642f7e5)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
rudnik/verbs/push.py:107 ruff S603: `subprocess` call: check for execution of untrusted input (id 379e3b1fccde)
rudnik/verbs/push.py:108 ruff S607: Starting a process with a partial executable path (id e2645a2eb4b9)
rudnik/verbs/push.py:117 ruff SLF001: Private member accessed: `_name` (id 9d90d97267e1)
tests/test_push_here.py:1 ruff INP001: File `tests/test_push_here.py` is part of an implicit namespace package. Add an `__init__.py`. (id 35a505fa7cc5)
tests/test_push_here.py:14 ruff E402: Module level import not at top of file (id e5cd0727c1d4)
rudnik/verbs/push.py:11 semgrep opt.analysers.semgrep-learned.sql.sql-value-exceeds-column-length: String constant longer than the String(16)/VARCHAR(16) column it is persisted into. (id ad1a9edecb34)
tests/test_push_here.py:18 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id c9f9e063bf91)
tests/test_push_here.py:53 semgrep opt.analysers.semgrep-learned.sql.sql-partial-output-assertion: Assert the exact expected output instead of substring membership
tests/test_push_here.py:15 ruff E402: Module level import not at top of file (id 119ee8ab6853)
tests/test_push_here.py:22 ruff S603: `subprocess` call: check for execution of untrusted input (id 0cf2fb926951)
tests/test_push_here.py:22 ruff S607: Starting a process with a partial executable path (id 8ecf42db8709)
tests/test_push_here.py:24 ruff S603: `subprocess` call: check for execution of untrusted input (id ca6c0361404c)
tests/test_push_here.py:25 ruff S607: Starting a process with a partial executable path (id 2255b0cf0e53)
tests/test_push_here.py:67 semgrep opt.analysers.semgrep-learned.sql.sql-partial-output-assertion: Assert the exact expected output instead of substring membership
tests/test_push_here.py:90 semgrep opt.analysers.semgrep-learned.sql.sql-partial-output-assertion: Assert the exact expected output instead of substring membership (id ba5082d6f472)
tests/test_push_here.py:104 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 5ba5a9674241)
tests/test_push_here.py:106 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 2659dd5af945)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 298-rudnik-push-in-a-clone-finds-its-project

## Size: ~60 lines

## Acceptance
- [x] Each defect above is gone, shown by a test that fails on main before the fix; one you find wrong, by a test that walks its path and holds on main (spec 2015: a commit line alone answers nothing).

## Files
- rudnik/verbs/push.py
- tests/test_push_here.py
