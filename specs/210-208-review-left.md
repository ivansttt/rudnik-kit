# 208-egress-proxy-passes-only-listed-hosts's review, after it landed

## What
208-egress-proxy-passes-only-listed-hosts landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, add one test of your own for the defect, beside the locked walk in the same file, that fails on main; never change the locked walk (spec 1877). Run the checks, commit:
BUG | rudnik/egress.py:99 | REPEAT: The revised port check still rejects valid decimal representations of port 443 with sufficiently many leading zeros, crashing the request handler. | Allow api.anthropic.com and send CONNECT api.anthropic.com: followed by 5000 zeros and 443, then HTTP/1.1 and the header terminator. This fits within HEAD_LIMIT_BYTES, but int(port) raises an uncaught ValueError under Python's default 4300-digit limit, closing the connection instead of opening the tunnel. | cites: "specs/208-egress-proxy-passes-only-listed-hosts.md, ## What: "A CONNECT to an allowed host on port 443 opens a tunnel to the upstream and passes bytes both ways until either side closes."" (id 6f3ff7c1720c)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_egress.py:132 jscpd duplicate: 6 lines (51 tokens) also at tests/test_egress.py:258
rudnik/egress.py:96 ruff PLR2004: Magic value used in comparison, consider replacing `3` with a constant variable (id 6c9a224af991)
rudnik/egress.py:120 ruff TRY003: Avoid specifying long messages outside the exception class (id 9bea5bb00629)
tests/test_egress.py:1 ruff INP001: File `tests/test_egress.py` is part of an implicit namespace package. Add an `__init__.py`. (id c7c6692b5d1a)
tests/test_egress.py:81 ruff PLC0415: `import` should be at the top-level of a file
tests/test_egress.py:166 ruff PT018: Assertion should be broken down into multiple parts (id f19c685052db)
tests/test_egress.py:172 ruff S603: `subprocess` call: check for execution of untrusted input (id d747540bd80f)
tests/test_egress.py:323 ruff PT012: `pytest.raises()` block should contain a single simple statement (id eb131c7b7c6d)
rudnik/egress.py:19 semgrep opt.analysers.semgrep-learned.sql.sql-value-exceeds-column-length: String constant longer than the String(16)/VARCHAR(16) column it is persisted into. (id b2fb3e81a7c1)
rudnik/egress.py:61 semgrep opt.analysers.semgrep-learned.python.python-truthiness-instead-of-none-check: Optional value tested for truthiness instead of `is not None`; None and empty values are treated the same. (id e3f82594c422)
rudnik/egress.py:86 semgrep opt.analysers.semgrep-learned.sql.sql-feature-gated-on-never-true-condition: A cache or optimization branch is gated on a condition that is never satisfied at its callsites (e.g. `if not nullpool:` when every caller passes `nullpool=True` by default), leaving the branch permanently dormant. (id 207aa2998bab)
tests/test_egress.py:44 semgrep opt.analysers.semgrep-learned.python.python-exception-for-control-flow: Exception is caught for normal control flow. Prefer a direct lookup that returns a None sentinel instead of raising and catching an exception. (id 65479142fc67)
tests/test_egress.py:110 semgrep opt.analysers.semgrep-learned.python.python-reassignment-uses-wrong-source-variable: `client, answer` was already computed from `port` above, but is reassigned here by transforming `port` directly instead of the derived value `client, answer`, silently discarding the earlier computation.
tests/test_egress.py:172 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'Popen' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id 972950c99a39)
tests/test_egress.py:190 semgrep opt.semgrep-rules.python.lang.best-practice.arbitrary-sleep: time.sleep() call; did you mean to leave this in? (id 4bc59950ee8a)
tests/test_egress.py:209 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 1d024f1e55f0)
tests/test_egress.py:323 semgrep opt.analysers.semgrep-learned.python.python-test-asserts-exception-type-only: Test asserts only the exception type. Bind the exception with `as err` and assert its distinguishing fields (e.g. translation_key, translation_domain, message), or pass a `match=` pattern to pytest.raises. (id 5032f21411e8)
rudnik/egress.py:44 vulture unused-variable: unused variable 'daemon_threads' (60% confidence) (id 29258a8de9b4)
tests/test_egress.py:258 jscpd duplicate: 6 lines (51 tokens) also at tests/test_egress.py:132 (id 19d1dd1de408)
rudnik/egress.py:119 ruff PLR2004: Magic value used in comparison, consider replacing `2` with a constant variable
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 208-egress-proxy-passes-only-listed-hosts

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, shown by a test that fails on main before the fix; one you find wrong, by a test that walks its path and holds on main (spec 2015: a commit line alone answers nothing).

## Files
- rudnik/egress.py
- tests/test_egress.py
