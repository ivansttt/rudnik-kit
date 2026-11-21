# Podman end uses zero stop grace

## Size: ~80 lines, cleanup argv, the check recipe and two gate walks

## What
rewritten 14 Nov 2026 after 3 builds, because the gate cannot run tests/real. Mended 15 Nov 2026: a refused real unit makes `just check` exit 1. The installed kit reads the refusal line only when the run exits 1 (steps.py, the `rc == 1 and tests.refused(...)` branch). On exit 0 it calls unproven() with every named unit and fails the gate for the dropped real unit.

Split from 74-end-removes-a-podman-container-at-once after 3 builds. Its archive tag is not in this repository, so build this from main. The change is small and fully described here.

Main's `sandbox._end` (rudnik/sandbox.py) calls `rm --force <name>` on every runtime. Podman's `rm` waits its default 10 seconds of stop grace before it kills. So a stalled container uses up all 10 seconds of END_SECONDS before the disappearance check gets a turn. In `sandbox._end`, call `rm --force --time 0 <name>` when the runtime is podman, and keep `rm --force <name>` for docker. Docker's `rm` has no `--time` flag, so never pass it to docker.

Leave `_end`'s loop as it is:
- the same single deadline for every query and wait;
- the same exact-name disappearance check through `_listed`;
- the same `Cannot` naming the container when it is still listed at the deadline (the message from `_left`).

`_end_all` and `end` reach the new argv through `_end` and need no change of their own.

Increase no timeout, grace, recipe bound or test allowance. Add no sleeps or retries. Keep END_SECONDS at 10 seconds and END_POLL_SECONDS as it is on main. Leave tests/real/, the picker and the image contents unchanged.

**This spec owns the runner rule.** It supersedes spec 040's named-real-unit exception and withdrawn spec 72's instruction to preserve it. `just check` never runs tests/real, named or not. Filter paths under `tests/real` out of the effective `RUDNIK_ONLY` or `FLEET_ONLY` selection. That includes the directory itself, trailing slashes and pytest node selectors. Keep the existing variable precedence and the order of ordinary units.

When the selection names any real unit, print exactly two lines, however many real units it names:
- one line in the fleet's own words naming every omitted unit, space-separated, in the order given: `FLEET_ONLY names no shard this tree can run: <units>` (the kit's tests.REFUSED);
- one line saying `just real` runs them.

Then exit with status 1 once the ordinary units have run, whether they passed or failed. This is how the kit is built: on an exit of 1 it drops the refused units, counts them not run (not dropped), and reruns only the remaining units that did not pass. If those all passed, the gate is green; if one failed, it is red. Do not write a passed record for a real unit, and do not exit 0 while a real unit is refused.

When the selection names no real unit, print neither line and keep the exit status as it is on main. Keep `--ignore=tests/real` for named selections too, so naming `tests` cannot collect real tests. If an explicit selection contains only real units, print the two lines and exit 1 without invoking pytest or falling back to the whole suite. With no selection, run the ordinary suite as before. Ordinary named units keep the gate bound unchanged. Update the justfile comments and its existing recipe walk to match. The comment must say why a refusal exits 1: the kit honours the refusal line only on a run that exits 1.

`just real` stays the only runner for the real suite, with FLEET_UNIT_SECONDS=1800, a real runtime and the network; a missing runtime still fails. Spec 73 updates the real suite's embedded recipe expectations after this lands. Neither spec locks a test under tests/real. Owner-run real walks remain release evidence after landing, not prerequisites for this containerless build. Do not skip, fake or weaken a real walk, and do not move cleanup code to dodge the picker.

## Acceptance
- [ ] Test first: add one functional walk, `tests/test_sandbox_edges.py::test_end_removes_the_container_with_no_stop_grace`, through `sandbox.end`.
  - It uses the existing `state` fixture. It replaces the fixture's fake runtime on PATH with a script that appends every argv to a log file, exits 0 for `rm`, and for `ps` prints no container names and exits 0.
  - With `machine.runtime = "podman"`, assert that the logged removal argv is exactly `rm --force --time 0 <name>`.
  - Then write `machine.runtime = "docker"` (through `conf.write_found`, as the fixture does) and put only a fake `docker` on PATH (remove the fake podman). Assert that the logged removal argv is exactly `rm --force <name>`, with no `--time`.
  - Both `sandbox.end` calls return normally after the disappearance check. Time each with `time.monotonic()` and assert it returns in under 2 seconds, well before the ten-second stop grace; the stand-ins do not sleep.
  - This walk fails on main before the fix.
- [ ] Second lock: extend `tests/test_real_recipes.py::test_just_real_runs_the_real_suite_and_check_leaves_it_out`. Use a recording `python3` stand-in on PATH and capture the recipe's output. Prove each of these:
  - Default check excludes tests/real, prints neither omission line and exits 0.
  - A selection of ordinary units only prints neither line and exits 0.
  - A real-only selection naming two real units invokes no pytest and exits 1. It prints exactly one `FLEET_ONLY names no shard this tree can run:` line, naming both units in order, and exactly one `just real` line.
  - A mixed selection runs only the ordinary units, in order and with `--ignore=tests/real`. It prints the same two lines once and exits 1 even though the stand-in pytest exits 0.
  - Naming `tests` keeps that ignore.
  - Cover both naming variables, their precedence, directory paths and node selectors.
  - Check keeps its unset/default 60-second bound; `just real` still invokes tests/real with 1800.
  - Adapt the helper so it takes the expected exit status and allows zero pytest invocations for real-only selections.
  - Keep the collection-only proof of the two real walks; collection is not execution. This walk needs no runtime or network.
- [ ] Affected suites `tests/test_sandbox.py`, `tests/test_sandbox_edges.py` and `tests/test_real_recipes.py` are green. Keep the existing hanging-runtime failure walk unchanged: `Cannot` names `rudnik-gate-hung` and elapsed time stays below END_BOUND_SECONDS. SHORT_END_SECONDS, END_BOUND_SECONDS and production END_SECONDS remain unchanged. These two locks are the only locked tests; no real-suite run is required to land this spec.

## Files
- rudnik/sandbox.py
- tests/test_sandbox_edges.py
- justfile
- tests/test_real_recipes.py

## Depends on
- 46-a-container-ends-with-what-started-it

## Out of scope
- Any file under tests/real/, the picker, image contents, and any timeout or bound.
- Skipping, faking or weakening a real walk so that a containerless gate goes green.
