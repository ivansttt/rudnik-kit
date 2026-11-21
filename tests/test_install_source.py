"""`install.sh` installs the checkout that holds it, finds the rudnik it installed and runs that one's init.

The walk runs `/bin/sh <checkout>/install.sh` as a subprocess whose PATH holds only directories of logging `#!/bin/sh`
fakes (they call system tools by absolute path; the script may not). Each fake appends one line to one call log: its
name, then each argument after a tab, so a checkout path with spaces is read back whole. The installed rudnik logs its
own `$0`, which proves it ran by the absolute path in the bin directory its installer reported. The checkout holds a
space and a `\\c`, which an `echo` of dash would cut short, and a CDPATH names a decoy of the same name.
A sound box (python3, git, podman) stands on PATH in every case, so a check added in front of the install later finds
nothing missing; doctor and the PATH hint may follow a successful init (spec 69) without changing what is asserted.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The script this walk tests, copied into each checkout the walk makes.
SOURCE = ROOT / "install.sh"
PRIVACY = ROOT / "tools" / "privacy.py"

CHECKOUT_NAME = "rud nik\\checkout"
PROBES = {"python3", "git", "podman", "docker"}
UV_HINT = "missing: uv, get it with: curl -LsSf https://astral.sh/uv/install.sh | sh"
UV_QUERY = ("uv", "tool", "dir", "--bin")
PIPX_QUERY = ("pipx", "environment", "--value", "PIPX_BIN_DIR")
QUERY_NOTE = "a note the bin query writes to stderr"
INIT_SAYS = "init asked its question"
USAGE = "usage: install.sh [--dry-run | --yes [--join <git url>...]]"
ANSWER = "y"
INSTALL_FAILS = 3
QUERY_FAILS = 7
INIT_FAILS = 4

LOG = """log() {
  printf '%s' "$1" >> "$FAKE_LOG"; shift
  for a in "$@"; do printf '\\t%s' "$a" >> "$FAKE_LOG"; done
  printf '\\n' >> "$FAKE_LOG"
}
"""


def _tool(name: str) -> str:
    found = shutil.which(name)
    assert found, f"the walk's helpers need the system's {name}"
    return found


def _fake(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + LOG + body)
    path.chmod(0o755)


def _installer(path: Path, install: str, query: str) -> None:
    """A uv or pipx that installs the template rudnik in $FAKE_BIN as $FAKE_RUDNIK says, and reports $FAKE_BIN."""
    mkdir, cp, chmod = _tool("mkdir"), _tool("cp"), _tool("chmod")
    _fake(
        path,
        f"""log {path.name} "$@"
case "$*" in
"{install} "*)
  [ "$FAKE_INSTALL_EXIT" = 0 ] || exit "$FAKE_INSTALL_EXIT"
  {mkdir} -p "$FAKE_BIN"
  case "$FAKE_RUDNIK" in
  exec) {cp} "$FAKE_TEMPLATE" "$FAKE_BIN/rudnik"; {chmod} 755 "$FAKE_BIN/rudnik" ;;
  plain) {cp} "$FAKE_TEMPLATE" "$FAKE_BIN/rudnik"; {chmod} 644 "$FAKE_BIN/rudnik" ;;
  dir) {mkdir} -p "$FAKE_BIN/rudnik"; {chmod} 755 "$FAKE_BIN/rudnik" ;;
  esac
  printf '%s\\n' 'installed rudnik'
  exit 0 ;;
"{query}")
  printf '%s\\n' '{QUERY_NOTE}' >&2
  case "$FAKE_QUERY" in
  ok) printf '%s\\n' "$FAKE_BIN" ;;
  multi) printf '%s\\n%s\\n' "$FAKE_BIN" "$FAKE_OTHER" ;;
  empty) printf '\\n%s\\n' "$FAKE_BIN" ;;
  fail) printf '%s\\n' "$FAKE_BIN"; exit {QUERY_FAILS} ;;
  esac
  exit 0 ;;
esac
exit 64
""",
    )


def _calls(log: Path) -> list[tuple[str, ...]]:
    return (
        [tuple(line.split("\t")) for line in log.read_text().splitlines()]
        if log.exists()
        else []
    )


def _core(calls: list[tuple[str, ...]]) -> list[tuple[str, ...]]:
    """The calls but the box's probes, which spec 67 adds in front of the install."""
    return [call for call in calls if call[0] not in PROBES]


def test_install_finds_and_initialises_its_own_rudnik(tmp_path: Path) -> None:
    assert SOURCE.is_file(), "install.sh is not in the repository"
    base = tmp_path.resolve()
    checkout = base / CHECKOUT_NAME
    checkout.mkdir()
    shutil.copy(SOURCE, checkout / "install.sh")
    (checkout / "pyproject.toml").write_text('[project]\nname = "rudnik"\n')
    bare = base / "no project\\checkout"
    bare.mkdir()
    shutil.copy(SOURCE, bare / "install.sh")
    # A CDPATH that holds a checkout of the same name: a `cd` that reads it goes there and prints where it went.
    decoy = base / "decoy"
    (decoy / CHECKOUT_NAME).mkdir(parents=True)
    (decoy / CHECKOUT_NAME / "pyproject.toml").write_text('[project]\nname = "decoy"\n')
    elsewhere = base / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "pyproject.toml").write_text('[project]\nname = "elsewhere"\n')

    fakes = base / "fakes"
    old, box, uv_dir, pipx_dir = (
        fakes / "old",
        fakes / "box",
        fakes / "uv",
        fakes / "pipx",
    )
    _fake(old / "rudnik", 'log old-rudnik "$@"\n')
    _fake(box / "sudo", 'log sudo "$@"\n')
    _fake(box / "python3", "log python3 \"$@\"\nprintf '%s\\n' 'Python 3.12.1'\n")
    _fake(box / "git", "log git \"$@\"\nprintf '%s\\n' 'git version 2.43.0'\n")
    _fake(box / "podman", 'log podman "$@"\n')
    _installer(uv_dir / "uv", "tool install --force", " ".join(UV_QUERY[1:]))
    _installer(pipx_dir / "pipx", "install --force", " ".join(PIPX_QUERY[1:]))
    template = fakes / "installed-rudnik"
    _fake(
        template,
        f"""log "$0" "$@"
case "$1" in
init)
  [ "$2" = --yes ] || {{ read -r answer; printf '%s\\n' "$answer" >> "$FAKE_ANSWERS"; }}
  printf '%s\\n' '{INIT_SAYS}'; exit "$FAKE_INIT_EXIT" ;;
esac
exit 0
""",
    )
    log, answers = base / "calls.log", base / "answers"
    with_uv = [old, box, uv_dir, pipx_dir]
    with_pipx = [old, box, pipx_dir]

    def run(
        bin_name: str,
        dirs: list[Path],
        argv: tuple[str, ...] = (str(checkout / "install.sh"),),
        cwd: Path = elsewhere,
        **fake: str,
    ) -> tuple[subprocess.CompletedProcess[str], list[tuple[str, ...]], Path]:
        log.unlink(missing_ok=True)
        answers.unlink(missing_ok=True)
        bin_dir = base / bin_name
        env = {
            "PATH": os.pathsep.join(map(str, dirs)),
            "CDPATH": str(decoy),
            "HOME": str(base),
            "FAKE_LOG": str(log),
            "FAKE_ANSWERS": str(answers),
            "FAKE_TEMPLATE": str(template),
            "FAKE_BIN": str(bin_dir),
            "FAKE_OTHER": str(old),
            "FAKE_INSTALL_EXIT": "0",
            "FAKE_RUDNIK": "exec",
            "FAKE_QUERY": "ok",
            "FAKE_INIT_EXIT": "0",
        }
        env.update({f"FAKE_{key.upper()}": value for key, value in fake.items()})
        proc = subprocess.run(
            ["/bin/sh", *argv],
            cwd=cwd,
            env=env,
            input=ANSWER + "\n",
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        calls = _calls(log)
        tags = {call[0] for call in calls}
        assert "sudo" not in tags, (proc.stdout, calls)
        assert "old-rudnik" not in tags, (proc.stdout, calls)
        return proc, calls, bin_dir

    def landed(
        proc, calls, bin_dir: Path, installer: tuple[str, ...], query: tuple[str, ...]
    ) -> None:
        installed = str(bin_dir / "rudnik")
        expected = [(*installer, str(checkout)), query, (installed, "init")]
        core = _core(calls)
        assert proc.returncode == 0, (proc.stdout, proc.stderr, calls)
        assert core[:3] == expected, (proc.stdout, calls)
        assert core[3:] in ([], [(installed, "doctor")]), calls
        assert answers.read_text() == ANSWER + "\n", (
            "init did not read the script's stdin"
        )
        assert INIT_SAYS in proc.stdout.splitlines()
        assert QUERY_NOTE in proc.stderr and QUERY_NOTE not in proc.stdout
        assert str(checkout) not in proc.stdout and str(decoy) not in proc.stdout, (
            proc.stdout
        )

    uv_install = ("uv", "tool", "install", "--force")
    pipx_install = ("pipx", "install", "--force")

    # uv, run by absolute path from a directory that is no checkout; then a second install, --force again.
    landed(*run("uv bin", with_uv), uv_install, UV_QUERY)
    landed(*run("uv bin", with_uv), uv_install, UV_QUERY)
    # Without uv, pipx, asked and only it.
    landed(*run("pipx bin", with_pipx), pipx_install, PIPX_QUERY)
    # `sh install.sh` inside the checkout, and a path relative to its parent with the CDPATH decoy in reach.
    landed(
        *run("here bin", with_uv, argv=("install.sh",), cwd=checkout),
        uv_install,
        UV_QUERY,
    )
    landed(
        *run("rel bin", with_uv, argv=(f"{CHECKOUT_NAME}/install.sh",), cwd=base),
        uv_install,
        UV_QUERY,
    )
    # A bin answer of two lines: only the first is the bin directory (the second names the old rudnik's).
    landed(*run("multi bin", with_uv, query="multi"), uv_install, UV_QUERY)

    # Spec 148: --yes, with no terminal and an answer waiting on stdin, runs the installed rudnik's `init --yes`,
    # which reads none of it, then its doctor; the install and the bin query are as without it.
    proc, calls, bin_dir = run(
        "yes bin", with_uv, argv=(str(checkout / "install.sh"), "--yes")
    )
    installed = str(bin_dir / "rudnik")
    assert proc.returncode == 0, (proc.stdout, proc.stderr, calls)
    assert _core(calls) == [
        (*uv_install, str(checkout)),
        UV_QUERY,
        (installed, "init", "--yes"),
        (installed, "doctor"),
    ], (proc.stdout, calls)
    assert not answers.exists(), "init --yes read an answer from stdin"
    assert INIT_SAYS in proc.stdout.splitlines(), proc.stdout
    proc, calls, bin_dir = run(
        "yes pipx bin", with_pipx, argv=(str(checkout / "install.sh"), "--yes")
    )
    assert proc.returncode == 0, (proc.stdout, proc.stderr, calls)
    assert [call[1:] for call in _core(calls)[2:]] == [
        ("init", "--yes"),
        ("doctor",),
    ], calls
    assert _core(calls)[2][0] == str(bin_dir / "rudnik"), calls

    # One bogus argument, and a checkout with no pyproject.toml: exit 2 before anything runs.
    proc, calls, _ = run(
        "bogus bin", with_uv, argv=(str(checkout / "install.sh"), "--bogus")
    )
    assert (proc.returncode, calls) == (2, []), (proc.stdout, calls)
    assert proc.stdout.startswith("usage: install.sh"), proc.stdout
    # Spec 148: at most one argument, --dry-run or --yes; both together, either order, or any other is the usage line.
    for args in (("--yes", "--dry-run"), ("--dry-run", "--yes"), ("--no",)):
        proc, calls, _ = run(
            "usage bin", with_uv, argv=(str(checkout / "install.sh"), *args)
        )
        assert (proc.returncode, calls) == (2, []), (args, proc.stdout, calls)
        assert proc.stdout.splitlines()[:1] == [USAGE], (args, proc.stdout)
    proc, calls, _ = run("bare bin", with_uv, argv=(str(bare / "install.sh"),))
    assert (proc.returncode, calls, proc.stdout) == (2, [], f"not a checkout: {bare}\n")

    # Neither installer: the uv hint, exit 2, no installer or rudnik run.
    proc, calls, _ = run("none bin", [old, box])
    assert (proc.returncode, _core(calls)) == (2, []), (proc.stdout, calls)
    assert UV_HINT in proc.stdout.splitlines(), proc.stdout

    # The install fails: its code, the exact failure line, nothing after it.
    for dirs, installer in ((with_uv, uv_install), (with_pipx, pipx_install)):
        proc, calls, _ = run("broken bin", dirs, install_exit=str(INSTALL_FAILS))
        assert proc.returncode == INSTALL_FAILS, (proc.stdout, calls)
        assert (
            f"failed: {' '.join(installer)} {checkout}" in proc.stdout.splitlines()
        ), proc.stdout
        assert _core(calls) == [(*installer, str(checkout))], calls

    # The bin query fails or answers an empty first line: exit 1, `failed: <query>`, no rudnik.
    for dirs, installer, query, how in (
        (with_uv, uv_install, UV_QUERY, "fail"),
        (with_pipx, pipx_install, PIPX_QUERY, "fail"),
        (with_uv, uv_install, UV_QUERY, "empty"),
    ):
        proc, calls, _ = run(f"{how} bin", dirs, query=how)
        assert proc.returncode == 1, (how, proc.stdout, calls)
        assert f"failed: {' '.join(query)}" in proc.stdout.splitlines(), (
            how,
            proc.stdout,
        )
        assert _core(calls) == [(*installer, str(checkout)), query], (how, calls)

    # No executable regular file at <bin dir>/rudnik: exit 1, `not found: <bin dir>/rudnik`, no rudnik.
    for how in ("absent", "plain", "dir"):
        proc, calls, bin_dir = run(f"{how} bin", with_uv, rudnik=how)
        assert proc.returncode == 1, (how, proc.stdout, calls)
        assert f"not found: {bin_dir}/rudnik" in proc.stdout.splitlines(), (
            how,
            proc.stdout,
        )
        assert _core(calls) == [(*uv_install, str(checkout)), UV_QUERY], (how, calls)

    # Init exits 4: the script exits 4 and runs no doctor.
    proc, calls, bin_dir = run("refused bin", with_uv, init_exit=str(INIT_FAILS))
    assert proc.returncode == INIT_FAILS, (proc.stdout, calls)
    assert _core(calls) == [
        (*uv_install, str(checkout)),
        UV_QUERY,
        (str(bin_dir / "rudnik"), "init"),
    ], calls

    # The script names no person, machine, network or secret.
    privacy = subprocess.run(
        [sys.executable, str(PRIVACY), "install.sh"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert privacy.returncode == 0, privacy.stdout + privacy.stderr
