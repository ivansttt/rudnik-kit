# 361 — the sandbox reads mounts and sweep at their own homes

## What
Specs 129 and 130 moved ending a container and the sweep into rudnik/sweep.py and what a container is given into
rudnik/mounts.py, and left rudnik/sandbox.py re-exporting both: two `from ... import` blocks (sandbox.py:18-27 and
28-38 on main after 358) hand on `DEFAULT_BASE`, `base_of`, `gives_gpu`, `node_of`, `QUERY_SECONDS`, `_owners`
and `_sweep` "read as sandbox.<name> too", and sandbox.py and rudnik/reach.py import the other modules' private
names (`mounts._gpu`, `_image`, `_mount`, `_project`; `sweep._ask`, `_end`, `_end_all`, `_executable`, `_me`,
`_owners`, `_sweep`). rudnik/ticks/tidy.py, rudnik/verbs/doctor.py and sandbox.py itself call `sweep._ask`,
`mounts._links_folder`, `sandbox._client_env`, `sandbox._spawn` and `call._group_runs`. With the ignore comments
taken off, basedpyright counts eleven reportPrivateUsage in sandbox.py and six in reach.py.

After this spec there is no re-export block and no private name crosses a module: every importer (rudnik/,
plugins/gpu/, tests/) names the module a name lives in, and the names other modules use lose their underscore:
`mounts.image`, `gpu`, `mount`, `links_folder` and `project_of` (`project` is the name of the module mounts.py
imports); `sweep.executable`, `ask`, `end_all`, `owners`, `me`, `end_named` and `sweep_dead` (sandbox.py keeps
its own public `end` and `sweep`, which rudnik/children.py and the tests call); `sandbox.client_env` and `spawn`;
`call.group_runs`. Measured as for spec 360, reportPrivateUsage falls from 349 to 319 (70 to 48 under rudnik/,
plugins/ and tools/; sandbox.py, reach.py and doctor.py at 0). sandbox.py goes from 380 to 369 lines. Net lines under
rudnik/ and tools/: +70 -93, -23 (`git diff --stat`: 19 files changed, 96 insertions(+), 117 deletions(-)); no grant.
No behaviour changes: only names and imports move.

The suites that hold the behaviour, the test files that name sandbox, mounts, sweep, reach or call, plus the ones this
diff edits: tests/test_add, test_alerts_stop, test_analysers, test_analysers_sandbox, test_beat, test_bench, test_board_health, test_board_logs, test_board, test_board_tools, test_build, test_call_edges, test_call, test_conf, test_creds_edges, test_creds, test_demo, test_detect, test_doctor_misses, test_doctor, test_fault_specs, test_fault_take, test_feature_edges, test_feature, test_gate, test_gemini_seat, test_gpu, test_guidance, test_image_edges, test_image, test_init, test_install_check, test_install, test_install_source, test_kit_edges, test_land, test_local_lane, test_local_seat, test_lock, test_login_edges, test_login, test_looks, test_loop_in_process, test_loop, test_machine_verb, test_metered, test_module_budget, test_no_alerts_env, test_plan, test_plan_tick, test_privacy, test_push_commit, test_readme, test_readme_report, test_real_recipes, test_rehearse_plea_judged, test_rehearse, test_report, test_review, test_role, test_sandbox_edges, test_sandbox, test_sandbox_sweep_empty, test_sandbox_sweep, test_sandbox_sweep_unjudged, test_seats_add, test_seats, test_selinux_walks, test_service_mac, test_service, test_settings, test_split_pyproject_toml, test_steps, test_tidy_left, test_tidy_links, test_tidy_plugin_temps, test_tidy_temps, test_tree_give, test_tree, test_tree_take_refusals, test_update_putback, test_update_release, test_update_switch, test_update_tests, test_update_trial, test_workers_parts, test_workers, test_workers_spread, test_wsl. They give the same results before and after the diff below, which is tried on rudnik-core
246ea878 with the diffs of 358, 362, 363 and 360 applied.

## Acceptance
- [x] rudnik/sandbox.py: the two re-export blocks (sandbox.py:18-27, 28-38) are deleted; it imports `mount` from
  rudnik/mounts.py and `OWNER_LABEL`, `Cannot`, `end_all`, `end_named`, `executable`, `me`, `sweep_dead` from
  rudnik/sweep.py, and reads `mounts.image`, `mounts.project_of`, `mounts.gpu`; `_client_env` (sandbox.py:275)
  and `_spawn` (:327) are renamed `client_env` and `spawn`, and the ignore on `call._group_runs` (:363) goes.
- [x] rudnik/mounts.py: `_image` (mounts.py:47), `_project` (:73), `_gpu` (:116), `_mount` (:155) and
  `_links_folder` (:212) are renamed `image`, `project_of`, `gpu`, `mount`, `links_folder`.
- [x] rudnik/sweep.py: `_executable` (sweep.py:39), `_ask` (:47), `_end` (:80), `_end_all` (:96), `_sweep` (:118),
  `_owners` (:144) and `_me` (:277) are renamed `executable`, `ask`, `end_named`, `end_all`, `sweep_dead`,
  `owners`, `me`.
- [x] rudnik/call.py: `_group_runs` (call.py:156) is renamed `group_runs`.
- [x] The callers move with them, their `reportPrivateUsage` ignores gone: rudnik/reach.py's two import blocks
  (reach.py:14-25), rudnik/ticks/tidy.py:88 and :106 (after 360), rudnik/verbs/doctor.py:259 and :261; the readers of
  `sandbox.DEFAULT_BASE`, `base_of`, `node_of`, `gives_gpu` (rudnik/image.py, rudnik/verbs/image.py,
  plugins/gpu/rudnik_gpu/__init__.py, tests/) read rudnik/mounts.py, `sandbox.QUERY_SECONDS` (rudnik/image.py)
  reads rudnik/sweep.py, and the tests that read `sandbox._owners`, `_sweep`, `_gpu`, `_spawn` read the new names.
- [x] The suites named in ## What give the same results before and after; `ruff check` and `ruff format --check` are
  clean on the files in ## Files.
- [ ] `just check` is green.

## Inputs
- what: the code under rudnik/ as it is; no input changes.

## Files
- plugins/gpu/rudnik_gpu/__init__.py
- rudnik/call.py
- rudnik/image.py
- rudnik/mounts.py
- rudnik/reach.py
- rudnik/sandbox.py
- rudnik/sweep.py
- rudnik/ticks/tidy.py
- rudnik/verbs/doctor.py
- rudnik/verbs/image.py
- tests/real/test_real.py
- tests/test_call_edges.py
- tests/test_demo.py
- tests/test_gate.py
- tests/test_gpu.py
- tests/test_image.py
- tests/test_sandbox_sweep_empty.py
- tests/test_sandbox_sweep_unjudged.py
- tests/test_tree.py

## Depends on
- 358-the-limits-are-read-in-one-place
- 360-the-loop-reads-stops-take-and-children-at-their-own-homes

## Out of scope
- The tests' own reach into private helpers (`mounts._link_to`, `sweep._judge`, ...): each is a test of that helper.
- `sandbox.machine_runtime`, read by rudnik/image.py: it is public and stays in sandbox.py.

## Exactly
```diff
diff --git i/plugins/gpu/rudnik_gpu/__init__.py w/plugins/gpu/rudnik_gpu/__init__.py
index 2bd3b463..c275d912 100644
--- i/plugins/gpu/rudnik_gpu/__init__.py
+++ w/plugins/gpu/rudnik_gpu/__init__.py
@@ -3,7 +3,7 @@
 Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/gpu`.
 """
 
-from rudnik import conf, project, sandbox, spec
+from rudnik import conf, mounts, project, spec
 
 KNOWN = ("gpu", "wsl")
 
@@ -43,7 +43,7 @@ def _has() -> set[str]:
     found = conf.found().get("machine")
     machine = found if conf.is_table(found) else {}
     has: set[str] = set()
-    if sandbox.gives_gpu():
+    if mounts.gives_gpu():
         has.add("gpu")
     if machine.get("wsl") is True:
         has.add("wsl")
diff --git i/rudnik/call.py w/rudnik/call.py
index 93ad57bb..0de63201 100644
--- i/rudnik/call.py
+++ w/rudnik/call.py
@@ -23,7 +23,7 @@ GRACE_SECONDS = 5
 POLL_SECONDS = 0.1
 SAID_TAIL_CHARS = 2000
 ARG_PROMPT_LIMIT_BYTES = 100 * 1024
-# XDG_RUNTIME_DIR: a boxed call's process is the runtime client, and rootless podman needs it (sandbox._client_env).
+# XDG_RUNTIME_DIR: a boxed call's process is the runtime client, and rootless podman needs it (sandbox.client_env).
 HOST_ENV = ("PATH", "HOME", "LANG", "XDG_RUNTIME_DIR")
 KEY_FIELD = "{key}"
 # Quota first: a spent plan often also says "rate limit".
@@ -153,7 +153,7 @@ def _signal(group: int, sig: signal.Signals) -> None:
         os.killpg(group, sig)
 
 
-def _group_runs(group: int) -> bool:
+def group_runs(group: int) -> bool:
     try:
         os.killpg(group, 0)
     except (ProcessLookupError, PermissionError):
@@ -165,7 +165,7 @@ def _end_group(proc: subprocess.Popen[bytes]) -> None:
     """TERM what is left of the call's process group, KILL it GRACE_SECONDS later."""
     _signal(proc.pid, signal.SIGTERM)
     deadline = time.monotonic() + GRACE_SECONDS
-    while _group_runs(proc.pid):
+    while group_runs(proc.pid):
         _ = proc.poll()  # reap the leader: a zombie still counts as a member
         if time.monotonic() >= deadline:
             _signal(proc.pid, signal.SIGKILL)
diff --git i/rudnik/image.py w/rudnik/image.py
index d7274d18..0e7ef137 100644
--- i/rudnik/image.py
+++ w/rudnik/image.py
@@ -13,9 +13,9 @@ import tempfile
 from collections.abc import Mapping
 from pathlib import Path
 
-from rudnik import cli, conf, sandbox, seats
+from rudnik import cli, conf, mounts, sandbox, seats, sweep
 
-BASE = sandbox.DEFAULT_BASE
+BASE = mounts.DEFAULT_BASE
 # procps is `ps`, which the loop's child listing runs (rudnik/children.py), so the kit's own check passes here (spec 340).
 DISTRIBUTION = (
     "RUN apt-get update && apt-get install -y --no-install-recommends"
@@ -54,7 +54,7 @@ def tag(text: str) -> str:
 
 def for_project(name: str) -> None:
     """The project's own image, from its `from` and its Node (spec 276), built and recorded unless it has none."""
-    base, node = sandbox.base_of(name), sandbox.node_of(name)
+    base, node = mounts.base_of(name), mounts.node_of(name)
     if conf.load().get("sandbox") != "none" and (base is not None or node is not None):
         _ = ensure(base, name, node)
 
@@ -147,7 +147,7 @@ def identity(name: str, runtime: str = "") -> str:
             capture_output=True,
             text=True,
             stdin=subprocess.DEVNULL,
-            timeout=sandbox.QUERY_SECONDS,
+            timeout=sweep.QUERY_SECONDS,
             check=False,
         )
     except (OSError, subprocess.TimeoutExpired) as err:
diff --git i/rudnik/mounts.py w/rudnik/mounts.py
index 6714bb4f..8843de88 100644
--- i/rudnik/mounts.py
+++ w/rudnik/mounts.py
@@ -44,7 +44,7 @@ RENDER_NODE = "--device=/dev/dri"
 NVIDIA_GPU = {"podman": "--device=nvidia.com/gpu=all", "docker": "--gpus=all"}
 
 
-def _image(table: conf.Table, name: str | None) -> str:
+def image(table: conf.Table, name: str | None) -> str:
     """The tag project name runs: its own, built from the base its main names, else the default; never another."""
     base, node = (base_of(name), node_of(name)) if name else (None, None)
     if name and (base is not None or node is not None):
@@ -70,7 +70,7 @@ def _image(table: conf.Table, name: str | None) -> str:
     return image
 
 
-def _project(tree: Path) -> str | None:
+def project_of(tree: Path) -> str | None:
     """The project of a tree under <state>/<project>/features/, else None."""
     match tree.relative_to(conf.state_dir().resolve()).parts:
         case (name, "features", _, *_):
@@ -109,11 +109,11 @@ def node_of(name: str) -> str | None:
 
 
 def gives_gpu() -> bool:
-    """Whether a gate or build gets an NVIDIA GPU or WSL's dxg from _gpu: a render node alone is no GPU (spec 197)."""
-    return any(option != RENDER_NODE for option in _gpu("podman", conf.load()))
+    """Whether a gate or build gets an NVIDIA GPU or WSL's dxg from gpu: a render node alone is no GPU (spec 197)."""
+    return any(option != RENDER_NODE for option in gpu("podman", conf.load()))
 
 
-def _gpu(runtime: str, table: conf.Table) -> list[str]:
+def gpu(runtime: str, table: conf.Table) -> list[str]:
     """The options that hand the gate or a build each GPU device found under DEVICE_ROOT, unless [devices] gpu = false."""
     devices, found = table.get("devices"), conf.found().get("machine")
     machine = found if conf.is_table(found) else {}
@@ -148,11 +148,11 @@ def tools_args(runtime: str, tools: Path | None) -> list[str]:
     real, state = tools.resolve(), conf.state_dir().resolve()
     if real == state or not real.is_relative_to(state):
         raise ValueError(f"{tools}: a sandbox mounts only a folder inside {state}")
-    mount = _mount(runtime, real, TOOLS, read_only=True)
-    return ["--mount", mount, "--env", f"RUDNIK_TOOLS={TOOLS}"]
+    bind = mount(runtime, real, TOOLS, read_only=True)
+    return ["--mount", bind, "--env", f"RUDNIK_TOOLS={TOOLS}"]
 
 
-def _mount(runtime: str, folder: Path, target: str, *, read_only: bool) -> str:
+def mount(runtime: str, folder: Path, target: str, *, read_only: bool) -> str:
     """A bind mount of folder as `--mount` takes it, its source the kit's link to folder, never folder's own name.
 
     Podman relabels it for SELinux; docker's `--mount` has no such key.
@@ -191,7 +191,7 @@ def _link_to(folder: Path) -> Path:
 
     A link kept is stamped now, under the lock the daily tidy takes links under, which takes one a day old (spec 317).
     """
-    links = _links_folder()
+    links = links_folder()
     name = hashlib.sha256(os.fsencode(folder)).hexdigest()[:MOUNT_LINK_HEX]
     link = links / name
     with conf.locked(links / MOUNT_LINKS_LOCK):
@@ -209,7 +209,7 @@ def _link_to(folder: Path) -> Path:
     return link
 
 
-def _links_folder() -> Path:
+def links_folder() -> Path:
     """The private folder of the kit's mount links, outside the state, so no container sees or changes one."""
     links = _links_place() / MOUNT_LINKS.format(uid=os.getuid())
     with suppress(FileExistsError):
diff --git i/rudnik/reach.py w/rudnik/reach.py
index e9e86ca8..7fda3d5c 100644
--- i/rudnik/reach.py
+++ w/rudnik/reach.py
@@ -11,18 +11,8 @@ from pathlib import Path
 from typing import cast
 
 from rudnik import cli, conf
-from rudnik.mounts import (
-    _image,  # pyright: ignore[reportPrivateUsage]
-    _mount,  # pyright: ignore[reportPrivateUsage]
-    _project,  # pyright: ignore[reportPrivateUsage]
-)
-from rudnik.sweep import (
-    OWNER_LABEL,
-    Cannot,
-    _ask,  # pyright: ignore[reportPrivateUsage]
-    _end,  # pyright: ignore[reportPrivateUsage]
-    _me,  # pyright: ignore[reportPrivateUsage]
-)
+from rudnik.mounts import image, mount, project_of
+from rudnik.sweep import OWNER_LABEL, Cannot, ask, end_named, me
 
 EGRESS_SCRIPT = Path(__file__).resolve().parent / "egress.py"
 EGRESS_TARGET = "/rudnik-egress.py"
@@ -87,7 +77,7 @@ def egress(
         yield [], {}
         return
     network, proxy = _names(call)
-    owner = f"{OWNER_LABEL}={_me()}"
+    owner = f"{OWNER_LABEL}={me()}"
     # podman's own DNS on an internal network answers outside names NXDOMAIN, so the proxy keeps the box's resolvers.
     no_dns = ["--disable-dns"] if runtime == "podman" else []
     _asked(runtime, f"create network {network}", "network", "create", "--internal", *no_dns, "--label", owner, network)  # fmt: skip
@@ -97,8 +87,8 @@ def egress(
             "run", "--detach", "--rm", "--name", proxy, "--label", owner,
             "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", str(PROCESS_LIMIT),
             "--network", DEFAULT_NETWORKS[runtime],
-            "--mount", _mount(runtime, EGRESS_SCRIPT, EGRESS_TARGET, read_only=True),
-            _image(conf.load(), _project(tree)), "python3", "-I", EGRESS_TARGET, str(EGRESS_PORT), *(allowed_hosts or [NO_HOST]),
+            "--mount", mount(runtime, EGRESS_SCRIPT, EGRESS_TARGET, read_only=True),
+            image(conf.load(), project_of(tree)), "python3", "-I", EGRESS_TARGET, str(EGRESS_PORT), *(allowed_hosts or [NO_HOST]),
         )  # fmt: skip
         _asked(runtime, f"connect {proxy} to {network}", "network", "connect", network, proxy)  # fmt: skip
         host = f"{proxy}:{_address(runtime, proxy, network)}"
@@ -138,14 +128,14 @@ def _names(call: str) -> tuple[str, str]:
 
 def _asked(runtime: str, step: str, *args: str) -> None:
     """Ask the runtime args; a failure raises Cannot naming the step and the runtime's stderr."""
-    answer = _ask(runtime, *args)
+    answer = ask(runtime, *args)
     if answer.returncode != 0:
         raise Cannot(f"{runtime} could not {step}: {answer.stderr.strip()}")
 
 
 def _address(runtime: str, proxy: str, network: str) -> str:
     """The proxy's address on the network, read by inspect; none read raises Cannot naming what was read instead."""
-    answer = _ask(runtime, "inspect", "--format", "json", proxy)
+    answer = ask(runtime, "inspect", "--format", "json", proxy)
     if answer.returncode != 0:
         raise Cannot(f"{runtime} could not read the address of {proxy} on {network}: {answer.stderr.strip()}")  # fmt: skip
     read = answer.stdout.strip()
@@ -161,6 +151,6 @@ def _address(runtime: str, proxy: str, network: str) -> str:
 def _close(runtime: str, proxy: str, network: str) -> None:
     """End the call's proxy, then remove its network, the network even when the proxy would not end."""
     try:
-        _end(runtime, proxy)
+        end_named(runtime, proxy)
     finally:
         _asked(runtime, f"remove network {network}", "network", "rm", network)
diff --git i/rudnik/sandbox.py w/rudnik/sandbox.py
index 49e998c3..6bb9f4d6 100644
--- i/rudnik/sandbox.py
+++ w/rudnik/sandbox.py
@@ -15,26 +15,15 @@ from contextlib import contextmanager, suppress
 from pathlib import Path
 
 from rudnik import call, cli, conf, mounts, reach
-from rudnik.mounts import (  # DEFAULT_BASE, base_of, gives_gpu and node_of are read as sandbox.<name> too
-    DEFAULT_BASE,  # noqa: F401
-    _gpu,  # pyright: ignore[reportPrivateUsage]
-    _image,  # pyright: ignore[reportPrivateUsage]
-    _mount,  # pyright: ignore[reportPrivateUsage]
-    _project,  # pyright: ignore[reportPrivateUsage]
-    base_of,  # noqa: F401
-    gives_gpu,  # noqa: F401
-    node_of,  # noqa: F401
-)
-from rudnik.sweep import (  # QUERY_SECONDS, _owners and _sweep are read as sandbox.<name> too
+from rudnik.mounts import mount
+from rudnik.sweep import (
     OWNER_LABEL,
-    QUERY_SECONDS,  # noqa: F401
     Cannot,
-    _end,  # pyright: ignore[reportPrivateUsage]
-    _end_all,  # pyright: ignore[reportPrivateUsage]
-    _executable,  # pyright: ignore[reportPrivateUsage]
-    _me,  # pyright: ignore[reportPrivateUsage]
-    _owners,  # noqa: F401  # pyright: ignore[reportPrivateUsage]
-    _sweep,  # pyright: ignore[reportPrivateUsage]
+    end_all,
+    end_named,
+    executable,
+    me,
+    sweep_dead,
 )
 
 # kind: (network on, tree and deps read-only, the limits table it takes)
@@ -116,15 +105,15 @@ def run(
     if runtime is None:
         _say_no_sandbox()
         bare_env = {**env, **_deps_env(deps, env.get("PATH"))}
-        return _spawn(_bare_line(cmd, tree, deps), tree, bare_env, timeout, log)
+        return spawn(_bare_line(cmd, tree, deps), tree, bare_env, timeout, log)
     name = _name(kind)
     line = _container(runtime, cmd, tree, kind, env, home, deps, name, project)
     line[2:2] = mounts.tools_args(runtime, tools)  # options after `run`
-    _ = _sweep(runtime)
+    _ = sweep_dead(runtime)
     try:
-        code = _spawn(line, None, _client_env(env), timeout, log)
+        code = spawn(line, None, client_env(env), timeout, log)
     finally:
-        _end(runtime, name)
+        end_named(runtime, name)
     if code in RUNTIME_FAILED:
         raise Cannot(f"{runtime} could not run {name}: {_last_line(log)}")
     return code
@@ -149,7 +138,7 @@ def wrapper(
         yield lambda cmd, env: _bare_command(cmd, tree, env, deps, home)
         return
     passes = reach.allowed(hosts) if hosts is not None and KINDS[kind][0] else None
-    _ = _sweep(runtime)
+    _ = sweep_dead(runtime)
     names: list[str] = []
     own = _name(kind)
 
@@ -160,7 +149,7 @@ def wrapper(
 
     with (
         reach.egress(runtime, tree, own, passes) as joins,
-        reach.ending(lambda: _end_all(runtime, names), "its containers"),
+        reach.ending(lambda: end_all(runtime, names), "its containers"),
     ):
         yield wrap
 
@@ -175,14 +164,14 @@ def sweep() -> list[str]:
     runtime = _runtime()
     if runtime is None:
         return []
-    return _sweep(runtime)
+    return sweep_dead(runtime)
 
 
 def end(name: str) -> None:
     """Remove the container by force; return once the runtime no longer lists the name, compared whole."""
     runtime = _runtime()
     if runtime is not None:
-        _end(runtime, name)
+        end_named(runtime, name)
 
 
 def _runtime() -> str | None:
@@ -272,7 +261,7 @@ def _bare_line(cmd: list[str], tree: Path, deps: Path | None) -> list[str]:
     return ["sh", "-c", script, str(tree), *cmd]
 
 
-def _client_env(env: dict[str, str]) -> dict[str, str]:
+def client_env(env: dict[str, str]) -> dict[str, str]:
     """The runtime client's environment: env, which it hands over by name, and what the client needs of the host."""
     host = {key: os.environ[key] for key in CLIENT_HOST_VARIABLES if key in os.environ}
     return {**host, **env}
@@ -292,7 +281,7 @@ def _container(
 ) -> list[str]:
     network, read_only, which = KINDS[kind]
     table = conf.load()
-    image = _image(table, project or _project(tree))
+    image = mounts.image(table, project or mounts.project_of(tree))
     mem, cpus = conf.limit(which, "mem_gb"), conf.limit(which, "cpus")
     user = (
         ["--userns=keep-id"]
@@ -300,21 +289,21 @@ def _container(
         else ["--user", f"{os.getuid()}:{os.getgid()}"]
     )
     line = [
-        _executable(runtime), "run", "--rm", "--interactive", "--name", name,
+        executable(runtime), "run", "--rm", "--interactive", "--name", name,
         "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", str(PROCESS_LIMIT),
         "--memory", f"{int(mem * 1024)}m", "--cpus", str(cpus), *user,
-        "--label", f"{OWNER_LABEL}={_me()}",
-        "--mount", _mount(runtime, tree, WORK, read_only=read_only), "--workdir", WORK,
+        "--label", f"{OWNER_LABEL}={me()}",
+        "--mount", mount(runtime, tree, WORK, read_only=read_only), "--workdir", WORK,
     ]  # fmt: skip
     line += joins[0] if network else ["--network", "none"]
     if kind in ("gate", "build"):
-        line += _gpu(runtime, table)
+        line += mounts.gpu(runtime, table)
     fixed = dict(joins[1]) if network else {}
     if home is not None:
-        line += ["--mount", _mount(runtime, home, CONTAINER_HOME, read_only=False)]
+        line += ["--mount", mount(runtime, home, CONTAINER_HOME, read_only=False)]
         fixed["HOME"] = CONTAINER_HOME
     if deps is not None:
-        line += ["--mount", _mount(runtime, deps, DEPS, read_only=read_only)]
+        line += ["--mount", mount(runtime, deps, DEPS, read_only=read_only)]
         fixed |= _deps_env(DEPS, env.get("PATH"))
     # env goes by name alone, its values through the client's environment; the kit's own, secret-free, by value.
     line += [arg for key in env if key not in fixed for arg in ("--env", key)]
@@ -324,7 +313,7 @@ def _container(
     return [*line, image, *cmd]
 
 
-def _spawn(
+def spawn(
     line: list[str], cwd: Path | None, env: dict[str, str], timeout: float, log: Path
 ) -> int:
     """Run line with its output appended to log, and return its exit, 124 at timeout, HUNG when log stops growing.
@@ -360,7 +349,7 @@ def _spawn(
                 with suppress(ProcessLookupError):
                     os.killpg(process.pid, signal.SIGKILL)
                 exit_code, gone = process.wait(), time.monotonic() + call.GRACE_SECONDS
-                while call._group_runs(process.pid) and time.monotonic() < gone:  # pyright: ignore[reportPrivateUsage]
+                while call.group_runs(process.pid) and time.monotonic() < gone:
                     time.sleep(POLL_SECONDS / 5)
             # A leader our SIGKILL did not end exited on its own: its exit is the step's, whatever the clock said.
             if code is None or exit_code != -signal.SIGKILL:
diff --git i/rudnik/sweep.py w/rudnik/sweep.py
index 31ba4b4f..c3ad3bcc 100644
--- i/rudnik/sweep.py
+++ w/rudnik/sweep.py
@@ -36,7 +36,7 @@ class Cannot(Exception):
     """The container runtime could not start or end a container."""
 
 
-def _executable(runtime: str) -> str:
+def executable(runtime: str) -> str:
     """The runtime's path, found on the host's PATH: the client's own PATH may be the container's."""
     found = shutil.which(runtime)
     if found is None:
@@ -44,12 +44,12 @@ def _executable(runtime: str) -> str:
     return found
 
 
-def _ask(
+def ask(
     runtime: str, *args: str, within: float = QUERY_SECONDS
 ) -> subprocess.CompletedProcess[str]:
     try:
         return subprocess.run(
-            [_executable(runtime), *args],
+            [executable(runtime), *args],
             capture_output=True,
             text=True,
             stdin=subprocess.DEVNULL,
@@ -62,7 +62,7 @@ def _ask(
 
 def _listed(runtime: str, name: str, within: float) -> bool:
     """Whether the runtime lists a container of this name, compared whole: its name filter matches a part."""
-    answer = _ask(
+    answer = ask(
         runtime,
         "ps",
         "--all",
@@ -77,7 +77,7 @@ def _listed(runtime: str, name: str, within: float) -> bool:
     return name in (line.strip() for line in answer.stdout.splitlines())
 
 
-def _end(runtime: str, name: str) -> None:
+def end_named(runtime: str, name: str) -> None:
     """rm --force until the runtime no longer lists name; every query and wait inside END_SECONDS.
 
     Podman's rm waits ten seconds of stop grace before it kills, the whole of END_SECONDS, so it is told none (--time 0);
@@ -87,18 +87,18 @@ def _end(runtime: str, name: str) -> None:
     )
     deadline = time.monotonic() + END_SECONDS
     while True:
-        _ = _ask(runtime, *removal, name, within=_left(deadline, runtime, name))
+        _ = ask(runtime, *removal, name, within=_left(deadline, runtime, name))
         if not _listed(runtime, name, _left(deadline, runtime, name)):
             return
         time.sleep(min(END_POLL_SECONDS, _left(deadline, runtime, name)))
 
 
-def _end_all(runtime: str, names: list[str]) -> None:
+def end_all(runtime: str, names: list[str]) -> None:
     """End every name, each tried even when one before it could not be ended."""
     failed: list[str] = []
     for name in names:
         try:
-            _end(runtime, name)
+            end_named(runtime, name)
         except Cannot as err:
             failed.append(str(err))
     if failed:
@@ -115,9 +115,9 @@ def _left(deadline: float, runtime: str, name: str) -> float:
     return left
 
 
-def _sweep(runtime: str) -> list[str]:
+def sweep_dead(runtime: str) -> list[str]:
     _kill_left_clients()
-    answer = _ask(
+    answer = ask(
         runtime,
         "ps",
         "--all",
@@ -129,7 +129,7 @@ def _sweep(runtime: str) -> list[str]:
     if answer.returncode != 0:
         raise Cannot(f"{runtime} ps failed: {answer.stderr.strip()}")
     dead: list[str] = []
-    for name, owner in _owners(runtime, answer.stdout):
+    for name, owner in owners(runtime, answer.stdout):
         judged = _judge(owner) if isinstance(owner, str) else None
         if judged is None:
             raise Cannot(
@@ -137,11 +137,11 @@ def _sweep(runtime: str) -> list[str]:
             )
         if not judged:
             dead.append(name)
-    _end_all(runtime, dead)
+    end_all(runtime, dead)
     return dead
 
 
-def _owners(runtime: str, listing: str) -> list[tuple[str, object]]:
+def owners(runtime: str, listing: str) -> list[tuple[str, object]]:
     """Each listed container's name and its owner label as the runtime holds it.
 
     An empty listing is no containers; any other listing that does not parse raises.
@@ -274,7 +274,7 @@ def _kill_and_watch(pid: int) -> None:
     raise Cannot(STILL_RUNS.format(pid, END_SECONDS))
 
 
-def _me() -> str:
+def me() -> str:
     """This process as an owner: <pid>-<start>."""
     pid = os.getpid()
     stat = _stat(pid)
diff --git i/rudnik/ticks/tidy.py w/rudnik/ticks/tidy.py
index 8ae2ea73..037671b2 100644
--- i/rudnik/ticks/tidy.py
+++ w/rudnik/ticks/tidy.py
@@ -85,7 +85,7 @@ def _at(line: bytes, otherwise: float) -> float:
 
 
 def _images(name: str) -> None:
-    found, ask = conf.found(), sweep._ask  # pyright: ignore[reportPrivateUsage]
+    found, ask = conf.found(), sweep.ask
     try:
         runtime = sandbox.machine_runtime("")
         out = ask(runtime, "images", "--format", "{{.Repository}}:{{.Tag}}")
@@ -103,7 +103,7 @@ def _images(name: str) -> None:
 def _links(now: float) -> None:
     """Spec 317: a mount link whose folder is gone goes a day after a run was last given it, under the links' lock."""
     try:
-        links = mounts._links_folder()  # pyright: ignore[reportPrivateUsage]
+        links = mounts.links_folder()
     except sweep.Cannot:
         return
     with conf.locked(links / mounts.MOUNT_LINKS_LOCK):
diff --git i/rudnik/verbs/doctor.py w/rudnik/verbs/doctor.py
index 5d848fa8..95ed0d15 100644
--- i/rudnik/verbs/doctor.py
+++ w/rudnik/verbs/doctor.py
@@ -256,9 +256,9 @@ def _image() -> Proof:
             with tempfile.TemporaryDirectory(dir=conf.state_dir()) as tree:
                 line = sandbox.command(["true"], Path(tree), "gate")
                 log = Path(tree) / "prepare.log"
-                env = sandbox._client_env({})  # pyright: ignore[reportPrivateUsage]
+                env = sandbox.client_env({})
                 # sandbox.run's spawner without run, whose sweep and end are the proof's alone:
-                code = sandbox._spawn(line, None, env, PREPARE_SECONDS, log)  # pyright: ignore[reportPrivateUsage]
+                code = sandbox.spawn(line, None, env, PREPARE_SECONDS, log)
                 said = _last_line(log.read_text(encoding="utf-8", errors="replace"))
             ran = OVERRAN if code == sandbox.TIMED_OUT else f"exited {code}: {said}"
             if code != 0:
diff --git i/rudnik/verbs/image.py w/rudnik/verbs/image.py
index e5144b3b..17cb9719 100644
--- i/rudnik/verbs/image.py
+++ w/rudnik/verbs/image.py
@@ -1,15 +1,13 @@
 """Print the sandbox image's Containerfile and build it unless the runtime has it: `rudnik image [project]`."""
 
-from rudnik import cli, image, sandbox, seats
+from rudnik import cli, image, mounts, seats
 
 
 def main(args: list[str]) -> int:
     if len(args) > 1:
         raise cli.Refused(f"image takes one project at most, got {' '.join(args)!r}")
     name = args[0] if args else None
-    base, node = (
-        (sandbox.base_of(name), sandbox.node_of(name)) if name else (None, None)
-    )
+    base, node = (mounts.base_of(name), mounts.node_of(name)) if name else (None, None)
     print(image.containerfile(seats.found(), base, node), end="")
     _ = image.ensure(base, name, node)
     return 0
diff --git i/tests/real/test_real.py w/tests/real/test_real.py
index 3c38e2a4..f41019ae 100644
--- i/tests/real/test_real.py
+++ w/tests/real/test_real.py
@@ -32,6 +32,7 @@ from rudnik import (
     creds,
     feature,
     gate,
+    mounts,
     order,
     project,
     sandbox,
@@ -193,7 +194,7 @@ def test_the_demo_lands_in_the_default_image_and_no_container_outlives_its_call(
         found = conf.found()
         tag = found.get("image")
         assert (
-            isinstance(tag, str) and found.get("image_from") == sandbox.DEFAULT_BASE
+            isinstance(tag, str) and found.get("image_from") == mounts.DEFAULT_BASE
         ), found
         image = box.image_id(tag)
         done = box.rudnik("doctor", timeout=900)
diff --git i/tests/test_call_edges.py w/tests/test_call_edges.py
index 81624378..7943251a 100644
--- i/tests/test_call_edges.py
+++ w/tests/test_call_edges.py
@@ -9,7 +9,7 @@ from pathlib import Path
 import pytest
 from test_call import LONG, SEAT, _gone, _kit
 
-from rudnik import call, conf, creds, sandbox, seats, vendors
+from rudnik import call, conf, creds, mounts, seats, vendors
 
 BIG_PROMPT_BYTES = 1024 * 1024
 # A child that ignores TERM and holds none of the call's pipes: only the group's KILL ends it.
@@ -82,7 +82,7 @@ def test_no_process_of_a_call_outlives_it_however_it_ended(
     conf.write_found(
         {
             "image": IMAGE,
-            "image_from": sandbox.DEFAULT_BASE,
+            "image_from": mounts.DEFAULT_BASE,
             "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
             "limits": {
                 "slots": 1,
diff --git i/tests/test_demo.py w/tests/test_demo.py
index 80da5b2a..7f692183 100644
--- i/tests/test_demo.py
+++ w/tests/test_demo.py
@@ -171,7 +171,7 @@ def test_demo_makes_a_project_whose_check_is_green_and_whose_plan_has_one_line(
     )
     bin_dir = _no_pytest_python(tmp_path)
     monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
-    real_spawn = sandbox._spawn  # pyright: ignore[reportPrivateUsage]
+    real_spawn = sandbox.spawn
     spawned: list[list[str]] = []
 
     def spawn(
@@ -184,7 +184,7 @@ def test_demo_makes_a_project_whose_check_is_green_and_whose_plan_has_one_line(
         spawned.append(line)
         return real_spawn(line, cwd, {**env, "PATH": str(bin_dir)}, timeout, log)
 
-    monkeypatch.setattr(sandbox, "_spawn", spawn)
+    monkeypatch.setattr(sandbox, "spawn", spawn)
     gate = importlib.import_module("rudnik.gate")
     line, record = gate.run(f)
     log = Path(f.work) / gate.LOG
diff --git i/tests/test_gate.py w/tests/test_gate.py
index 982fed0e..abde4e67 100644
--- i/tests/test_gate.py
+++ w/tests/test_gate.py
@@ -195,7 +195,7 @@ def test_the_gate_judges_the_branch_merged_with_main_as_it_is_now(
     # Every command a sandbox runs is counted; while `clock` is set, its timeout is that many seconds.
     spawned: list[list[str]] = []
     clock: list[float] = []
-    real_spawn = sandbox._spawn  # pyright: ignore[reportPrivateUsage]
+    real_spawn = sandbox.spawn
 
     def spawn(
         line: list[str],
@@ -207,7 +207,7 @@ def test_the_gate_judges_the_branch_merged_with_main_as_it_is_now(
         spawned.append(line)
         return real_spawn(line, cwd, env, min([timeout, *clock]), log)
 
-    monkeypatch.setattr(sandbox, "_spawn", spawn)
+    monkeypatch.setattr(sandbox, "spawn", spawn)
 
     def judge() -> tuple[str, dict[str, object] | None]:
         """One gate; it writes nothing to the status and leaves no scratch folder."""
diff --git i/tests/test_gpu.py w/tests/test_gpu.py
index abdd41de..5b90e0f8 100644
--- i/tests/test_gpu.py
+++ w/tests/test_gpu.py
@@ -136,7 +136,7 @@ def test_a_spec_that_needs_a_gpu_waits_for_a_box_that_has_one(
     tick()
     waits(gpu, wsl)
     assert box.records(gpu, "take") == []
-    assert "--device=/dev/dri" in mounts._gpu("podman", conf.load())  # pyright: ignore[reportPrivateUsage]
+    assert "--device=/dev/dri" in mounts.gpu("podman", conf.load())
 
     # A found NVIDIA gpu with a CDI file naming nvidia.com/gpu under the root: the next tick takes it.
     root("nvidia", "etc/cdi/nvidia.yaml")
diff --git i/tests/test_image.py w/tests/test_image.py
index a8e18a61..e967607a 100644
--- i/tests/test_image.py
+++ w/tests/test_image.py
@@ -527,6 +527,7 @@ def test_a_node_project_runs_the_node_it_asks_for(
     assert GIT is not None
     (bin_dir / "git").symlink_to(GIT)
     sandbox = importlib.import_module("rudnik.sandbox")
+    mounts = importlib.import_module("rudnik.mounts")
     project = importlib.import_module("rudnik.project")
     asks = {
         "c": {"package.json": NODE_22},
@@ -542,7 +543,7 @@ def test_a_node_project_runs_the_node_it_asks_for(
         _ = kit.clone(origin, project.main(name), env)
         trees[name] = conf.state_dir() / name / "features" / "one"
         trees[name].mkdir(parents=True)
-    assert [sandbox.node_of(n) for n in "cdef"] == ["22", "24", None, None]
+    assert [mounts.node_of(n) for n in "cdef"] == ["22", "24", None, None]
 
     # `rudnik image c` prints the default base, the distribution's Node and then the newest 22.x from nodejs.org, its
     # sum checked; it records c's image under c alone, and c's sandbox runs it.
diff --git i/tests/test_sandbox_sweep_empty.py w/tests/test_sandbox_sweep_empty.py
index 5d2deafa..31cfbd07 100644
--- i/tests/test_sandbox_sweep_empty.py
+++ w/tests/test_sandbox_sweep_empty.py
@@ -7,7 +7,7 @@ from pathlib import Path
 
 import pytest
 
-from rudnik import sandbox
+from rudnik import sandbox, sweep
 
 # A podman on PATH: it records each call's arguments, and for `ps` prints the listing the test left beside it.
 FAKE_PODMAN = """#!{python}
@@ -27,7 +27,7 @@ UNREADABLE = ("{", "{}", "[1]")
 def test_an_empty_podman_listing_is_no_containers_and_any_other_unreadable_one_ends_nothing(
     tmp_path: Path, monkeypatch: pytest.MonkeyPatch
 ) -> None:
-    owners = sandbox._owners  # pyright: ignore[reportPrivateUsage]
+    owners = sweep.owners
 
     # Read alone: an empty or blank listing is no containers; one that is not empty and not a list of objects raises.
     for listing in EMPTY:
@@ -56,11 +56,11 @@ def test_an_empty_podman_listing_is_no_containers_and_any_other_unreadable_one_e
             json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()
         ]
 
-    sweep = sandbox._sweep  # pyright: ignore[reportPrivateUsage]
+    dead = sweep.sweep_dead
     for listing in EMPTY:
         (home / "listing").write_text(listing, encoding="utf-8")
         before = len(asked())
-        assert sweep("podman") == [], repr(listing)
+        assert dead("podman") == [], repr(listing)
         said = [argv[0] for argv in asked()[before:]]
         assert said == ["ps"], said
 
@@ -69,6 +69,6 @@ def test_an_empty_podman_listing_is_no_containers_and_any_other_unreadable_one_e
         (home / "listing").write_text(listing, encoding="utf-8")
         before = len(asked())
         with pytest.raises(sandbox.Cannot, match="cannot read"):
-            _ = sweep("podman")
+            _ = dead("podman")
         said = [argv[0] for argv in asked()[before:]]
         assert said == ["ps"], said
diff --git i/tests/test_sandbox_sweep_unjudged.py w/tests/test_sandbox_sweep_unjudged.py
index 99fc3c99..63dc9d0d 100644
--- i/tests/test_sandbox_sweep_unjudged.py
+++ w/tests/test_sandbox_sweep_unjudged.py
@@ -24,7 +24,7 @@ from test_sandbox_sweep import (
     _tree,
 )
 
-from rudnik import sandbox
+from rudnik import sandbox, sweep
 
 # The locked file's fixture, the kit's home on a fake podman, made this module's so its tests can take it.
 box = test_sandbox_sweep.box
@@ -101,7 +101,7 @@ def test_docker_s_listing_is_read_whole_and_one_it_cannot_read_ends_nothing() ->
     tab, vertical = json.dumps(f"{gone}\t"), json.dumps(f"{gone}\v")
     listing = f'"rudnik-gate-a"\t{json.dumps(gone)}\n"rudnik-gate-b"\t{vertical}\n'
 
-    assert sandbox._owners("docker", listing) == [  # pyright: ignore[reportPrivateUsage]
+    assert sweep.owners("docker", listing) == [
         ("rudnik-gate-a", gone),
         ("rudnik-gate-b", f"{gone}\v"),
     ]
@@ -111,4 +111,4 @@ def test_docker_s_listing_is_read_whole_and_one_it_cannot_read_ends_nothing() ->
         '"rudnik-gate-a"\n',
     ):
         with pytest.raises(sandbox.Cannot, match="cannot read"):
-            _ = sandbox._owners("docker", unreadable)  # pyright: ignore[reportPrivateUsage]
+            _ = sweep.owners("docker", unreadable)
diff --git i/tests/test_tree.py w/tests/test_tree.py
index 0a2f6c86..07d4d8b1 100644
--- i/tests/test_tree.py
+++ w/tests/test_tree.py
@@ -47,7 +47,7 @@ HOOKS = (
     "pre-push", "reference-transaction", "push-to-checkout", "pre-auto-gc", "post-rewrite",
     "post-index-change", "fsmonitor-watchman",
 )  # fmt: skip
-# The variable the kit's wrapper of sandbox._spawn gives every command it runs: the kind of sandbox it runs in.
+# The variable the kit's wrapper of sandbox.spawn gives every command it runs: the kind of sandbox it runs in.
 KIND_VARIABLE = "KIT_SANDBOX_KIND"
 NO_HOOKS = ("-c", "core.hooksPath=/dev/null")
 
@@ -131,8 +131,8 @@ def _push(env: dict[str, str], remote: Path, work: Path, path: str, text: str) -
 
 
 class Watch:
-    """While a build call runs: every host process that runs git naming the tree outside sandbox._spawn is a fault,
-    every _spawn says its kind to what it runs, and a trap may leave a link at out.bundle after each run in the tree.
+    """While a build call runs: every host process that runs git naming the tree outside sandbox.spawn is a fault,
+    every spawn says its kind to what it runs, and a trap may leave a link at out.bundle after each run in the tree.
     """
 
     def __init__(self, tree: Path, monkeypatch: pytest.MonkeyPatch) -> None:
@@ -143,7 +143,7 @@ class Watch:
         self.faults: list[str] = []
         self.spawned: list[tuple[str, Path | None]] = []
         self.trap: Path | None = None
-        real_spawn = sandbox._spawn  # pyright: ignore[reportPrivateUsage]
+        real_spawn = sandbox.spawn
         watch = self
 
         def spawn(
@@ -178,7 +178,7 @@ class Watch:
                 watch.seen(args, options.get("cwd"), options.get("env"))
                 super().__init__(args, *rest, **options)
 
-        monkeypatch.setattr(sandbox, "_spawn", spawn)
+        monkeypatch.setattr(sandbox, "spawn", spawn)
         monkeypatch.setattr(subprocess, "Popen", Spy)
 
     def seen(self, args: object, cwd: object, env: object) -> None:
```
