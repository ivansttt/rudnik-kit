# End removes a podman container at once, with no stop grace

## What
Split from 72-the-real-run-ends-its-containers-and-honours-named-checks, which stopped because the project session decided: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/72-the-real-run-ends-its-containers-and-honours-named-checks on GitHub: reuse what holds.

On 14 Nov 2026, `just real` on main ee1a581 (a test box, podman, the network, a fresh HOME) failed at the five-second `stall` call. `call._run` ends the client's process group, and `sandbox.wrapper` then calls `_end_all`, which reaches `sandbox._end`. `_end` runs `podman rm --force <name>` with no stop time. podman then waits out its default ten-second stop grace before it kills the stall script's endless loop, and that grace alone fills END_SECONDS (10). `_end` then raises `Cannot`.

The fix: in `_end`, the shared cleanup path, pass `rm --force --time 0 <name>` when the runtime is podman. docker's `rm --force` already kills at once, so docker keeps `rm --force <name>`. Never pass a podman-only option to docker. Keep killing and waiting for the client before the removal. Keep the exact-name disappearance check afterwards, inside the same deadline. A container that cannot be removed still raises `Cannot` naming it. Do not raise END_SECONDS or any subprocess timeout, call grace, recipe bound or test allowance, and add no sleeps or retries. This spec touches no file under tests/real/ (spec 73 owns those), the justfile or tests/test_real_recipes.py. The lock is the one new walk below. It fails on main, which passes no `--time`.

**This spec waits for an input not on main: a gate box with podman or docker and the network.** The change to `rudnik/sandbox.py` reaches `tests/real/test_real.py`, which imports `sandbox`. The gate's picker adds that unit, and the owner's rule of 14 Nov 2026 (spec 040) is that the picker may add tests but never drop one. That unit runs as named, with no `--ignore`. On a box with no runtime it fails by design, and today's containerless gate has none. So until a gate box has a runtime and the network, this spec waits. It is not built against a gate that cannot run it, and it is never mended by skipping, faking or weakening the real walk, or by ignoring it in the justfile.

## Acceptance
- [ ] The lock, run by the gate: add one new walk, `tests/test_sandbox_edges.py::test_end_removes_the_container_with_no_stop_grace`, through `sandbox.end`. It uses the file's `state` fixture and a fake runtime on PATH. The fake appends the argv of every call it receives to a log, exits 0 on `rm` and lists nothing on `ps`. With `machine.runtime = "podman"` and a fake `podman`, the walk asserts that the recorded removal is exactly `rm --force --time 0 <name>` and that `end` returns. With `machine.runtime = "docker"` and only a fake `docker` on PATH, it asserts that the removal is exactly `rm --force <name>`, with no `--time`. The walk fails on main, which passes no `--time`.
- [ ] The existing walk `tests/test_sandbox_edges.py::test_end_gives_up_at_its_deadline_when_the_runtime_hangs` stays green and unchanged. A hanging runtime still raises `Cannot` naming the container, inside its existing bound. No bound or timeout is raised.
- [ ] `just check` is green on the gate box with a runtime and the network for the units the gate runs: `tests/test_sandbox.py`, `tests/test_sandbox_edges.py`, `tests/test_real_recipes.py` and the unit the picker adds, `tests/real/test_real.py::test_the_demo_lands_in_the_default_image_and_no_container_outlives_its_call`, which passes unchanged with this fix. The justfile stays unchanged and no file under tests/real/ is touched.
- [ ] **you:** `just real` on a box with podman and the network, with a fresh HOME. You are shown the command, revision, runtime and result. Did the demo walk pass, with no container outliving its call? Spec 73 fixes the dependency walk's stale recipe assertion. A missing runtime or network is not a pass.

## Files
- rudnik/sandbox.py
- tests/test_sandbox_edges.py

## Out of scope
- Any file under tests/real/, the justfile's named-unit rule or `--ignore`, the picker, image contents, and any timeout or bound.
- Skipping, faking or weakening a real walk so that a containerless gate goes green.
