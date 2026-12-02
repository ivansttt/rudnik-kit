"""`rudnik service install | remove`: the loop as a user unit that outlives the login and never cuts a step (spec 039).

The walk runs `rudnik` in this process under the kit's home, with PATH holding the kit's bin and a folder of the host
tools a push needs (git, python3, sh), so no host systemd, login session or agent shows through. `systemctl` and
`loginctl` are fakes that keep every call; `rudnik` is a shim on PATH that starts this checkout's command.
"""

import importlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from rudnik import cli

# Imported at the top, so the gate's load records name rudnik/verbs/service.py.
try:
    from rudnik.verbs import service as _service_verb
except ImportError:
    # Before the verb exists the walk fails on its first run, not the whole file's collection.
    _service_verb = None

kit = importlib.import_module("kit")
walk = importlib.import_module("test_seats")

# Found now, while PATH is still the host's: the walk sets PATH to the kit's own folders.
TOOLS = {
    "sh": shutil.which("sh"),
    "git": shutil.which("git"),
    "python3": sys.executable,
}

UNIT = "rudnik.service"
BOARD_UNIT = "rudnik-board.service"
BACK_UNIT = "rudnik-back.service"
OLLAMA_UNIT = "rudnik-ollama.service"
VENDOR_KEY = "kit-service-anthropic-key"
TOKEN = "kit-service-github-token"
NO_BUS = "Failed to connect to bus: No medium found"
COPIED = {"PATH", "RUDNIK_CONFIG", "RUDNIK_STATE"}

# The fake systemctl: each call is one json line in calls.jsonl, with whether the unit file was there. While
# no-user-systemd exists, every `--user` call fails as it does where no user systemd runs.
FAKE_SYSTEMCTL = r"""#!{python}
import json, os, sys
from pathlib import Path

HOME, UNIT = Path({home!r}), Path({unit!r})
argv = sys.argv[1:]
with open(HOME / "calls.jsonl", "a") as calls:
    calls.write(json.dumps({{"argv": argv, "unit": UNIT.exists()}}) + "\n")
if "--user" in argv and (HOME / "no-user-systemd").exists():
    print({no_bus!r}, file=sys.stderr)
    sys.exit(1)
words = [arg for arg in argv if not arg.startswith("-")]
sub = words[0] if words else ""
if sub == "is-system-running":
    print("running")
elif sub == "show-environment":
    print("PATH=/usr/bin:/bin")
elif sub == "is-enabled":
    print("enabled")
elif sub == "is-active":
    print("active")
elif sub == "status":
    print("* rudnik.service - rudnik\n     Active: active (running)")
elif sub == "show":
    print((HOME / "result").read_text() if (HOME / "result").exists() else "success")
sys.exit(0)
"""

# The fake loginctl: each call is one json line in calls.jsonl; lingering is on for every user while lingering exists.
FAKE_LOGINCTL = r"""#!{python}
import json, sys
from pathlib import Path

HOME = Path({home!r})
argv = sys.argv[1:]
with open(HOME / "calls.jsonl", "a") as calls:
    calls.write(json.dumps(argv) + "\n")
if any("enable-linger" in arg or "disable-linger" in arg for arg in argv):
    sys.exit(0)
word = "yes" if (HOME / "lingering").exists() else "no"
print(word if "--value" in argv else f"Linger={{word}}")
sys.exit(0)
"""

# `rudnik` as the unit will start it: this checkout's command, by an absolute path on PATH.
RUDNIK_SHIM = """#!/bin/sh
exec {python} -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from rudnik import cli; sys.exit(cli.main())' {root} "$@"
"""


def _script(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)
    return path


def _rudnik(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, *args: str
) -> tuple[int, list[str], str]:
    """`rudnik <args>` in this process with stdin at /dev/null: (exit, stdout's non-blank lines, all it said)."""
    stdin = open(os.devnull, encoding="utf-8")  # noqa: SIM115 -- closed below
    monkeypatch.setattr(sys, "stdin", stdin)
    _ = capsys.readouterr()
    try:
        code = cli.main(list(args))
    finally:
        stdin.close()
    said = capsys.readouterr()
    lines = [line.strip() for line in said.out.splitlines() if line.strip()]
    return code, lines, f"exit {code}\n--- stdout\n{said.out}--- stderr\n{said.err}"


def _calls(folder: Path) -> list:
    """Every call a fake kept in folder, in order."""
    calls = folder / "calls.jsonl"
    if not calls.exists():
        return []
    return [json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()]


def _environment(unit: str) -> dict[str, str]:
    """NAME -> value of every `Environment=` assignment in the unit, systemd's quoting undone."""
    found: dict[str, str] = {}
    for line in unit.splitlines():
        line = line.strip()
        if not line.startswith("Environment="):
            continue
        for item in shlex.split(line.removeprefix("Environment=")):
            name, sep, value = item.partition("=")
            assert sep, f"an Environment= item with no value: {line!r}"
            assert name not in found, f"{name} is set twice in the unit:\n{unit}"
            found[name] = value.replace("%%", "%")
    return found


def _settings(unit: str, key: str) -> list[str]:
    return [
        line.strip().partition("=")[2].strip()
        for line in unit.splitlines()
        if line.strip().partition("=")[0].strip() == key
    ]


def _refuses_a_line_break_resolve_brings(
    tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    unit_path: Path,
    systemctl: Path,
) -> None:
    """A RUDNIK_CONFIG or RUDNIK_STATE whose raw value is one line but whose resolved path holds a line break is
    refused with exit 2: no unit written, nothing enabled (the review of spec 039, 6c35ce20504b)."""
    for name, folder in (
        ("RUDNIK_CONFIG", "config\nextra"),
        ("RUDNIK_STATE", "state\rextra"),
    ):
        target = tmp / folder
        target.mkdir()
        link = tmp / f"{name.lower()}-link"
        link.symlink_to(target, target_is_directory=True)
        before = len(_calls(systemctl))
        with monkeypatch.context() as patch:
            patch.setenv(name, str(link))
            code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
        assert code == cli.EXIT_REFUSED, (name, said)
        assert name in said, (name, said)
        assert not unit_path.exists(), (name, unit_path.read_text(encoding="utf-8"))
        later = [call["argv"] for call in _calls(systemctl)][before:]
        assert not any("enable" in argv for argv in later), (name, later)


def test_the_service_is_a_user_unit_that_never_cuts_a_running_step(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tmp = tmp_path.resolve()
    env = walk.enter_home(tmp, monkeypatch)
    home = Path(env["HOME"])
    tools = tmp / "tools"
    tools.mkdir()
    for name, where in TOOLS.items():
        assert where is not None, f"the host has no {name}"
        (tools / name).symlink_to(where)
    path = os.pathsep.join((env["PATH"], str(tools)))
    monkeypatch.setenv("PATH", path)
    runtime = tmp / "run"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("USER", "kit")
    monkeypatch.setenv("LOGNAME", "kit")

    unit_path = home / ".config" / "systemd" / "user" / UNIT
    board_path = unit_path.with_name(BOARD_UNIT)
    systemctl, loginctl = tmp / "systemctl", tmp / "loginctl"
    systemctl.mkdir()
    loginctl.mkdir()
    _script(
        tmp / "bin" / "systemctl",
        FAKE_SYSTEMCTL.format(
            python=sys.executable,
            home=str(systemctl),
            unit=str(unit_path),
            no_bus=NO_BUS,
        ),
    )
    _script(
        tmp / "bin" / "loginctl",
        FAKE_LOGINCTL.format(python=sys.executable, home=str(loginctl)),
    )
    (loginctl / "lingering").touch()
    rudnik = _script(
        tmp / "bin" / "rudnik",
        RUDNIK_SHIM.format(
            python=shlex.quote(sys.executable), root=shlex.quote(str(ROOT))
        ),
    )
    monkeypatch.setattr(sys, "argv", [str(rudnik)])

    # One project, brought in from the kit's remote.
    remote = Path(
        kit.remote(
            tmp,
            {
                "pyproject.toml": '[project]\nname = "shop"\n',
                "tests/test_shop.py": "def test_shop():\n    assert True\n",
            },
        )
    )
    project = remote.name.removesuffix(".git")
    code, _, said = _rudnik(capsys, monkeypatch, "add", str(remote), "--yes")
    assert code == 0, said

    # The installer's environment also holds what the service must never see.
    agent = tmp / "agent.sock"
    monkeypatch.setenv("SSH_AUTH_SOCK", str(agent))
    monkeypatch.setenv("ANTHROPIC_API_KEY", VENDOR_KEY)
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)
    installer = dict(os.environ)

    # install, the user lingering: the unit, the reload and the start, and the push proved as the service.
    code, lines, said = _rudnik(capsys, monkeypatch, "service", "install")
    assert code == 0, said
    assert unit_path.is_file(), said
    unit = unit_path.read_text(encoding="utf-8")

    starts = _settings(unit, "ExecStart")
    assert len(starts) == 1, unit
    command = shlex.split(starts[0].lstrip("-@:+!"))
    assert Path(command[0]).is_absolute(), unit
    assert Path(command[0]).name == "rudnik", unit
    assert os.access(command[0], os.X_OK), unit
    assert "run" in command[1:], unit
    assert _settings(unit, "Restart") and _settings(unit, "Restart")[-1] in (
        "on-failure",
        "always",
    ), unit
    assert _settings(unit, "KillMode") == ["process"], unit
    assert "SSH_AUTH_SOCK" in " ".join(_settings(unit, "UnsetEnvironment")).split(), (
        unit
    )

    environment = _environment(unit)
    assert set(environment) == COPIED, unit
    assert environment["PATH"] == installer["PATH"], unit
    assert environment["RUDNIK_CONFIG"] == installer["RUDNIK_CONFIG"], unit
    assert environment["RUDNIK_STATE"] == installer["RUDNIK_STATE"], unit
    assert not _settings(unit, "EnvironmentFile"), unit
    assert not _settings(unit, "PassEnvironment"), unit
    for secret in (VENDOR_KEY, TOKEN, str(agent)):
        assert secret not in unit, (secret, unit)

    calls = [call["argv"] for call in _calls(systemctl)]
    reload = ["--user", "daemon-reload"]
    enable = ["--user", "enable", "--now", UNIT]
    assert reload in calls and enable in calls, calls
    assert calls.index(reload) < calls.index(enable), calls
    assert _calls(systemctl)[calls.index(reload)]["unit"], (
        "the reload ran before the unit was written"
    )
    # No board plug-in installed: no board unit, and systemctl never hears of one (spec 224).
    assert not board_path.exists(), board_path.read_text(encoding="utf-8")
    assert not any(BOARD_UNIT in argv for argv in calls), calls
    # No local seat: no ollama unit (spec 335).
    assert not unit_path.with_name(OLLAMA_UNIT).exists()

    pushes = [line for line in lines if line.startswith("push (as the service):")]
    assert len(pushes) == 1, said
    assert project in pushes[0], said
    assert lines[-1] == "next: rudnik doctor", said
    probes = subprocess.run(
        ["git", "--git-dir", str(remote), "for-each-ref", "--format=%(refname)"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "rudnik-doctor-" not in probes, probes

    for argv in _calls(loginctl):
        assert not any(arg.endswith("-linger") for arg in argv), argv

    # remove: the unit stopped, disabled and gone.
    code, _, said = _rudnik(capsys, monkeypatch, "service", "remove")
    assert code == 0, said
    later = [call["argv"] for call in _calls(systemctl)][len(calls) :]
    assert any(
        "--user" in argv and "disable" in argv and UNIT in argv for argv in later
    ), later
    assert not unit_path.exists(), said

    # The board plug-in installed (spec 224): install writes the board's unit beside the loop's, from the same text.
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    before = len(_calls(systemctl))
    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
    assert code == 0, said
    assert unit_path.is_file() and board_path.is_file(), said
    board = board_path.read_text(encoding="utf-8")
    starts = _settings(board, "ExecStart")
    assert len(starts) == 1, board
    board_command = shlex.split(starts[0].lstrip("-@:+!"))
    assert board_command[0] == command[0], board
    assert board_command[1:] == ["board"], board
    environment = _environment(board)
    assert set(environment) == COPIED, board
    for name in COPIED:
        assert environment[name] == installer[name], (name, board)
    for secret in (VENDOR_KEY, TOKEN, str(agent)):
        assert secret not in board, (secret, board)
    later = [call["argv"] for call in _calls(systemctl)][before:]
    board_enable = ["--user", "enable", "--now", BOARD_UNIT]
    assert reload in later and board_enable in later, later
    assert later.index(reload) < later.index(board_enable), later
    # No update plug-in installed: no put-back unit, and the loop's unit names none (spec 275).
    back_path = unit_path.with_name(BACK_UNIT)
    assert not back_path.exists() and not _settings(
        unit_path.read_text(encoding="utf-8"), "OnFailure"
    )

    # The local seat on another box's server and ollama on PATH (spec 335): no ollama unit here.
    ollama_path = unit_path.with_name(OLLAMA_UNIT)
    up, served = tmp / "up", tmp / "served"
    fake = f'#!/bin/sh\nif [ "$1" = serve ]; then echo "$OLLAMA_HOST" > {served}; else test -e {up}; fi\n'
    ollama = _script(tmp / "bin" / "ollama", fake)
    seat = '[seats.local]\nurl = "http://{}/v1"\nmodel = "kit-small:1b"\n'
    config = Path(installer["RUDNIK_CONFIG"]) / "config.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    _ = config.write_text(seat.format("models.example:11434"), encoding="utf-8")

    # The update plug-in installed too (spec 275): rudnik-back.service beside the loop's unit, written but never enabled or
    # started, and the loop's unit names it as its OnFailure with a start limit of five starts a minute.
    assert kit.plugin("update", site, monkeypatch) == "rudnik_update"
    before = len(_calls(systemctl))
    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
    assert code == 0, said
    loop_unit = unit_path.read_text(encoding="utf-8")
    assert _settings(loop_unit, "OnFailure") == [BACK_UNIT], loop_unit
    assert _settings(loop_unit, "StartLimitIntervalSec") == ["60"], loop_unit
    assert _settings(loop_unit, "StartLimitBurst") == ["5"], loop_unit
    assert _settings(board_path.read_text(encoding="utf-8"), "OnFailure") == []
    later = [call["argv"] for call in _calls(systemctl)][before:]
    assert not any(BACK_UNIT in argv for argv in later), later
    back_unit = back_path.read_text(encoding="utf-8")
    assert _settings(back_unit, "Type") == ["oneshot"], back_unit
    # OnFailure starts it at each failed start of the loop: with a start limit of its own it would be spent before the loop's.
    assert _settings(back_unit, "StartLimitIntervalSec") == ["0"], back_unit
    for secret in (VENDOR_KEY, TOKEN, str(agent)):
        assert secret not in back_unit, (secret, back_unit)

    def words(value: str) -> list[str]:
        """A unit's command line as systemd runs it: its words, `$$` and `%%` undone."""
        return [w.replace("$$", "$").replace("%%", "%") for w in shlex.split(value)]

    def condition() -> int:
        (value,) = _settings(back_unit, "ExecCondition")
        return subprocess.run(words(value), env={"PATH": path}, check=False).returncode

    # The condition holds only with the update plug-in's script in the state folder and the loop's unit at its start limit;
    # then the start runs that script, and the loop's unit is reset and started.
    script = Path(installer["RUDNIK_STATE"]) / "update" / "back.sh"
    marker = tmp / "put-back-ran"
    assert condition() != 0
    script.parent.mkdir(parents=True, exist_ok=True)
    _ = script.write_text(f"echo ran > {shlex.quote(str(marker))}\n", encoding="utf-8")
    assert condition() != 0
    _ = (systemctl / "result").write_text("start-limit-hit\n", encoding="utf-8")
    assert condition() == 0
    (start,) = _settings(back_unit, "ExecStart")
    assert subprocess.run(words(start), env={"PATH": path}, check=False).returncode == 0
    assert marker.read_text(encoding="utf-8") == "ran\n"
    posts = [words(value)[1:] for value in _settings(back_unit, "ExecStartPost")]
    assert posts == [["--user", "reset-failed", UNIT], ["--user", "start", UNIT]], posts
    assert not ollama_path.exists(), ollama_path.read_text(encoding="utf-8")

    # The local seat on this box: install writes and starts ollama's unit, which waits while another server answers where
    # the seat's url points (`ollama list` exits 0: a terminal's, or the distribution's), then serves there.
    _ = config.write_text(seat.format("127.0.0.1:11999"), encoding="utf-8")
    before = len(_calls(systemctl))
    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
    assert code == 0, said
    unit = ollama_path.read_text(encoding="utf-8")
    assert _environment(unit) == {"OLLAMA_HOST": "127.0.0.1:11999"}, unit
    assert _settings(unit, "Restart") == ["always"], unit
    later = [call["argv"] for call in _calls(systemctl)][before:]
    assert ["--user", "enable", "--now", OLLAMA_UNIT] in later, later
    assert not any("restart" in argv for argv in later), later
    (start,) = [words(value) for value in _settings(unit, "ExecStart")]
    assert start[-1] == str(ollama), start
    host = {**os.environ, "OLLAMA_HOST": "127.0.0.1:11999"}
    up.touch()
    with pytest.raises(subprocess.TimeoutExpired):
        _ = subprocess.run(start, env=host, check=False, timeout=2)
    assert not served.exists()
    up.unlink()
    assert subprocess.run(start, env=host, check=False, timeout=30).returncode == 0
    assert served.read_text(encoding="utf-8") == "127.0.0.1:11999\n"

    # The seat's port changed: the rewritten unit is restarted, so the server moves with it.
    _ = config.write_text(seat.format("127.0.0.1:11998"), encoding="utf-8")
    before = len(_calls(systemctl))
    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
    assert code == 0, said
    unit = ollama_path.read_text(encoding="utf-8")
    assert _environment(unit) == {"OLLAMA_HOST": "127.0.0.1:11998"}, unit
    later = [call["argv"] for call in _calls(systemctl)][before:]
    assert ["--user", "restart", OLLAMA_UNIT] in later, later

    # A url Python cannot read writes no ollama unit and still installs the loop; the unit there goes, stopped and disabled.
    _ = config.write_text(seat.format("[localhost:11434"), encoding="utf-8")
    before = len(_calls(systemctl))
    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
    assert code == 0, said
    later = [call["argv"] for call in _calls(systemctl)][before:]
    assert ["--user", "disable", "--now", OLLAMA_UNIT] in later, later
    assert ["--user", "enable", "--now", UNIT] in later, later
    assert not ollama_path.exists(), said
    _ = config.write_text(seat.format("localhost:11998"), encoding="utf-8")
    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
    assert code == 0, said
    assert _environment(ollama_path.read_text(encoding="utf-8")) == {
        "OLLAMA_HOST": "localhost:11998"
    }

    # remove: every unit stopped, disabled and gone; the put-back unit, never enabled, is only deleted.
    before = len(_calls(systemctl))
    code, _, said = _rudnik(capsys, monkeypatch, "service", "remove")
    assert code == 0, said
    later = [call["argv"] for call in _calls(systemctl)][before:]
    assert any(
        "--user" in argv and "disable" in argv and BOARD_UNIT in argv for argv in later
    ), later
    assert not any(BACK_UNIT in argv for argv in later), later
    assert not unit_path.exists() and not board_path.exists(), said
    assert not back_path.exists(), said
    assert ["--user", "disable", "--now", OLLAMA_UNIT] in later, later
    assert not ollama_path.exists(), said

    # Lingering off (spec 193): install is refused with the one fix, before it writes the unit, reloads or enables.
    (loginctl / "lingering").unlink()
    before = len(_calls(systemctl))
    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
    assert code == cli.EXIT_REFUSED, said
    assert "sudo loginctl enable-linger kit" in said, said
    assert not unit_path.exists() and not board_path.exists(), said
    later = [call["argv"] for call in _calls(systemctl)][before:]
    assert not any("daemon-reload" in argv or "enable" in argv for argv in later), later
    for argv in _calls(loginctl):
        assert not any(arg.endswith("-linger") for arg in argv), argv
    (loginctl / "lingering").touch()

    # A path whose line break comes only from resolving it is refused as a raw one is, and writes nothing.
    _refuses_a_line_break_resolve_brings(tmp, monkeypatch, capsys, unit_path, systemctl)
    assert not board_path.exists(), board_path.read_text(encoding="utf-8")

    # Where no user systemd runs, install is refused with the other way, and writes nothing.
    (systemctl / "no-user-systemd").touch()
    code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
    assert code == cli.EXIT_REFUSED, said
    assert "rudnik run" in said and "multiplexer" in said.lower(), said
    assert not unit_path.exists() and not board_path.exists(), said


# A loginctl that never answers: it sleeps past doctor's proof clock.
HUNG_LOGINCTL = r"""#!{python}
import time

time.sleep(60)
"""


def test_install_names_the_linger_fix_before_it_asks_systemd_anything(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Linger off is refused with its fix before any systemctl call (spec 193): with no user bus, or a hung loginctl."""
    tmp = tmp_path.resolve()
    _ = walk.enter_home(tmp, monkeypatch)
    monkeypatch.setenv("USER", "kit")
    monkeypatch.setenv("LOGNAME", "kit")
    systemctl, loginctl = tmp / "systemctl", tmp / "loginctl"
    systemctl.mkdir()
    loginctl.mkdir()
    unit_path = Path(os.environ["HOME"]) / ".config" / "systemd" / "user" / UNIT
    _script(
        tmp / "bin" / "systemctl",
        FAKE_SYSTEMCTL.format(
            python=sys.executable,
            home=str(systemctl),
            unit=str(unit_path),
            no_bus=NO_BUS,
        ),
    )
    (systemctl / "no-user-systemd").touch()
    fake = FAKE_LOGINCTL.format(python=sys.executable, home=str(loginctl))
    _script(tmp / "bin" / "loginctl", fake)
    monkeypatch.setattr(
        importlib.import_module("rudnik.verbs.doctor"), "PROOF_SECONDS", 2.0
    )

    # No user bus and lingering off: the linger fix, not the multiplexer's way; then a loginctl that hangs.
    for hung in (False, True):
        if hung:
            _script(
                tmp / "bin" / "loginctl", HUNG_LOGINCTL.format(python=sys.executable)
            )
        code, _, said = _rudnik(capsys, monkeypatch, "service", "install")
        assert code == cli.EXIT_REFUSED, (hung, said)
        assert "sudo loginctl enable-linger kit" in said, (hung, said)
        assert "multiplexer" not in said.lower(), (hung, said)
        assert _calls(systemctl) == [], (hung, said)
        assert not unit_path.exists(), (hung, said)


def _as_systemd_runs(value: str) -> list[str]:
    """An Exec line's words as systemd runs them: past the executable, $NAME and ${NAME} substituted (unset here, so
    empty), then `$$` and `%%` undone."""
    first, *rest = shlex.split(value)
    keep = "\0"
    rest = [re.sub(r"\$(\{\w+\}|\w+)", "", w.replace("$$", keep)) for w in rest]
    return [w.replace(keep, "$").replace("%%", "%") for w in (first, *rest)]


def test_a_path_with_a_dollar_reaches_the_shell_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ollama's path and the put-back script's are Exec arguments (spec 335, 275): a `${NAME}` in them is the path's own,
    never substituted by systemd."""
    service = importlib.import_module("rudnik.verbs.service")
    tmp = tmp_path.resolve()
    _ = walk.enter_home(tmp, monkeypatch)
    folder = tmp / "opt" / "${UNSET_NAME}"
    served = tmp / "served"
    fake = f'#!/bin/sh\nif [ "$1" = serve ]; then echo "$OLLAMA_HOST" > {served}; else exit 1; fi\n'
    ollama = _script(folder / "bin" / "ollama", fake)
    monkeypatch.setenv(
        "PATH", os.pathsep.join((str(ollama.parent), os.environ["PATH"]))
    )
    config = Path(os.environ["RUDNIK_CONFIG"]) / "config.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    seat = '[seats.local]\nurl = "http://127.0.0.1:11434/v1"\nmodel = "kit-small:1b"\n'
    _ = config.write_text(seat, encoding="utf-8")

    unit = service._ollama()
    (start,) = _settings(unit, "ExecStart")
    argv = _as_systemd_runs(start)
    assert argv[-1] == str(ollama), argv
    host = {**os.environ, **_environment(unit)}
    assert subprocess.run(argv, env=host, check=False, timeout=30).returncode == 0
    assert served.read_text(encoding="utf-8") == "127.0.0.1:11434\n"

    monkeypatch.setenv("RUDNIK_STATE", str(folder / "state"))
    (start,) = _settings(service._back(), "ExecStart")
    script = folder / "state" / "update" / "back.sh"
    assert _as_systemd_runs(start) == ["/bin/sh", str(script)], start
