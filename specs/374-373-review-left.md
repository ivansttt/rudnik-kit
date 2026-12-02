# 373-rudnik-makes-the-boards-cert-from-a-company-ca-and-the-readme-gives-three-ways-in's review, after it landed

## What
373-rudnik-makes-the-boards-cert-from-a-company-ca-and-the-readme-gives-three-ways-in landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, add one test of your own for the defect, beside the locked walk in the same file, that fails on main; never change the locked walk (spec 1877). Run the checks, commit:
BUG | plugins/board/rudnik_board/tls.py:116 | REPEAT: A valid first DNS name longer than 64 characters produces a leaf without the required subject CN. | Configure a valid company CA and names = ["aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.corp.test"]. Issuance now succeeds, but common becomes [], so the generated certificate has an empty subject instead of a CN containing the first configured name. | cites: "specs/373-rudnik-makes-the-boards-cert-from-a-company-ca-and-the-readme-gives-three-ways-in.md: "subject CN set to the first [board] names entry"." (id c2999ce5d712)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
plugins/board/rudnik_board/tls.py:277 lizard CCN: serving has cyclomatic complexity 16, over 15 (id ee6278257818)
plugins/board/rudnik_board/tls.py:26 ruff S104: Possible binding to all interfaces (id 594729ef46de)
plugins/board/rudnik_board/tls.py:40 ruff TRY003: Avoid specifying long messages outside the exception class (id 0a038cf82396)
rudnik/verbs/doctor.py:139 ruff PLR2004: Magic value used in comparison, consider replacing `2` with a constant variable (id 0945852da9f9)
tests/test_board.py:1594 ruff S603: `subprocess` call: check for execution of untrusted input (id 09afebd66a73)
tests/test_board.py:1622 ruff SLF001: Private member accessed: `_plugins` (id 2c154359fa5d)
tests/test_board.py:1638 ruff PT018: Assertion should be broken down into multiple parts (id 3537ddb01206)
plugins/board/rudnik_board/tls.py:26 semgrep opt.analysers.semgrep-learned.sql.sql-config-dict-defaults-overwritten: Config defaults for individual keys are stored as entries in one shared config dict. A user who overrides the dict with a single key replaces the whole dict and silently drops the other keys' defaults. (id 395988136d64)
plugins/board/rudnik_board/tls.py:47 semgrep opt.analysers.semgrep-learned.sql.sql-feature-gated-on-never-true-condition: A cache or optimization branch is gated on a condition that is never satisfied at its callsites (e.g. `if not nullpool:` when every caller passes `nullpool=True` by default), leaving the branch permanently dormant. (id 0359d9d2ea6f)
plugins/board/rudnik_board/tls.py:51 semgrep opt.analysers.semgrep-learned.python.python-exception-for-control-flow: Exception is caught for normal control flow. Prefer a direct lookup that returns a None sentinel instead of raising and catching an exception.
plugins/board/rudnik_board/tls.py:161 semgrep opt.analysers.semgrep-learned.python.python-subprocess-implicit-encoding: Bytes decoded or text encoded with the implicit default encoding; pass an explicit encoding argument. (id b7ca2a095af8)
plugins/board/rudnik_board/tls.py:196 semgrep opt.analysers.semgrep-learned.sql.sql-adjacent-strings-not-concatenated: Adjacent string literals are not concatenated (id fbb7cd9316c5)
plugins/board/rudnik_board/tls.py:301 semgrep opt.analysers.semgrep-learned.sql.sql-duplicate-join-on-filtered-table: query.join(...) adds a join to a table the base filter already joins, duplicating the join and changing the result. Use a subquery filter instead, e.g. query.filter(SqlaTable.database_id.in_(select(...))). (id 3d70fc5a2e9f)
rudnik/verbs/doctor.py:139 semgrep opt.analysers.semgrep-learned.sql.sql-shallow-type-guard: This type guard tests only the top-level value, so nested occurrences of the forbidden type are silently accepted or coerced. (id 78d23b38ee32)
tests/test_board.py:91 semgrep opt.analysers.semgrep-learned.sql.sql-value-exceeds-column-length: String constant longer than the String(16)/VARCHAR(16) column it is persisted into. (id 1af31032b323)
tests/test_board.py:353 semgrep opt.analysers.semgrep-learned.python.python-string-interpolation-missing-f-prefix: String literal contains a {placeholder} but is missing the f prefix, so it is emitted literally. (id e5cd8733a738)
tests/test_board.py:1590 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 3d96ad43d7f0)
tests/test_board.py:1593 semgrep opt.analysers.semgrep-learned.python.python-sensitive-log-insecure-open: Sensitive output file opened with plain open() instead of a restrictive no-follow os.open (id 7b7b15a99017)
tests/test_board.py:1594 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'Popen' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id 6c6d09cc27c5)
tests/test_board.py:1608 semgrep opt.semgrep-rules.python.lang.best-practice.arbitrary-sleep: time.sleep() call; did you mean to leave this in? (id 2fcbc5246c37)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 373-rudnik-makes-the-boards-cert-from-a-company-ca-and-the-readme-gives-three-ways-in

## Size: ~60 lines

## Acceptance
- [x] Each defect above is gone, shown by a test that fails on main before the fix; one you find wrong, unbuilt: `.work/artifacts/BLOCKED` begins `SPEC: wrong:` and names the code on main that answers it (spec 2015: a commit line alone answers nothing).

## Files
- plugins/board/rudnik_board/tls.py
- rudnik/verbs/doctor.py
- tests/test_board.py
