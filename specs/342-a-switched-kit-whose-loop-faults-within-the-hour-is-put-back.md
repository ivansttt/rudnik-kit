# 342 — a switched kit whose loop faults within the hour is put back

## What
The update plug-in switches the loop to a proved release (`_restart`: install, doctor, os.execv) and has two ways back.
back.sh (spec 275) runs when the switched kit cannot start: rudnik-back.service is the loop unit's OnFailure, and the
switched kit's first loop tick deletes back.sh. `rudnik update --back` (spec 314, `_put_back`) is the owner's, by hand.
So a kit that starts, ticks once and then faults leaves no put-back. The loop exits non-zero, systemd restarts it
(rudnik.service has `Restart=on-failure`), each start ticks again, and the box runs the faulty release until someone
notices.

After this spec, the loop puts such a kit back itself. A fault is defined exactly: systemd restarted the loop's unit
(rudnik.service, `UNITS["run"][0]`; its `NRestarts` as `systemctl --user show -p NRestarts --value` prints it) at
least the new `FAULTS = 2` times more than it had at the switch, within the new `WATCH_SECONDS = 3600` of the switch. The
os.execv of the switch keeps the process, so the switch itself is no restart.
- New `_restarts()` reads that count through `_run`, bounded to `BOARD_SECONDS`. It returns None when systemctl cannot
  start, exits non-zero, or prints no number.
- `_restart`, after `_back(...)` and before os.execv, writes <state>/update/watch.json (the new `WATCH`) with
  `conf.write_atomic`: `{"to": tag, "at": time.time(), "restarts": n}`. A box where `_restarts()` is None gets no watch.
  When the os.execv fails, the watch is deleted with back.sh.
- `tick`, in the loop process only (`sys.argv[1:2] == ["run"]`) and before the hourly stamp, calls the new `_watch()`.
  - With no watch.json it does nothing. One that does not parse, is `WATCH_SECONDS` old or more, or names a release other
    than the running one (`declared_version()`) is deleted.
  - Otherwise, with `_restarts()` at least `FAULTS` past the watch's count, it deletes the watch and prints `update: <tag>
    faulted: rudnik.service restarted <k> times since the switch`.
  - It then puts back through `_guarded(in_loop=False, back=True)`, `rudnik update --back`'s own path (`_put_back`): it
    installs the release switched from out of its tree with the carried plug-ins, rejects the running release, restarts
    a running board and logs `put-back`.
  - When that returns 0, os.execv runs `_installed()` in the loop process's place, so the loop runs the kit put back.
  - When that os.execv fails (OSError), the kit put back is installed but this process still runs the faulty one. It
    prints `update: <tag> put back; restart failed: <strerror>; the loop stops for systemd to start the kit put back`
    and ends with `os._exit(1)`, as `_switch` ends the loop when its own put-back fails. rudnik.service's
    `Restart=on-failure` then starts its ExecStart, the installed rudnik: the kit put back. A plain SystemExit would not
    do, since the loop's `_extensions` catches it among `cli.PLUGIN_FAULTS`. The failure is never swallowed.
  - A put-back refused (`CannotRun`, printed) leaves the faulty kit running, as before this spec.

tests/test_update_release.py's stand-in systemctl answers `show` with the contents of stand/restarts (0 when there is
none) and does not record it, so `Stand.systemctl_runs()` still lists only the board restarts. The plug-in lives under
plugins/, which tests/test_module_budget.py does not count, so the spec carries no grant.

The change is exactly the diff below. Except for the os.execv-failure branch in `_watch`, it was tried on rudnik-core
030dfa5c with spec 341's diff applied (before 341 gained its `CHECKS` re-run, which touches none of these hunks' lines
but `_tests`). The walk cannot reach that branch, because its os.execv stub returns. tests/test_update_watch.py fails at
the base: the switch writes no watch.json (`assert False` where `.../update/watch.json.is_file`). It passes with the
change. tests/test_update_*.py, test_module_budget.py, test_privacy*.py, test_spec*.py and test_readme.py pass. ruff
check and format are clean, and `tools/privacy.py` is clean on the files the diff touches.

## Acceptance
- [x] tests/test_update_watch.py's new `test_a_switched_kit_whose_loop_restarts_twice_within_the_hour_is_put_back` passes.
  - With the stand's restarts at 3, the loop's tick switches v0.1.0 to v0.2.0 (one os.execv) and leaves watch.json naming
    `v0.2.0` and 3 restarts.
  - The switched kit then runs from the v0.2.0 tree. A watch aged 3700 s with restarts at 9 is deleted: nothing is
    printed as faulted, installed or rejected.
  - The watch restored, restarts at 4 (one since the switch) is no fault: the watch stays, nothing is installed.
  - At 5, the tick prints `update: v0.2.0 faulted: rudnik.service restarted 2 times since the switch` and `v0.1.0 put
    back`. One `uv tool install` names the v0.1.0 tree and not v0.2.0's, `rejected` is `["v0.2.0"]` and the log gains
    one `put-back` from 0.1.0 to v0.2.0.
  - os.execv ran the installed rudnik twice in all, watch.json is gone, and the stand's systemctl ran only the two board
    restarts.
  - It fails at the base.
- [x] `_watch`'s os.execv after a put-back that returned 0 is not wrapped in `suppress`. An OSError from it prints `update:
  <tag> put back; restart failed: <strerror>; the loop stops for systemd to start the kit put back` and calls
  `os._exit(1)`, as the diff below has it.
- [x] tests/test_update_release.py, test_update_switch.py, test_update_back.py, test_update_trial.py,
  test_update_putback.py, test_update_byhand_back.py, test_update_board.py and test_update_tests.py pass.
- [x] test_module_budget.py, test_privacy*.py, test_spec*.py and test_readme.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the switch and the switched kit as tests/test_update_byhand_back.py walks them, with tests/test_update_release.py's
  `Box` and `Stand`.

## Files
- plugins/update/rudnik_update/__init__.py
- tests/test_update_release.py
- tests/test_update_watch.py

## Depends on
- 341-a-release-is-proved-only-when-its-own-tests-pass-in-the-sandbox

## Out of scope
- A manual `systemctl --user restart rudnik.service` resets systemd's NRestarts below the watch's count. Faults after it
  are then missed until the count passes it again. The miss errs toward keeping the release; a baseline that follows the
  reset is a follow-up.
- Faults that do not restart the loop: a loop that stays up but fails its projects, a hung loop, or a red board. The
  by-hand `--back` stays for those.
- A box without systemd (a Mac, spec 289): `_restarts()` is None and no watch is written.
- A watch whose put-back cannot take the update lock (a by-hand pass is running) is spent; the faulty kit runs on.
- A walk of the os.execv-failure branch after a put-back. The lock is at its two tests, and `_switch`'s own `os._exit(1)`
  ending is walked by tests/test_update_switch.py.

## Exactly
```diff
diff --git i/plugins/update/rudnik_update/__init__.py w/plugins/update/rudnik_update/__init__.py
index eb8e47e2..057aa4a8 100644
--- i/plugins/update/rudnik_update/__init__.py
+++ w/plugins/update/rudnik_update/__init__.py
@@ -5,7 +5,8 @@ new one fails (spec 115). With other boxes on the board, one box goes first (spe
 cards have shown the release an hour clean. `rudnik update --back` puts back by hand the release this box last switched
 from, for a switched kit that started and then misbehaved (spec 314). Each of these installs restarts a running
 rudnik-board.service, so the board runs the kit installed rather than the one it started on (spec 316). A release is
-proved only when its own tests pass in the sandbox, as the gate runs a project's (spec 341).
+proved only when its own tests pass in the sandbox, as the gate runs a project's (spec 341). A switched kit whose loop
+faults soon after the switch is put back by the loop itself (spec 342).
 """
 
 import fcntl
@@ -38,6 +39,10 @@ TRIAL_SECONDS = 3600
 BOARD_SECONDS = 60
 # The bound on a release's own tests (spec 341).
 TESTS_SECONDS = 3600
+# A switched kit's loop that systemd restarts FAULTS times within WATCH_SECONDS of the switch is put back (spec 342).
+WATCH_SECONDS = 3600
+FAULTS = 2
+WATCH = "watch.json"  # <state>/update/watch.json: the release switched to, when, and the loop's restarts then (spec 342)
 ONE = "one"  # <state>/update/one: `rudnik update --one` made this box the next release's trial box
 BACK = "back.sh"  # <state>/update/back.sh: the put-back rudnik-back.service runs when a switched kit cannot start (spec 275)
 CARRIED_ENV = (
@@ -79,6 +84,8 @@ def tick(_project: str) -> None:
     """The loop's pass, one an hour at most however many projects tick it; only the loop process (`rudnik run`) switches."""
     # This loop ticks, so the kit it runs did start: no put-back is owed for it (spec 275).
     (_folder() / BACK).unlink(missing_ok=True)
+    if sys.argv[1:2] == ["run"]:
+        _watch()
     stamp = _folder() / "stamp"
     if stamp.exists() and 0 <= time.time() - stamp.stat().st_mtime < PASS_SECONDS:
         return
@@ -487,12 +494,17 @@ def _restart(
     # The trial is spent: the next release waits for the board again (spec 273).
     (folder / ONE).unlink(missing_ok=True)
     _back(folder, running, tag, carried)
+    restarts = _restarts()
+    if restarts is not None:
+        watch = {"to": tag, "at": time.time(), "restarts": restarts}
+        conf.write_atomic(folder / WATCH, json.dumps(watch))
     _board()
     _flush()
     try:
         os.execv(rudnik, [str(rudnik), *sys.argv[1:]])
     except OSError as err:
         (folder / BACK).unlink(missing_ok=True)
+        (folder / WATCH).unlink(missing_ok=True)
         return "not-yet", f"{tag} not yet: restart failed: {err.strerror}"
 
 
@@ -519,6 +531,63 @@ def _back(folder: Path, running: str, tag: str, carried: list[Path]) -> None:
     conf.write_atomic(script, text)
 
 
+def _watch() -> None:
+    """Spec 342: the loop's fault check. A switched kit whose loop unit systemd has restarted FAULTS times or more since the
+    switch (rudnik.service's NRestarts past the count watch.json took then), within WATCH_SECONDS of it, is put back as
+    `rudnik update --back` puts it back, and the loop process then runs the release put back; when its os.execv fails, the
+    loop ends (os._exit(1)) and systemd starts the installed kit, the one put back. A watch.json past that time, of another
+    release or unreadable is deleted."""
+    path = _folder() / WATCH
+    if not path.is_file():
+        return
+    try:
+        watch = json.loads(path.read_text(encoding="utf-8"))
+        to, at, restarts = str(watch["to"]), float(watch["at"]), int(watch["restarts"])
+    except (ValueError, TypeError, KeyError):
+        return path.unlink(missing_ok=True)
+    if not 0 <= time.time() - at < WATCH_SECONDS or to != f"v{declared_version()}":
+        return path.unlink(missing_ok=True)
+    now = _restarts()
+    if now is None or now - restarts < FAULTS:
+        return None
+    path.unlink(missing_ok=True)
+    print(
+        f"update: {to} faulted: rudnik.service restarted {now - restarts} times since the switch"
+    )
+    if _guarded(in_loop=False, back=True) == 0:
+        rudnik = _installed()
+        _flush()
+        try:
+            os.execv(rudnik, [str(rudnik), *sys.argv[1:]])
+        except OSError as err:
+            # The kit put back is installed; the loop ends non-zero and systemd (Restart=on-failure) starts it.
+            print(
+                f"update: {to} put back; restart failed: {err.strerror}; the loop stops for systemd to start the kit put back"
+            )
+            _flush()
+            os._exit(1)
+    return None
+
+
+def _restarts() -> int | None:
+    """Spec 342: how many times systemd has restarted the loop's unit (its NRestarts); None when systemctl cannot tell."""
+    argv = [
+        "systemctl",
+        "--user",
+        "show",
+        "-p",
+        "NRestarts",
+        "--value",
+        UNITS["run"][0],
+    ]
+    try:
+        done = _run(argv, BOARD_SECONDS)
+    except NotYet:
+        return None
+    text = done.stdout.strip()
+    return int(text) if done.returncode == 0 and text.isdigit() else None
+
+
 def _board_argv() -> list[str]:
     return ["systemctl", "--user", "try-restart", UNITS["board"][0]]
 
diff --git i/tests/test_update_release.py w/tests/test_update_release.py
index abd739f9..534fb3b2 100644
--- i/tests/test_update_release.py
+++ w/tests/test_update_release.py
@@ -85,8 +85,9 @@ exit 1
 """
 
 # The stand-in systemctl (spec 316): each run is a line of stand/systemctl (its arguments); it exits 0. It keeps a switch in
-# a walk from restarting a board the host runs.
+# a walk from restarting a board the host runs. `show` (spec 342) prints stand/restarts, else 0, and is not a line.
 _SYSTEMCTL = """#!/bin/sh
+if [ "$2" = show ]; then cat {restarts} 2>/dev/null || echo 0; exit 0; fi
 printf '%s\\n' "$*" >> {runs}
 exit 0
 """
@@ -127,7 +128,10 @@ class Stand:
         uv.chmod(0o755)
         systemctl = uv.parent / "systemctl"
         _ = systemctl.write_text(
-            _SYSTEMCTL.format(runs=shlex.quote(str(self.folder / "systemctl"))),
+            _SYSTEMCTL.format(
+                runs=shlex.quote(str(self.folder / "systemctl")),
+                restarts=shlex.quote(str(self.folder / "restarts")),
+            ),
             encoding="utf-8",
         )
         systemctl.chmod(0o755)
diff --git i/tests/test_update_watch.py w/tests/test_update_watch.py
new file mode 100644
index 00000000..6a822cfa
--- /dev/null
+++ w/tests/test_update_watch.py
@@ -0,0 +1,117 @@
+"""A switched kit whose loop faults soon after the switch is put back by the loop itself (spec 342).
+
+The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported; the stand-in
+systemctl's `show` prints the loop unit's restarts from stand/restarts. The switch and the switched kit are set up as in
+tests/test_update_byhand_back.py."""
+
+import json
+import os
+import sys
+import time
+from pathlib import Path
+
+import pytest
+
+HERE = Path(__file__).resolve().parent
+if str(HERE) not in sys.path:
+    sys.path.insert(0, str(HERE))
+
+from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
+    EXTRA,
+    PROVED,
+    Box,
+    mentioned,
+)
+
+from rudnik import cli
+from rudnik.verbs import version
+
+PROJECT = "demo"
+
+
+def test_a_switched_kit_whose_loop_restarts_twice_within_the_hour_is_put_back(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
+) -> None:
+    box = Box(tmp_path, monkeypatch)
+    stand = box.stand
+    tools = (box.tmp / "tools").resolve()
+    tools.mkdir()
+    box.env["UV_TOOL_BIN_DIR"] = str(tools)
+    execs: list[str] = []
+    monkeypatch.setattr(os, "execv", lambda path, _args: execs.append(str(path)))  # pyright: ignore[reportUnknownLambdaType]
+    main = box.state / PROJECT / "main"
+    main.mkdir(parents=True)
+    _ = box.git(main, "init", "-q")
+    restarts = stand.folder / "restarts"
+    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])
+
+    def tick() -> str:
+        """One tick of the loop process (`rudnik run`): what it printed."""
+        _ = capsys.readouterr()
+        with box.use():
+            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
+            found[0].load().tick(PROJECT)
+        said = capsys.readouterr()
+        return said.out + said.err
+
+    # v0.2.0 proved, and the loop switches to it while systemd has restarted the loop 3 times: the switch notes that.
+    code, said = box.update(capsys)
+    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
+    _ = restarts.write_text("3\n", encoding="utf-8")
+    then = (box.updates / "stamp").stat().st_mtime - 3660
+    os.utime(box.updates / "stamp", (then, then))
+    said = tick()
+    assert "-> v0.2.0" in said and len(execs) == 1, said
+    path = box.updates / "watch.json"
+    assert path.is_file(), said
+    watch = json.loads(path.read_text(encoding="utf-8"))
+    assert (watch["to"], watch["restarts"]) == ("v0.2.0", 3), watch
+    old = (box.updates / "v0.1.0" / "tree").resolve()
+    new = (box.updates / "v0.2.0" / "tree").resolve()
+
+    # The switched kit runs: installed from the v0.2.0 tree with its carried plug-in.
+    site = box.tmp / "site"
+    Box._direct_url(site / "rudnik-0.1.0.dist-info", new)  # pyright: ignore[reportPrivateUsage]
+    Box._direct_url(site / "rudnik_extra-0.1.dist-info", new / EXTRA)  # pyright: ignore[reportPrivateUsage]
+    monkeypatch.setattr(version, "CHECKOUT_PYPROJECT", new / "pyproject.toml")
+    calls, lines = len(stand.uv_calls()), len(box.log())
+
+    # Restarts past the hour after the switch are no fault: the watch ends, nothing is put back.
+    text = path.read_text(encoding="utf-8")
+    _ = path.write_text(
+        json.dumps({**watch, "at": time.time() - 3700}), encoding="utf-8"
+    )
+    _ = restarts.write_text("9\n", encoding="utf-8")
+    said = tick()
+    assert not path.exists() and "faulted" not in said, said
+    assert len(stand.uv_calls()) == calls and box.rejected() == [], said
+
+    # Within the hour, one restart since the switch is no fault yet.
+    _ = path.write_text(text, encoding="utf-8")
+    _ = restarts.write_text("4\n", encoding="utf-8")
+    said = tick()
+    assert path.is_file() and "faulted" not in said, said
+    assert len(stand.uv_calls()) == calls and box.rejected() == [], said
+
+    # The second is: v0.1.0 put back from its tree with the carried plug-in, v0.2.0 rejected, the put-back logged, and the
+    # loop process runs the kit put back.
+    _ = restarts.write_text("5\n", encoding="utf-8")
+    said = tick()
+    faulted = (
+        "update: v0.2.0 faulted: rudnik.service restarted 2 times since the switch"
+    )
+    assert faulted in said and "v0.1.0 put back" in said, said
+    (install,) = stand.uv_calls()[calls:]
+    assert install["argv"][:2] == ["tool", "install"], install  # pyright: ignore[reportIndexIssue]
+    assert old in mentioned(install) and new not in mentioned(install), install
+    assert box.rejected() == ["v0.2.0"], box.rejected()
+    entry = box.log()[-1]
+    assert len(box.log()) == lines + 1, box.log()
+    assert (entry["result"], entry["from"], entry["to"]) == (
+        "put-back",
+        "0.1.0",
+        "v0.2.0",
+    )
+    assert execs == [str(tools / "rudnik")] * 2 and not path.exists(), execs
+    board = ["--user try-restart rudnik-board.service"] * 2
+    assert stand.systemctl_runs() == board, stand.systemctl_runs()
```
