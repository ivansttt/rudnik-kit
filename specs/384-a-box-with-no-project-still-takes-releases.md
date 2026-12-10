# 384 — a box with no project still takes releases

## What
`rudnik run` ticks each project and each tick runs every plug-in's tick (rudnik/verbs/run.py:15, rudnik/loop.py:359). A box
installed with the service but with no project yet (`project.projects()` empty, rudnik/project.py:38) therefore runs no plug-in
tick at all: `plugins/update`'s hourly pass never starts, and the box stays on the release it was installed with until somebody
runs `rudnik add`. Found on an install rehearsal, 2 Dec 2026: a fresh box with no project never asked for the next release.

After this change, when no project exists, `run.main` calls `idle()` on every `rudnik.ticks` plug-in that has one
(`cli.plugins(cli.PLUGIN_TICKS)`, each under the same one-line fault guard as the project loop). `rudnik_update` gets
`def idle() -> None`, which does what `tick` does (`tick` ignores its project argument, plugins/update/rudnik_update/__init__.py:95).
No other plug-in gets an `idle`: night, alerts and board are per project.

## Acceptance
- [x] Test first: extend `tests/test_update_switch.py::test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one`
  with a first leg: with no project under the state folder, `rudnik run --once` starts the update pass (the pass stamp
  `<state>/update/stamp` exists afterwards). It fails at the base.
- [x] tests/test_update*.py, tests/test_loop*.py and tests/test_module_budget.py pass; `ruff check` and `ruff format --check`
  are clean.

## Inputs
- what: a box with the service running and no project
- from: rudnik/verbs/run.py `main`

## Files
- rudnik/verbs/run.py
- plugins/update/rudnik_update/__init__.py
- tests/test_update_switch.py
- tests/grants/384-a-box-with-no-project-still-takes-releases.txt

## Depends on
-

## Size
+8 lines under rudnik/ (rudnik/verbs/run.py), +4 in plugins/update. Grant: `rudnik +8 a box with no project runs the idle ticks`.

## Out of scope
- The night check and alerts without a project: both need one.
- Adding a project during install: `./install.sh --yes --join <git url>` already does it.
