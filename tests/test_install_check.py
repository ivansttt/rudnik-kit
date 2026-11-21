"""Spec 067: `install.sh` checks the box before it installs anything, names each missing prerequisite with the line
that installs it on the stranger's distribution, runs none of those lines, and keeps spec 041's install.

`/bin/sh <repo>/install.sh` runs as a subprocess on a `PATH` that is only directories of fakes. Every fake is a
`#!/bin/sh` script that appends one line to the case's call log: its name, a space, its arguments. The probes
(python3, git, podman, docker) are made per case, in the case's own directory, so a case leaves out what it lacks; a
fake sudo, the old rudnik first on PATH, uv and pipx stand on PATH in every case. uv and pipx are built as in spec
041's test: on install they drop the logging rudnik into the case's bin directory, and name it when asked. The
installed rudnik logs its own `$0`. `RUDNIK_OS_RELEASE` names the case's os-release file. Fakes call system tools
only by absolute path.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "install.sh"
CHECKOUT = str(INSTALL.parent)
PRIVACY = ROOT / "tools" / "privacy.py"

LOG = """log() {
  printf '%s\\n' "$*" >> "$FAKE_LOG"
}
"""

FEDORA = """NAME="Fedora Linux"
ID=fedora
PRETTY_NAME='Fedora Linux 40'
VERSION_ID=40
"""
MINT = """NAME="Linux Mint"
VERSION="21.3 (Virginia)"
ID=linuxmint
ID_LIKE="ubuntu debian"
"""

GOOD_PYTHON = ("Python 3.12.1", 0)
GOOD_GIT = ("git version 2.43.0", 0)


def _tool(name: str) -> str:
    found = shutil.which(name)
    assert found, f"the walk's fakes need the system's {name}"
    return str(Path(found).resolve())


def _fake(path: Path, body: str, code: int = 0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{LOG}{body}\nexit {code}\n")
    path.chmod(0o755)


def _installer(path: Path, install: str, query: str, template: Path) -> None:
    """A uv or pipx that drops the logging rudnik into $FAKE_BIN on install and names $FAKE_BIN when asked."""
    cp, chmod = _tool("cp"), _tool("chmod")
    _fake(
        path,
        f"""log {path.name} "$@"
case "$*" in
"{install} "*)
  {cp} '{template}' "$FAKE_BIN/rudnik"
  {chmod} 755 "$FAKE_BIN/rudnik" ;;
"{query}")
  printf '%s\\n' "$FAKE_BIN" ;;
esac""",
    )


def _installs(calls: list[str]) -> list[str]:
    """The log lines of uv, pipx or any rudnik."""
    return [
        line
        for line in calls
        if (tag := Path(line.split(" ", 1)[0]).name) in ("uv", "pipx")
        or tag.endswith("rudnik")
    ]


def test_install_names_what_is_missing_and_runs_none_of_it(tmp_path: Path) -> None:
    assert INSTALL.is_file(), "install.sh is missing"
    base = tmp_path.resolve()
    fakes = base / "fakes"
    old, shared, uv_dir, pipx_dir = (fakes / d for d in ("old", "shared", "uv", "pipx"))
    template = fakes / "installed-rudnik"
    _fake(template, 'log "$0" "$@"')
    _fake(old / "rudnik", 'log old-rudnik "$@"')
    _fake(shared / "sudo", 'log sudo "$@"')
    _installer(uv_dir / "uv", "tool install --force", "tool dir --bin", template)
    _installer(
        pipx_dir / "pipx",
        "install --force",
        "environment --value PIPX_BIN_DIR",
        template,
    )
    all_calls: dict[str, list[str]] = {}

    def run(
        name: str,
        *args: str,
        python: tuple[str, int] | None = GOOD_PYTHON,
        git: tuple[str, int] | None = GOOD_GIT,
        runtimes: tuple[str, ...] = ("podman",),
        os_release: str | None = FEDORA,
    ) -> tuple[int, list[str], str, list[str]]:
        case = base / name
        probes, bin_dir, home, cwd = (
            case / d for d in ("probes", "bin", "home", "cwd")
        )
        for folder in (probes, bin_dir, home, cwd):
            folder.mkdir(parents=True)
        if python is not None:
            _fake(
                probes / "python3",
                f"log python3 \"$@\"\nprintf '%s\\n' '{python[0]}'",
                python[1],
            )
        if git is not None:
            _fake(probes / "git", f"log git \"$@\"\nprintf '%s\\n' '{git[0]}'", git[1])
        for runtime in runtimes:
            _fake(probes / runtime, f'log {runtime} "$@"')
        release = case / "os-release"
        if os_release is not None:
            release.write_text(os_release)
        log = case / "calls.log"
        env = {
            "PATH": ":".join(str(d) for d in (old, shared, probes, uv_dir, pipx_dir)),
            "HOME": str(home),
            "SHELL": "/bin/bash",
            "FAKE_LOG": str(log),
            "FAKE_BIN": str(bin_dir),
            "RUDNIK_OS_RELEASE": str(release),
        }
        done = subprocess.run(
            ["/bin/sh", str(INSTALL), *args],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        calls = log.read_text().splitlines() if log.exists() else []
        all_calls[name] = calls
        return (
            done.returncode,
            done.stdout.splitlines(),
            done.stdout + done.stderr,
            calls,
        )

    # An old python and no container runtime on Fedora: one line each, in order, exit 2, nothing installed.
    code, lines, out, calls = run("fedora", python=("Python 3.9.18", 0), runtimes=())
    assert code == 2, (out, calls)
    assert lines == [
        "missing: python3 3.11, install it with: sudo dnf install python3",
        "missing: podman or docker, install it with: sudo dnf install podman",
    ], out
    assert _installs(calls) == [], calls

    # An old git on Linux Mint: the first ID_LIKE word the table names gives apt; no os-release: the generic line.
    code, lines, out, calls = run(
        "mint", git=("git version 2.37.1", 0), os_release=MINT
    )
    assert code == 2, (out, calls)
    assert "sudo apt install git" in out, out
    assert _installs(calls) == [], calls
    code, lines, out, calls = run(
        "no-release", git=("git version 2.37.1", 0), os_release=None
    )
    assert code == 2, (out, calls)
    assert "your distribution's package manager" in out, out

    # No python3 at all; a 3.10 (compared as numbers, so below 3.11); a new one whose probe exits 1.
    code, lines, out, calls = run("no-python", python=None)
    assert code == 2, (out, calls)
    assert "missing: python3 3.11" in out, out
    code, lines, out, calls = run("python-3.10", python=("Python 3.10.2", 0))
    assert code == 2, (out, calls)
    assert "missing: python3 3.11" in out, out
    code, lines, out, calls = run("python-fails", python=("Python 3.12.1", 1))
    assert code == 2, (out, calls)
    assert "missing: python3 3.11" in out, out
    assert _installs(calls) == [], calls

    # A new git whose probe exits 1 is missing.
    code, lines, out, calls = run("git-fails", git=("git version 2.45.0", 1))
    assert code == 2, (out, calls)
    assert "missing: git 2.38" in out, out

    # Patch parts ignored, docker alone will do: nothing missing, the install of spec 041 runs, exit 0.
    code, lines, out, calls = run(
        "sound",
        python=("Python 3.11.0rc1", 0),
        git=("git version 2.39.2.windows.1", 0),
        runtimes=("docker",),
    )
    assert code == 0, (out, calls)
    assert not any(line.startswith("missing:") for line in lines), out
    assert f"uv tool install --force {CHECKOUT}" in calls, (calls, out)

    # --dry-run: the three lines (then spec 179's join steps), exit 0, nothing run, not even a probe. Twice: the usage
    # line, exit 2.
    code, lines, out, calls = run("dry-run", "--dry-run")
    assert code == 0, (out, calls)
    assert lines[:3] == [
        "1. check python3 3.11, git 2.38, podman or docker",
        f"2. install {CHECKOUT} with uv tool install --force, else pipx install --force",
        "3. run <installer's bin dir>/rudnik init, then rudnik doctor",
    ], out
    assert calls == [], calls
    code, lines, out, calls = run("dry-run-twice", "--dry-run", "--dry-run")
    assert code == 2, (out, calls)
    assert (
        lines
        and lines[0] == "usage: install.sh [--dry-run | --yes [--join <git url>...]]"
    ), out

    # In every case: sudo never ran.
    for name, calls in all_calls.items():
        assert "sudo" not in {line.split(" ", 1)[0] for line in calls}, (name, calls)

    # The script, check and all, names no person, machine, network or secret.
    private = subprocess.run(
        [sys.executable, str(PRIVACY), "install.sh"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert private.returncode == 0, private.stdout + private.stderr
