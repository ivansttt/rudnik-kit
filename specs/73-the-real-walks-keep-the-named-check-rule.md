# The real walks keep the named-check rule

## Size: ~40 lines, embedded recipe assertions and one existing gate walk

## What
Mended 15 Nov 2026: the earlier text told the real-only probe to assert success. Spec 77 has landed, and on main a refused real unit makes `just check` exit 1, for a real-only selection and for a mixed one. The kit honours the refusal line only on a run that exits 1. This spec follows that rule and does not change it.

Spec 77 owns the runner rule. `just check` never runs tests/real, named or not. When a selection names real units, it prints exactly two lines: the kit's `FLEET_ONLY names no shard this tree can run: <units>` line, and one line saying `just real` runs them. It runs only the ordinary units, with `--ignore=tests/real`, and then exits 1 whether those passed or failed. A selection of real units alone invokes no pytest and exits 1. Ordinary named units keep their order and the gate bound. `just real` is still the real suite's only runner, at FLEET_UNIT_SECONDS=1800. This replaces spec 040's named-real-unit exception and withdrawn spec 72's instruction to keep it.

Bring the dependency walk's embedded recipe probes (`tests/real/test_real.py`, `test_npm_and_python_dependencies_installed_with_the_network_are_there_for_a_check_without`) and the real suite's docstring and comments into line with that rule:
- For the real-only selection `tests/real/test_real.py`, assert that `just check` exits 1. Assert one refusal line naming that unit, one `just real` line, and that the recording python3 logged no pytest invocation for this run. To tell no pytest invocation apart from an empty selection that runs the whole suite by accident, compare the recorder's log before and after this run and assert nothing was appended.
- For the mixed selection `tests/real/test_real.py tests/test_cli.py`, assert that `just check` exits 1, even though the recording python3 exits 0. Assert the same two lines once each, and exactly one pytest invocation. Its only unit is `tests/test_cli.py`, it carries `--ignore=tests/real`, and its bound is unset or 60.
- The module docstring stops saying check runs real units a selection names. It says that check leaves them out, names them, says `just real` runs them and exits 1.

Keep the dependency installation, network isolation and stale-dependency checks exactly as they are. Keep these demo walk guarantees unchanged: landing, timeout, explicit stop, container disappearance, stopped heartbeat and credential cleanup. No skip, fake runtime or weakened assertion replaces either real walk.

The real walks are this spec's product, not its lock. The gate has no runtime or network. The lock is the existing functional recipe walk outside tests/real, which drives the actual just recipes with a recording python3 on PATH. Spec 77 already extended that walk to cover real-only (no pytest, exit 1), mixed (ordinary units only, with the ignore, exit 1), both lines, both variables and the bounds. Change it only if a case named above is missing. Owner-run `just real` after landing supplies release evidence. This containerless build does not need it.

## Acceptance
- [x] The sole lock, `tests/test_real_recipes.py::test_just_real_runs_the_real_suite_and_check_leaves_it_out`, covers the same real-only and mixed selections the embedded probes use:
  - real-only invokes no pytest and exits 1;
  - mixed invokes only the ordinary unit, with the ignore, and exits 1;
  - each omission prints the refusal line and the `just real` line;
  - the check bound stays unset or the default 60.

  It keeps its `just real` 1800-second recipe check and its collection-only check, and it passes without a runtime or network. Spec 77 already covers these cases on main, so leave the walk as it is unless one is missing.
- [x] Update the embedded recipe assertions, docstring and comments in `tests/real/test_real.py` as described above. Both probes expect exit 1, the real-only probe proves no pytest invocation by an unchanged recorder log, and the mixed probe proves exactly one invocation of `tests/test_cli.py`. Add no real test, and keep both walks' runtime, network, dependency and cleanup guarantees. Neither real walk is a locked test or a gate acceptance command.
- [x] `tests/test_real_recipes.py` is green, and `python3 -m pytest --collect-only -q tests/real` still collects both real walks. **you:** after landing, record the revision, command, runtime and result of `just real`, run with a fresh HOME on a box with podman and the network, before releasing. A missing runtime or network is not a pass.

## Files
- tests/real/test_real.py
- tests/test_real_recipes.py

## Depends on
- 77-podman-end-uses-zero-stop-grace

## Out of scope
- Changing spec 77's runner rule or the check recipe's exit status, the ready bar, `rudnik/sandbox.py`, the stall fixture, image contents, or any timeout or bound.
- Rehearsals, inviting testers, publishing, or treating a mocked run as real evidence.
