# Every walk passes with every plug-in installed

## What
20 Nov 2026, measured on main e29b6de in a venv holding the core and all eight plug-ins in `plugins/` (`uv pip install -e .` plus
`-e plugins/<each>`): `pytest --ignore=tests/real` fails eight walks that pass in a venv holding the core alone. Each walk fakes the
plug-ins it means in a site folder of its own. The plug-ins installed in the venv answer too: the board tick has no card, the analysers
judge adds notes, the workers runner takes the gate, the lock holds a spec. The eight:
- tests/test_alerts_stop.py::test_a_stop_reaches_the_phone_once_and_a_wait_never
- tests/test_gate.py::test_the_gate_judges_the_branch_merged_with_main_as_it_is_now
- tests/test_gate.py::test_the_gate_installs_anew_with_the_network_and_checks_without
- tests/test_plugins.py::test_a_plug_in_package_adds_a_verb_and_a_tick_with_no_change_to_the_core
- tests/test_review.py::test_the_review_goes_to_another_family_and_only_defects_block
- tests/test_loop.py::test_a_spec_waits_for_what_it_depends_on_for_a_file_it_shares_and_for_a_second_family
- tests/test_plan_tick.py::test_one_line_in_the_plan_is_cut_built_landed_and_ticked_by_the_loop_alone
- tests/test_plan_tick.py::test_a_cut_whose_start_died_before_its_pid_is_found_and_never_doubled
(tests/test_rehearse.py's walk failed on that box with and without the plug-ins; it is not one of these.)

The core reads entry points in four places: `cli.plugins`, `cli.plugin_verbs`, `gate._judge` (runners) and `review._judge` (judges).
After this, all four read through one helper in rudnik/cli.py. The helper skips an entry point whose distribution's folder
(`entry.dist.locate_file("")`, resolved) is one of the folders named in `RUDNIK_PLUGINS_SKIP` (os.pathsep-separated; unset or
empty skips nothing). tests/conftest.py sets `RUDNIK_PLUGINS_SKIP` for the whole run, as it sets `RUDNIK_NO_ALERTS`. Its value is the
running interpreter's `sysconfig` purelib and platlib, so a plug-in installed in the venv is never asked, and a walk's own site folder
still is. A user never sets it, and the README does not name it.

The walks build their environment with `kit.home(tmp)`, which drops every `RUDNIK_*` variable it inherits; several walks then
delete every `RUDNIK_*` name from `os.environ` and set kit.home's environment in its place. So `kit.home` in tests/kit.py carries
`RUDNIK_PLUGINS_SKIP` over from `os.environ` when it is set (one line beside its `RUDNIK_NO_ALERTS`), and the skip reaches every walk,
in process and in each subprocess it starts.

## Acceptance
- [x] Test first: a new walk `test_a_plug_in_in_a_skipped_folder_is_never_asked` in `tests/test_plugins_skipped.py`. Two site folders
  A and B, each on PYTHONPATH with a dist-info declaring a `rudnik.verbs` verb (`hello-a`, `hello-b`) and a `rudnik.ticks` tick.
  With `RUDNIK_PLUGINS_SKIP` naming A, `rudnik` run as a subprocess lists `hello-b` and not `hello-a`, `rudnik hello-a` exits non-zero
  as an unknown verb, and `cli.plugins(cli.PLUGIN_TICKS)` in process holds B's tick and not A's. With it empty, both are listed.
  The walk also asserts that the conftest's value in `os.environ` names this interpreter's `sysconfig` purelib, and that
  `kit.home(tmp)` holds that same value. On the code as it is, `hello-a` is listed.
- [x] `rg -n 'entry_points\(' rudnik` prints only the helper's one line in rudnik/cli.py.
- [x] In a venv with the core and every plug-in in `plugins/` installed, the eight walks above pass, as do tests/test_plugins.py,
  tests/test_no_alerts_env.py and tests/test_module_budget.py.

## Files
- rudnik/cli.py
- rudnik/gate.py
- rudnik/review.py
- tests/conftest.py
- tests/kit.py
- tests/test_plugins_skipped.py

## Depends on
- 194-a-release-is-a-tag-ci-proved-and-update-has-something-to-follow

## Size
~14 lines in rudnik/cli.py, ~2 each in gate.py and review.py (rudnik/ stays inside test_module_budget's bound), ~5 in the conftest,
~2 in tests/kit.py, ~60 in the walk

## Out of scope
Installing the plug-ins in the gate container or in CI (154's workflow installs the dev group alone), and tests/test_rehearse.py.
