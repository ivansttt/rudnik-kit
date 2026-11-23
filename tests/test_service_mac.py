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
