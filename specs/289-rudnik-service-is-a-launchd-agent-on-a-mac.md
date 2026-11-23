# `rudnik service` is a launchd agent on a Mac

## What
`./install.sh --yes --join` ends with `rudnik service install`, and today that needs a user systemd: on macOS it is
refused ("this box runs no user systemd"), so a Mac never finishes joining. With this change, on macOS
(`platform.system() == "Darwin"`), `rudnik service install | remove | status` keep the same verbs as launchd agents of
the user's login instead of systemd user units:

- install writes `~/Library/LaunchAgents/dev.rudnik.run.plist` (and `dev.rudnik.board.plist` when the board plug-in is
  installed), each `ProgramArguments` `[<rudnik's absolute path>, run|board]`, `RunAtLoad`, `KeepAlive` with
  `SuccessfulExit` false (started again when it ends in a failure, as `Restart=on-failure`), `AbandonProcessGroup`
  (a stop ends the loop alone, never a build or gate it started, as `KillMode=process`), the same copied variables as
  the unit (PATH, RUDNIK_CONFIG, RUDNIK_STATE) and SSH_AUTH_SOCK set empty (as `UnsetEnvironment=SSH_AUTH_SOCK`), and
  its output to `<state>/service.log`. Then the push is proved as the service, as on Linux.
- launchctl's answers: `bootout` and `print` exiting 3 ("No such process") or 113 ("Could not find service") mean
  nothing is loaded; any other failure of either is a refusal that names launchctl's words.
- install resolves rudnik's path and the variables before it touches launchd, so a refusal there unloads nothing. Each
  agent is then booted out of `gui/<uid>` if loaded, its file written, and bootstrapped. A refused bootstrap is a
  refusal of install that names launchctl's words and puts the agent it replaced back: the old file, bootstrapped again
  when it was loaded (the refusal says so when that fails too); with no old file, the new one is deleted.
- remove boots both agents out and deletes their files; a refused bootout stops it before that agent's file goes, so
  no loaded agent loses its file.
- status prints the loop agent's `state` from `launchctl print` (`not loaded` on 3 or 113) and the last ten lines of
  the log the installed plist's `StandardOutPath` names, whatever RUDNIK_STATE the asking terminal has (`(no log)`
  without one).
- The update plug-in's put-back unit (spec 275) is systemd's: a Mac has none.

A launchd agent runs while the user is logged in: a Mac that builds stays logged in (the equivalent of lingering).
What only a real Mac proves: launchctl's `bootstrap`/`bootout`/`print` answers and exit codes as the fake gives them
(read from launchctl's manual), that an empty SSH_AUTH_SOCK keeps git from the login's agent, and the agent surviving a
reboot with automatic login. The walk's launchctl is a stand-in; the gate has no Mac.

In rudnik/verbs/service.py (the trial's diff on main, after spec 275; after `just fmt`):
```diff
diff --git a/rudnik/verbs/service.py b/rudnik/verbs/service.py
index 7261df5..cd52f66 100644
--- a/rudnik/verbs/service.py
+++ b/rudnik/verbs/service.py
@@ -1,6 +1,8 @@
 """Keep `rudnik run` (and `rudnik board` as rudnik-board.service, when installed) going as user services past logout and reboot: `rudnik service install | remove | status`."""
 
 import os
+import platform
+import plistlib
 import shutil
 import subprocess
 import sys
@@ -18,6 +20,10 @@ UNITS = {
     "board": ("rudnik-board.service", "the board page on 127.0.0.1"),
     "update": (BACK, "the last kit back when a new one cannot start"),
 }
+# launchd's labels on macOS (spec 289), and launchctl's exits for a service not loaded ("No such process", "Could not find
+# service").
+AGENTS = {"run": "dev.rudnik.run", "board": "dev.rudnik.board"}
+GONE = (3, 113)
 USAGE = "usage: rudnik service install | remove | status"
 NO_USER_SYSTEMD = "this box runs no user systemd: run `rudnik run` in a terminal multiplexer (tmux, screen)"
 COPIED = ("PATH",)
@@ -33,6 +39,8 @@ def main(args: list[str]) -> int:
     forms = {"install": _install, "remove": _remove, "status": _status}
     if len(args) != 1 or args[0] not in forms:
         raise cli.Refused(USAGE)
+    if platform.system() == "Darwin":  # launchd agents, not systemd units (spec 289)
+        return _mac(args[0])
     if args == ["install"] and not (lingers := doctor.lingering())[0]:
         raise cli.Refused(
             lingers[1]
@@ -54,6 +62,87 @@ def _install() -> int:
     for unit in (UNITS[verb][0] for verb in verbs if verb != "update"):
         _ = _systemctl("enable", "--now", unit)
         print(f"installed {_unit_path(unit)}; it runs as {unit}")
+    return _proved(variables)
+
+
+def _mac(form: str) -> int:
+    """`rudnik service` on macOS (spec 289): the loop, and the board when installed, as launchd agents of the login (a Mac
+    that builds stays logged in), started again when they fail; a stop ends the loop alone. The put-back is Linux's."""
+    domain, folder = f"gui/{os.getuid()}", Path.home() / "Library" / "LaunchAgents"
+    if form == "status":
+        return _mac_status(domain, folder / f"{AGENTS['run']}.plist")
+    if form == "remove":
+        for label in AGENTS.values():
+            path = folder / f"{label}.plist"
+            # Refused when launchctl cannot unload it: the file of an agent still loaded stays.
+            _ = _bootout(f"{domain}/{label}")
+            print(f"removed {path}" if path.exists() else f"no {path}")
+            path.unlink(missing_ok=True)
+        return 0
+    # First, so a refusal here unloads nothing.
+    variables, rudnik = _service_variables(), _rudnik()
+    log = conf.state_dir().resolve() / "service.log"
+    plugged = {"board"} & {verb for verb, _, _ in cli.plugin_verbs()}
+    for verb in ["run", *plugged]:
+        label, path = AGENTS[verb], folder / f"{AGENTS[verb]}.plist"
+        # SSH_AUTH_SOCK empty: the login's agent socket never reaches the loop, as UnsetEnvironment does on Linux.
+        agent = {"Label": label, "ProgramArguments": [str(rudnik), verb], "RunAtLoad": True, "AbandonProcessGroup": True,
+                 "EnvironmentVariables": variables | {"SSH_AUTH_SOCK": ""}, "KeepAlive": {"SuccessfulExit": False},
+                 "StandardOutPath": str(log), "StandardErrorPath": str(log)}  # fmt: skip
+        folder.mkdir(parents=True, exist_ok=True)
+        old = path.read_bytes() if path.is_file() else None
+        loaded = _bootout(f"{domain}/{label}")  # a loaded agent is replaced
+        _ = path.write_bytes(plistlib.dumps(agent))
+        done = _run(["launchctl", "bootstrap", domain, str(path)])
+        if done.returncode != 0:
+            # The agent as it was: its old file back, loaded again if it was; no new file left behind.
+            _ = path.write_bytes(old) if old is not None else path.unlink()
+            said = f"launchctl bootstrap failed: {done.stderr.strip()}"
+            if (
+                loaded
+                and _run(["launchctl", "bootstrap", domain, str(path)]).returncode
+            ):
+                said += f"; {label} as it was is not loaded again"
+            raise cli.Refused(said)
+        print(f"installed {path}; it runs as {label}")
+    return _proved(variables)
+
+
+def _bootout(target: str) -> bool:
+    """Whether target was loaded and is now out; refused when launchctl fails otherwise than on nothing loaded."""
+    done = _run(["launchctl", "bootout", target])
+    if done.returncode not in (0, *GONE):
+        raise cli.Refused(f"launchctl bootout {target} failed: {done.stderr.strip()}")
+    return done.returncode == 0
+
+
+def _mac_status(domain: str, plist: Path) -> int:
+    """The loop agent's state from launchctl, then the last lines of the log its installed plist names."""
+    said = _run(["launchctl", "print", f"{domain}/{AGENTS['run']}"])
+    if said.returncode not in (0, *GONE):
+        raise cli.Refused(f"launchctl print failed: {said.stderr.strip()}")
+    states = [
+        line.strip()[8:]
+        for line in said.stdout.splitlines()
+        if line.strip().startswith("state = ")
+    ]
+    state = (states or ["unknown"])[0] if said.returncode == 0 else "not loaded"
+    print(f"{AGENTS['run']}: {state}")
+    out = (
+        plistlib.loads(plist.read_bytes()).get("StandardOutPath")
+        if plist.is_file()
+        else None
+    )
+    lines = (
+        Path(out).read_text(errors="replace").splitlines()
+        if out and Path(out).is_file()
+        else []
+    )
+    print("\n".join(lines[-int(LOG_LINES) :]) or "(no log)")
+    return 0
+
+
+def _proved(variables: dict[str, str]) -> int:
     print(f"push (as the service): {_push_as_service(variables)}")
     print("a terminal's `rudnik doctor` proves the terminal's push, not the service's")
     print("next: rudnik doctor")
```

## Acceptance
- [x] A new tests/test_service_mac.py holds one walk, `test_the_service_is_a_launchd_agent_on_a_mac`, exactly as below.
  It reuses tests/test_service.py's `TOOLS`, `RUDNIK_SHIM`, `COPIED`, `VENDOR_KEY`, `TOKEN`, `_script` and `_rudnik`, and
  tests/test_seats.py's `enter_home`; no systemctl or loginctl is on its PATH.
- [x] tests/test_service_mac.py, tests/test_service.py and tests/test_module_budget.py pass.
- [x] The line grant is spec 262's file: a new `tests/grants/289-rudnik-service-is-a-launchd-agent-on-a-mac.txt` reads exactly `rudnik +89 rudnik service as launchd agents on macOS` and a newline (the trial
  grew rudnik/verbs/service.py by 89 after `just fmt`). tests/test_module_budget.py does not change.

The walk (tests/test_service_mac.py), whole:
```python
"""`rudnik service install | status | remove` on macOS: the loop, and the board when installed, as launchd agents (spec 289).

The walk runs `rudnik` in this process under the kit's home with tests/test_service.py's tools and shim, and
platform.system() saying Darwin. `launchctl` is a fake that keeps every call and answers `print` while an agent is loaded;
there is no `systemctl` or `loginctl` on PATH, so a call to either would fail the walk."""

import importlib
import json
import os
import plistlib
import shlex
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from rudnik import cli
from rudnik.verbs import service

kit = importlib.import_module("kit")
walk = importlib.import_module("test_seats")
svc = importlib.import_module("test_service")

RUN, BOARD = "dev.rudnik.run", "dev.rudnik.board"
# The fake launchctl: each call one json line in calls.jsonl; bootstrap loads, bootout unloads (and fails on nothing
# loaded, as launchctl does), print answers with a state while the run agent is loaded. While `refuse` exists the next
# bootstrap fails (once); while `stuck` exists every bootout and print fails otherwise than on nothing loaded.
FAKE_LAUNCHCTL = r"""#!{python}
import json, sys
from pathlib import Path

HOME = Path({home!r})
argv = sys.argv[1:]
with open(HOME / "calls.jsonl", "a") as calls:
    calls.write(json.dumps(argv) + "\n")
label = argv[-1].rpartition("/")[2].removesuffix(".plist") if argv else ""
loaded = HOME / label
if argv[:1] == ["bootstrap"]:
    if (HOME / "refuse").exists():
        (HOME / "refuse").unlink()
        print("Bootstrap failed: 5: Input/output error", file=sys.stderr)
        sys.exit(5)
    loaded.touch()
elif (HOME / "stuck").exists():
    print(argv[0] + " failed: 5: Input/output error", file=sys.stderr)
    sys.exit(5)
elif argv[:1] == ["bootout"]:
    if not loaded.exists():
        print("Boot-out failed: 3: No such process", file=sys.stderr)
        sys.exit(3)
    loaded.unlink()
elif argv[:1] == ["print"]:
    if not loaded.exists():
        print("Could not find service", file=sys.stderr)
        sys.exit(113)
    print(argv[-1] + " = {{\n\tstate = running\n}}")
"""


def test_the_service_is_a_launchd_agent_on_a_mac(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tmp = tmp_path.resolve()
    env = walk.enter_home(tmp, monkeypatch)
    home = Path(env["HOME"])
    tools = tmp / "tools"
    tools.mkdir()
    for name, where in svc.TOOLS.items():
        assert where is not None, f"the host has no {name}"
        (tools / name).symlink_to(where)
    path = os.pathsep.join((env["PATH"], str(tools)))
    monkeypatch.setenv("PATH", path)
    monkeypatch.setenv("USER", "kit")
    launchctl = tmp / "launchctl"
    launchctl.mkdir()
    svc._script(  # pyright: ignore[reportPrivateUsage]
        tmp / "bin" / "launchctl",
        FAKE_LAUNCHCTL.format(python=sys.executable, home=str(launchctl)),
    )
    shim = svc.RUDNIK_SHIM.format(
        python=shlex.quote(sys.executable), root=shlex.quote(str(ROOT))
    )
    rudnik = svc._script(tmp / "bin" / "rudnik", shim)  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(sys, "argv", [str(rudnik)])

    def rudnik_says(*args: str) -> tuple[int, list[str], str]:
        return svc._rudnik(capsys, monkeypatch, *args)  # pyright: ignore[reportPrivateUsage]

    def calls() -> list[list[str]]:
        kept = launchctl / "calls.jsonl"
        return (
            [json.loads(line) for line in kept.read_text(encoding="utf-8").splitlines()]
            if kept.exists()
            else []
        )

    remote = Path(kit.remote(tmp, {"pyproject.toml": '[project]\nname = "shop"\n'}))
    code, _, said = rudnik_says("add", str(remote), "--yes")
    assert code == 0, said
    monkeypatch.setenv("SSH_AUTH_SOCK", str(tmp / "agent.sock"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", svc.VENDOR_KEY)
    monkeypatch.setenv("GITHUB_TOKEN", svc.TOKEN)
    installer = dict(os.environ)
    monkeypatch.setattr(service.platform, "system", lambda: "Darwin")
    agents = home / "Library" / "LaunchAgents"
    domain = f"gui/{os.getuid()}"

    # install: the loop's agent written and loaded into the login's domain; the push proved as the service.
    code, lines, said = rudnik_says("service", "install")
    assert code == 0, said
    plist = agents / f"{RUN}.plist"
    agent = plistlib.loads(plist.read_bytes())
    assert agent["Label"] == RUN, agent
    assert agent["ProgramArguments"][1:] == ["run"], agent
    assert Path(agent["ProgramArguments"][0]).is_absolute(), agent
    assert Path(agent["ProgramArguments"][0]).name == "rudnik", agent
    environment = agent["EnvironmentVariables"]
    assert set(environment) == svc.COPIED | {"SSH_AUTH_SOCK"}, agent
    assert environment["SSH_AUTH_SOCK"] == "", agent
    for name in svc.COPIED:
        assert environment[name] == installer[name], (name, agent)
    assert agent["RunAtLoad"] is True and agent["KeepAlive"] == {
        "SuccessfulExit": False
    }, agent
    assert agent["AbandonProcessGroup"] is True, agent
    assert Path(agent["StandardOutPath"]).parent.is_dir(), agent
    for secret in (svc.VENDOR_KEY, svc.TOKEN, str(tmp / "agent.sock")):
        assert secret.encode() not in plist.read_bytes(), secret
    assert calls() == [
        ["bootout", f"{domain}/{RUN}"],
        ["bootstrap", domain, str(plist)],
    ], calls()
    assert not (agents / f"{BOARD}.plist").exists()
    assert [line for line in lines if line.startswith("push (as the service):")], said
    assert lines[-1] == "next: rudnik doctor", said

    # status: the agent's state from launchctl, then the last lines of the log its plist names, whatever RUDNIK_STATE
    # the terminal asking has.
    _ = Path(agent["StandardOutPath"]).write_text("kit-loop-line\n", encoding="utf-8")
    with monkeypatch.context() as elsewhere:
        elsewhere.setenv("RUDNIK_STATE", str(tmp / "another-state"))
        code, lines, said = rudnik_says("service", "status")
    assert code == 0 and lines == [f"{RUN}: running", "kit-loop-line"], said

    # With the board plug-in: its agent too; installing again replaces the loaded loop's agent.
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    before = len(calls())
    code, _, said = rudnik_says("service", "install")
    assert code == 0, said
    board = plistlib.loads((agents / f"{BOARD}.plist").read_bytes())
    assert board["ProgramArguments"][1:] == ["board"], board
    assert calls()[before:] == [
        ["bootout", f"{domain}/{RUN}"],
        ["bootstrap", domain, str(plist)],
        ["bootout", f"{domain}/{BOARD}"],
        ["bootstrap", domain, str(agents / f"{BOARD}.plist")],
    ], calls()

    # A refused load of a new agent is a refusal of install that names launchctl's words, and puts the agent it
    # replaced back: its old file, loaded again.
    monkeypatch.setenv("PATH", os.pathsep.join((path, str(tmp / "more"))))
    working, before = plist.read_bytes(), len(calls())
    (launchctl / "refuse").touch()
    code, _, said = rudnik_says("service", "install")
    assert code == cli.EXIT_REFUSED and "Bootstrap failed: 5" in said, said
    assert plist.read_bytes() == working and (launchctl / RUN).exists(), said
    assert calls()[before:] == [
        ["bootout", f"{domain}/{RUN}"],
        ["bootstrap", domain, str(plist)],
        ["bootstrap", domain, str(plist)],
    ], calls()

    # A launchctl that fails otherwise than on nothing loaded: status and remove are refused with its words, and
    # remove keeps the file of the agent it could not unload.
    (launchctl / "stuck").touch()
    for form in ("status", "remove"):
        code, _, said = rudnik_says("service", form)
        assert code == cli.EXIT_REFUSED and "Input/output error" in said, said
    assert plist.read_bytes() == working, said
    (launchctl / "stuck").unlink()

    # remove: both agents unloaded and gone; status then says not loaded.
    code, _, said = rudnik_says("service", "remove")
    assert code == 0, said
    assert not plist.exists() and not (agents / f"{BOARD}.plist").exists(), said
    assert not (launchctl / RUN).exists() and not (launchctl / BOARD).exists()
    code, lines, said = rudnik_says("service", "status")
    assert code == 0 and lines[0] == f"{RUN}: not loaded", said

    # A refused first load leaves no agent file behind.
    (launchctl / "refuse").touch()
    code, _, said = rudnik_says("service", "install")
    assert code == cli.EXIT_REFUSED and "Bootstrap failed: 5" in said, said
    assert not plist.exists() and not (launchctl / RUN).exists(), said
```

## Inputs
- what: launchctl on a Mac, as the walk's stand-in answers
- from: this box

## Files
- rudnik/verbs/service.py
- tests/test_service_mac.py
- tests/grants/289-rudnik-service-is-a-launchd-agent-on-a-mac.txt

## Depends on
-

## Size
+89 under rudnik/ (measured after `just fmt`), +202 in the new walk. A trial build on main (after spec 275 landed) passed
tests/test_service_mac.py, tests/test_service.py and tests/test_module_budget.py, and 474 of the suite's tests; the one red,
tests/test_conf.py's ruff walk, fails the same way on main (tests/test_red_judge.py and tests/test_update_trial.py's imports).

## Out of scope
- Machine detection and doctor on a Mac: spec 277.
- A launchd daemon that runs with nobody logged in: it needs root and a user's keychain the loop cannot reach.
- The put-back when a new kit cannot start, on a Mac: no OnFailure in launchd; the update plug-in's own put-back still
  runs for a failed install, doctor or exec.
