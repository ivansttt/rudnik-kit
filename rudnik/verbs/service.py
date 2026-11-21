"""Keep `rudnik run` going as a user service past logout and reboot: `rudnik service install | remove | status`."""

import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from rudnik import cli
from rudnik.verbs import doctor

UNIT = "rudnik.service"
USAGE = "usage: rudnik service install | remove | status"
NO_USER_SYSTEMD = "this box runs no user systemd: run `rudnik run` in a terminal multiplexer (tmux, screen)"
COPIED = ("PATH",)
COPIED_PATHS = ("RUDNIK_CONFIG", "RUDNIK_STATE")
LOGIN = ("HOME", "USER", "LOGNAME")
SYSTEMCTL_SECONDS = 60.0
LOG_LINES = "10"
# systemd's escapes inside a double-quoted Environment= item; `%` is a specifier, so doubled.
QUOTING = str.maketrans({"%": "%%", "\\": "\\\\", '"': '\\"'})


def main(args: list[str]) -> int:
    forms = {"install": _install, "remove": _remove, "status": _status}
    if len(args) != 1 or args[0] not in forms:
        raise cli.Refused(USAGE)
    if args == ["install"] and not (lingers := doctor.lingering())[0]:
        raise cli.Refused(
            lingers[1]
        )  # first: no unit for a loop that logout would stop
    _ = _systemctl("show-environment")  # refused here where no user systemd runs
    return forms[args[0]]()


def _install() -> int:
    variables = _service_variables()
    text = _unit(_rudnik(), variables)
    path = _unit_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_text(text, encoding="utf-8")
    _ = _systemctl("daemon-reload")
    _ = _systemctl("enable", "--now", UNIT)
    print(f"installed {path}; the loop runs as {UNIT}")
    print(f"push (as the service): {_push_as_service(variables)}")
    print("a terminal's `rudnik doctor` proves the terminal's push, not the service's")
    print("next: rudnik doctor")
    return 0


def _remove() -> int:
    path = _unit_path()
    _ = _systemctl("disable", "--now", UNIT)
    path.unlink(missing_ok=True)
    _ = _systemctl("daemon-reload")
    print(f"removed {path}")
    return 0


def _status() -> int:
    state = _run(["systemctl", "--user", "is-active", UNIT])
    print(f"{UNIT}: {state.stdout.strip() or 'unknown'}")
    log = _run(["journalctl", "--user", "-u", UNIT, "-n", LOG_LINES, "--no-pager"])
    print(log.stdout.rstrip() or "(no log)")
    return 0


def _unit_path() -> Path:
    return Path.home() / ".config" / "systemd" / "user" / UNIT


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


def _unit(rudnik: Path, variables: dict[str, str]) -> str:
    environment = "".join(
        f'Environment="{name}={value.translate(QUOTING)}"\n'
        for name, value in variables.items()
    )
    return (
        "[Unit]\n"
        "Description=rudnik: the loop that moves every project's features a step a tick\n\n"
        "[Service]\n"
        f'ExecStart="{str(rudnik).translate(QUOTING)}" run\n'
        "Restart=on-failure\n"
        # A stop or restart kills the loop alone, never a build or gate it started.
        "KillMode=process\n"
        f"{environment}"
        "UnsetEnvironment=SSH_AUTH_SOCK\n\n"
        "[Install]\n"
        "WantedBy=default.target\n"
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
