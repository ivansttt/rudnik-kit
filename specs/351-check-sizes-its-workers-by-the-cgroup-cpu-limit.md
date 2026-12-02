# 351 — check sizes its workers by the cgroup's CPU limit

## What
`just check` runs pytest under xdist with half the cores this process may run on (the justfile's check recipe:
`len(os.sched_getaffinity(0)) // 2`, at least one) unless the gate names `PYTEST_XDIST_AUTO_NUM_WORKERS`. The affinity
set is the host's cores in a container whose CPU is capped by its cgroup (`/sys/fs/cgroup/cpu.max`, cgroup v2), so a
gate container capped at 16 CPUs on a 32-core box starts 16 workers, each with its children and fakes, on 16 CPUs' worth
of time: units ran past the 60 s bound and one board walk failed in a full run while every one passed on its own.

The kit already reads that limit once: rudnik/detect.py `_cores(root)` is the affinity set capped by `cpu.max`'s quota
over its period (whole CPUs, rounded down; `max` or an unreadable file is no cap), at least one, read under a root
folder. After this spec it is public, `detect.cores(root)`, and the check recipe's worker count is
`max(1, detect.cores(root) // 2)`, from one `python3 -c` line (the repo's own `rudnik` package, importable from its root
as `tests/` imports it), with root `${RUDNIK_MACHINE_ROOT:-/}`: an environment variable only the recipe reads, so a walk
gives it a folder holding a stand-in `sys/fs/cgroup/cpu.max`. On a box with no cgroup cap the count is unchanged (half the
affinity set). `PYTEST_XDIST_AUTO_NUM_WORKERS` still wins (`-n auto`), and no xdist still means no `-n`. `detect.machine()`
reads the same function, unchanged.

The change adds 1 line under rudnik/ (the docstring of the now public function), granted by
`tests/grants/351-check-sizes-its-workers-by-the-cgroup-cpu-limit.txt`.

The walk's worker cases name `RUDNIK_MACHINE_ROOT` as a folder of their own, so the box that runs the walk never decides
them: a gate container capped by its own `cpu.max` (4 CPUs on a 32-core box) gives the no-cap cases half the affinity set
all the same. One case names no folder and expects half of `detect.cores` of `/`, the box's own count.

The change is exactly the diff below (tried on rudnik-core b2c8c962 in a box of 32 cores capped at `400000 100000`:
tests/test_real_recipes.py's `test_just_real_runs_the_real_suite_and_check_leaves_it_out` fails at the base, where
`detect.cores` does not exist and the recipe ignores `RUDNIK_MACHINE_ROOT`, and passes with the change; tests/test_real_recipes.py,
tests/test_machine*.py, tests/test_detect*.py, tests/test_module_budget.py, tests/test_privacy*.py and tests/test_spec*.py
pass (73); ruff check and format clean).

## Acceptance
- [x] tests/test_real_recipes.py's `test_just_real_runs_the_real_suite_and_check_leaves_it_out`, grown: `just check`
  under the stub `python3` with `RUDNIK_MACHINE_ROOT` naming a folder with no `sys/fs/cgroup/cpu.max` passes `-n` half the
  affinity set (also under `OMP_NUM_THREADS=1`; `PYTEST_XDIST_AUTO_NUM_WORKERS=3` gives `auto`); with no folder named,
  half of `detect.cores(Path("/"))`, at least one; with that folder's `cpu.max` reading `400000 100000`, the half of the
  fewer of the affinity set and 4; `50000 100000`, `-n 1`; `max 100000`, half the affinity set. It passes in a box whose
  own cgroup caps its CPUs, and fails at the base.
- [x] tests/test_real_recipes.py, tests/test_module_budget.py, tests/test_privacy*.py and tests/test_spec*.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: cgroup v2's `cpu.max` (`<quota> <period>` or `max <period>`) under `RUDNIK_MACHINE_ROOT` or `/`.

## Files
- justfile
- rudnik/detect.py
- tests/test_real_recipes.py
- tests/grants/351-check-sizes-its-workers-by-the-cgroup-cpu-limit.txt

## Depends on
-

## Out of scope
- cgroup v1 (`cpu.cfs_quota_us` / `cpu.cfs_period_us`): detect does not read it for its own limits either; a spec of its
  own grows `detect.cores`, and check follows.
- Rounding a fractional quota up: detect counts whole CPUs (1.5 CPUs is 1), and check halves it anyway.
- A cgroup nested below the root one (`/proc/self/cgroup`'s path): detect reads `/sys/fs/cgroup/cpu.max`, which is the
  container's own in a container.
- The gate's own `PYTEST_XDIST_AUTO_NUM_WORKERS` (the kit's side): unchanged.

## Exactly
```diff
diff --git a/justfile b/justfile
index d86d025..5456795 100644
--- a/justfile
+++ b/justfile
@@ -1,5 +1,6 @@
 # `just check` is the gate: pytest on every unit outside tests/real, or on those RUDNIK_ONLY (or FLEET_ONLY) names, each under
-# tests/conftest.py's FLEET_UNIT_SECONDS (60); its workers are the gate's PYTEST_XDIST_AUTO_NUM_WORKERS, or half the cores.
+# tests/conftest.py's FLEET_UNIT_SECONDS (60); its workers are the gate's PYTEST_XDIST_AUTO_NUM_WORKERS, or half the cores
+# the cgroup's CPU limit leaves (spec 351).
 # A named tests/real unit is refused (spec 77): check names it, says `just real` runs it, and exits 1.
 # `just real` runs tests/real with a real runtime and the network; `just fmt` formats Python files; `just rehearse` tries the
 # README on fresh containers; `just plugins-md` assembles docs/plugins.md.
@@ -23,8 +24,10 @@ check:            # the gate: fast, always green before a branch may land
         if is_real "$unit"; then real+=("$unit"); else run+=("$unit"); fi
     done
     xdist=(); if python3 -c 'import xdist' 2>/dev/null; then
-        # Half the affinity set (taskset narrows it, OMP_NUM_THREADS does not), so each unit's loop and its children get a core.
-        workers=auto; [[ -n ${PYTEST_XDIST_AUTO_NUM_WORKERS:-} ]] || workers=$(python3 -c 'import os; print(max(1, len(os.sched_getaffinity(0)) // 2))')
+        # Half the cores detect counts (spec 351): the affinity set (taskset narrows it, OMP_NUM_THREADS does not) capped by the
+        # cgroup's cpu.max under RUDNIK_MACHINE_ROOT (default /), so each unit's loop and its children get a core.
+        cores='import sys, pathlib; from rudnik import detect; print(max(1, detect.cores(pathlib.Path(sys.argv[1])) // 2))'
+        workers=auto; [[ -n ${PYTEST_XDIST_AUTO_NUM_WORKERS:-} ]] || workers=$(python3 -c "$cores" "${RUDNIK_MACHINE_ROOT:-/}")
         xdist=(-n "$workers")
     fi
     if [[ ${#real[@]} -eq 0 ]]; then exec python3 -m pytest -x -q "${xdist[@]}" --ignore=tests/real "${run[@]}"; fi
diff --git a/rudnik/detect.py b/rudnik/detect.py
index d0bf2f2..ff39171 100644
--- a/rudnik/detect.py
+++ b/rudnik/detect.py
@@ -51,7 +51,8 @@ def _os_release(text: str) -> dict[str, str]:
     return fields
 
 
-def _cores(root: Path) -> int:
+def cores(root: Path) -> int:
+    """The cores this process may run on, capped by the cgroup's cpu.max under root; `just check` halves it (spec 351)."""
     cores = (
         len(os.sched_getaffinity(0))
         if hasattr(os, "sched_getaffinity")
@@ -147,7 +148,7 @@ def machine(root: str = "/") -> Table:
         "wsl": "microsoft" in version.lower(),
         "arch": platform.machine(),
         "box": socket.gethostname().split(".")[0],
-        "cores": _cores(base),
+        "cores": cores(base),
         "ram_gb": _ram_gb(base),
         "disk_free_gb": _disk_free_gb(),
         "gpu": _gpu(base),
diff --git a/tests/grants/351-check-sizes-its-workers-by-the-cgroup-cpu-limit.txt b/tests/grants/351-check-sizes-its-workers-by-the-cgroup-cpu-limit.txt
new file mode 100644
index 0000000..e6cf562
--- /dev/null
+++ b/tests/grants/351-check-sizes-its-workers-by-the-cgroup-cpu-limit.txt
@@ -0,0 +1 @@
+rudnik +1 detect.cores is public: just check sizes its workers by it
diff --git a/tests/test_real_recipes.py b/tests/test_real_recipes.py
index 0e07a02..febc787 100644
--- a/tests/test_real_recipes.py
+++ b/tests/test_real_recipes.py
@@ -13,7 +13,7 @@ import subprocess
 import sys
 from pathlib import Path
 
-from rudnik import reach
+from rudnik import detect, reach
 
 ROOT = Path(__file__).resolve().parents[1]
 WALKS = {
@@ -30,6 +30,7 @@ NAMING = (
     "FLEET_ONLY",
     "RUDNIK_ONLY",
     "PYTEST_XDIST_AUTO_NUM_WORKERS",
+    "RUDNIK_MACHINE_ROOT",
 )
 
 
@@ -121,15 +122,35 @@ def test_just_real_runs_the_real_suite_and_check_leaves_it_out(tmp_path: Path) -
 
     # Its workers: half the cores this process may run on, at least one (the affinity set, which OMP_NUM_THREADS does not
     # narrow), so each unit's loop, its children and its fakes have a core to run on; the gate's own share, when it names one.
+    # A machine folder with no cgroup in it keeps this box's own cpu.max out (spec 351).
+    machine = tmp_path / "machine"
+    machine.mkdir()
+    bare = {"RUDNIK_MACHINE_ROOT": str(machine)}
     half = str(max(1, len(os.sched_getaffinity(0)) // 2))
     for named, workers in (
-        ({}, half),
-        ({"OMP_NUM_THREADS": "1"}, half),
-        ({"PYTEST_XDIST_AUTO_NUM_WORKERS": "3"}, "auto"),
+        (bare, half),
+        ({**bare, "OMP_NUM_THREADS": "1"}, half),
+        ({**bare, "PYTEST_XDIST_AUTO_NUM_WORKERS": "3"}, "auto"),
+        # No folder named: this box's own root, as detect counts its cores.
+        ({}, str(max(1, detect.cores(Path("/")) // 2))),
     ):
         [(_, args)], _ = _pytest(tmp_path, "check", 0, **named)
         assert args[args.index("-n") + 1] == workers, (named, workers, args)
 
+    # In a container its cgroup caps them (spec 351): half the fewer of the affinity set and cpu.max's quota over its period,
+    # as rudnik's detect reads it, at least one; `max` is no cap.
+    cgroup = machine / "sys" / "fs" / "cgroup"
+    cgroup.mkdir(parents=True)
+    affinity = len(os.sched_getaffinity(0))
+    for limit, workers in (
+        ("400000 100000\n", str(max(1, min(affinity, 4) // 2))),
+        ("50000 100000\n", "1"),
+        ("max 100000\n", half),
+    ):
+        _ = (cgroup / "cpu.max").write_text(limit, encoding="utf-8")
+        [(_, args)], _ = _pytest(tmp_path, "check", 0, **bare)
+        assert args[args.index("-n") + 1] == workers, (limit, workers, args)
+
     # Real units alone, under either name, as a directory, with a trailing slash or as a node: no pytest at all, no fallback to
     # the whole suite, two lines however many units (one naming them all in the order given, one saying `just real` runs them)
     # and exit 1, so the kit counts them not run instead of passed or dropped.
```
