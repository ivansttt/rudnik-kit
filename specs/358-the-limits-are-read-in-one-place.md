# 358 — the limits are read in one place

## What
Four functions read the box's `[limits]` (config.toml over found.toml, `conf.load()`), and each fails differently:
rudnik/gate.py:331 `_minutes` (limits.gate.minutes, default `detect.GATE_MINUTES`, a table that is not one is the
default, a bad value `cli.Refused`), rudnik/role.py:88 `_seconds` (limits.build.minutes, default
`detect.BUILD_MINUTES`, a bad value or a table that is not one `ValueError`), rudnik/take.py:21 `free_slots`
(limits.slots, any value that is not an int is `DEFAULT_SLOTS`, never an error) and rudnik/sandbox.py:237 `_limits`
(limits.<gate|build>.mem_gb and cpus, no default, `cli.Refused` "limits.gate needs mem_gb and cpus above 0: run
`rudnik init`"). The workers plug-in reads the gate's minutes through the private `gate._minutes`
(plugins/workers/rudnik_workers/spread.py:32).

After this spec the one reader is `conf.limit(*path, default=None)` in rudnik/conf.py, beside `conf.load`, which owns
the config: the number above 0 at `limits.<path>`; `default` when the line is unset; `cli.Refused`
"<config.toml>: limits.<path> is not a positive number" for a value that is not a finite number above 0 (a bool,
`nan` and `inf` refuse too: TOML parses all three, and `true` is an int to Python), for an unset line with no default,
and for a value where a table belongs. `_minutes`, `_seconds` and `_limits` are deleted;
their callers (gate.py:281 `_set_up_and_check`, role.py:340 `ask`, sandbox.py:316 `_container`, spread.py:32
`taken_seconds`) and `free_slots`'s body call `conf.limit`. `free_slots` stays, as loop.py and ticks/plan.py read it.

Behaviour kept from the stricter path, on configs `rudnik init` never writes: a `limits` or `limits.gate` that is not a
table now refuses in the gate as in role (it was the gate's default); role's refusal is `cli.Refused` with its same
words (it was a `ValueError`, which no caller catches); a `slots` that is not a number above 0 (`0`, `-1`, `"2"`) now
refuses the tick that takes (it was silently 1; `true`, `nan` and `inf` refuse too, so the `int(...)` never sees
them), and a fractional one is cut to a whole (`int`); the sandbox's words
for a missing mem_gb or cpus are the shared ones, naming the line and config.toml. No test reads any of these words.

The suites that hold the behaviour, run before and after: tests/test_gate.py, tests/test_gate_edges.py,
tests/test_workers_spread.py, tests/test_workers.py, tests/test_sandbox.py, tests/test_sandbox_edges.py,
tests/test_analysers_sandbox.py, tests/test_role.py, tests/test_role_answers.py, tests/test_role_cut_off.py,
tests/test_loop.py, tests/test_loop_in_process.py, tests/test_fault_take.py, tests/test_plan_tick.py,
tests/test_tree_take_refusals.py, tests/test_build.py, tests/test_beat.py, tests/test_conf.py, tests/test_conf_edges.py.

Net lines: rudnik/ −32 (25 added, 57 deleted); the workers plug-in 0.

## Acceptance
- [x] rudnik/conf.py has `limit(*path: str, default: float | None = None) -> float`, the one reader of `[limits]`.
- [x] rudnik/gate.py:331 `_minutes`, rudnik/role.py:88 `_seconds` and rudnik/sandbox.py:237 `_limits` are deleted;
  gate.py:281, role.py:340, sandbox.py:316, take.py:21 `free_slots` and plugins/workers/rudnik_workers/spread.py:32
  call `conf.limit`; spread.py no longer imports `gate`.
- [x] No `conf.load().get("limits")` or `table.get("limits")` is left under rudnik/ or plugins/; no test changes.
- [ ] `just check` is green.

## Inputs
- what: the box's config, found.toml under config.toml, with `[limits]` as `rudnik init` writes it (detect.limits).

## Files
- rudnik/conf.py
- rudnik/gate.py
- rudnik/role.py
- rudnik/take.py
- rudnik/sandbox.py
- plugins/workers/rudnik_workers/spread.py

## Depends on
- 357-the-gate-and-the-lock-clone-a-commit-one-way

## Out of scope
- verbs/report.py's `## limits` section, which prints the whole table and its overrides, not one value.
- The default limits themselves (detect.limits): unchanged.

## Exactly
```diff
diff --git a/plugins/workers/rudnik_workers/spread.py b/plugins/workers/rudnik_workers/spread.py
index 428eab2b..c239aac5 100644
--- a/plugins/workers/rudnik_workers/spread.py
+++ b/plugins/workers/rudnik_workers/spread.py
@@ -9,7 +9,7 @@ from collections.abc import Callable, Sequence
 from fnmatch import fnmatch
 from pathlib import Path
 
-from rudnik import cli, conf, feature, gate, project
+from rudnik import cli, conf, detect, feature, project
 
 from . import NAME, parts, reach
 
@@ -29,7 +29,7 @@ Check = Callable[[Sequence[str]], str]
 
 def taken_seconds() -> float:
     """How long a taken part may go unanswered: the gate's own minutes, read as rudnik/gate.py reads them."""
-    return gate._minutes() * 60  # pyright: ignore[reportPrivateUsage]  # the one reading of limits.gate.minutes
+    return conf.limit("gate", "minutes", default=detect.GATE_MINUTES) * 60
 
 
 def run(name: str, spec: str, merge: str, base: str, check: Check) -> str:
diff --git a/rudnik/conf.py b/rudnik/conf.py
index d915d967..1cdee862 100644
--- a/rudnik/conf.py
+++ b/rudnik/conf.py
@@ -130,6 +130,25 @@ def load() -> Table:
     return merge(found(), mine())
 
 
+def limit(*path: str, default: float | None = None) -> float:
+    """The number above 0 at limits.<path>, default when unset; a value or a table that is not one refuses (spec 358)."""
+    value: object = load()
+    for key in ("limits", *path):
+        if value is not None:  # a value where a table belongs becomes "", refused below
+            value = value.get(key) if is_table(value) else ""
+    if value is None and default is not None:
+        return default
+    if (
+        isinstance(value, bool)
+        or not isinstance(value, int | float)
+        or not 0 < value < math.inf  # nan and inf are not numbers above 0
+    ):
+        raise cli.Refused(
+            f"{mine_path()}: limits.{'.'.join(path)} is not a positive number"
+        )
+    return value
+
+
 def write_atomic(path: Path, text: str, mode: int = 0o600) -> None:
     """Write beside path and rename over it, so a reader sees the old file or the new one."""
     descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
diff --git a/rudnik/gate.py b/rudnik/gate.py
index c7cc05c7..b478030d 100644
--- a/rudnik/gate.py
+++ b/rudnik/gate.py
@@ -266,7 +266,7 @@ def _set_up_and_check(
         env = {"RUDNIK_BASE": base, "RUDNIK_CHANGED": changed(repo, base, commit)}
         env |= {"RUDNIK_FAILED": FAILED}
         env |= {"RUDNIK_ONLY": " ".join(only)} if only else {}
-        minutes = _minutes()
+        minutes = conf.limit("gate", "minutes", default=detect.GATE_MINUTES)
         start = log.stat().st_size if log.exists() else 0
         code = sandbox.run(
             ["sh", "-c", command or str(project.settings(project_name)["check"])],
@@ -316,21 +316,6 @@ def red(log: Path, start: int, code: int) -> str:
     return "red " + "\n".join(text.splitlines()[-TAIL_LINES:])
 
 
-def _minutes() -> float:
-    limits = conf.load().get("limits")
-    table = limits.get("gate") if conf.is_table(limits) else None
-    minutes = (
-        table.get("minutes", detect.GATE_MINUTES)
-        if conf.is_table(table)
-        else detect.GATE_MINUTES
-    )
-    if not isinstance(minutes, int | float) or minutes <= 0:
-        raise cli.Refused(
-            f"{conf.mine_path()}: limits.gate.minutes is not a positive number"
-        )
-    return float(minutes)
-
-
 def _kept(made: Path, to: Path) -> None:
     """to holds made's regular files alone, as the untrusted run left them: no link, nothing past KEEP_BYTES in all."""
     _remove(to)
diff --git a/rudnik/role.py b/rudnik/role.py
index 16860831..a68d1918 100644
--- a/rudnik/role.py
+++ b/rudnik/role.py
@@ -85,21 +85,6 @@ def seats_here(*, versions: bool = True) -> dict[str, conf.Table]:
     return _seats(seats.table(), versions)
 
 
-def _seconds(role: str) -> float:
-    if role == "review":
-        return REVIEW_SECONDS
-    limits = conf.load().get("limits", {})
-    build = limits.get("build", {}) if conf.is_table(limits) else None
-    minutes = (
-        build.get("minutes", detect.BUILD_MINUTES) if conf.is_table(build) else None
-    )
-    if not isinstance(minutes, int | float) or minutes <= 0:
-        raise ValueError(
-            f"{conf.mine_path()}: limits.build.minutes is not a positive number"
-        )
-    return float(minutes) * 60.0
-
-
 class DuplicateKeyError(ValueError):
     """A JSON object that names one key twice: decoding would keep the last value and drop the rest."""
 
@@ -337,7 +322,9 @@ def ask(
         role,
         prompt,
         cwd,
-        _seconds(role),
+        REVIEW_SECONDS
+        if role == "review"
+        else conf.limit("build", "minutes", default=detect.BUILD_MINUTES) * 60,
         check,
         box,
         sessions,
diff --git a/rudnik/sandbox.py b/rudnik/sandbox.py
index 9d821cfc..49e998c3 100644
--- a/rudnik/sandbox.py
+++ b/rudnik/sandbox.py
@@ -234,26 +234,6 @@ def _name(kind: str) -> str:
     return f"rudnik-{kind}-{secrets.token_hex(6)}"
 
 
-def _limits(table: conf.Table, which: str) -> tuple[float, float]:
-    limits = table.get("limits")
-    chosen = limits.get(which) if conf.is_table(limits) else None
-    mem, cpus = (
-        (chosen.get("mem_gb"), chosen.get("cpus"))
-        if conf.is_table(chosen)
-        else (None, None)
-    )
-    if (
-        not isinstance(mem, int | float)
-        or not isinstance(cpus, int | float)
-        or mem <= 0
-        or cpus <= 0
-    ):
-        raise cli.Refused(
-            f"limits.{which} needs mem_gb and cpus above 0: run `rudnik init`"
-        )
-    return mem, cpus
-
-
 def _deps_env(deps: Path | str | None, path: str | None) -> dict[str, str]:
     """Where what a project installs lives, so a gate without network finds what its setup installed."""
     if deps is None:
@@ -313,7 +293,7 @@ def _container(
     network, read_only, which = KINDS[kind]
     table = conf.load()
     image = _image(table, project or _project(tree))
-    mem, cpus = _limits(table, which)
+    mem, cpus = conf.limit(which, "mem_gb"), conf.limit(which, "cpus")
     user = (
         ["--userns=keep-id"]
         if runtime == "podman"
diff --git a/rudnik/take.py b/rudnik/take.py
index 972fe965..ae822e1d 100644
--- a/rudnik/take.py
+++ b/rudnik/take.py
@@ -20,10 +20,7 @@ FAULT = re.compile(r"\d+-fault-")  # a fault spec of the kit (spec 320)
 
 def free_slots(name: str) -> int:
     """The slots of the box's limits the project's features leave free; none or fewer is 0 or less."""
-    limits = conf.load().get("limits")
-    slots = limits.get("slots") if conf.is_table(limits) else None
-    slots = slots if isinstance(slots, int) else DEFAULT_SLOTS
-    return slots - len(feature.features(name))
+    return int(conf.limit("slots", default=DEFAULT_SLOTS)) - len(feature.features(name))
 
 
 def two_families() -> bool:
```
