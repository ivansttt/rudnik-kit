# 168-a-project-added-for-every-box-reaches-every-box's review, after it landed

## What
168-a-project-added-for-every-box-reaches-every-box landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, add one test of your own for the defect, beside the locked walk in the same file, that fails on main; never change the locked walk (spec 1877). Run the checks, commit:
BUG | rudnik/verbs/add.py:120 | Comparing literal header targets rejects announcements to the same endpoint when HTTPS port 443 is explicit in only one URL. | This home holds shared from https://git.example/shared.git, has tokens/widget, and lacks widget; receiving https://git.example:443/widget.git raises Refused before _bring, although both URLs use the same scheme, host and effective port. Hostname capitalization differences produce the same failure. | cites: "specs/168-a-project-added-for-every-box-reaches-every-box.md: "A url whose name this home lacks is brought in with add's _bring: a clone, and nothing pushed"." (id d82683a4cabe)

The fix belongs where the target is computed (`project.header_target` in rudnik/project.py): lowercase the host and drop a port that is the scheme's default (443 for https, 80 for http), so every caller that compares targets compares effective endpoints.

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_add.py:79 jscpd duplicate: 7 lines (65 tokens) also at tests/test_add.py:325
rudnik/ticks/spread.py:21 ruff TRY003: Avoid specifying long messages outside the exception class (id fc31ebebaa36)
tests/test_add.py:164 ruff S105: Possible hardcoded password assigned to: "secret" (id 34a4af0f22c7)
tests/test_add.py:365 ruff PT018: Assertion should be broken down into multiple parts (id d36d24583aa6)
rudnik/project.py:104 semgrep opt.analysers.semgrep-learned.python.python-exception-for-control-flow: Exception is caught for normal control flow. Prefer a direct lookup that returns a None sentinel instead of raising and catching an exception. (id ff32cb0f8af9)
rudnik/project.py:108 semgrep opt.analysers.semgrep-learned.python.python-truthiness-instead-of-none-check: Optional value tested for truthiness instead of `is not None`; None and empty values are treated the same. (id 4792b999844d)
rudnik/project.py:110 semgrep opt.analysers.semgrep-learned.sql.sql-adjacent-strings-not-concatenated: Adjacent string literals are not concatenated (id 41ea37854ad6)
rudnik/ticks/spread.py:29 semgrep opt.analysers.semgrep-learned.sql.sql-debug-log-left-in: Debug logging left in the change (id 19c357defa27)
rudnik/verbs/add.py:17 semgrep opt.analysers.semgrep-learned.sql.sql-value-exceeds-column-length: String constant longer than the String(16)/VARCHAR(16) column it is persisted into. (id 001a7a9a8767)
rudnik/verbs/add.py:55 semgrep opt.analysers.semgrep-learned.sql.sql-feature-gated-on-never-true-condition: A cache or optimization branch is gated on a condition that is never satisfied at its callsites (e.g. `if not nullpool:` when every caller passes `nullpool=True` by default), leaving the branch permanently dormant. (id f6bbf102a59c)
rudnik/verbs/add.py:123 semgrep opt.analysers.semgrep-learned.python.python-string-interpolation-missing-f-prefix: String literal contains a {placeholder} but is missing the f prefix, so it is emitted literally. (id 3d452c1b7204)
tests/test_add.py:139 semgrep opt.analysers.semgrep-learned.python.python-reassignment-uses-wrong-source-variable: `code, said` was already computed from `"--yes"` above, but is reassigned here by transforming `"--yes"` directly instead of the derived value `code, said`, silently discarding the earlier computation.
tests/test_add.py:177 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id d64e2088db70)
tests/test_add.py:366 semgrep opt.analysers.semgrep-learned.python.python-subprocess-implicit-encoding: Bytes decoded or text encoded with the implicit default encoding; pass an explicit encoding argument. (id c5c11a38b25f)
tests/test_add.py:415 semgrep opt.analysers.semgrep-learned.sql.sql-duplicate-join-on-filtered-table: query.join(...) adds a join to a table the base filter already joins, duplicating the join and changing the result. Use a subquery filter instead, e.g. query.filter(SqlaTable.database_id.in_(select(...))). (id 4485e6264a91)
tests/test_add.py:325 jscpd duplicate: 7 lines (65 tokens) also at tests/test_add.py:79 (id 524b8c9587ac)
rudnik/verbs/add.py:46 ruff TRY003: Avoid specifying long messages outside the exception class (id 2c6807262d0a)
rudnik/verbs/add.py:56 ruff TRY003: Avoid specifying long messages outside the exception class
rudnik/verbs/add.py:63 ruff TRY003: Avoid specifying long messages outside the exception class (id 8d1dc3e0641c)
rudnik/verbs/add.py:67 ruff TRY003: Avoid specifying long messages outside the exception class (id 69b2e8f3fbea)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 168-a-project-added-for-every-box-reaches-every-box

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix: a home holding shared from https://git.example/shared.git with tokens/widget brings in https://git.example:443/widget.git and https://GIT.example/widget.git with _bring, no Refused.

## Files
- rudnik/project.py
- rudnik/ticks/spread.py
- rudnik/verbs/add.py
- tests/test_add.py
