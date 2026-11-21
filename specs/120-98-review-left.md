# 98-the-lock-plug-in-writes-a-specs-tests-first's review, after it landed

## What
98-the-lock-plug-in-writes-a-specs-tests-first landed on its last build with a green gate. Its review still named two defects (owner, 13 Nov 2026: "ship any feature in max 3 builds"; a defect that is left becomes its own spec). This spec fixes one of them and answers the other as wrong.

1. Fix: a `global` declaration that binds nothing is counted as a binding (review id eacf96e2c006, plugins/lock/rudnik_lock/__init__.py:309).
   `_tests_in` counts every name in every `global` statement as one more module binding. So `def test_one():\n    global test_one\n    assert False\n` is refused as "the name is bound more than once", but the declaration assigns nothing.
   The flaw is counting a declaration as a binding, so fix every case of it. A name declared `global` in a scope counts as a module binding only when that same scope binds the name, and it counts once for each binding there. A scope here is a def body or a class body. Read the scope by the rules `_module_bindings` already uses: what a nested def, lambda, class or comprehension binds inside itself stays inside it. Bindings include assignment, augmented or annotated assignment with a value, `del`, def, class, import, a for or with target, an except name, a match capture and `:=`.
   - A `global test_one` with no binding of `test_one` in its own scope adds nothing, and the test is proved and locked as usual.
   - `global test_one` followed by `test_one = ...` (or a def, import or `del` of it) in the same scope is still refused as bound more than once.
   - A `global` in an outer def does not count a binding made by a def nested inside it, and the reverse is also true.
2. Answer as wrong (review id 0429e461689a, :320, the star-import refusal). Do not change the code. The lock reads tests and never runs them. A star import's names cannot be read without importing the module, and some modules have no source to read (`math`). So a star import could bring in a `test_*` name or rebind one that pytest would collect unproved, beyond the two-test limit. The writer's prompt already says "import no name with `*`", and each refusal sends the reason back to the writer, so the writer can fix it on the next attempt. Put a line in the commit message: `NOTE-WRONG: 0429e461689a: a star import's names cannot be read without running the module; the writer's prompt forbids it and each refusal names the fix`.

The analysers' notes (ruff TRY003/S603/S607/SLF001/INP001/E402/S101/PT018/PLR2004, semgrep assert narrowing, jscpd duplication between tests/test_board.py and tests/test_lock.py) carry no red. Leave them alone unless the line you edit carries one. Answer any note you find wrong in the commit message with `NOTE-WRONG: <its id>: <why>` (spec 1253).

## Depends on
- 98-the-lock-plug-in-writes-a-specs-tests-first

## Size
~40 lines

## Acceptance
- [x] A test function that declares its own name `global` and binds it nowhere is proved red and locked. The locked walk in tests/test_lock.py shows this: one writer answer holds such a test and it is locked. This step of the walk fails on main before the fix.
- [x] A `global` name that its declaring def or class body does bind is still counted. The same walk shows this: a writer answer whose file holds a function that declares `global test_x` and assigns it is refused as bound more than once.
- [x] A star import is still refused, and the commit message carries the NOTE-WRONG line for 0429e461689a.
- [x] tests/test_lock.py passes. It stays one walk, with no new test function.

## Files
- plugins/lock/rudnik_lock/__init__.py
- tests/test_lock.py
