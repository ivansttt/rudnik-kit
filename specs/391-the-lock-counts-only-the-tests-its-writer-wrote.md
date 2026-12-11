# 391 — the lock counts only the tests its writer wrote

## What
The lock plug-in's writer adds a spec's tests to the test paths the spec names. When a path is a file main already holds,
`_written` (plugins/lock/rudnik_lock/__init__.py) counts and proves every test function of the file, the ones main holds
too: `nodes = [node for path in copied for node in _tests_in(clone, path)]`. So a spec that names a test file holding two
tests is refused whatever the writer adds (`3 tests; at most two`), and under a check that runs a named test alone a file
holding one passing test is refused for it (`the test passes on the code as it is`). Three refusals hold the spec, and
`rudnik lock <project>/<spec> --again` only repeats them.

Seen on the Ubuntu install rehearsal of 10 Dec 2026 (public 0.4.3, check `python3 -m pytest -q`): the first spec of a new
project named tests/test_calc.py, which held one test. The writer kept it and added two tests, three times of three:
`lock refused three times: 3 tests; at most two`, and the spec was held. After `--again` it was refused a fourth time, then
the writer added one test and the spec locked. A real project's test files hold far more than two tests: there no spec that
names one can ever lock.

After this change the lock counts, and proves red, only the tests its writer wrote: a test whose `def` main's file at that
path holds as it is (the same parsed function) is the project's, not the writer's.

In plugins/lock/rudnik_lock/__init__.py:
- A new function after `_copy`, `_kept(name: str, clone: Path, main_commit: str, path: str) -> set[str]`: the nodes
  (`f"{path}::{fn.name}"`) of the top-level functions of the clone's file at `path` whose `ast.dump` equals the
  `ast.dump` of a top-level function of main's file. Main's file is read as bytes,
  `project.raw(clone, "show", f"{main_commit}:{path}", env=project.env(name))`, and parsed from those bytes with
  `ast.parse`, as `_tests_in` parses the clone's bytes: an encoding cookie or a non-UTF-8 byte reads the same on both
  sides, and no text decoding (no `project.run`, no `errors="replace"`) stands between them. The empty set when git fails
  (main holds no such file) or main's bytes do not parse (SyntaxError, ValueError, RecursionError).
- `_written`: after `nodes = [...]` (unchanged, so every rule on reading the file still covers the whole file), the kept
  nodes of every copied path are taken out of `nodes`. Then as today: none left is `no test was written`, more than
  `MOST_TESTS` left is `<n> tests; at most two` with `<n>` the tests left, and only the tests left are proved red alone.
  The lock commit still holds the whole file.
- `_prompt`: after the rule that begins `Write them at the test paths`, one rule more:
  `A test a file already holds stays as it is and is not counted.`

## Acceptance
- [x] Test first: extend
      `tests/test_lock.py::test_a_specs_tests_are_written_first_proved_red_and_the_build_starts_from_them`. Main's
      `files` hold the path `ONE_TEST` from the start as a new constant `ONE_HELD`: `_tests_file("one", ...)` with two
      functions that pass on main, one asserting `answer() is not None` and the other `isinstance(answer(), int)` (their
      names are strings inside the constant, each beginning with the word test, so this file still defines no test but
      its walks). The writer's answers 1 and 7 write a new constant `ONE_LOCKED`, those same two functions and then
      `ONE_TEST_TEXT`'s function, in place of `ONE_TEST_TEXT`. The walk's asserts stay, but: the lock's file is
      `ONE_LOCKED.strip()`, and `asked()[0]` also holds `A test a file already holds stays as it is and is not counted.`
      The `seen` lines stay `[PROBE_PATH, ONE_TEST, ONE_NODE]`: neither kept function is run alone. It fails at the base
      (the first spec is refused `3 tests; at most two` and `lock is not None` fails).
- [x] `ONE_TEST_TEXT` and the other two walks of tests/test_lock.py are not changed; tests/test_lock*.py and
      tests/test_module_budget.py pass; `ruff check` and `ruff format --check` are clean.

## Inputs
- what: main's file at a test path, as bytes, beside the writer's file at that path
- from: the lock's clone, `git show <main_commit>:<path>` through `project.raw`

## Files
- plugins/lock/rudnik_lock/__init__.py
- tests/test_lock.py

## Depends on
-

## Size
About +20 lines in plugins/lock/rudnik_lock/__init__.py (outside the rudnik/ budget: no grant), about +15 in the test.

## Out of scope
- A kept test whose result changes because the writer changed an import or a helper of the file: the gate's whole check
  still runs it.
- A check that runs the whole suite whatever `RUDNIK_ONLY` names and still fails the failing probe (plain `pytest`): the
  lock does not step aside for it (spec 266), and its "red alone" is the whole suite's red.
- Telling a writer how many tests it added in the refusal line.
