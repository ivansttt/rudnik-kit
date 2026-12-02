"""Keep `rudnik run` (and `rudnik board` as rudnik-board.service, when installed, and the local seat's ollama) going as user services past logout and reboot: `rudnik service install | remove | status`."""

import os
import platform
import plistlib
import shutil
import subprocess
import sys
import urllib.parse
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from rudnik import cli, conf, local, seats
from rudnik.verbs import doctor

UNIT = "rudnik.service"
BACK = "rudnik-back.service"  # with the update plug-in: its put-back, when the loop cannot start (spec 275)
OLLAMA = "rudnik-ollama.service"  # with [seats.local] on this box: its model server (spec 335)
UNITS = {
    "run": (UNIT, "the loop that moves every project's features a step a tick"),
    "board": ("rudnik-board.service", "the board page on 127.0.0.1"),
    "update": (BACK, "the last kit back when a new one cannot start"),
    "ollama": (OLLAMA, "the model server the local seat reviews with"),
}
# launchd's labels on macOS (spec 289), and launchctl's exits for a service not loaded ("No such process", "Could not find
# service").
AGENTS = {"run": "dev.rudnik.run", "board": "dev.rudnik.board"}
GONE = (3, 113)
USAGE = "usage: rudnik service install | remove | status"
NO_USER_SYSTEMD = "this box runs no user systemd: run `rudnik run` in a terminal multiplexer (tmux, screen)"
COPIED = ("PATH",)
COPIED_PATHS = ("RUDNIK_CONFIG", "RUDNIK_STATE")
LOGIN = ("HOME", "USER", "LOGNAME")
SYSTEMCTL_SECONDS = 60.0
LOG_LINES = "10"
# systemd's escapes inside a double-quoted Environment= item; `%` is a specifier, so doubled.
QUOTING = str.maketrans({"%": "%%", "\\": "\\\\", '"': '\\"'})
# An Exec line's arguments past the executable: systemd substitutes $NAME and ${NAME} there too.
ARGUMENT = str.maketrans({"%": "%%", "\\": "\\\\", '"': '\\"', "$": "$$"})


def main(args: list[str]) -> int:
    forms = {"install": _install, "remove": _remove, "status": _status}
    if len(args) != 1 or args[0] not in forms:
        raise cli.Refused(USAGE)
    if platform.system() == "Darwin":  # launchd agents, not systemd units (spec 289)
        return _mac(args[0])
    if args == ["install"] and not (lingers := doctor.lingering())[0]:
        raise cli.Refused(
            lingers[1]
        )  # first: no unit for a loop that logout would stop
    _ = _systemctl("show-environment")  # refused here where no user systemd runs
    return forms[args[0]]()


def _install() -> int:
    variables = _service_variables()
    rudnik = _rudnik()
    verbs = ["run", *sorted({v for v, _, _ in cli.plugin_verbs() if v in UNITS})]
    ollama, served = _ollama(), _unit_path(OLLAMA)
    verbs += ["ollama"] if ollama else []
    was = served.read_text(encoding="utf-8") if served.exists() else ""
    # The seat moved off this box, or ollama off PATH: the unit there goes (spec 335).
    if was and not ollama:
        _ = _systemctl("disable", "--now", OLLAMA)
        served.unlink()
        print(f"removed {served}")
    for verb in verbs:
        path = _unit_path(UNITS[verb][0])
        path.parent.mkdir(parents=True, exist_ok=True)
        text = _unit(rudnik, verb, variables, back="update" in verbs)
        text = ollama if verb == "ollama" else _back() if verb == "update" else text
        _ = path.write_text(text, encoding="utf-8")
    _ = _systemctl("daemon-reload")
    for unit in (UNITS[verb][0] for verb in verbs if verb != "update"):
        _ = _systemctl("enable", "--now", unit)
        print(f"installed {_unit_path(unit)}; it runs as {unit}")
    # enable --now leaves a running server where the old unit said.
    if was and ollama and was != ollama:
        _ = _systemctl("restart", OLLAMA)
    return _proved(variables)


def _mac(form: str) -> int:
    """`rudnik service` on macOS (spec 289): the loop, and the board when installed, as launchd agents of the login (a Mac
    that builds stays logged in), started again when they fail; a stop ends the loop alone. The put-back is Linux's."""
    domain, folder = f"gui/{os.getuid()}", Path.home() / "Library" / "LaunchAgents"
    if form == "status":
        return _mac_status(domain, folder / f"{AGENTS['run']}.plist")
    if form == "remove":
        for label in AGENTS.values():
            path = folder / f"{label}.plist"
            # Refused when launchctl cannot unload it: the file of an agent still loaded stays.
            _ = _bootout(f"{domain}/{label}")
            print(f"removed {path}" if path.exists() else f"no {path}")
            path.unlink(missing_ok=True)
        return 0
    # First, so a refusal here unloads nothing.
    variables, rudnik = _service_variables(), _rudnik()
    log = conf.state_dir().resolve() / "service.log"
    plugged = {"board"} & {verb for verb, _, _ in cli.plugin_verbs()}
    for verb in ["run", *plugged]:
        label, path = AGENTS[verb], folder / f"{AGENTS[verb]}.plist"
        # SSH_AUTH_SOCK empty: the login's agent socket never reaches the loop, as UnsetEnvironment does on Linux.
        agent = {"Label": label, "ProgramArguments": [str(rudnik), verb], "RunAtLoad": True, "AbandonProcessGroup": True,
                 "EnvironmentVariables": variables | {"SSH_AUTH_SOCK": ""}, "KeepAlive": {"SuccessfulExit": False},
                 "StandardOutPath": str(log), "StandardErrorPath": str(log)}  # fmt: skip
        folder.mkdir(parents=True, exist_ok=True)
        old = path.read_bytes() if path.is_file() else None
        loaded = _bootout(f"{domain}/{label}")  # a loaded agent is replaced
        _ = path.write_bytes(plistlib.dumps(agent))
        done = _run(["launchctl", "bootstrap", domain, str(path)])
        if done.returncode != 0:
            # The agent as it was: its old file back, loaded again if it was; no new file left behind.
            _ = path.write_bytes(old) if old is not None else path.unlink()
            said = f"launchctl bootstrap failed: {done.stderr.strip()}"
            if (
                loaded
                and _run(["launchctl", "bootstrap", domain, str(path)]).returncode
            ):
                said += f"; {label} as it was is not loaded again"
            raise cli.Refused(said)
        print(f"installed {path}; it runs as {label}")
    return _proved(variables)


def _bootout(target: str) -> bool:
    """Whether target was loaded and is now out; refused when launchctl fails otherwise than on nothing loaded."""
    done = _run(["launchctl", "bootout", target])
    if done.returncode not in (0, *GONE):
        raise cli.Refused(f"launchctl bootout {target} failed: {done.stderr.strip()}")
    return done.returncode == 0


def _mac_status(domain: str, plist: Path) -> int:
    """The loop agent's state from launchctl, then the last lines of the log its installed plist names."""
    said = _run(["launchctl", "print", f"{domain}/{AGENTS['run']}"])
    if said.returncode not in (0, *GONE):
        raise cli.Refused(f"launchctl print failed: {said.stderr.strip()}")
    states = [
        line.strip()[8:]
        for line in said.stdout.splitlines()
        if line.strip().startswith("state = ")
    ]
    state = (states or ["unknown"])[0] if said.returncode == 0 else "not loaded"
    print(f"{AGENTS['run']}: {state}")
    out = (
        plistlib.loads(plist.read_bytes()).get("StandardOutPath")
        if plist.is_file()
        else None
    )
    lines = (
        Path(out).read_text(encoding="utf-8", errors="replace").splitlines()
        if out and Path(out).is_file()
        else []
    )
    print("\n".join(lines[-int(LOG_LINES) :]) or "(no log)")
    return 0


def _proved(variables: dict[str, str]) -> int:
    print(f"push (as the service): {_push_as_service(variables)}")
    print("a terminal's `rudnik doctor` proves the terminal's push, not the service's")
    print("next: rudnik doctor")
    return 0


def _remove() -> int:
    for unit, _ in UNITS.values():
        path = _unit_path(unit)
        if unit == UNIT or path.exists():  # systemd cannot disable an unknown unit
            if unit != BACK:  # never enabled (spec 275)
                _ = _systemctl("disable", "--now", unit)
            path.unlink(missing_ok=True)
            print(f"removed {path}")
    _ = _systemctl("daemon-reload")
    return 0


def _status() -> int:
    state = _run(["systemctl", "--user", "is-active", UNIT])
    print(f"{UNIT}: {state.stdout.strip() or 'unknown'}")
    log = _run(["journalctl", "--user", "-u", UNIT, "-n", LOG_LINES, "--no-pager"])
    print(log.stdout.rstrip() or "(no log)")
    return 0


def _unit_path(unit: str) -> Path:
    return Path.home() / ".config" / "systemd" / "user" / unit


def _rudnik() -> Path:
    """This command by its absolute path, as the service will start it."""
    found = shutil.which(sys.argv[0]) or shutil.which("rudnik")
    if found is None:
        raise cli.Refused("no `rudnik` command on PATH to start as the service")
    return Path(_one_line("the rudnik command's path", str(Path(found).absolute())))


def _service_variables() -> dict[str, str]:
    """PATH, and RUDNIK_CONFIG and RUDNIK_STATE when set, as absolute paths; nothing else is copied."""
    variables = {
        name: _one_line(name, os.environ[name])
        for name in COPIED
        if os.environ.get(name)
    }
    for name in COPIED_PATHS:
        value = os.environ.get(name)
        if value:
            # Checked as set, since resolving can drop the component holding the newline,
            # and as resolved, since a symlink's target can bring one.
            path = Path(_one_line(name, value)).expanduser().resolve()
            variables[name] = _one_line(name, str(path))
    return variables


def _one_line(name: str, value: str) -> str:
    """value as given, refused when it holds a line break a unit line cannot carry."""
    if "\n" in value or "\r" in value:
        raise cli.Refused(
            f"{name} holds a newline, which a unit cannot carry; no unit written"
        )
    return value


def _unit(rudnik: Path, verb: str, variables: dict[str, str], back: bool) -> str:
    environment = "".join(
        f'Environment="{name}={value.translate(QUOTING)}"\n'
        for name, value in variables.items()
    )
    failing = f"OnFailure={BACK}\nStartLimitIntervalSec=60\nStartLimitBurst=5\n"
    return (
        "[Unit]\n"
        f"Description=rudnik: {UNITS[verb][1]}\n"
        f"{failing if back and verb == 'run' else ''}\n"
        "[Service]\n"
        f'ExecStart="{str(rudnik).translate(QUOTING)}" {verb}\n'
        "Restart=on-failure\n"
        # A stop or restart kills the loop alone, never a build or gate it started.
        "KillMode=process\n"
        f"{environment}"
        "UnsetEnvironment=SSH_AUTH_SOCK\n\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def _back() -> str:
    """rudnik-back.service (spec 275): when the loop's unit hit its start limit and the update plug-in left its put-back
    script, run it, then start the loop again."""
    script = str(conf.state_dir().resolve() / "update" / "back.sh")
    script = f'"{_one_line("the put-back script", script).translate(ARGUMENT)}"'
    systemctl = shutil.which("systemctl") or "/usr/bin/systemctl"
    result = f"$$({systemctl} --user show -p Result --value {UNIT})"
    return (
        f"[Unit]\nDescription=rudnik: {UNITS['update'][1]}\n"
        # OnFailure starts it at each failed start of the loop, so it has no start limit of its own; the condition skips all
        # but the start that hit the loop's limit.
        "StartLimitIntervalSec=0\n\n[Service]\nType=oneshot\n"
        # The script's path is the shell's $0, so the condition needs no quoting of its own.
        f'ExecCondition=/bin/sh -c \'test -f "$$0" && test "{result}" = start-limit-hit\' {script}\n'
        f"ExecStart=/bin/sh {script}\n"
        f"ExecStartPost={systemctl} --user reset-failed {UNIT}\n"
        f"ExecStartPost={systemctl} --user start {UNIT}\n"
    )


def _ollama() -> str:
    """rudnik-ollama.service (spec 335) when [seats.local] names a model on a url of this box and ollama is on PATH: it
    waits while another server answers where the url points (`ollama list` exits 0), then serves there; "" else."""
    row = seats.table().get(local.NAME)
    url, model = local.endpoint(row) if conf.is_table(row) else ("", "")
    found = shutil.which("ollama")
    try:
        where = urllib.parse.urlsplit(url)
        host = f"{where.hostname}:{where.port}" if where.port else where.hostname
    except ValueError:  # a url Python cannot read (`http://[localhost:11434/v1`): no unit, as for a server elsewhere
        return ""
    if not model or where.hostname not in ("127.0.0.1", "localhost") or not found:
        return ""
    binary = _one_line("ollama's path", str(Path(found).absolute()))
    quoted = f'"{binary.translate(ARGUMENT)}"'
    wait = 'while "$$0" list >/dev/null 2>&1; do sleep 10; done; exec "$$0" serve'
    return (
        f"[Unit]\nDescription=rudnik: {UNITS['ollama'][1]}\n\n[Service]\n"
        f"Environment=\"OLLAMA_HOST={host}\"\nExecStart=/bin/sh -c '{wait}' {quoted}\n"
        "Restart=always\nRestartSec=10\n\n[Install]\nWantedBy=default.target\n"
    )


def _push_as_service(variables: dict[str, str]) -> str:
    """Doctor's push proof (spec 031) with the service's environment: the login names and the copied variables."""
    login = {name: os.environ[name] for name in LOGIN if name in os.environ}
    with _environment({**login, **variables}):
        ok, text = doctor._push()  # pyright: ignore[reportPrivateUsage] -- the one push proof (spec 031) lives in doctor
    return text if ok else f"refused: {text}"


@contextmanager
def _environment(variables: dict[str, str]) -> Iterator[None]:
    """os.environ exactly variables for the block, then as it was."""
    saved = dict(os.environ)
    os.environ.clear()
    os.environ.update(variables)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def _systemctl(*args: str) -> subprocess.CompletedProcess[str]:
    done = _run(["systemctl", "--user", *args])
    if done.returncode != 0:
        if args == ("show-environment",):
            raise cli.Refused(NO_USER_SYSTEMD)
        said = (done.stderr.strip().splitlines() or ["(said nothing)"])[-1]
        raise cli.Refused(f"systemctl --user {' '.join(args)} failed: {said}")
    return done


def _run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            argv, capture_output=True, text=True, check=False, timeout=SYSTEMCTL_SECONDS
        )
    except FileNotFoundError as err:
        if argv[0] == "systemctl":
            raise cli.Refused(NO_USER_SYSTEMD) from err
        raise cli.Refused(f"no {argv[0]} on PATH") from err
