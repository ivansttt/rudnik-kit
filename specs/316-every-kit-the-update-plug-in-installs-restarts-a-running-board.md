# 316 — every kit the update plug-in installs restarts a running board

## What
The update plug-in (plugins/update; specs 112, 115, 273, 275 and 314) installs a kit in four places: the loop's switch
(`_restart`, then os.execv into the new kit), the switch's own put-back when that restart cannot run (`_switch`),
back.sh when the switched kit cannot start (spec 275), and `rudnik update --back` (spec 314, `_put_back`). Each one
replaces the loop's kit, but `rudnik-board.service` (rudnik/verbs/service.py's `UNITS["board"]`) is a process of its own:
it keeps the modules it started on. On a box with the board running, the board stays on the old kit through any number of
switches, so a release's board features (a spec like 313's `[board] names`) stay off until someone restarts it by hand.
Seen on a three-box fleet: the board process outlived two switches, from v0.2.3 to v0.2.6.

After this spec, each of the four installs restarts a running board on the kit it installed: new `_board()` runs
`systemctl --user try-restart rudnik-board.service` (`_board_argv()`, the unit named by `UNITS["board"][0]`), bounded to
the new `BOARD_SECONDS = 60` through `_run`, and ignores the result: `try-restart` restarts the unit only when it runs,
and a box without systemctl (`_run` raises NotYet: cannot start) or without the unit goes on as before.
- `_restart` calls `_board()` after `_back(...)` and before os.execv, so the board restarts on the kit just installed
  and doctor-proved.
- `_switch`, when the restart could not run and the put-back install succeeded, returns `_board()`, so the board is on
  the old kit again.
- back.sh gains `timeout 60 systemctl --user try-restart rudnik-board.service || true` after its install line, the 60
  being `BOARD_SECONDS`: back.sh runs with `set -e` and no `_run` around it, so `timeout` keeps the same bound there, and
  `|| true` keeps a failed, hung (124) or missing restart from stopping the reject, log and delete lines after it.
- `_put_back` calls `_board()` after `_reject`; its printed line is unchanged (the loop is still the owner's to restart).

A refused or failed pass (nothing installed) and a pass that only proves a release restart nothing.

tests/test_update_release.py's `Stand` gains a stand-in `systemctl` in tmp/bin (first on the kit home's PATH) that
records its arguments, read by `Stand.systemctl_runs()`, so no walk restarts a board the host runs. The kit home's PATH
ends in the host's (tests/kit.py), so the board walk's box without systemctl does not just delete the stand-in: it sets
the kit home's PATH to tmp/bin and a folder of links to the git and cat the walk runs, and checks that `shutil.which`
finds no systemctl on it. The plug-in lives under plugins/, which tests/test_module_budget.py does not count, so the spec
carries no grant.

The change is exactly the diff below (tried on rudnik-core ca17aa96; tests/test_update_board.py and
tests/test_update_byhand_back.py fail at the base, the board walk with `[[]] != [['--user try-restart
rudnik-board.service']]`, and pass with the change; tests/test_update_*.py, test_module_budget.py, test_service.py and
test_readme.py pass; ruff check and format clean; `tools/privacy.py` clean on the four files the diff touches).

## Acceptance
- [x] tests/test_update_board.py's new `test_a_switch_and_each_put_back_restart_a_running_board` passes. Proving v0.2.0
  by hand runs no systemctl. The loop's tick switches v0.1.0 to v0.2.0, and when os.execv is called the stand's systemctl
  has run exactly once, `--user try-restart rudnik-board.service`. back.sh, run by /bin/sh with the stand's folder and
  /usr/bin:/bin as PATH, holds the line `timeout 60 systemctl --user try-restart rudnik-board.service || true`, exits 0,
  logs `put-back` and runs it a second time. With os.execv raising ENOEXEC, the switch
  prints `restart failed`, puts back at once, and the runs number four (one before the restart, one after the put-back).
  With the stand-in removed and the kit home's PATH holding no systemctl (`shutil.which` finds none), the switch still
  prints `-> v0.2.0` and execs. It fails at the base.
- [x] tests/test_update_byhand_back.py's `test_by_hand_back_puts_the_release_it_switched_from_back_and_rejects_the_running_one`
  passes with its new check: after the switch and the by-hand put-back the stand's systemctl ran exactly twice (the refused
  and failed passes before it ran none). It fails at the base.
- [x] tests/test_update_back.py, test_update_switch.py, test_update_release.py, test_update_trial.py,
  test_update_putback.py, test_module_budget.py, test_service.py and test_readme.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the switch and put-backs as tests/test_update_back.py and test_update_byhand_back.py walk them, with
  tests/test_update_release.py's `Box` and `Stand`.

## Files
plugins/update/rudnik_update/__init__.py
tests/test_update_release.py
tests/test_update_board.py
tests/test_update_byhand_back.py

## Depends on
-

## Out of scope
- A Mac, where the board is a launchd agent (spec 289): `systemctl` cannot start there, `_board()` does nothing, and the
  board is restarted by hand as before.
- Restarting the loop from `--back` (spec 314 leaves that to the owner) or any unit but the board.
- Waiting for the restarted board to answer: `try-restart` returns once systemd has restarted it.

## Exactly
```diff
diff --git i/plugins/update/rudnik_update/__init__.py w/plugins/update/rudnik_update/__init__.py
index c476f46..22c1dec 100644
--- i/plugins/update/rudnik_update/__init__.py
+++ w/plugins/update/rudnik_update/__init__.py
@@ -3,7 +3,8 @@
 The loop's tick also switches the box to a proved release when it is idle, and puts the running release back when the
 new one fails (spec 115). With other boxes on the board, one box goes first (spec 273): the rest switch once its
 cards have shown the release an hour clean. `rudnik update --back` puts back by hand the release this box last switched
-from, for a switched kit that started and then misbehaved (spec 314).
+from, for a switched kit that started and then misbehaved (spec 314). Each of these installs restarts a running
+rudnik-board.service, so the board runs the kit installed rather than the one it started on (spec 316).
 """
 
 import fcntl
@@ -15,12 +16,14 @@ import shutil
 import subprocess
 import sys
 import time
+from contextlib import suppress
 from datetime import UTC, datetime
 from importlib import metadata
 from pathlib import Path
 from urllib.parse import unquote, urlparse
 
 from rudnik import cli, conf, feature, project
+from rudnik.verbs.service import UNITS
 from rudnik.verbs.version import declared_version
 
 DOCTOR_SECONDS = 300
@@ -30,6 +33,7 @@ SWITCH_SECONDS = 300
 PASS_SECONDS = 3600
 # How long another box runs a release clean, as this box saw it on the board, before this box takes it (spec 273).
 TRIAL_SECONDS = 3600
+BOARD_SECONDS = 60
 ONE = "one"  # <state>/update/one: `rudnik update --one` made this box the next release's trial box
 BACK = "back.sh"  # <state>/update/back.sh: the put-back rudnik-back.service runs when a switched kit cannot start (spec 275)
 CARRIED_ENV = (
@@ -171,6 +175,7 @@ def _put_back(checkout: Path, folder: Path) -> None:
     if failed is not None:
         raise CannotRun(f"put back failed: {failed}")
     _reject(folder, running)
+    _board()
     line = f"{old} put back and {running} rejected; restart the loop to run it: systemctl --user restart rudnik.service"
     _say(folder, str(last["from"]), running, "put-back", line)
 
@@ -404,7 +409,7 @@ def _switch(checkout: Path, folder: Path, running: str, tag: str) -> None:
     failed = _install(folder / old / "tree", carried)
     _say(folder, running, tag, *outcome)
     if failed is None:
-        return None
+        return _board()
     print(f"update: put back failed: {failed}; the loop stops")
     _flush()
     os._exit(1)
@@ -430,6 +435,7 @@ def _restart(
     # The trial is spent: the next release waits for the board again (spec 273).
     (folder / ONE).unlink(missing_ok=True)
     _back(folder, running, tag, carried)
+    _board()
     _flush()
     try:
         os.execv(rudnik, [str(rudnik), *sys.argv[1:]])
@@ -440,8 +446,9 @@ def _restart(
 
 def _back(folder: Path, running: str, tag: str, carried: list[Path]) -> None:
     """Spec 275: <state>/update/back.sh, the put-back rudnik-back.service runs when the kit switched to cannot start. It
-    installs the running release from its tree with this process's PATH and uv folders, rejects tag, logs `put-back` and
-    deletes itself; the switched kit's first loop tick deletes it unrun."""
+    installs the running release from its tree with this process's PATH and uv folders, restarts a running board within
+    BOARD_SECONDS (spec 316), rejects tag, logs `put-back` and deletes itself; the switched kit's first loop tick deletes
+    it unrun."""
     old, script = f"v{running}", folder / BACK
     env = "".join(
         f"export {name}={shlex.quote(os.environ[name])}\n"
@@ -452,6 +459,7 @@ def _back(folder: Path, running: str, tag: str, carried: list[Path]) -> None:
     text = (
         f"#!/bin/sh\n# rudnik-back.service (spec 275): {tag} could not start; {old} back.\nset -e\n{env}"
         f"{shlex.join(_install_argv(folder / old / 'tree', carried))}\n"
+        f"{shlex.join(['timeout', str(BOARD_SECONDS), *_board_argv()])} || true\n"
         f"echo {tag} >> {shlex.quote(str(folder / 'rejected'))}\n"
         f'printf {shlex.quote(entry + chr(10))} "$(date -u +%Y-%m-%dT%H:%M:%S+00:00)" >> {shlex.quote(str(folder / "log.jsonl"))}\n'
         f"rm -f -- {shlex.quote(str(script))}\n"
@@ -459,6 +467,17 @@ def _back(folder: Path, running: str, tag: str, carried: list[Path]) -> None:
     conf.write_atomic(script, text)
 
 
+def _board_argv() -> list[str]:
+    return ["systemctl", "--user", "try-restart", UNITS["board"][0]]
+
+
+def _board() -> None:
+    """Spec 316: a running rudnik-board.service restarted, so the board runs the kit just installed; a box with no such unit
+    running, or no systemctl, is left as it is."""
+    with suppress(NotYet):
+        _ = _run(_board_argv(), BOARD_SECONDS)
+
+
 def _install_argv(tree: Path, carried: list[Path]) -> list[str]:
     """`uv tool install` of tree with its carried plug-ins."""
     argv = ["uv", "tool", "install", "--force", str(tree)]
diff --git i/tests/test_update_board.py w/tests/test_update_board.py
new file mode 100644
index 0000000..7968935
--- /dev/null
+++ w/tests/test_update_board.py
@@ -0,0 +1,121 @@
+"""Every install the update plug-in makes restarts a running board on the kit installed (spec 316).
+
+The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported; `systemctl` is
+the stand's, which records its arguments. The loop's pass is the plug-in's `rudnik.ticks` entry point `update`, ticked as
+the loop ticks it, in a process whose sys.argv is `rudnik run`; os.execv is stubbed to record the systemctl runs at its
+call and return, as if the new kit had started. back.sh is run as rudnik-back.service runs it, by /bin/sh, with the
+stand's folder and /usr/bin:/bin as its PATH."""
+
+import errno
+import os
+import shutil
+import subprocess
+import sys
+from pathlib import Path
+
+import pytest
+
+HERE = Path(__file__).resolve().parent
+if str(HERE) not in sys.path:
+    sys.path.insert(0, str(HERE))
+
+from test_update_release import PROVED, Box  # pyright: ignore[reportImplicitRelativeImport]
+
+from rudnik import cli
+
+PROJECT = "demo"
+RESTART = "--user try-restart rudnik-board.service"
+
+
+def test_a_switch_and_each_put_back_restart_a_running_board(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
+) -> None:
+    box = Box(tmp_path, monkeypatch)
+    stand = box.stand
+    tools = (box.tmp / "tools").resolve()
+    tools.mkdir()
+    box.env["UV_TOOL_BIN_DIR"] = str(tools)
+    execs: list[list[str]] = []
+
+    def execv(_path: str, _args: list[str]) -> None:
+        execs.append(stand.systemctl_runs())
+
+    monkeypatch.setattr(os, "execv", execv)
+    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])
+
+    def fresh(name: str) -> Path:
+        """A state folder of its own with project demo in it, and v0.2.0 proved there by hand; its back.sh path."""
+        box.state = box.tmp / name
+        box.updates = box.state / "update"
+        box.env["RUDNIK_STATE"] = str(box.state)
+        main = box.state / PROJECT / "main"
+        main.mkdir(parents=True)
+        _ = box.git(main, "init", "-q")
+        code, said = box.update(capsys)
+        assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
+        return box.updates / "back.sh"
+
+    def tick() -> str:
+        """One loop pass an hour after the last: the plug-in's `update` tick; what it printed."""
+        stamp = box.updates / "stamp"
+        then = stamp.stat().st_mtime - 3660
+        os.utime(stamp, (then, then))
+        _ = capsys.readouterr()
+        with box.use():
+            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
+            assert len(found) == 1, f"no rudnik.ticks entry point update: {found}"
+            found[0].load().tick(PROJECT)
+        said = capsys.readouterr()
+        return said.out + said.err
+
+    # Proving a release installs nothing for the board: no restart.
+    back = fresh("state-one")
+    assert stand.systemctl_runs() == [], stand.systemctl_runs()
+
+    # The switch restarts the board once the new kit is installed, before the new kit runs in the loop's place.
+    said = tick()
+    assert "-> v0.2.0" in said and execs == [[RESTART]], (said, execs)
+
+    # back.sh, run as rudnik-back.service runs it, restarts the board again once it has put the old kit back, within the
+    # bound _board() keeps, and goes on to reject and log whatever the restart did.
+    assert (
+        "\ntimeout 60 systemctl --user try-restart rudnik-board.service || true\n"
+        in back.read_text(encoding="utf-8")
+    )
+    done = subprocess.run(
+        ["/bin/sh", str(back)],
+        env={"PATH": f"{box.tmp / 'bin'}:/usr/bin:/bin", "HOME": box.env["HOME"]},
+        capture_output=True,
+        text=True,
+        timeout=60,
+        check=False,
+    )
+    assert done.returncode == 0, done.stdout + done.stderr
+    assert stand.systemctl_runs() == [RESTART, RESTART], stand.systemctl_runs()
+    assert box.log()[-1]["result"] == "put-back", box.log()
+
+    # A restart that cannot run: the switch puts the old kit back at once and restarts the board on it too.
+    def cannot(path: str, _args: list[str]) -> None:
+        raise OSError(errno.ENOEXEC, os.strerror(errno.ENOEXEC), path)
+
+    monkeypatch.setattr(os, "execv", cannot)
+    _ = fresh("state-two")
+    said = tick()
+    assert "restart failed" in said, said
+    assert stand.systemctl_runs() == [RESTART] * 4, stand.systemctl_runs()
+
+    # A box with no systemctl: the kit home's PATH is the stand's folder and one holding links to the git and cat the walk
+    # runs, so no systemctl can start; the switch goes on, as before.
+    monkeypatch.setattr(os, "execv", execv)
+    (box.tmp / "bin" / "systemctl").unlink()
+    alone = box.tmp / "no-systemctl"
+    alone.mkdir()
+    for name in ("git", "cat"):
+        found = shutil.which(name, path=box.env["PATH"])
+        assert found is not None, name
+        (alone / name).symlink_to(found)
+    box.env["PATH"] = f"{box.tmp / 'bin'}:{alone}"
+    assert shutil.which("systemctl", path=box.env["PATH"]) is None, box.env["PATH"]
+    _ = fresh("state-three")
+    said = tick()
+    assert "-> v0.2.0" in said and len(execs) == 2, (said, execs)
diff --git i/tests/test_update_byhand_back.py w/tests/test_update_byhand_back.py
index c93e229..c787eac 100644
--- i/tests/test_update_byhand_back.py
+++ w/tests/test_update_byhand_back.py
@@ -132,6 +132,9 @@ def test_by_hand_back_puts_the_release_it_switched_from_back_and_rejects_the_run
         "v0.2.0",
     ), entry
     assert len(execs) == 1, execs
+    # The switch and this put-back each restarted a running board; the refused and failed passes did not (spec 316).
+    board = ["--user try-restart rudnik-board.service"] * 2
+    assert stand.systemctl_runs() == board, stand.systemctl_runs()
 
     # The last move in the log is now that put-back: a second --back finds no switch to put back, installs nothing, rejects nothing.
     calls = len(stand.uv_calls())
diff --git i/tests/test_update_release.py w/tests/test_update_release.py
index 03a6144..62d2a65 100644
--- i/tests/test_update_release.py
+++ w/tests/test_update_release.py
@@ -83,6 +83,13 @@ echo '{red}'
 exit 1
 """
 
+# The stand-in systemctl (spec 316): each run is a line of stand/systemctl (its arguments); it exits 0. It keeps a switch in
+# a walk from restarting a board the host runs.
+_SYSTEMCTL = """#!/bin/sh
+printf '%s\\n' "$*" >> {runs}
+exit 0
+"""
+
 
 # Another process holding the update lock until its stdin closes: it prints `held` once it has it.
 _HOLDER = """import fcntl, sys
@@ -94,7 +101,8 @@ sys.stdin.read()
 
 
 class Stand:
-    """The stand-ins under tmp/stand: `uv` in tmp/bin (first on the kit home's PATH) and the `rudnik` it makes."""
+    """The stand-ins under tmp/stand: `uv` and `systemctl` in tmp/bin (first on the kit home's PATH) and the `rudnik` uv
+    makes."""
 
     def __init__(self, tmp: Path) -> None:
         self.folder: Path = (Path(tmp) / "stand").resolve()
@@ -116,6 +124,12 @@ class Stand:
             _UV.format(python=sys.executable, stand=str(self.folder)), encoding="utf-8"
         )
         uv.chmod(0o755)
+        systemctl = uv.parent / "systemctl"
+        _ = systemctl.write_text(
+            _SYSTEMCTL.format(runs=shlex.quote(str(self.folder / "systemctl"))),
+            encoding="utf-8",
+        )
+        systemctl.chmod(0o755)
         self.doctor("green")
 
     def doctor(self, verdict: str) -> None:
@@ -140,6 +154,11 @@ class Stand:
             json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()
         ]
 
+    def systemctl_runs(self) -> list[str]:
+        """Each run of the stand-in systemctl: its arguments, one line."""
+        runs = self.folder / "systemctl"
+        return runs.read_text(encoding="utf-8").splitlines() if runs.exists() else []
+
     def doctor_runs(self) -> list[str]:
         """Each run of a stand-in rudnik: its path and arguments, one line."""
         doctors = self.folder / "doctors"
```
