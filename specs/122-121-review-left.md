# 121-lock-freeze-judges-the-locked-tests's review, after it landed

## What
121-lock-freeze-judges-the-locked-tests landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | plugins/lock/rudnik_lock/freeze.py:44 | Comparing entry kinds as well as blob IDs blocks a head whose blob equals the lock's. | The lock holds a regular tests/test_frozen.py containing `answer\n`; main remains at the lock's parent. Head replaces the file with a symlink whose target is exactly `answer\n`. Both entries have the same blob ID, but their kinds differ, so line 44 fails equality and line 47 returns a blocking line. | cites: "specs/121-lock-freeze-judges-the-locked-tests.md: "each `Locked:` path of the lock commit is judged by its blob"; "If head's blob equals the lock's, there is no line."" (id fcb58325eb8f)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_lock_freeze.py:146 basedpyright reportArgumentType: Argument of type "dict[str, str]" cannot be assigned to parameter "files" of type "dict[str, str | None]" in function "_commit" "dict[str, str]" is not assignable to "dict[str, str | None]" Type parameter "_VT@dict" is invariant, but "str" is not the same as "str | None" Consider switching from "dict" to "Mapping" which is covariant in the value type
plugins/lock/rudnik_lock/freeze.py:112 ruff S603: `subprocess` call: check for execution of untrusted input (id 74f8ac49a136)
plugins/lock/rudnik_lock/freeze.py:113 ruff S607: Starting a process with a partial executable path (id 102aacf55140)
tests/test_lock_freeze.py:1 ruff INP001: File `tests/test_lock_freeze.py` is part of an implicit namespace package. Add an `__init__.py`. (id 92cd937cb831)
tests/test_lock_freeze.py:22 ruff E402: Module level import not at top of file (id 56069c44ab43)
tests/test_lock_freeze.py:56 ruff RUF005: Consider iterable unpacking instead of concatenation (id 3279dc2bc4b2)
tests/test_lock_freeze.py:62 ruff S101: Use of `assert` detected (id 2f08d9db66bd)
tests/test_lock_freeze.py:111 ruff TC006: Add quotes to type expression in `typing.cast()` (id 822e5786c201)
tests/test_lock_freeze.py:55 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'run' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id 721f46660d39)
tests/test_lock_freeze.py:166 basedpyright reportArgumentType: Argument of type "dict[str, str]" cannot be assigned to parameter "files" of type "dict[str, str | None]" in function "_commit" "dict[str, str]" is not assignable to "dict[str, str | None]" Type parameter "_VT@dict" is invariant, but "str" is not the same as "str | None" Consider switching from "dict" to "Mapping" which is covariant in the value type (id 4032680be2f3)
tests/test_lock_freeze.py:24 ruff E402: Module level import not at top of file (id 80e17b50a221)
tests/test_lock_freeze.py:55 ruff S603: `subprocess` call: check for execution of untrusted input (id de363331165d)
tests/test_lock_freeze.py:108 ruff S101: Use of `assert` detected (id 29dfda994691)
tests/test_lock_freeze.py:117 ruff S101: Use of `assert` detected (id ba1a76106c08)
tests/test_lock_freeze.py:118 ruff S101: Use of `assert` detected (id 11c764df83fb)
tests/test_lock_freeze.py:133 ruff S101: Use of `assert` detected
tests/test_lock_freeze.py:137 ruff S101: Use of `assert` detected
tests/test_lock_freeze.py:140 ruff S101: Use of `assert` detected (id 562dd2bf5e61)
tests/test_lock_freeze.py:143 ruff S101: Use of `assert` detected
tests/test_lock_freeze.py:147 ruff S101: Use of `assert` detected
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 121-lock-freeze-judges-the-locked-tests

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, each shown by a test that fails on main before the fix.

## Files
- plugins/lock/rudnik_lock/freeze.py
- tests/test_lock_freeze.py
