# The machine is detected and sets the limits

## Size: ~160 lines

## What
After this, `rudnik machine` prints what the box is and how much work the kit will put on it. Nobody
writes an inventory. Why derive the limits: a stranger does not know that a gate sharing its cores
with four builders runs out of its clock, and should not have to learn it.

`detect.machine(root="/")` returns a table. It reads files under `root`, so a test can hand it a tree, and
finds its tools on `PATH`:
- `os` and `version` (`NAME`, `VERSION_ID`) from `etc/os-release`; `kernel` from `proc/version`; `wsl`
  true when that file names Microsoft (any case); `arch` from the platform; `box`, the host name's first part.
- `cores`: the process's CPU affinity, cut to the cgroup's share in `sys/fs/cgroup/cpu.max`
  (quota over period, rounded down), 1 at least. A quota of `max` leaves it uncut.
- `ram_gb`: `MemTotal` of `proc/meminfo`, cut to the cgroup's `sys/fs/cgroup/memory.max`, in GiB
  (2**30 bytes) rounded down. A `memory.max` of `max` leaves it uncut.
- `disk_free_gb`: free GiB, rounded down, where `conf.state_dir()` lives.
- `gpu`: the first line of `nvidia-smi --query-gpu=name,memory.total --format=csv,noheader`, stripped,
  when it answers in 5 s; else `render` when `dev/dri/renderD*` exists under `root`; else `none`.
- `runtime`: `podman` when `podman info` answers in 10 s, else `docker` when `docker info` does, else `none`.

A tool answers when it is on `PATH`, exits 0 inside its time and prints something. A tool that is missing,
fails, hangs past its time or prints nothing is the same as no tool: never an exception. A file that is
missing or unreadable is the same: `unknown` for a text field, `false` for `wsl`, no cut for a cgroup file,
0 for `ram_gb` when `meminfo` is gone. Every number in the table is an `int`.

`detect.limits(machine, build_seats=1)` is a pure function. It returns
`{"slots": int, "gate": {"mem_gb", "cpus", "minutes"}, "build": {"mem_gb", "cpus", "minutes"}}`, all
ints, the shape `found.toml`'s `[limits]` keeps (spec 004). With `C` cores and `M` GB:
- `slots = max(1, min(C // 4, (M - 4) // 8, 2 * build_seats))`
- `gate.mem_gb = clamp(M // 4, 2, 16)`; `gate.cpus = max(1, C // 2)`; `gate.minutes = 60`
- `build.mem_gb = clamp((M - 2 - gate.mem_gb) // slots, 2, 8)`; `build.cpus = min(4, C)`;
  `build.minutes = 30`

`rudnik machine` is `rudnik/verbs/machine.py`, a module with `main(args: list[str]) -> int` as
`rudnik/verbs/version.py` is. It prints `conf.dump({"machine": machine(), "limits": limits(machine())})` (one
detection, `build_seats` 1: the seats come in 006) and returns 0. It writes no file: not `found.toml`, not
anything under the config or state folder. Any argument is refused with `cli.Refused` (exit 2), as `rudnik version` does.

The gate's rule 4 counts a source file as tested only when its load record names it, and eight builds went
red on `rudnik/verbs/machine.py` alone: a verb reached only through `cli.main`'s dynamic import was not
recorded. So `tests/test_detect.py` imports the verb at its top, `from rudnik.verbs import machine as
machine_verb`, the way `tests/test_add_edges.py` imports `add`, and calls `machine_verb.main` directly too.

## Acceptance
- [ ] `test_a_machine_is_read_from_its_files_and_its_tools`: on a tree with an `os-release`, a
  `proc/version` that names Microsoft, a `meminfo` of 16 GB, a `cpu.max` of two CPUs and a
  `memory.max` of 8 GB, with `RUDNIK_STATE` under the test's folder, and with `PATH` holding only a folder
  the test writes: a fake `nvidia-smi` that prints one GPU line and a fake `podman` that exits 0:
  `machine(root)` gives that system and version, `wsl` true, `cores` at most 2, `ram_gb` 8, the
  GPU's line, `podman`, and an int `disk_free_gb`; with the fakes removed from that folder, `gpu` is
  `none` and `runtime` is `none`; with a fake `nvidia-smi` that exits 1 and a `dev/dri/renderD128` in the
  tree, `gpu` is `render`; on an empty tree, `machine` returns without raising and `wsl` is false.
- [ ] `test_limits_follow_the_machines_of_the_design_table`: `limits` gives slots, gate memory,
  gate cores, build memory and build cores of (1, 2, 2, 4, 4) for 4 cores and 8 GB; (4, 16, 8, 8, 4)
  for 16 and 64 with two build seats; (8, 16, 16, 8, 4) for 32 and 128 with four; and slots 2 for 32
  and 128 with one build seat.
- [ ] `test_rudnik_machine_prints_its_tables_and_writes_no_file`: under the kit's home, `cli.main(["machine"])`
  exits 0, its stdout reads through `tomllib` into a `[machine]` holding every key above and a `[limits]`
  equal to `limits` of that `[machine]`; no file exists under the config or state folder afterwards;
  `cli.main(["machine", "x"])` exits 2.
- [ ] `test_the_machine_verb_is_loaded_by_its_test`: `tests/test_detect.py` holds
  `from rudnik.verbs import machine as machine_verb` at module level; `machine_verb.main([])` returns 0 and
  prints TOML with `[machine]` and `[limits]`; `machine_verb.main(["x"])` raises `cli.Refused`.
- [ ] `just check` is green, with no `files no test loads` line for `rudnik/verbs/machine.py`.

## Files
- rudnik/detect.py
- rudnik/verbs/machine.py
- tests/test_detect.py

## Depends on
- 004-configuration-is-what-was-found-and-what-you-set
