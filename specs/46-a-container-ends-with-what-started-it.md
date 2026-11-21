# A container ends with what started it

## Size: ~140 lines

## What
Spec 012 ends a container by its name when the kit process that owns it leaves its `run` or its
`wrapper`. A kit process that gets killed runs no exit of its own. Its container can live on,
writing to the tree and using its credential beside the next attempt. So can a runtime client it
spawned that has not created its container yet. After this, every container and every client
names the process that started it. Before the kit starts another container, it ends whatever a
dead starter left, and it starts nothing when it cannot tell whether a starter is dead.

- The owner is a kit process, written `<pid>-<start>`. `start` is field 22 of `/proc/<pid>/stat`
  (its start time in clock ticks since boot). A pid that another process took over later does
  not count as the owner.
- `sandbox.command` (and so `run` and `wrap`) passes the runtime the two arguments `--label`
  `rudnik.owner=<pid>-<start>` of the process that builds the line. The label is on the
  container, and it is also in the client's own argv.
- An owner is judged in one of three ways:
  - **alive**: `/proc/<pid>/stat` reads, its state is not `Z`, and its start equals `<start>`.
  - **dead**: `/proc/<pid>` does not exist (`FileNotFoundError` or `ProcessLookupError`), or its
    state is `Z`, or its start differs.
  - **unknown**: a label that is not two decimal numbers joined by `-`, or any other failure to
    read or parse the stat (`PermissionError`, another `OSError`, a stat that does not parse).
    Unknown is never taken as dead.
- `sandbox.sweep()` does these steps in order:
  1. **Clients first.** It reads `/proc/*/cmdline`, and a process whose argv holds an element
     `rudnik.owner=<owner>` with a dead owner is a client that owner left. It sends that client
     SIGKILL, then waits until `/proc/<pid>` is gone or in state `Z`, inside 012's `END_SECONDS`.
     A process that vanishes while it is being read is skipped. Any other read failure, or a
     client still running at the deadline, raises `sandbox.Cannot`. Once this step is done, no
     client of a dead owner is left to create a container after the listing.
  2. **Then containers.** It lists every container of the runtime that carries `rudnik.owner`,
     with `--all` so created-but-stopped ones count, and judges every owner before it ends any.
     If one is unknown, it raises `sandbox.Cannot` naming that container and its label, and ends
     nothing. Otherwise it calls `sandbox.end(name)` (spec 012) on each container with a dead
     owner, leaves the rest, and returns the names it ended.
  3. A `ps` that fails or times out raises `Cannot`, the same as 012's queries.
- `sandbox.run` and `sandbox.wrapper` sweep before they start anything, and a `Cannot` from the
  sweep reaches their caller with nothing started. So no container starts beside what a dead
  process left, or while that cannot be ruled out.
- With `sandbox = "none"`, `sweep` reads no `/proc`, runs no runtime and returns `[]`.
- Spec 026 has `loop.end` call `sweep` after it kills a child. That call is 026's to build:
  `rudnik/loop.py` is not on main, and this spec only supplies `sweep`.

## Acceptance
- [x] `test_a_container_whose_owner_is_gone_is_ended_before_the_next_starts`. It runs under the
  kit's home, with a fake `podman` that records its arguments and lists the containers it is
  given:
  - the command that `command` gives, and the one `wrap` gives inside a `wrapper` block, carry
    `--label` `rudnik.owner=<pid>-<start>` with this process's pid and its start from
    `/proc/self/stat`;
  - the fake lists three containers: one owned by a process that has exited, one owned by this
    pid with another start time, and one owned by this process. `run` ran `rm --force` of the
    first two by name before it started its own, and left the third. Entering a `wrapper` does
    the same;
  - `sweep()` with `sandbox = "none"` runs no runtime and returns `[]`.
- [x] `test_a_dead_owners_client_is_killed_before_the_listing`. A real process
  (`sh -c 'sleep 300' x --label rudnik.owner=<this pid>-<another start>`) is running, and a
  second one carries this process's own owner. After `sweep()`, the first is gone, and the fake
  `podman` recorded at its `ps` that the first was no longer running. The second still runs and
  the test ends it.
- [x] `test_an_owner_that_cannot_be_judged_stops_the_start`. The fake lists one container with a
  dead owner and one with the label `rudnik.owner=garbage`. `sweep()` raises `sandbox.Cannot`
  naming the second and ran no `rm`, and `run` raises it too, having started no container. The
  same holds when the label is well formed but reading the owner's stat raises `PermissionError`
  (the test makes the read fail).
- [x] `just check` is green.

## Files
- rudnik/sandbox.py
- tests/test_sandbox_sweep.py

## Depends on
- 012-the-sandbox-is-a-container-that-sees-one-folder
