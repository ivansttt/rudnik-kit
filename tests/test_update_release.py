"""The update plug-in proves the newest origin release by hand (spec 112): plugins/update installed as `uv tool install --with`
would, `rudnik update` run in this process against a temp origin and a checkout cloned from it.

The running kit is v0.1.0: a stand-in `rudnik` dist-info whose direct_url.json names the checkout, and the checkout's own
pyproject.toml as the version's source. A carried plug-in, `rudnik-extra`, was installed from plugins/extra inside the checkout.
A stand-in `uv` records every call; its `uv venv` makes a stand-in `rudnik` whose `doctor` is green, red or cannot start, as
the marker says. The stand-ins are helpers the next spec's test (tests/test_update_switch.py) imports: `Box` and `Stand`.
config.toml says sandbox = "none", so a release's own tests (spec 341) run on this machine."""

import contextlib
import json
import os
import shlex
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli
from rudnik.verbs import version

EXTRA = "plugins/extra"
RED_LINE = "doctor: kit-red-line"
PROVED = "update: {tag} proved; the loop switches it"
LOCKED = "update: another pass is running"

# The stand-in uv: one JSON line a call (argv, cwd, VIRTUAL_ENV) in calls.jsonl. `uv venv PATH` makes PATH/bin/rudnik and
# `uv tool install` makes ~/.local/bin/rudnik (UV_TOOL_BIN_DIR when set), both the stand-in rudnik. A call whose subcommand
# words (`tool install`, `pip install`, `venv`) are a line of the fails file exits 1 after it is recorded.
_UV = """#!{python}
import json, os, sys
from pathlib import Path
stand = Path({stand!r})
args = sys.argv[1:]
with open(stand / "calls.jsonl", "a", encoding="utf-8") as calls:
    calls.write(json.dumps({{"argv": args, "cwd": os.getcwd(), "venv": os.environ.get("VIRTUAL_ENV")}}) + "\\n")
VALUED = {{"-p", "--python", "--prompt", "--directory", "--project", "--cache-dir", "--index-url", "--with", "-w"}}
words, skip = [], False
for arg in args:
    if skip:
        skip = False
    elif arg in VALUED:
        skip = True
    elif not arg.startswith("-"):
        words.append(arg)
fails = (stand / "fails").read_text(encoding="utf-8").splitlines() if (stand / "fails").exists() else []
if " ".join(words[:2]) in fails or words[:1] and words[0] in fails:
    print("uv: kit-fails " + " ".join(words[:2]), file=sys.stderr)
    sys.exit(1)
rudnik = (stand / "rudnik").read_text(encoding="utf-8")
if words[:1] == ["venv"] and len(words) > 1:
    made = Path(os.path.abspath(words[1])) / "bin"
elif words[:2] == ["tool", "install"]:
    made = Path(os.environ.get("UV_TOOL_BIN_DIR") or Path.home() / ".local" / "bin")
else:
    made = None
if made is not None:
    made.mkdir(parents=True, exist_ok=True)
    (made / "rudnik").write_text(rudnik, encoding="utf-8")
    (made / "rudnik").chmod(0o755)
"""

# The stand-in rudnik: its interpreter is stand/sh, a link to /bin/sh the "dead" marker takes away, so it cannot start.
# Each run is a line of doctors ($0 and its arguments); green exits 0, red prints RED_LINE last and exits 1, seats misses
# only seat lines and exits 1 (spec 345).
_RUDNIK = """#!{sh}
printf '%s\\n' "$0 $*" >> {doctors}
if [ "$(cat {marker})" = green ]; then
    echo 'doctor: kit-green'
    exit 0
fi
if [ "$(cat {marker})" = seats ]; then
    echo 'MISS seat-claude: quota: weekly limit'
    echo 'MISS families: every review seat is paused'
    echo 'FAIL seat-claude: quota: weekly limit'
    exit 1
fi
echo 'doctor: kit-checks'
echo '{red}' >&2
echo '{red}'
exit 1
"""

# The stand-in systemctl (spec 316): each run is a line of stand/systemctl (its arguments); it exits 0. It keeps a switch in
# a walk from restarting a board the host runs. `show` (spec 342) prints stand/restarts, else 0, and is not a line.
_SYSTEMCTL = """#!/bin/sh
if [ "$2" = show ]; then cat {restarts} 2>/dev/null || echo 0; exit 0; fi
printf '%s\\n' "$*" >> {runs}
exit 0
"""


# Another process holding the update lock until its stdin closes: it prints `held` once it has it.
_HOLDER = """import fcntl, sys
held = open(sys.argv[1], "a")
fcntl.flock(held, fcntl.LOCK_EX)
print("held", flush=True)
sys.stdin.read()
"""


class Stand:
    """The stand-ins under tmp/stand: `uv` and `systemctl` in tmp/bin (first on the kit home's PATH) and the `rudnik` uv
    makes."""

    def __init__(self, tmp: Path) -> None:
        self.folder: Path = (Path(tmp) / "stand").resolve()
        self.folder.mkdir(parents=True)
        self.marker: Path = self.folder / "doctor"
        self.sh: Path = self.folder / "sh"
        _ = (self.folder / "rudnik").write_text(
            _RUDNIK.format(
                sh=self.sh,
                doctors=shlex.quote(str(self.folder / "doctors")),
                marker=shlex.quote(str(self.marker)),
                red=RED_LINE,
            ),
            encoding="utf-8",
        )
        uv = Path(tmp).resolve() / "bin" / "uv"
        uv.parent.mkdir(parents=True, exist_ok=True)
        _ = uv.write_text(
            _UV.format(python=sys.executable, stand=str(self.folder)), encoding="utf-8"
        )
        uv.chmod(0o755)
        systemctl = uv.parent / "systemctl"
        _ = systemctl.write_text(
            _SYSTEMCTL.format(
                runs=shlex.quote(str(self.folder / "systemctl")),
                restarts=shlex.quote(str(self.folder / "restarts")),
            ),
            encoding="utf-8",
        )
        systemctl.chmod(0o755)
        self.doctor("green")

    def doctor(self, verdict: str) -> None:
        """Every stand-in rudnik's doctor from now on: "green" exits 0, "red" exits 1, "seats" misses only seats, "dead"
        cannot start."""
        assert verdict in ("green", "red", "seats", "dead"), verdict
        _ = self.marker.write_text(verdict, encoding="utf-8")
        if verdict == "dead":
            self.sh.unlink(missing_ok=True)
        elif not self.sh.is_symlink():
            self.sh.symlink_to("/bin/sh")

    def fail(self, *words: str) -> None:
        """A uv call whose subcommand is words (`fail("tool", "install")`) exits 1 from now on."""
        with open(self.folder / "fails", "a", encoding="utf-8") as fails:
            _ = fails.write(" ".join(words) + "\n")

    def uv_calls(self) -> list[dict[str, object]]:
        calls = self.folder / "calls.jsonl"
        if not calls.exists():
            return []
        return [
            json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()
        ]

    def systemctl_runs(self) -> list[str]:
        """Each run of the stand-in systemctl: its arguments, one line."""
        runs = self.folder / "systemctl"
        return runs.read_text(encoding="utf-8").splitlines() if runs.exists() else []

    def doctor_runs(self) -> list[str]:
        """Each run of a stand-in rudnik: its path and arguments, one line."""
        doctors = self.folder / "doctors"
        return (
            doctors.read_text(encoding="utf-8").splitlines() if doctors.exists() else []
        )


def mentioned(call: dict[str, object]) -> set[Path]:
    """Every argument of a uv call read as a path (a `file://` url, `name @ url` or `--opt=path` too), resolved in its cwd."""
    argv = call["argv"]
    assert isinstance(argv, list)
    found: set[Path] = set()
    for arg in argv:
        text = str(arg).split(" @ ")[-1].split("=")[-1].removeprefix("file://")
        found.add(Path(str(call["cwd"]), text).resolve())
    return found


class Box:
    """A box whose running kit was installed from a checkout of a temp origin.

    The origin's main and the checkout stand at v0.1.0; the origin also has v0.0.9 (below it) and v0.2.0, and the checkout a
    local-only v0.3.0. Every tag's tree holds pyproject.toml (rudnik, its version), plugins/extra/pyproject.toml and a
    .rudnik.toml whose check (spec 341) passes in that tag's tree alone, unless release() is given other settings. tmp/site
    holds a `rudnik` dist-info naming the checkout, `rudnik-extra`'s naming the checkout's plugins/extra, and the update
    plug-in's. use() is the kit home as the process's environment."""

    def __init__(self, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp: Path = Path(tmp).resolve()
        self.monkeypatch: pytest.MonkeyPatch = monkeypatch
        self.env: dict[str, str] = kit.home(self.tmp)
        config = Path(self.env["RUDNIK_CONFIG"])
        config.mkdir()
        _ = (config / "config.toml").write_text('sandbox = "none"\n', encoding="utf-8")
        self.stand: Stand = Stand(self.tmp)
        self.origin: Path = kit.remote(self.tmp, {})
        self.work: Path = kit.clone(self.origin, self.tmp / "work", self.env)
        self.release("v0.0.9")
        self.release("v0.1.0")
        _ = self.git(self.work, "push", "-q", "origin", "HEAD:main")
        self.release("v0.2.0")
        self.checkout: Path = kit.clone(self.origin, self.tmp / "checkout", self.env)
        assert self.git(self.checkout, "describe", "--tags") == "v0.1.0"
        local = self.git(
            self.checkout,
            "commit-tree",
            "HEAD^{tree}",
            "-p",
            "HEAD",
            "-m",
            "a local tag",
        )
        _ = self.git(self.checkout, "tag", "v0.3.0", local)
        self.state: Path = Path(self.env["RUDNIK_STATE"])
        self.updates: Path = self.state / "update"
        site = self.tmp / "site"
        site.mkdir()
        self._dist(site, "rudnik", "0.1.0", self.checkout)
        _ = kit.package(
            site,
            "rudnik-extra",
            '"""A carried plug-in."""\n',
            {"rudnik.verbs": ["kit-extra = rudnik_kit_extra"]},
        )
        info = site / "rudnik_extra-0.1.dist-info"
        with open(info / "METADATA", "a", encoding="utf-8") as metadata:
            _ = metadata.write("Requires-Dist: rudnik\n")
        self._direct_url(info, self.checkout / EXTRA)
        _ = kit.plugin("update", site, monkeypatch)
        monkeypatch.syspath_prepend(str(site))
        monkeypatch.setattr(
            version, "CHECKOUT_PYPROJECT", self.checkout / "pyproject.toml"
        )

    def git(self, cwd: Path, *args: str) -> str:
        done = subprocess.run(
            ["git", *args],
            cwd=cwd,
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, (args, done.stderr)
        return done.stdout.strip()

    def release(self, tag: str, settings: str | None = None) -> None:
        """A commit of tag's tree on the work clone, tagged and the tag pushed to origin; its .rudnik.toml is settings, by
        default a check that passes where pyproject.toml is tag's."""
        version = f'version = "{tag[1:]}"'
        _ = (self.work / "pyproject.toml").write_text(
            f'[project]\nname = "rudnik"\n{version}\n', encoding="utf-8"
        )
        check = f"grep -qx {shlex.quote(version)} pyproject.toml"
        _ = (self.work / ".rudnik.toml").write_text(
            f"check = {json.dumps(check)}\n" if settings is None else settings,
            encoding="utf-8",
        )
        extra = self.work / EXTRA / "pyproject.toml"
        extra.parent.mkdir(parents=True, exist_ok=True)
        _ = extra.write_text(
            f'[project]\nname = "rudnik-extra"\nversion = "{tag[1:]}"\n',
            encoding="utf-8",
        )
        _ = self.git(self.work, "add", "-A")
        _ = self.git(self.work, "commit", "-q", "-m", tag)
        _ = self.git(self.work, "tag", tag)
        _ = self.git(self.work, "push", "-q", "origin", tag)

    def _dist(self, site: Path, name: str, number: str, source: Path) -> None:
        info = site / f"{name}-{number}.dist-info"
        info.mkdir()
        _ = (info / "METADATA").write_text(
            f"Metadata-Version: 2.1\nName: {name}\nVersion: {number}\n",
            encoding="utf-8",
        )
        self._direct_url(info, source)

    @staticmethod
    def _direct_url(info: Path, source: Path) -> None:
        _ = (info / "direct_url.json").write_text(
            json.dumps({"url": source.as_uri(), "dir_info": {}}), encoding="utf-8"
        )

    @contextlib.contextmanager
    def use(self) -> Iterator[None]:
        with self.monkeypatch.context() as patch:
            for name in list(os.environ):
                if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
                    patch.delenv(name)
            for name, value in self.env.items():
                patch.setenv(name, value)
            yield

    def update(self, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
        """`rudnik update` by hand: its exit and what it printed, stdout and stderr together."""
        _ = capsys.readouterr()
        with self.use():
            code = cli.main(["update"])
        said = capsys.readouterr()
        return code, said.out + said.err

    def log(self) -> list[dict[str, object]]:
        path = self.updates / "log.jsonl"
        if not path.exists():
            return []
        return [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]

    def rejected(self) -> list[str]:
        path = self.updates / "rejected"
        return path.read_text(encoding="utf-8").split() if path.exists() else []


def test_by_hand_a_pass_proves_the_newest_origin_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand
    tree = box.updates / "v0.2.0" / "tree"
    venv = box.updates / "v0.2.0" / "venv"

    def installs(since: int) -> list[dict[str, object]]:
        return [
            call
            for call in stand.uv_calls()[since:]
            if call["argv"][:2] == ["pip", "install"]
        ]  # pyright: ignore[reportIndexIssue]

    def passed(result: str, to: str | None, lines: int) -> None:
        log = box.log()
        assert len(log) == lines, log
        assert set(log[-1]) >= {"at", "from", "to", "result"}, log[-1]
        assert str(log[-1]["from"]).removeprefix("v") == "0.1.0", log[-1]
        assert (log[-1]["result"], log[-1]["to"]) == (result, to), log[-1]

    # A doctor that cannot start is no verdict: neither proved nor rejected.
    stand.doctor("dead")
    code, said = box.update(capsys)
    assert code == 0, said
    assert "update: v0.2.0 not yet: " in said, said
    assert not (box.updates / "v0.2.0" / "proved").exists()
    assert "v0.2.0" not in box.rejected()
    assert installs(0), stand.uv_calls()
    passed("not-yet", "v0.2.0", 1)

    # The next pass proves it again, green; the proof installs the carried plug-in from the v0.2.0 tree, never the checkout.
    stand.doctor("green")
    calls, runs = len(stand.uv_calls()), len(stand.doctor_runs())
    code, said = box.update(capsys)
    assert code == 0, said
    assert PROVED.format(tag="v0.2.0") in said, said
    assert (box.updates / "v0.2.0" / "proved").is_file()
    assert 'version = "0.2.0"' in (tree / "pyproject.toml").read_text(encoding="utf-8")
    assert any(tree / EXTRA in mentioned(call) for call in installs(calls)), (
        stand.uv_calls()[calls:]
    )
    assert not any(
        box.checkout / EXTRA in mentioned(call) for call in stand.uv_calls()
    ), stand.uv_calls()
    proofs = stand.doctor_runs()[runs:]
    assert len(proofs) == 1 and proofs[0].split()[1:] == ["doctor"], proofs
    assert Path(proofs[0].split()[0]).resolve().is_relative_to(venv.resolve()), proofs
    passed("proved", "v0.2.0", 2)

    # A further pass proves nothing again: it waits for the loop.
    calls, runs = len(stand.uv_calls()), len(stand.doctor_runs())
    code, said = box.update(capsys)
    assert code == 0, said
    assert PROVED.format(tag="v0.2.0") in said, said
    assert stand.uv_calls()[calls:] == [] and stand.doctor_runs()[runs:] == []
    passed("waiting", "v0.2.0", 3)

    # A newer origin tag whose doctor misses only seats is not yet, and is proved again at the next pass (spec 345).
    box.release("v0.2.1")
    stand.doctor("seats")
    code, said = box.update(capsys)
    assert code == 0, said
    assert (
        "update: v0.2.1 not yet: its doctor misses only seats: FAIL seat-claude" in said
    ), said
    assert "v0.2.1" not in box.rejected(), box.rejected()
    passed("not-yet", "v0.2.1", 4)

    # A newer origin tag whose proof is red is rejected with the doctor's last line, and never proved again.
    stand.doctor("red")
    code, said = box.update(capsys)
    assert code == 0, said
    assert f"update: v0.2.1 rejected: {RED_LINE}" in said, said
    assert "v0.2.1" in box.rejected() and "v0.2.0" not in box.rejected()
    assert not (box.updates / "v0.2.1" / "proved").exists()
    passed("rejected", "v0.2.1", 5)

    stand.doctor("green")
    calls, runs = len(stand.uv_calls()), len(stand.doctor_runs())
    code, said = box.update(capsys)
    assert code == 0, said
    assert PROVED.format(tag="v0.2.0") in said, said
    assert stand.uv_calls()[calls:] == [] and stand.doctor_runs()[runs:] == []
    assert not (box.updates / "v0.2.1" / "proved").exists()
    passed("waiting", "v0.2.0", 6)

    # While another process holds the lock, the pass does not run: no uv, no line.
    holder = subprocess.Popen(
        [
            sys.executable,
            "-c",
            _HOLDER,
            str(box.updates / "lock"),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout is not None and holder.stdout.readline().strip() == "held"
        calls = len(stand.uv_calls())
        code, said = box.update(capsys)
    finally:
        assert holder.stdin is not None
        holder.stdin.close()
        _ = holder.wait(timeout=30)
    assert code == 2, said
    assert LOCKED in said, said
    assert stand.uv_calls()[calls:] == []
    assert len(box.log()) == 6, box.log()

    # No pass ever installed anything, nor touched an older tag or one only the checkout has.
    assert not any("tool" in call["argv"] for call in stand.uv_calls()), (
        stand.uv_calls()
    )  # pyright: ignore[reportOperatorIssue]
    worktrees = box.git(box.checkout, "worktree", "list", "--porcelain")
    for tag in ("v0.0.9", "v0.3.0"):
        assert not (box.updates / tag).exists(), tag
        assert tag not in worktrees, worktrees
        assert not any(tag in str(call) for call in stand.uv_calls()), (
            tag,
            stand.uv_calls(),
        )
    assert box.git(box.checkout, "describe", "--tags") == "v0.1.0"
