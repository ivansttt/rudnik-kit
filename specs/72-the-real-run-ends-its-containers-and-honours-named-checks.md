# The real run ends its containers and honours named checks

## Size: ~40 lines, one fix in `_end` and one new gate walk

## What
On 14 Nov 2026, `just real` on main `ee1a581` failed both real walks. It ran on a test box with podman, the network and a fresh HOME. Section 1 of `docs/ready.md` requires this run to pass before anyone is asked to test. This spec fixes the cause the gate can judge. It does not relax the ready bar.

The build box and the gate box have no container runtime: neither has podman or docker. The gate runs every test file a spec names exactly as named. The real suite needs a runtime and its own 1800-second bound, so this spec names no file under `tests/real/`. The split-off spec `73-the-real-walks-keep-the-named-check-rule` depends on this one and corrects the real suite's stale assertion.

1. **End the container without waiting out its stop grace.** The demo landed. The first real walk failed later, at the five-second `stall` call. `call._run` ends the runtime client's process group, and then `sandbox.wrapper` calls `_end_all`. That reaches `sandbox._end`, which runs `podman rm --force <name>` with no explicit stop time. The same ten-second deadline also covers the exact-name disappearance query that follows. The removal command used up the whole deadline, and `_end` raised `Cannot`. Killing the client does not stop the container, because the stall script is an endless shell loop inside it. podman's `rm --force` stops a running container with its default ten-second grace first, and that grace alone fills `END_SECONDS`.
   - For podman, pass `rm --force --time 0 <name>`, its supported immediate termination.
   - docker's `rm --force` already kills at once, so docker keeps `rm --force <name>`. Never pass a podman-only option to docker.
   - Make the change in `_end`, the shared cleanup path. Normal exits, timed-out calls, explicit stops and dead-owner sweeps then all keep the same guarantee.
   - Keep killing and waiting for the client before the container is removed. Keep checking afterwards that the exact name is gone.
   - A container that cannot be removed still reports failure. Neither a removal attempt nor a killed client counts as cleanup on its own.
   - Do not raise `END_SECONDS` (10), any subprocess timeout, call grace, recipe bound or test allowance. Do not add sleeps or retries that stretch them.

2. **The named-check rule stays as it is on main.** The current justfile is correct: when FLEET_ONLY or RUDNIK_ONLY names units, `check` runs them as named, with no `--ignore`, at the conftest's 60-second bound. With no unit named, `check` passes `--ignore=tests/real`. `just real` runs `tests/real` at 1800. The existing walk `tests/test_real_recipes.py::test_just_real_runs_the_real_suite_and_check_leaves_it_out` proves this on main. Main already meets this bar, so it stays a hard bar here: do not change the justfile, and keep that walk green and unchanged. Main meets it already, so it cannot be this spec's lock.

## Acceptance
- [ ] The lock, run by the gate: add one new walk, `tests/test_sandbox_edges.py::test_end_removes_the_container_with_no_stop_grace`, through `sandbox.end`. It uses the file's `state` fixture and a fake runtime on PATH that appends the argv of every call it receives to a log, exits 0 on `rm`, and lists nothing on `ps`. With `machine.runtime = "podman"` and a fake `podman`, the walk asserts that the recorded removal is exactly `rm --force --time 0 <name>` and that `end` returns. With `machine.runtime = "docker"` and only a fake `docker` on PATH, it asserts that the removal is exactly `rm --force <name>`, with no `--time`. The walk fails on main, which passes no `--time`.
- [ ] The existing walk `test_end_gives_up_at_its_deadline_when_the_runtime_hangs` stays green and unchanged: a hanging runtime still raises `Cannot` naming the container, inside its existing bound. No bound is raised.
- [ ] `just check` is green for the affected suites: `tests/test_sandbox.py`, `tests/test_sandbox_edges.py` and `tests/test_real_recipes.py`. Keep the bounded cleanup failure, the docker behaviour and the named-check recipe contract that those suites cover.
- [ ] **you:** `just real` on a box with podman and the network, with a fresh HOME. You are shown the command, revision, runtime and result. Did the demo walk pass, with no container outliving its call? Split-off spec 73 fixes the dependency walk's stale recipe assertion. A missing runtime or network is not a pass.

## Files
- rudnik/sandbox.py
- tests/test_sandbox_edges.py

## Depends on
- 040-the-real-path-is-proven-in-real-containers
- 46-a-container-ends-with-what-started-it

## Out of scope
- Any file under `tests/real/`: the split-off spec 73 owns those changes.
- The justfile and `tests/test_real_recipes.py`: main already meets their contract.
- Changing the named-unit rule, the ready bar, the stall fixture so it stops sooner, image contents, dependencies, or any timeout, to hide the failure.
- Rehearsals, inviting testers, publishing, or treating a mocked run as real evidence.
