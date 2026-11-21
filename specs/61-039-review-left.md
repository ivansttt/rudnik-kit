# 039-rudnik-runs-as-a-user-service's review, after it landed

## What
039-rudnik-runs-as-a-user-service landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | rudnik/verbs/service.py:94 | Validating only before path resolution allows resolved paths containing newlines to corrupt the generated unit. | With working user systemd, set RUDNIK_CONFIG=/tmp/config-link where that symlink targets a directory named /tmp/config\nextra (with a literal newline). The raw value passes validation, resolve() introduces the newline, and install writes an Environment assignment split across physical lines instead of refusing. RUDNIK_STATE has the same defect. The previously reported raw-value case is fixed; this regression comes from removing validation of the resolved value. | cites: "specs/039-rudnik-runs-as-a-user-service.md: "Each value is written in systemd's quoting"; "a value holding a newline is refused with exit 2 and no file written."" (id 6c35ce20504b)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_service.py:122 basedpyright reportMissingTypeArgument: Expected type arguments for generic class "list" (id 59594a646692)
tests/test_service.py:153 lizard CCN: test_the_service_is_a_user_unit_that_never_cuts_a_running_step has cyclomatic complexity 16, over 15 (id 23376cc92a2e)
rudnik/verbs/service.py:78 ruff TRY003: Avoid specifying long messages outside the exception class (id 74079dd15052)
rudnik/verbs/service.py:137 ruff SLF001: Private member accessed: `_push` (id 9ff3dfe18250)
rudnik/verbs/service.py:166 ruff S603: `subprocess` call: check for execution of untrusted input (id 263b11da7d9f)
tests/test_service.py:1 ruff INP001: File `tests/test_service.py` is part of an implicit namespace package. Add an `__init__.py`. (id b74f7ab9995e)
tests/test_service.py:25 ruff E402: Module level import not at top of file (id b3dabb65dd1d)
tests/test_service.py:46 ruff S105: Possible hardcoded password assigned to: "TOKEN" (id 015e8192b39e)
tests/test_service.py:134 ruff PLW2901: `for` loop variable `line` overwritten by assignment target (id adbcbedc0de2)
tests/test_service.py:139 ruff S101: Use of `assert` detected (id b64076caf2a4)
tests/test_service.py:233 ruff PT018: Assertion should be broken down into multiple parts (id 8b5795c16d48)
tests/test_service.py:266 ruff S607: Starting a process with a partial executable path (id 18e41b6f6377)
rudnik/verbs/service.py:166 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'run' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id 8aceabdfec56)
rudnik/verbs/service.py:101 ruff TRY003: Avoid specifying long messages outside the exception class (id 154958735d78)
rudnik/verbs/service.py:160 ruff TRY003: Avoid specifying long messages outside the exception class (id 9ad22d5f6bfd)
rudnik/verbs/service.py:172 ruff TRY003: Avoid specifying long messages outside the exception class (id 8ddf38a0d44a)
tests/test_service.py:140 ruff S101: Use of `assert` detected (id 7527b5e8d487)
tests/test_service.py:164 ruff S101: Use of `assert` detected (id 32c7c69a3ef8)
tests/test_service.py:211 ruff S101: Use of `assert` detected
tests/test_service.py:222 ruff S101: Use of `assert` detected
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 039-rudnik-runs-as-a-user-service

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix.

## Files
- rudnik/verbs/service.py
- tests/test_service.py
