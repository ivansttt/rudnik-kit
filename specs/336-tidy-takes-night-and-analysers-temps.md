# the daily tidy takes the night's and the analysers' temporary trees a day untouched

## What
Spec 328's `_temps` in `rudnik/ticks/tidy.py` takes a feature's and the plan's temporary trees, none a running child may
use. Two trees of the kit's plug-ins a killed run leaves under the state folder are still never taken: the night plug-in's
`revert-*` clone under `<state>/<project>/night/` (`rudnik_night` `_attempt`), and the analysers plug-in's unpacking
`.rudnik-*` under `<state>/analysers-tools/*/`.

After this spec `_temps` also finds these, with the same rule spec 328 keeps: an entry whose own lstat is a folder (no
link, no file) with an mtime more than `DAY` old goes with gate.py's `_remove`; one gone in between or that cannot be
removed (an `OSError`) stays; no `ps` listing (`children.Cannot`) takes none of them. A tree whose maker may still run
stays, so a long check is never raced:
- `night/revert-*` of the project goes only when no process `ps` lists, not a zombie, has a command line holding
  ` night run <project> ` (the child `rudnik_night.start` runs);
- `analysers-tools/*/.rudnik-*` goes only when no feature of any project of this state (`project.projects()`) has a live
  step child (`children._live`), and no process `ps` lists, not a zombie, runs rudnik's `night run` or `push` verb: each
  may run the analysers' judge. Both trees sit under this state's own folder, so only this state's runs make them.

## Acceptance
- [x] A new functional test in tests/test_tidy_plugin_temps.py: with two-day-old `night/revert-x1` and
  `analysers-tools/tool/.rudnik-x2`, a regular file `night/revert-file` two days old, and a fresh `night/revert-x4`, first
  with a feature whose step child is the test's own process (its pid and `ps` start time): after `tidy.tick("demo")` all
  stay but `revert-x1` (no night child runs); with that child gone and the tidy's stamp removed, a second tick takes
  `.rudnik-x2`, and the file and `revert-x4` stay. It fails at the base.
- [x] tests/test_tidy_temps.py, tests/test_tidy_links.py, tests/test_loop.py and tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Files
- rudnik/ticks/tidy.py
- tests/test_tidy_plugin_temps.py
- tests/grants/<this spec>.txt

## Depends on
- 328-the-daily-tidy-takes-the-kits-temporary-trees-a-day-untouched

## Out of scope
- Reporting what the tidy cannot remove (spec 329); temporary folders with no name of the kit's.
- The analysers' `rudnik-analysers-*` scratch in `tempfile.gettempdir()` (`rudnik_analysers` `judge`): that folder is
  shared by every `RUDNIK_STATE` on the box, and one state's tidy cannot see another state's live children, so it is never
  taken here; it goes when its judge gives it a state-scoped home, a spec of its own.
