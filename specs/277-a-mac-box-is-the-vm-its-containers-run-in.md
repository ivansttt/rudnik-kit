# A Mac box is the VM its containers run in: its machine is read from its own tools, and doctor asks it no Linux fix

## What
`./install.sh --yes --join` on a Mac runs `rudnik init` (which detects the machine) and `rudnik doctor`. Today both read
Linux files: on macOS there is no /etc/os-release, no /proc/meminfo and no /etc/subuid, so the machine has 0 GB of
memory (the limits then give a gate and a build nothing) and doctor misses `subids` and `cgroup` with Linux-only fixes
(`usermod`, a systemd drop-in), so the install stops. A Mac's containers run in a Linux VM: podman machine's or Docker
Desktop's. With this change, on macOS (`platform.system() == "Darwin"`):

- `detect.machine` reads the Mac from its own tools: os `macOS` at `sw_vers -productVersion`, the kernel from
  `platform.release()`, wsl False, no GPU a container gets (`none`), and the cores and memory of the VM the runtime
  runs (`podman info --format "{{.Host.CPUs}} {{.Host.MemTotal}}"`, `docker info --format "{{.NCPU}} {{.MemTotal}}"`),
  since that VM is what a gate and a build get. With no runtime, the Mac's own (`os.cpu_count()`, `sysctl -n hw.memsize`).
  The tree under `root` is not read on a Mac.
- doctor's two rootless-podman checks (`subids`, `cgroup`) are ok on a Mac whose runtime is podman, with one line that
  says the VM holds them, instead of a Linux fix.

What only a real Mac proves (the gate has no Mac; the walk stubs `platform.system`, `sw_vers`, `sysctl`, `podman` and
`docker`): that `podman info --format` on macOS answers with the machine's CPUs and memory as the stub does (podman's
Go template names, read from its docs), that the sandbox's mounts and `--userns=keep-id` work through podman machine,
and doctor's `image` and `sandbox` proofs there.

In rudnik/detect.py, directly below `UNKNOWN_VERSION = "?"`:
```
# A Mac's container VM, as its runtime reports it: cores, then memory in bytes (spec 277).
MAC_ASK = {"podman": "{{.Host.CPUs}} {{.Host.MemTotal}}", "docker": "{{.NCPU}} {{.MemTotal}}"}  # fmt: skip
```
and directly above `machine`:
```
def _mac() -> Table:
    """A Mac (spec 277): its containers run in the runtime's Linux VM, so its cores and memory are the VM's (podman
    machine's or Docker Desktop's); with no runtime, the Mac's own."""
    runtime = _runtime()
    asked = _answer(RUNTIME_SECONDS, runtime, "info", "--format", MAC_ASK[runtime]) if runtime in MAC_ASK else None  # fmt: skip
    cores, memory = [*map(_whole, (asked or "").split()), None, None][:2]
    memory = memory or _whole(_answer(RUNTIME_SECONDS, "sysctl", "-n", "hw.memsize") or "") or 0  # fmt: skip
    version = (_answer(RUNTIME_SECONDS, "sw_vers", "-productVersion") or "unknown").strip()  # fmt: skip
    return {"os": "macOS", "version": version, "kernel": platform.release(), "wsl": False, "arch": platform.machine(),
            "box": socket.gethostname().split(".")[0], "cores": cores or os.cpu_count() or 1,
            "ram_gb": memory // BYTES_PER_GB, "disk_free_gb": _disk_free_gb(), "gpu": "none", "runtime": runtime}  # fmt: skip
```
`machine`'s docstring becomes `What the box is, read from the files under root and the tools on PATH; a Mac's from its
own tools (spec 277).` and its body starts with:
```
    if platform.system() == "Darwin":
        return _mac()
```

In rudnik/verbs/doctor.py (the trial's diff):
```diff
diff --git i/rudnik/verbs/doctor.py w/rudnik/verbs/doctor.py
index 339f34ee..35462bb2 100644
--- i/rudnik/verbs/doctor.py
+++ w/rudnik/verbs/doctor.py
@@ -61,6 +61,7 @@ MODULES = Path("/usr/lib/modules")
 SUBIDS_LEAST, SUBIDS_FROM = 65536, 100000
 SUBIDS_ROW = re.compile(r"([^:]+):(\d+):(\d+)", re.ASCII)
 NOT_ROOTLESS = "not a rootless podman box"
+MAC_VM = "podman runs in its machine's Linux VM on macOS: the VM holds the ids and cgroups (spec 277)"
 LINGER = "lingering is off, so the loop stops at logout: sudo loginctl enable-linger "
 DELEGATE = (
     "sudo mkdir -p /etc/systemd/system/user@.service.d && printf '[Service]\\nDelegate=cpu cpuset io memory pids\\n'"
@@ -202,6 +203,8 @@ def _podman(prove: Callable[[], Proof]) -> Proof:
     machine = conf.load().get("machine")
     runtime = machine.get("runtime") if conf.is_table(machine) else None
     rootless = conf.load().get("sandbox") != "none" and runtime == "podman"
+    if rootless and machine.get("os") == "macOS":  # pyright: ignore[reportOptionalMemberAccess]
+        return True, MAC_VM
     return prove() if rootless else (True, NOT_ROOTLESS)
 
 
```

## Acceptance
- [x] `test_a_machine_is_read_from_its_files_and_its_tools` (tests/test_detect.py) is extended as the diff below, directly
  after the empty-tree block: a Mac with podman (4 cores, 8 GB), then Docker Desktop (6, 16), then no runtime (the Mac's
  own cores and `sysctl`'s 32 GB); then doctor's `_podman` on a found machine whose os is macOS is ok with `MAC_VM` for
  `_subids` and `_cgroup`, and on Ubuntu still runs the proof.
- [x] tests/test_detect.py, tests/test_doctor.py, tests/test_doctor_misses.py, tests/test_init.py and
  tests/test_module_budget.py pass.
- [x] The line grant is spec 262's file: a new `tests/grants/277-a-mac-box-is-the-vm-its-containers-run-in.txt` reads exactly `rudnik +20 a Mac box read from its container VM, and doctor asks it no Linux fix` and a newline (the trial
  grew rudnik/detect.py by 17 and rudnik/verbs/doctor.py by 3 after `just fmt`). tests/test_module_budget.py does not
  change.

The walk's change (tests/test_detect.py):
```diff
diff --git i/tests/test_detect.py w/tests/test_detect.py
index 57fa9684..e77b3170 100644
--- i/tests/test_detect.py
+++ w/tests/test_detect.py
@@ -2,6 +2,7 @@
 
 import ast
 import importlib
+import os
 import sys
 import tomllib
 from pathlib import Path
@@ -134,6 +135,58 @@ def test_a_machine_is_read_from_its_files_and_its_tools(
     nothing = detect.machine(str(empty))
     assert nothing["wsl"] is False
 
+    # A Mac (spec 277): platform.system() says Darwin, and the tree is not read. Its cores and memory are the container VM's:
+    # podman machine's from `podman info --format`, else Docker Desktop's from `docker info --format`, else the Mac's own
+    # (os.cpu_count() and `sysctl -n hw.memsize`). Its os is macOS at sw_vers's version; it has no GPU a container gets.
+    _tool(tools, "sw_vers", "echo 15.1")
+    _tool(tools, "sysctl", "echo 34359738368")
+    podman = _tool(
+        tools,
+        "podman",
+        'case "$*" in *--format*) echo "4 8589934592" ;; *) echo host ;; esac',
+    )
+    with monkeypatch.context() as patch:
+        patch.setattr(detect.platform, "system", lambda: "Darwin")
+        mac = detect.machine(str(tree))
+        assert set(mac) == MACHINE_KEYS, mac
+        assert (mac["os"], mac["version"], mac["wsl"], mac["gpu"]) == (
+            "macOS",
+            "15.1",
+            False,
+            "none",
+        )
+        assert (mac["runtime"], mac["cores"], mac["ram_gb"]) == ("podman", 4, 8), mac
+        podman.unlink()
+        _tool(
+            tools,
+            "docker",
+            'case "$*" in *--format*) echo "6 17179869184" ;; *) echo host ;; esac',
+        )
+        mac = detect.machine(str(tree))
+        assert (mac["runtime"], mac["cores"], mac["ram_gb"]) == ("docker", 6, 16), mac
+        (tools / "docker").unlink()
+        mac = detect.machine(str(tree))
+        assert (mac["runtime"], mac["cores"], mac["ram_gb"]) == (
+            "none",
+            os.cpu_count() or 1,
+            32,
+        ), mac
+
+    # On a Mac whose runtime is podman, doctor asks no Linux fix of its subordinate ids or cgroups: the VM holds them.
+    doctor = importlib.import_module("rudnik.verbs.doctor")
+    conf = importlib.import_module("rudnik.conf")
+    conf.found_path().parent.mkdir(parents=True, exist_ok=True)
+    conf.found_path().write_text(
+        '[machine]\nos = "macOS"\nruntime = "podman"\n', encoding="utf-8"
+    )
+    for proof in (doctor._subids, doctor._cgroup):  # pyright: ignore[reportPrivateUsage]
+        assert doctor._podman(proof) == (True, doctor.MAC_VM), proof  # pyright: ignore[reportPrivateUsage]
+    conf.found_path().write_text(
+        '[machine]\nos = "Ubuntu"\nruntime = "podman"\n', encoding="utf-8"
+    )
+    assert doctor._podman(lambda: (False, "kit-linux-fix")) == (False, "kit-linux-fix")  # pyright: ignore[reportPrivateUsage]
+    conf.found_path().unlink()
+
     # `rudnik machine`, under the kit's home and its PATH, on this box: both tables as TOML, and no file written.
     monkeypatch.setenv("PATH", env["PATH"])
     cli = importlib.import_module("rudnik.cli")
```

## Inputs
- what: the Mac's own tools (sw_vers, sysctl) and its runtime's info, as the walk's stand-ins answer
- from: this box

## Files
- rudnik/detect.py
- rudnik/verbs/doctor.py
- tests/test_detect.py
- tests/grants/277-a-mac-box-is-the-vm-its-containers-run-in.txt

## Depends on
-

## Size
+20 under rudnik/, +53 in the walk. A trial build on main passed `just check`: 467 tests. The diff only grows: a box kind
nobody read.

## Out of scope
- `rudnik service` on macOS (launchd instead of systemd): the next spec.
- A WSL box: it is Linux and reads as one today (`wsl` from /proc/version); the WSL spec names systemd's switch.
- The image on an Apple-silicon Mac, whose VM is arm64: only a real Mac shows whether the image and the CLIs in it build
  there.
- install.sh on macOS: it already probes python3, git and podman or docker by `--version` and reads /etc/os-release only
  for its install hints, which a Mac does not have (it then prints none).
