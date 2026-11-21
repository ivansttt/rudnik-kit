# 014-a-call-gets-one-credential-in-a-home-of-its-own's review, after it landed

## What
014-a-call-gets-one-credential-in-a-home-of-its-own landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | rudnik/creds.py:255 | A failed quarantine rename leaves the builder home eligible for reuse even though its previous container could not be ended. | A Codex build's wrapper exit raises sandbox.Cannot and renaming build-codex fails with EACCES because the homes directory temporarily lacks write permission. After that permission is restored, the next Codex build reuses build-codex and writes its new credential into the home the old container may still access. | cites: "specs/014-a-call-gets-one-credential-in-a-home-of-its-own.md: "A stuck home is never mounted, swept into or deleted by the kit again" and "The next call of that seat and role gets a new home (a builder starts with no session)."" | box 6 (id b389e5464b7a)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_creds.py:27 basedpyright reportImplicitRelativeImport: Import from `kit` is implicitly relative and will not work if this file is imported as a module Use a relative import from `.kit` instead or specify the full module path: `tests.kit` (id add2ab5b9507)
tests/test_creds.py:123 lizard CCN: test_each_call_gets_one_seats_login_in_a_home_that_keeps_none has cyclomatic complexity 19, over 15 (id 0ba0b967ac52)
rudnik/creds.py:71 ruff TRY003: Avoid specifying long messages outside the exception class (id 2540f29809bb)
tests/test_call.py:392 ruff S101: Use of `assert` detected (id f009d46ee00d)
tests/test_creds.py:1 ruff INP001: File `tests/test_creds.py` is part of an implicit namespace package. Add an `__init__.py`. (id 9527dbe36926)
tests/test_creds.py:27 ruff E402: Module level import not at top of file (id a77f58848861)
tests/test_creds.py:40 ruff S105: Possible hardcoded password assigned to: "CLAUDE_TOKEN" (id 6228ab03fbdf)
tests/test_creds.py:247 ruff PT018: Assertion should be broken down into multiple parts (id 69fcdcef013e)
tests/test_creds.py:248 ruff PLR2004: Magic value used in comparison, consider replacing `0o700` with a constant variable (id 440e513fb273)
tests/test_sandbox.py:688 ruff S603: `subprocess` call: check for execution of untrusted input (id f38cf05f9e0f)
rudnik/creds.py:109 semgrep opt.semgrep-rules.python.lang.security.audit.insecure-file-permissions: These permissions `HOME_MODE` are widely permissive and grant access to more people than may be necessary. A good default is `0o644` which gives read and write access to yourself and read access to everyone else. (id d153c08a254c)
tests/test_sandbox.py:688 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'run' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id cb7e7115843d)
rudnik/creds.py:79 ruff TRY003: Avoid specifying long messages outside the exception class (id b15face28edf)
rudnik/creds.py:131 ruff TRY003: Avoid specifying long messages outside the exception class (id 1c55d1f5840f)
rudnik/creds.py:228 ruff TRY003: Avoid specifying long messages outside the exception class (id b8b04262fd53)
tests/test_call.py:393 ruff S101: Use of `assert` detected (id aa0e467a5e16)
tests/test_call.py:398 ruff S101: Use of `assert` detected (id df22cc4bee37)
tests/test_call.py:399 ruff S101: Use of `assert` detected (id 7f58f7a46fa2)
tests/test_call.py:400 ruff S101: Use of `assert` detected (id 16e519859086)
tests/test_creds.py:29 ruff E402: Module level import not at top of file (id ce01776d4833)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 014-a-call-gets-one-credential-in-a-home-of-its-own

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix.

## Files
- rudnik/creds.py
- tests/test_call.py
- tests/test_creds.py
- tests/test_sandbox.py
