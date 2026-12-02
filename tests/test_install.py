"""Spec 069: `install.sh` installs the checkout, runs the installed rudnik's init and then its doctor by path, says
when the bin directory is not on PATH, and never runs sudo.

`/bin/sh <repo>/install.sh` runs as a subprocess on a `PATH` that is only directories of fakes, so the script may call
nothing but uv, pipx and the rudnik it installed. Every fake is a `#!/bin/sh` script that appends one line to the
case's call log: its name, a space, its arguments. The installed rudnik logs its own `$0`, which proves it ran by its
absolute path in the bin directory the installer reported; the old rudnik first on PATH logs `old-rudnik`. The fakes
of a sound box (python3, git, podman) stand on PATH in every case, so a check put in front of the install later finds
nothing missing. Fakes call system tools only by absolute path.

Spec 179: `install.sh --yes --join <git url>...` installs the kit with every plug-in of the checkout (one `--with` an
absolute `plugins/<name>` that holds a `pyproject.toml`), then runs init `--yes`, doctor, `add <url> --yes` for each url and
`service install`, each failure stopping the run with its code; it needs uv, and a malformed `--join` is the usage.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "install.sh"
CHECKOUT = str(INSTALL.parent)
PRIVACY = ROOT / "tools" / "privacy.py"

USAGE = "usage: install.sh [--dry-run | --yes [--join <git url>...]]"
MISSING_UV = (
    "missing: uv, --join installs the plug-ins with uv tool install --with; "
    "get it with: curl -LsSf https://astral.sh/uv/install.sh | sh"
)

LOG = """log() {
  printf '%s\\n' "$*" >> "$FAKE_LOG"
}
"""


def _tool(name: str) -> str:
    found = shutil.which(name)
    assert found, f"the walk's fakes need the system's {name}"
    return str(Path(found).resolve())


def _fake(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + LOG + body + "\nexit 0\n")
    path.chmod(0o755)


def _installer(path: Path, install: str, query: str, template: Path) -> None:
    """A uv or pipx that drops the logging rudnik into $FAKE_BIN on install and names $FAKE_BIN when asked."""
    cp, chmod = _tool("cp"), _tool("chmod")
    _fake(
        path,
        f"""log {path.name} "$@"
case "$*" in
"{install} "*)
  [ "$FAKE_INSTALL_EXIT" = 0 ] || exit "$FAKE_INSTALL_EXIT"
  {cp} '{template}' "$FAKE_BIN/rudnik"
  {chmod} 755 "$FAKE_BIN/rudnik" ;;
"{query}")
  [ "$FAKE_DIR_SILENT" = 1 ] || printf '%s\\n' "$FAKE_BIN" ;;
esac""",
    )


def _hint(bin_dir: Path, profile: str) -> str:
    return f"not on PATH: {bin_dir}; add it with: echo 'export PATH=\"{bin_dir}:$PATH\"' >> {profile}"


def _in_order(calls: list[str], *wanted: str) -> bool:
    """Each wanted line stands in the log, each after the one before it."""
    at = 0
    for line in wanted:
        if line not in calls[at:]:
            return False
        at += calls[at:].index(line) + 1
    return True


def _rudniks(calls: list[str]) -> list[str]:
    return [
        line for line in calls if Path(line.split(" ", 1)[0]).name.endswith("rudnik")
    ]


def _not_on_path(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith("not on PATH")]


def test_install_runs_the_installed_rudnik_and_never_sudo(tmp_path: Path) -> None:
    assert INSTALL.is_file(), "install.sh is missing"
    base = tmp_path.resolve()
    fakes = base / "fakes"
    old, box, uv_dir, pipx_dir = (fakes / d for d in ("old", "box", "uv", "pipx"))
    template = fakes / "installed-rudnik"
    _fake(
        template,
        """log "$0" "$@"
case "$1" in
init) exit "$FAKE_INIT_EXIT" ;;
doctor) exit "$FAKE_DOCTOR_EXIT" ;;
add) exit "$FAKE_ADD_EXIT" ;;
service) exit "$FAKE_SERVICE_EXIT" ;;
esac""",
    )
    _fake(old / "rudnik", 'log old-rudnik "$@"')
    _fake(box / "sudo", 'log sudo "$@"')
    _fake(box / "python3", "log python3 \"$@\"\nprintf '%s\\n' 'Python 3.12.1'")
    _fake(box / "git", "log git \"$@\"\nprintf '%s\\n' 'git version 2.43.0'")
    _fake(box / "podman", 'log podman "$@"')
    _installer(uv_dir / "uv", "tool install --force", "tool dir --bin", template)
    _installer(
        pipx_dir / "pipx",
        "install --force",
        "environment --value PIPX_BIN_DIR",
        template,
    )
    # A checkout of its own for the join: two plug-ins, a folder with no pyproject.toml and a stray file beside them.
    checkout = base / "checkout"
    checkout.mkdir()
    shutil.copy2(INSTALL, checkout / "install.sh")
    shutil.copy2(ROOT / "pyproject.toml", checkout / "pyproject.toml")
    for name in ("alpha", "beta"):
        (checkout / "plugins" / name).mkdir(parents=True)
        (checkout / "plugins" / name / "pyproject.toml").write_text("[project]\n")
    (checkout / "plugins" / "notes").mkdir()
    (checkout / "plugins" / "notes" / "README.md").write_text("not a package\n")
    (checkout / "plugins" / "stray.toml").write_text("")
    all_calls: dict[str, list[str]] = {}

    def run(
        name: str,
        *args: str,
        installers: tuple[Path, ...] = (uv_dir, pipx_dir),
        shell: str = "/bin/bash",
        bin_on_path: bool = False,
        install: int = 0,
        dir_silent: bool = False,
        init: int = 0,
        doctor: int = 0,
        add: int = 0,
        service: int = 0,
        script: Path = INSTALL,
    ) -> tuple[int, list[str], str, list[str], Path]:
        case = base / name
        bin_dir, home, cwd = case / "bin", case / "home", case / "cwd"
        for folder in (bin_dir, home, cwd):
            folder.mkdir(parents=True)
        log = case / "calls.log"
        path = ":".join(str(d) for d in (old, box, *installers))
        if bin_on_path:
            path += f":{bin_dir}/"
        env = {
            "PATH": path,
            "HOME": str(home),
            "SHELL": shell,
            "FAKE_LOG": str(log),
            "FAKE_BIN": str(bin_dir),
            "FAKE_INSTALL_EXIT": str(install),
            "FAKE_DIR_SILENT": "1" if dir_silent else "0",
            "FAKE_INIT_EXIT": str(init),
            "FAKE_DOCTOR_EXIT": str(doctor),
            "FAKE_ADD_EXIT": str(add),
            "FAKE_SERVICE_EXIT": str(service),
        }
        done = subprocess.run(
            ["/bin/sh", str(script), *args],
            cwd=cwd,  # never the checkout: the script installs the directory that holds it
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        calls = log.read_text().splitlines() if log.exists() else []
        all_calls[name] = calls
        out = done.stdout + done.stderr
        return done.returncode, done.stdout.splitlines(), out, calls, bin_dir

    # One argument: the usage line, exit 2, nothing run.
    code, lines, out, calls, _ = run("bogus", "--bogus")
    assert code == 2, out
    assert lines and lines[0].startswith("usage: install.sh"), out
    assert calls == [], calls

    # Everything present: uv installs the checkout, the installed init runs, then its doctor; zsh's profile is named.
    code, lines, out, calls, bin_dir = run("uv", shell="/usr/bin/zsh")
    assert code == 0, (out, calls)
    assert _in_order(
        calls,
        f"uv tool install --force {CHECKOUT}",
        f"{bin_dir}/rudnik init",
        f"{bin_dir}/rudnik doctor",
    ), (calls, out)
    assert lines and lines[-1] == _hint(bin_dir, "~/.zshrc"), out

    # No uv: pipx, the same way. Neither: uv's line, exit 2.
    code, lines, out, calls, bin_dir = run("pipx", installers=(pipx_dir,))
    assert code == 0, (out, calls)
    assert _in_order(
        calls,
        f"pipx install --force {CHECKOUT}",
        f"{bin_dir}/rudnik init",
        f"{bin_dir}/rudnik doctor",
    ), (calls, out)
    code, lines, out, calls, _ = run("neither", installers=())
    assert code == 2, out
    assert any("missing: uv" in line for line in lines), out
    assert _rudniks(calls) == [], calls

    # The bin directory on PATH, written with a trailing slash: no PATH line.
    code, lines, out, calls, bin_dir = run("on-path", bin_on_path=True)
    assert code == 0, (out, calls)
    assert _in_order(calls, f"{bin_dir}/rudnik init", f"{bin_dir}/rudnik doctor"), calls
    assert _not_on_path(lines) == [], out

    # The install fails: its code, the failure line, no rudnik run.
    code, lines, out, calls, _ = run("install-fails", install=3)
    assert code == 3, out
    assert f"failed: uv tool install --force {CHECKOUT}" in lines, out
    assert _rudniks(calls) == [], calls

    # The bin query prints nothing: exit 1, no rudnik run.
    code, lines, out, calls, _ = run("dir-silent", dir_silent=True)
    assert code == 1, out
    assert _rudniks(calls) == [], calls

    # Init fails: its code, no doctor, no PATH line.
    code, lines, out, calls, bin_dir = run("init-fails", init=4)
    assert code == 4, out
    assert f"{bin_dir}/rudnik init" in calls, calls
    assert not any(line.split(" ")[1:2] == ["doctor"] for line in calls), calls
    assert _not_on_path(lines) == [], out

    # Doctor fails: its code, and the PATH line still last.
    code, lines, out, calls, bin_dir = run("doctor-fails", doctor=5)
    assert code == 5, out
    assert _in_order(calls, f"{bin_dir}/rudnik init", f"{bin_dir}/rudnik doctor"), calls
    assert lines and lines[-1] == _hint(bin_dir, "~/.bashrc"), out

    # Spec 179. --join: with uv, the one install line carries an absolute --with for each plug-in folder that holds a
    # pyproject.toml, once; then init --yes, doctor, each add --yes in the order given, service install; exit 0.
    code, lines, out, calls, bin_dir = run(
        "join", "--yes", "--join", "U1", "U2", script=checkout / "install.sh"
    )
    assert code == 0, (out, calls)
    installs = [line for line in calls if line.startswith("uv tool install")]
    assert len(installs) == 1, calls
    head = f"uv tool install --force {checkout}"
    assert installs[0].startswith(head + " --with "), installs
    withs = installs[0][len(head) :].split(" --with ")[1:]
    assert sorted(withs) == [f"{checkout}/plugins/{n}" for n in ("alpha", "beta")], (
        installs
    )
    joined = ["init --yes", "doctor", "add U1 --yes", "add U2 --yes", "service install"]
    assert _rudniks(calls) == [f"{bin_dir}/rudnik {step}" for step in joined], calls
    assert _not_on_path(lines) == [_hint(bin_dir, "~/.bashrc")], out

    # A failing add: its code, no later add, no service install; the PATH line still printed.
    code, lines, out, calls, bin_dir = run(
        "join-add-fails", "--yes", "--join", "U1", "U2", add=6
    )
    assert code == 6, (out, calls)
    assert _rudniks(calls) == [
        f"{bin_dir}/rudnik {step}" for step in ("init --yes", "doctor", "add U1 --yes")
    ], calls
    assert _not_on_path(lines) == [_hint(bin_dir, "~/.bashrc")], out

    # A failing doctor: its code, no add, no service install.
    code, lines, out, calls, bin_dir = run(
        "join-doctor-fails", "--yes", "--join", "U1", doctor=5
    )
    assert code == 5, (out, calls)
    assert _rudniks(calls) == [
        f"{bin_dir}/rudnik {step}" for step in ("init --yes", "doctor")
    ], calls

    # A failing service install: its code, after every add.
    code, lines, out, calls, bin_dir = run(
        "join-service-fails", "--yes", "--join", "U1", service=7
    )
    assert code == 7, (out, calls)
    assert _rudniks(calls)[-2:] == [
        f"{bin_dir}/rudnik {step}" for step in ("add U1 --yes", "service install")
    ], calls

    # Only pipx: --join needs uv, so the missing line, exit 2, and pipx never runs.
    code, lines, out, calls, _ = run(
        "join-pipx", "--yes", "--join", "U1", installers=(pipx_dir,)
    )
    assert code == 2, (out, calls)
    assert MISSING_UV in lines, out
    assert not any(line.split(" ", 1)[0] == "pipx" for line in calls), calls
    assert _rudniks(calls) == [], calls

    # --join with no url, without --yes, or after --dry-run: the usage, exit 2, nothing run.
    for name, args in (
        ("join-no-url", ("--yes", "--join")),
        ("join-no-yes", ("--join", "U1")),
        ("join-dry-run", ("--dry-run", "--join", "U1")),
    ):
        code, lines, out, calls, _ = run(name, *args)
        assert code == 2, (name, out)
        assert lines and lines[0] == USAGE, (name, out)
        assert calls == [], (name, calls)

    # --dry-run lists the join steps, and runs nothing.
    code, lines, out, calls, _ = run("dry-run", "--dry-run")
    assert code == 0, out
    assert calls == [], calls
    for needle in (r"--join", r"\badd\b", r"service install"):
        assert re.search(needle, out), (needle, out)

    # The header names every command besides builtins it runs, rudnik add and rudnik service among them.
    header = []
    for line in INSTALL.read_text().splitlines()[1:]:
        if not line.startswith("#"):
            break
        header.append(line.lstrip("#").strip())
    said = " ".join(" ".join(header).split())
    for needle in ("rudnik add", "rudnik service"):
        assert needle in said, (needle, said)

    # In every case: never the old rudnik first on PATH, never sudo.
    for name, calls in all_calls.items():
        tags = {line.split(" ", 1)[0] for line in calls}
        assert "old-rudnik" not in tags, (name, calls)
        assert "sudo" not in tags, (name, calls)

    # The script names no person, machine, network or secret.
    private = subprocess.run(
        [sys.executable, str(PRIVACY), "install.sh"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert private.returncode == 0, private.stdout + private.stderr


def test_join_checks_uv_first_and_installs_hidden_plugins(tmp_path: Path) -> None:
    """--join names missing uv before any probe runs, and a dot-named plug-in folder gets its --with too."""
    base = tmp_path.resolve()
    box, uv_dir, empty = base / "box", base / "uv", base / "empty"
    empty.mkdir()
    log = base / "calls.log"
    template = base / "installed-rudnik"
    _fake(template, 'log "$0" "$@"')
    _fake(box / "python3", "log python3 \"$@\"\nprintf '%s\\n' 'Python 3.12.1'")
    _fake(box / "git", "log git \"$@\"\nprintf '%s\\n' 'git version 2.43.0'")
    _fake(box / "podman", 'log podman "$@"')
    _installer(uv_dir / "uv", "tool install --force", "tool dir --bin", template)
    checkout = base / "checkout"
    checkout.mkdir()
    shutil.copy2(INSTALL, checkout / "install.sh")
    shutil.copy2(ROOT / "pyproject.toml", checkout / "pyproject.toml")
    for name in (".company", "alpha"):
        (checkout / "plugins" / name).mkdir(parents=True)
        (checkout / "plugins" / name / "pyproject.toml").write_text("[project]\n")

    def run(*dirs: Path) -> tuple[int, str, list[str]]:
        log.unlink(missing_ok=True)
        done = subprocess.run(
            ["/bin/sh", str(checkout / "install.sh"), "--yes", "--join", "U1"],
            cwd=empty,
            env={
                "PATH": ":".join(str(d) for d in dirs),
                "HOME": str(empty),
                "FAKE_LOG": str(log),
                "FAKE_BIN": str(empty),
                "FAKE_INSTALL_EXIT": "0",
                "FAKE_DIR_SILENT": "0",
            },
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        calls = log.read_text().splitlines() if log.exists() else []
        return done.returncode, done.stdout, calls

    # No uv: only the missing-uv line, before any probe, with python3 and git present or not.
    for dirs in ((empty,), (box,)):
        code, out, calls = run(*dirs)
        assert code == 2, out
        assert out.splitlines() == [MISSING_UV], out
        assert calls == [], calls

    # With uv: the dot-named plug-in is installed beside the other.
    code, out, calls = run(box, uv_dir)
    installs = [line for line in calls if line.startswith("uv tool install")]
    assert len(installs) == 1, (out, calls)
    head = f"uv tool install --force {checkout}"
    withs = installs[0][len(head) :].split(" --with ")[1:]
    assert sorted(withs) == [f"{checkout}/plugins/{n}" for n in (".company", "alpha")]


def test_join_turns_lingering_on_before_doctor(tmp_path: Path) -> None:
    """Spec 331: under --join, a user loginctl reads as not lingering gets `loginctl enable-linger "$USER"`, without sudo,
    right before doctor, whose linger miss would stop the run; a lingering user, a box without loginctl and a run
    without --join get no call. The fake doctor misses as doctor's `lingering` does: loginctl on PATH, user not lingering."""
    base = tmp_path.resolve()
    box, uv_dir, logind, bin_dir = (base / d for d in ("box", "uv", "logind", "bin"))
    bin_dir.mkdir()
    log, lingers = base / "calls.log", base / "lingers"
    template = base / "installed-rudnik"
    _fake(
        template,
        """log "$0" "$@"
if [ "$1" = doctor ] && command -v loginctl >/dev/null && [ "$FAKE_LINGER" != yes ] && [ ! -e "$FAKE_LINGERS" ]; then
  exit 1
fi""",
    )
    _fake(box / "sudo", 'log sudo "$@"')
    _fake(box / "python3", "log python3 \"$@\"\nprintf '%s\\n' 'Python 3.12.1'")
    _fake(box / "git", "log git \"$@\"\nprintf '%s\\n' 'git version 2.43.0'")
    _fake(box / "podman", 'log podman "$@"')
    _installer(uv_dir / "uv", "tool install --force", "tool dir --bin", template)
    _fake(
        logind / "loginctl",
        """log loginctl "$@"
case "$1" in
show-user) printf '%s\\n' "$FAKE_LINGER" ;;
enable-linger) [ "$FAKE_ENABLE_EXIT" != 0 ] || : > "$FAKE_LINGERS"; exit "$FAKE_ENABLE_EXIT" ;;
esac""",
    )
    seen: list[str] = []

    def run(
        *args: str, linger: str = "no", enable: int = 0, dirs: tuple[Path, ...] = ()
    ) -> tuple[int, str, list[str]]:
        log.unlink(missing_ok=True)
        lingers.unlink(missing_ok=True)
        done = subprocess.run(
            ["/bin/sh", str(INSTALL), *args],
            cwd=base,
            env={
                "PATH": ":".join(str(d) for d in (box, uv_dir, *dirs)),
                "HOME": str(base),
                "USER": "kit",
                "FAKE_LOG": str(log),
                "FAKE_BIN": str(bin_dir),
                "FAKE_INSTALL_EXIT": "0",
                "FAKE_DIR_SILENT": "0",
                "FAKE_LINGER": linger,
                "FAKE_LINGERS": str(lingers),
                "FAKE_ENABLE_EXIT": str(enable),
            },
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        calls = log.read_text().splitlines() if log.exists() else []
        seen.extend(calls)
        return done.returncode, done.stdout + done.stderr, calls

    asked = "loginctl show-user kit --property=Linger --value"
    enabled = "loginctl enable-linger kit"
    rudnik = f"{bin_dir}/rudnik"
    join = ("--yes", "--join", "U1")

    # Not lingering: asked and turned on between init and doctor, then add and service install; exit 0.
    code, out, calls = run(*join, dirs=(logind,))
    assert code == 0, (out, calls)
    after = [f"{rudnik} init --yes", asked, enabled, f"{rudnik} doctor"]
    assert calls[-6:] == [
        *after,
        f"{rudnik} add U1 --yes",
        f"{rudnik} service install",
    ], calls

    # enable-linger refused (no polkit grant): doctor runs next, misses, and stops the run before add.
    code, out, calls = run(*join, enable=1, dirs=(logind,))
    assert code == 1 and calls[-3:] == [asked, enabled, f"{rudnik} doctor"], (
        out,
        calls,
    )

    # Lingering already: asked, never turned on, the run goes through.
    code, out, calls = run(*join, linger="yes", dirs=(logind,))
    assert code == 0 and asked in calls and enabled not in calls, (out, calls)
    assert calls[-1] == f"{rudnik} service install", calls

    # No loginctl on PATH: no call, service install as before.
    code, out, calls = run(*join)
    assert code == 0 and calls[-1] == f"{rudnik} service install", calls
    # No --join: loginctl is never called, whatever doctor says.
    code, out, calls = run("--yes", dirs=(logind,))
    assert not any(c.startswith("loginctl") for c in calls), calls
    code, out, calls = run("--dry-run")
    assert "loginctl enable-linger" in out, out
    assert not any(c.startswith("sudo") for c in seen), seen
