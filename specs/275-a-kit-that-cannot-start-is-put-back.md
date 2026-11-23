# A kit that cannot start is put back: rudnik-back.service runs the put-back the switch left

## What
The update plug-in (spec 115) switches a box to a proved release with `uv tool install` and runs it in the loop's place
(os.execv). When the new kit fails its install or its doctor, or the exec fails, the switch puts the running release
back at once. But when the new kit passes doctor and then cannot start as the loop (an import that fails only under
`rudnik run`, a plug-in that breaks at the first tick), nothing puts it back: the user unit restarts it until systemd's
start limit, and the box stays down until someone logs in. With this change the box puts the release it ran before back
by itself:

- The switch writes `<state>/update/back.sh` just before the exec: a shell script that installs the release it ran from
  its tree with the carried plug-ins (the same `uv tool install` the put-back runs today), adds the new tag to
  `rejected`, logs a `put-back` line to `log.jsonl` and deletes itself. The new kit's first loop tick deletes it unrun.
- `rudnik service install`, with the update plug-in installed, writes `rudnik-back.service` beside `rudnik.service`, and
  `rudnik.service` gains `OnFailure=rudnik-back.service` and a start limit of five starts a minute. The back unit is a
  oneshot that runs the script only when the script exists and the loop's unit's Result is `start-limit-hit`, then
  resets and starts the loop's unit. It is never enabled; `rudnik service remove` deletes it.
- systemd starts an OnFailure unit at each failed start of the loop, not only at the last: the back unit has no start
  limit of its own (`StartLimitIntervalSec=0`), or its own limit is spent before the loop's is hit. A trial on a real user
  systemd (version 262) showed exactly that before the line was added, and the put-back ran once after it.

In plugins/update/rudnik_update/__init__.py (on top of spec 273):
- `import shlex` joins the imports. Directly above `SEEN = `:
```
BACK = "back.sh"  # <state>/update/back.sh: the put-back rudnik-back.service runs when a switched kit cannot start (spec 275)
CARRIED_ENV = (
    "PATH",
    "UV_TOOL_BIN_DIR",
    "UV_TOOL_DIR",
    "XDG_BIN_HOME",
    "XDG_DATA_HOME",
)
```
- `tick` starts with:
```
    # This loop ticks, so the kit it runs did start: no put-back is owed for it (spec 275).
    (_folder() / BACK).unlink(missing_ok=True)
```
- `_restart`'s end, from the switched line, becomes:
```
    _say(folder, running, tag, "switched", f"v{running} -> {tag}")
    # The trial is spent: the next release waits for the board again (spec 273).
    (folder / ONE).unlink(missing_ok=True)
    _back(folder, running, tag, carried)
    _flush()
    try:
        os.execv(rudnik, [str(rudnik), *sys.argv[1:]])
    except OSError as err:
        (folder / BACK).unlink(missing_ok=True)
        return "not-yet", f"{tag} not yet: restart failed: {err.strerror}"
```
- `_install`'s argv moves into `_install_argv`, and `_back` is new; the three, directly above `_installed`:
```
def _back(folder: Path, running: str, tag: str, carried: list[Path]) -> None:
    """Spec 275: <state>/update/back.sh, the put-back rudnik-back.service runs when the kit switched to cannot start. It
    installs the running release from its tree with this process's PATH and uv folders, rejects tag, logs `put-back` and
    deletes itself; the switched kit's first loop tick deletes it unrun."""
    old, script = f"v{running}", folder / BACK
    env = "".join(
        f"export {name}={shlex.quote(os.environ[name])}\n"
        for name in CARRIED_ENV
        if os.environ.get(name)
    )
    entry = json.dumps({"at": "%s", "from": running, "to": tag, "result": "put-back"})
    text = (
        f"#!/bin/sh\n# rudnik-back.service (spec 275): {tag} could not start; {old} back.\nset -e\n{env}"
        f"{shlex.join(_install_argv(folder / old / 'tree', carried))}\n"
        f"echo {tag} >> {shlex.quote(str(folder / 'rejected'))}\n"
        f'printf {shlex.quote(entry + chr(10))} "$(date -u +%Y-%m-%dT%H:%M:%S+00:00)" >> {shlex.quote(str(folder / "log.jsonl"))}\n'
        f"rm -f -- {shlex.quote(str(script))}\n"
    )
    conf.write_atomic(script, text)


def _install_argv(tree: Path, carried: list[Path]) -> list[str]:
    """`uv tool install` of tree with its carried plug-ins."""
    argv = ["uv", "tool", "install", "--force", str(tree)]
    for path in carried:
        argv += ["--with", str(tree / path)]
    return argv


def _install(tree: Path, carried: list[Path]) -> str | None:
    """`uv tool install` of tree with its carried plug-ins; None when it exits 0, else why it failed."""
    try:
        done = _run(_install_argv(tree, carried), SWITCH_SECONDS)
    except NotYet as why:
        return str(why)
    return None if done.returncode == 0 else _last(done)
```

In rudnik/verbs/service.py (the trial's diff on main):
```diff
diff --git i/rudnik/verbs/service.py w/rudnik/verbs/service.py
index caf10477..7261df5d 100644
--- i/rudnik/verbs/service.py
+++ w/rudnik/verbs/service.py
@@ -8,13 +8,15 @@ from collections.abc import Iterator
 from contextlib import contextmanager
 from pathlib import Path
 
-from rudnik import cli
+from rudnik import cli, conf
 from rudnik.verbs import doctor
 
 UNIT = "rudnik.service"
+BACK = "rudnik-back.service"  # with the update plug-in: its put-back, when the loop cannot start (spec 275)
 UNITS = {
     "run": (UNIT, "the loop that moves every project's features a step a tick"),
     "board": ("rudnik-board.service", "the board page on 127.0.0.1"),
+    "update": (BACK, "the last kit back when a new one cannot start"),
 }
 USAGE = "usage: rudnik service install | remove | status"
 NO_USER_SYSTEMD = "this box runs no user systemd: run `rudnik run` in a terminal multiplexer (tmux, screen)"
@@ -42,13 +44,14 @@ def main(args: list[str]) -> int:
 def _install() -> int:
     variables = _service_variables()
     rudnik = _rudnik()
-    verbs = ["run", *{v for v, _, _ in cli.plugin_verbs() if v == "board"}]
+    verbs = ["run", *sorted({v for v, _, _ in cli.plugin_verbs() if v in UNITS})]
     for verb in verbs:
         path = _unit_path(UNITS[verb][0])
         path.parent.mkdir(parents=True, exist_ok=True)
-        _ = path.write_text(_unit(rudnik, verb, variables), encoding="utf-8")
+        text = _unit(rudnik, verb, variables, back="update" in verbs)
+        _ = path.write_text(text if verb != "update" else _back(), encoding="utf-8")
     _ = _systemctl("daemon-reload")
-    for unit in (UNITS[verb][0] for verb in verbs):
+    for unit in (UNITS[verb][0] for verb in verbs if verb != "update"):
         _ = _systemctl("enable", "--now", unit)
         print(f"installed {_unit_path(unit)}; it runs as {unit}")
     print(f"push (as the service): {_push_as_service(variables)}")
@@ -61,7 +64,8 @@ def _remove() -> int:
     for unit, _ in UNITS.values():
         path = _unit_path(unit)
         if unit == UNIT or path.exists():  # systemd cannot disable an unknown unit
-            _ = _systemctl("disable", "--now", unit)
+            if unit != BACK:  # never enabled (spec 275)
+                _ = _systemctl("disable", "--now", unit)
             path.unlink(missing_ok=True)
             print(f"removed {path}")
     _ = _systemctl("daemon-reload")
@@ -114,14 +118,16 @@ def _one_line(name: str, value: str) -> str:
     return value
 
 
-def _unit(rudnik: Path, verb: str, variables: dict[str, str]) -> str:
+def _unit(rudnik: Path, verb: str, variables: dict[str, str], back: bool) -> str:
     environment = "".join(
         f'Environment="{name}={value.translate(QUOTING)}"\n'
         for name, value in variables.items()
     )
+    failing = f"OnFailure={BACK}\nStartLimitIntervalSec=60\nStartLimitBurst=5\n"
     return (
         "[Unit]\n"
-        f"Description=rudnik: {UNITS[verb][1]}\n\n"
+        f"Description=rudnik: {UNITS[verb][1]}\n"
+        f"{failing if back and verb == 'run' else ''}\n"
         "[Service]\n"
         f'ExecStart="{str(rudnik).translate(QUOTING)}" {verb}\n'
         "Restart=on-failure\n"
@@ -134,6 +140,26 @@ def _unit(rudnik: Path, verb: str, variables: dict[str, str]) -> str:
     )
 
 
+def _back() -> str:
+    """rudnik-back.service (spec 275): when the loop's unit hit its start limit and the update plug-in left its put-back
+    script, run it, then start the loop again."""
+    script = str(conf.state_dir().resolve() / "update" / "back.sh")
+    script = f'"{_one_line("the put-back script", script).translate(QUOTING)}"'
+    systemctl = shutil.which("systemctl") or "/usr/bin/systemctl"
+    result = f"$$({systemctl} --user show -p Result --value {UNIT})"
+    return (
+        f"[Unit]\nDescription=rudnik: {UNITS['update'][1]}\n"
+        # OnFailure starts it at each failed start of the loop, so it has no start limit of its own; the condition skips all
+        # but the start that hit the loop's limit.
+        "StartLimitIntervalSec=0\n\n[Service]\nType=oneshot\n"
+        # The script's path is the shell's $0, so the condition needs no quoting of its own.
+        f'ExecCondition=/bin/sh -c \'test -f "$$0" && test "{result}" = start-limit-hit\' {script}\n'
+        f"ExecStart=/bin/sh {script}\n"
+        f"ExecStartPost={systemctl} --user reset-failed {UNIT}\n"
+        f"ExecStartPost={systemctl} --user start {UNIT}\n"
+    )
+
+
 def _push_as_service(variables: dict[str, str]) -> str:
     """Doctor's push proof (spec 031) with the service's environment: the login names and the copied variables."""
     login = {name: os.environ[name] for name in LOGIN if name in os.environ}
```

## Acceptance
- [x] A new tests/test_update_back.py holds one walk, `test_a_switched_kit_that_cannot_start_is_put_back_by_the_script_it_left`,
  exactly as below. It reuses tests/test_update_release.py's `Box`, `EXTRA`, `PROVED`, `mentioned` and
  tests/test_update_switch.py's `withs`.
- [x] `test_the_service_is_a_user_unit_that_never_cuts_a_running_step` (tests/test_service.py) is extended as the diff below:
  the fake systemctl answers `show` with its `result` file (else `success`); after the board block, the walk installs the
  update plug-in, reads `rudnik-back.service` and runs its condition and start as systemd would (`$$` and `%%` undone).
- [x] tests/test_service.py, tests/test_update_back.py, tests/test_update_trial.py, tests/test_update_switch.py,
  tests/test_update_putback.py, tests/test_update_release.py and tests/test_module_budget.py pass.
- [x] The line grant is spec 262's file: a new `tests/grants/275-a-kit-that-cannot-start-is-put-back.txt` reads exactly
  `rudnik +26 the put-back unit beside the loop's unit` and a newline (the trial's rudnik/verbs/service.py, +33 -7 after `just fmt`).
  tests/test_module_budget.py does not change.

The new walk (tests/test_update_back.py), whole:
```python
"""A switched kit that cannot start is put back by the script the switch left (spec 275).

The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported. The loop's pass is
the plug-in's `rudnik.ticks` entry point `update`, ticked as the loop ticks it, in a process whose sys.argv is `rudnik run`;
os.execv is stubbed to record its calls and return, as if the new kit had started. rudnik-back.service runs
`/bin/sh <state>/update/back.sh`; the walk runs it the same way, with a bare PATH, as systemd would."""

import errno
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
    EXTRA,
    PROVED,
    Box,
    mentioned,
)
from test_update_switch import withs  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli

PROJECT = "demo"


def test_a_switched_kit_that_cannot_start_is_put_back_by_the_script_it_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand
    tools = (box.tmp / "tools").resolve()
    tools.mkdir()
    box.env["UV_TOOL_BIN_DIR"] = str(tools)
    execs: list[str] = []
    monkeypatch.setattr(os, "execv", lambda path, _args: execs.append(str(path)))  # pyright: ignore[reportUnknownLambdaType]
    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])

    def fresh(name: str) -> Path:
        """A state folder of its own with project demo in it, and v0.2.0 proved there by hand; its back.sh path."""
        box.state = box.tmp / name
        box.updates = box.state / "update"
        box.env["RUDNIK_STATE"] = str(box.state)
        main = box.state / PROJECT / "main"
        main.mkdir(parents=True)
        _ = box.git(main, "init", "-q")
        code, said = box.update(capsys)
        assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
        return box.updates / "back.sh"

    def tick(aged: bool = True) -> str:
        """One loop pass (an hour after the last when aged): the plug-in's `update` tick; what it printed."""
        stamp = box.updates / "stamp"
        if aged and stamp.exists():
            then = stamp.stat().st_mtime - 3660
            os.utime(stamp, (then, then))
        _ = capsys.readouterr()
        with box.use():
            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
            assert len(found) == 1, f"no rudnik.ticks entry point update: {found}"
            found[0].load().tick(PROJECT)
        said = capsys.readouterr()
        return said.out + said.err

    # The switch leaves back.sh before it runs the new kit: the put-back of v0.1.0 from its tree, with the carried plug-in.
    back = fresh("state-one")
    said = tick()
    assert "-> v0.2.0" in said and len(execs) == 1, said
    assert back.is_file(), said
    text = back.read_text(encoding="utf-8")
    old = (box.updates / "v0.1.0" / "tree").resolve()
    assert str(old) in text and str(tools) in text, text

    # The new kit never ticks: rudnik-back.service runs it with a bare PATH. It installs v0.1.0 from its tree with the carried
    # plug-in, rejects v0.2.0, logs the put-back and deletes itself.
    calls = len(stand.uv_calls())
    done = subprocess.run(
        ["/bin/sh", str(back)],
        env={"PATH": "/usr/bin:/bin", "HOME": box.env["HOME"]},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    (install,) = stand.uv_calls()[calls:]
    assert install["argv"][:2] == ["tool", "install"], install  # pyright: ignore[reportIndexIssue]
    assert old in mentioned(install) and withs(install) == {old / EXTRA}, install
    assert box.rejected() == ["v0.2.0"], box.rejected()
    assert box.log()[-1]["result"] == "put-back", box.log()
    assert str(box.log()[-1]["at"]).startswith("20"), box.log()
    assert not back.exists()

    # A rejected release is never switched to again.
    said = tick()
    assert box.log()[-1]["result"] == "none" and len(execs) == 1, said

    # The new kit starts: its first loop tick, within the hour of the switch, deletes back.sh unrun.
    back = fresh("state-two")
    said = tick()
    assert "-> v0.2.0" in said and back.is_file(), said
    calls = len(stand.uv_calls())
    said = tick(aged=False)
    assert not back.exists(), said
    assert stand.uv_calls()[calls:] == [] and box.rejected() == [], said

    # A restart that cannot run leaves no back.sh: the switch puts back at once, as before.
    def cannot(path: str, _args: list[str]) -> None:
        raise OSError(errno.ENOEXEC, os.strerror(errno.ENOEXEC), path)

    monkeypatch.setattr(os, "execv", cannot)
    back = fresh("state-three")
    said = tick()
    assert "restart failed" in said, said
    assert not back.exists(), said
```

The service walk's change (tests/test_service.py):
```diff
diff --git i/tests/test_service.py w/tests/test_service.py
index 40398960..746ab764 100644
--- i/tests/test_service.py
+++ w/tests/test_service.py
@@ -43,6 +43,7 @@ TOOLS = {
 
 UNIT = "rudnik.service"
 BOARD_UNIT = "rudnik-board.service"
+BACK_UNIT = "rudnik-back.service"
 VENDOR_KEY = "kit-service-anthropic-key"
 TOKEN = "kit-service-github-token"
 NO_BUS = "Failed to connect to bus: No medium found"
@@ -73,6 +74,8 @@ elif sub == "is-active":
     print("active")
 elif sub == "status":
     print("* rudnik.service - rudnik\n     Active: active (running)")
+elif sub == "show":
+    print((HOME / "result").read_text() if (HOME / "result").exists() else "success")
 sys.exit(0)
 """
 
@@ -341,8 +344,57 @@ def test_the_service_is_a_user_unit_that_never_cuts_a_running_step(
     board_enable = ["--user", "enable", "--now", BOARD_UNIT]
     assert reload in later and board_enable in later, later
     assert later.index(reload) < later.index(board_enable), later
+    # No update plug-in installed: no put-back unit, and the loop's unit names none (spec 275).
+    back_path = unit_path.with_name(BACK_UNIT)
+    assert not back_path.exists() and not _settings(
+        unit_path.read_text(encoding="utf-8"), "OnFailure"
+    )
 
-    # remove: both units stopped, disabled and gone.
+    # The update plug-in installed too (spec 275): rudnik-back.service beside the loop's unit, written but never enabled or
+    # started, and the loop's unit names it as its OnFailure with a start limit of five starts a minute.
+    assert kit.plugin("update", site, monkeypatch) == "rudnik_update"
+    before = len(_calls(systemctl))
+    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
+    assert code == 0, said
+    loop_unit = unit_path.read_text(encoding="utf-8")
+    assert _settings(loop_unit, "OnFailure") == [BACK_UNIT], loop_unit
+    assert _settings(loop_unit, "StartLimitIntervalSec") == ["60"], loop_unit
+    assert _settings(loop_unit, "StartLimitBurst") == ["5"], loop_unit
+    assert _settings(board_path.read_text(encoding="utf-8"), "OnFailure") == []
+    later = [call["argv"] for call in _calls(systemctl)][before:]
+    assert not any(BACK_UNIT in argv for argv in later), later
+    back_unit = back_path.read_text(encoding="utf-8")
+    assert _settings(back_unit, "Type") == ["oneshot"], back_unit
+    # OnFailure starts it at each failed start of the loop: with a start limit of its own it would be spent before the loop's.
+    assert _settings(back_unit, "StartLimitIntervalSec") == ["0"], back_unit
+    for secret in (VENDOR_KEY, TOKEN, str(agent)):
+        assert secret not in back_unit, (secret, back_unit)
+
+    def words(value: str) -> list[str]:
+        """A unit's command line as systemd runs it: its words, `$$` and `%%` undone."""
+        return [w.replace("$$", "$").replace("%%", "%") for w in shlex.split(value)]
+
+    def condition() -> int:
+        (value,) = _settings(back_unit, "ExecCondition")
+        return subprocess.run(words(value), env={"PATH": path}, check=False).returncode
+
+    # The condition holds only with the update plug-in's script in the state folder and the loop's unit at its start limit;
+    # then the start runs that script, and the loop's unit is reset and started.
+    script = Path(installer["RUDNIK_STATE"]) / "update" / "back.sh"
+    marker = tmp / "put-back-ran"
+    assert condition() != 0
+    script.parent.mkdir(parents=True, exist_ok=True)
+    _ = script.write_text(f"echo ran > {shlex.quote(str(marker))}\n", encoding="utf-8")
+    assert condition() != 0
+    _ = (systemctl / "result").write_text("start-limit-hit\n", encoding="utf-8")
+    assert condition() == 0
+    (start,) = _settings(back_unit, "ExecStart")
+    assert subprocess.run(words(start), env={"PATH": path}, check=False).returncode == 0
+    assert marker.read_text(encoding="utf-8") == "ran\n"
+    posts = [words(value)[1:] for value in _settings(back_unit, "ExecStartPost")]
+    assert posts == [["--user", "reset-failed", UNIT], ["--user", "start", UNIT]], posts
+
+    # remove: every unit stopped, disabled and gone; the put-back unit, never enabled, is only deleted.
     before = len(_calls(systemctl))
     code, _, said = _rudnik(capsys, monkeypatch, "service", "remove")
     assert code == 0, said
@@ -350,7 +402,9 @@ def test_the_service_is_a_user_unit_that_never_cuts_a_running_step(
     assert any(
         "--user" in argv and "disable" in argv and BOARD_UNIT in argv for argv in later
     ), later
+    assert not any(BACK_UNIT in argv for argv in later), later
     assert not unit_path.exists() and not board_path.exists(), said
+    assert not back_path.exists(), said
 
     # Lingering off (spec 193): install is refused with the one fix, before it writes the unit, reloads or enables.
     (loginctl / "lingering").unlink()
```

## Inputs
- what: the update plug-in's switch and put-back as on main after spec 273; the user unit `rudnik service install` writes
- from: this box

## Files
- plugins/update/rudnik_update/__init__.py
- rudnik/verbs/service.py
- tests/test_service.py
- tests/test_update_back.py
- tests/grants/275-a-kit-that-cannot-start-is-put-back.txt

## Depends on
273-one-box-tries-a-release-first-and-the-others-follow-its-card
# 273 changes the same plug-in module (`_restart` unlinks its trial mark on the line above this spec's `_back` call).

## Size
+26 under rudnik/ (rudnik/verbs/service.py), about +45 in the update plug-in, +55 in the service walk, +130 in the new
walk. A trial build on main with spec 273's trial passed `just check`: 465 tests. A real user systemd (version 262) ran
the two units, renamed, with a loop unit that always fails and a state path holding a space: the loop hit its start limit
after 5 restarts, the back unit's condition skipped the earlier failures, ran the script once (it deleted itself), and
started the loop again. The diff only grows: a put-back nobody did.

## Out of scope
- A kit that starts but goes wrong later (a red first build, a loop that hangs): the trial box (spec 273) and doctor's
  verdict on its card cover that; this spec covers a kit that cannot start.
- A box with no user systemd (`rudnik run` in tmux), and macOS (launchd): no OnFailure there; the switch's own put-back
  still runs for a failed install, doctor or exec.
- Putting back a kit that was installed by hand (`./install.sh`), not switched by the plug-in: no script is left then.
