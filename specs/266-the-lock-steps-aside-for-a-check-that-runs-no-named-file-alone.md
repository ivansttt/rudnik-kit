# The lock steps aside for a check that runs no named test file alone

## What
23 Nov 2026, on a fresh Arch VM: `./install.sh --yes --join <url>` installed every plug-in, the lock among them, and joined a
project of `rudnik demo`'s shape (check `python3 -m unittest discover -s tests -q`). Its spec 001, whose `## Files` names the
existing `tests/test_words.py`, never built: the lock refused it three times with `tests/test_words.py: the check does not run
this path alone` and held it (`rudnik status`: `ready, held by rudnik-lock: lock refused three times ...; rudnik lock
words/001-words-top --again`). `--again` only repeats it. Cause: plugins/lock/rudnik_lock `_written` proves the path by `_probe`,
which replaces the file with the pytest function `PROBE`; a unittest check collects no top-level function and ignores
`RUDNIK_ONLY`, so it ran 0 tests and Python's unittest exits 5 (`NO TESTS RAN`): red. Every joined box that runs `rudnik demo`,
or holds any unittest project whose spec names an existing test file, stops the same way, with nothing the user can do. A spec
naming a new test file locks only because a writer happens to add a `load_tests`; the lock's "red alone" means nothing for a
check that runs the whole suite whatever `RUDNIK_ONLY` names.

After this spec the lock proves, once for each project's check, whether the check runs a named test file alone: a failing probe
beside the spec's first test path, named alone by `RUDNIK_ONLY`. A check that runs it green runs no named file alone, so the lock
steps aside for that project while its check is that one: no writer is asked, nothing is refused, every spec builds from main as
without the plug-in, and `rudnik lock` says why. A check that runs it red is locked as today. The answer is kept per project with
the check command it was proved for; a changed check is proved again.

In plugins/lock/rudnik_lock/__init__.py (the tested diff, after `just fmt`):
- `from pathlib import Path` becomes `from pathlib import Path, PurePosixPath`.
- After `PROBE = ...`, the constants
  ```
  # A probe that fails, at a path of its own beside the spec's first test path: a check that runs it green runs no file
  # named alone, so a lock would prove nothing, and the lock steps aside for the project while its check is that one.
  FAILING = "def test_rudnik_lock_probe():\n    assert False\n"
  FAILING_NAME = "test_rudnik_lock_probe.py"
  PROBED = "probed"
  ASIDE = "aside"
  STEPS_ASIDE = (
      "the lock steps aside: the check runs no test file that RUDNIK_ONLY names alone"
  )
  ```
- After `class _Refusal`, `class _Aside(Exception)` with the docstring `"""The project's check ran a failing probe it was named
  alone green: no lock can be proved."""`.
- `hold`: `return None if text is None or _aside(name) else _held(name, each, text, _locks(name))`.
- `tick`: its first statement `if _aside(name): return`.
- `main` (the listing): in `for name in project.projects():`, first `if _aside(name): print(f"{name}: {STEPS_ASIDE}"); continue`.
- After `_test_paths`, three functions:
  ```
  def _probed(name: str) -> str | None:
      """What the failing probe proved of the project's check as it is now (ASIDE or "runs"); None when not yet proved."""
      path = conf.state_dir() / name / "lock" / PROBED
      if not path.is_file():
          return None
      said, _, check = path.read_text(encoding="utf-8").partition("\n")
      return said if check == str(project.settings(name)["check"]) else None


  def _aside(name: str) -> bool:
      return _probed(name) == ASIDE


  def _prove(name: str, clone: Path, main_commit: str, paths: list[str]) -> None:
      """Once for each check: a failing probe beside the first test path, the check named it alone; green is _Aside."""
      path = (PurePosixPath(paths[0]).parent / FAILING_NAME).as_posix()
      probe = _probe(name, clone, main_commit, path, FAILING)
      said = ASIDE if _green(name, clone, probe, main_commit, path) else "runs"
      _ = _run(name, clone, "checkout", "-q", "--detach", main_commit)
      check = str(project.settings(name)["check"])
      conf.write_atomic(conf.state_dir() / name / "lock" / PROBED, f"{said}\n{check}")
      if said == ASIDE:
          raise _Aside(STEPS_ASIDE)
  ```
- `_lock`: after the `except _Refusal as why:` branch and before `except Exception:`,
  ```
          except _Aside as why:
              _ = _push(name, clone, lease, drop)
              _say(name, f"{why}; {each} builds unlocked, as every spec of it will")
              return
  ```
- `_written`: right after `folder, paths = _folder(name, each), _test_paths(text)`,
  `if _probed(name) is None: _prove(name, clone, main_commit, paths)` (before the writer is asked, so an aside costs no call).
- `_probe` takes `text: str = PROBE` as a fifth parameter and places `text.encode("utf-8")`; its docstring ends `holding a test
  that passes (or text).`

## Acceptance
- [x] Test first: a new walk `test_a_check_that_runs_no_named_file_alone_sets_the_lock_aside_and_the_spec_builds` at the end of
  tests/test_lock.py. New module constants after `REFUSED_GLOBAL`: `PROBE_PATH = "tests/test_rudnik_lock_probe.py"`,
  `STEPS_ASIDE` (the text above), `UNITTEST_CHECK` (a check.sh that appends `${RUDNIK_ONLY-the whole suite}` to the seen file as
  `CHECK` does, then `exec <python> -m unittest discover -s tests -q`, formatted with `seen` and `python` like `CHECK`), and
  `UNITTEST_FILE` (a `unittest.TestCase` with one passing `test_it_runs`). The walk builds a `_Box` holding `justfile`,
  `.rudnik.toml` (`check = "sh check.sh"`), that check.sh, `one.py`, `tests/test_one.py` = `UNITTEST_FILE`, spec `LOCKED` naming
  `one.py` and `tests/test_one.py`, and `specs/ORDER.md` `next 2` / `LOCKED ready`; the writer is `_writer(tmp, "exit 1")`; the
  lock plug-in is installed as in the first walk. It asserts: before a tick `hold(name, LOCKED) == NOT_LOCKED`; after one
  `rudnik run --once` its stderr holds `f"{STEPS_ASIDE}; {LOCKED} builds unlocked"`, the seen file is exactly `[PROBE_PATH]`,
  `asked() == []`, `hold(name, LOCKED) is None`, `start(name, LOCKED) is None`, no `refs/rudnik/lock/LOCKED` and no
  `refs/rudnik/locking/` ref on the remote, and `rudnik lock` prints exactly `f"{name}: {STEPS_ASIDE}"`; after a second
  `rudnik run --once` `box.line(LOCKED)[:2] == [BOX, "building"]` and the seen file is still `[PROBE_PATH]` (the answer is kept).
  On main this walk fails (main's lock refuses with `the writer answered failed`).
- [x] In `test_a_specs_tests_are_written_first_proved_red_and_the_build_starts_from_them` the one assertion
  `seen... == [ONE_TEST, ONE_NODE]` becomes `== [PROBE_PATH, ONE_TEST, ONE_NODE]` under the comment line
  `# Spec 266: first, once for the check, a failing probe beside the test path, named alone, was red.`; no other line of that
  walk changes. (Its check honours `RUDNIK_ONLY`, so the probe is red and every lock goes on as today.)
- [x] `pytest tests/test_lock.py tests/test_lock_freeze.py -x` passes, and `uv run just check` is green (on a trial build of this
  diff on 23 Nov 2026: 458 passed; the new walk and the changed line each failed on main's lock code).
- [ ] **you:** on a joined box (`./install.sh --yes --join <url>` with every plug-in), `rudnik demo`: does its spec build and land
  with `rudnik lock` saying the lock steps aside for the demo?

## Files
- plugins/lock/rudnik_lock/__init__.py
- tests/test_lock.py

## Depends on

## Size
about +50 lines in the plug-in (it is under plugins/, outside the rudnik/ and tools/ budget: no grant), about +65 in tests.

## Out of scope
- Teaching the lock writer unittest (`load_tests`, TestCase classes): the lock stays a pytest-shaped proof where the check runs a
  named file alone.
- `rudnik demo`'s check: the demo stays a stdlib unittest project.
- The workers plug-in's spread, which also names units in `RUDNIK_ONLY`: a check that ignores it runs whole, which is slower but
  not wrong.
- README: the Plug-ins row of the lock may say this in a later README spec.
