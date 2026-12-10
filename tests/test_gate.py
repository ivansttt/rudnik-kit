"""The gate runs the project's check with no network: `rudnik.gate` walked over a project added from the kit's remote."""

import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from importlib.metadata import EntryPoint
from pathlib import Path
from types import ModuleType

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import cli, conf, feature, loop, project, sandbox, stops

# Imported at the top, so the gate's load records name rudnik/gate.py.
try:
    from rudnik import gate as _gate_module
except ImportError:
    # Before the module exists its tests fail one by one, not the whole file's collection.
    _gate_module = None

SPEC = "022-the-gate-runs-the-projects-check-with-no-network"
CLAIM = "0a1b2c3d"
JUSTFILE = "check:\n    echo ok\n"
ORDER = "next 1\n"
CONFLICT = (
    "red Main moved and your branch no longer merges: merge host/main, resolve the conflict"
    " with one targeted change, run the tests, commit."
)
SECRET = "kit-credential-7a2d"
CREDENTIALS = ("ANTHROPIC_API_KEY", "GH_TOKEN", "OPENAI_API_KEY")
SETUP_BROKE = "setup-broke"
# A fake runtime: it records each call's arguments and environment, and every call succeeds; `ps` lists no
# containers, as `[]`; a run whose line says SETUP_BROKE exits 1.
FAKE_RUNTIME = """#!{python}
import json, os, sys
with open({calls!r}, "a", encoding="utf-8") as out:
    out.write(json.dumps({{"argv": sys.argv[1:], "env": dict(os.environ)}}) + "\\n")
if sys.argv[1:2] == ["ps"]:
    print("[]")
if sys.argv[1:2] == ["run"] and any({broke!r} in arg for arg in sys.argv):
    print({broke!r})
    sys.exit(1)
"""
# Spec 380: what every git the kit runs through project.run or project.raw begins with, so a power loss empties no file.
DURABLE = "-c core.fsync=loose-object,reference -c core.fsyncMethod=batch"
# Set while project.run or project.raw runs; LOGGING_GIT appends the arguments of each git it is set for.
VIA = "KIT_GIT_VIA_PROJECT"
# A `git` on PATH: under VIA it appends its arguments to a file as one JSON line; then it runs the real git without VIA,
# so the gits git itself starts are not counted.
LOGGING_GIT = """#!{python} -S
import json, os, sys
if os.environ.pop({via!r}, None) is not None:
    with open({calls!r}, "a", encoding="utf-8") as out:
        out.write(json.dumps(sys.argv[1:]) + "\\n")
os.execv({git!r}, [{git!r}, *sys.argv[1:]])
"""


def _gate() -> ModuleType:
    assert _gate_module is not None, "rudnik/gate.py does not exist yet"
    return importlib.import_module("rudnik.gate")


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _settings(check: str, setup: str | None = None) -> str:
    """A `.rudnik.toml`; a JSON string of ASCII is a TOML basic string."""
    text = f"check = {json.dumps(check)}\n"
    return text + (f"setup = {json.dumps(setup)}\n" if setup is not None else "")


def _project(
    tmp: Path,
    files: dict[str, str],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[dict[str, str], Path, str]:
    """The kit's home as this process's environment and a project brought in by `rudnik add` from the kit's remote."""
    env = kit.home(tmp)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    remote = Path(kit.remote(tmp, files))
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    _ = capsys.readouterr()
    code = cli.main(["add", str(remote), "--yes"])
    said = capsys.readouterr()
    assert code == 0, said.out + said.err
    return env, remote, remote.name.removesuffix(".git")


def _apply(work: Path, changes: dict[str, str | None]) -> None:
    for name, text in changes.items():
        if text is None:
            (work / name).unlink()
        else:
            (work / name).write_text(text, encoding="utf-8")


class Hands:
    """The test's two hands: one moves the remote's main, one makes the branch's heads in f.repo."""

    def __init__(
        self, env: dict[str, str], remote: Path, tmp: Path, repo: Path
    ) -> None:
        self.env = env
        self.repo = repo
        self.main_work = kit.clone(remote, tmp / "main-hand", env)
        self.branch_work = kit.clone(remote, tmp / "branch-hand", env)

    def main(self, changes: dict[str, str | None]) -> str:
        """Commit changes on the remote's main and return the commit."""
        at = ["-C", str(self.main_work)]
        _ = _git(self.env, *at, "pull", "-q", "origin", "main")
        _apply(self.main_work, changes)
        _ = _git(self.env, *at, "add", "--force", "-A")
        _ = _git(self.env, *at, "commit", "-q", "--allow-empty", "-m", "main moves")
        _ = _git(self.env, *at, "push", "-q", "origin", "HEAD:main")
        return _git(self.env, *at, "rev-parse", "HEAD")

    def head(self, base: str, changes: dict[str, str | None]) -> str:
        """A commit of changes on base, made the branch's head in f.repo; returned."""
        at = ["-C", str(self.branch_work)]
        _ = _git(self.env, *at, "fetch", "-q", "origin")
        _ = _git(self.env, *at, "checkout", "-q", "--detach", base)
        _apply(self.branch_work, changes)
        _ = _git(self.env, *at, "add", "--force", "-A")
        _ = _git(self.env, *at, "commit", "-q", "--allow-empty", "-m", "the build")
        return self.point(_git(self.env, *at, "rev-parse", "HEAD"))

    def point(self, sha: str) -> str:
        """Make sha, a commit of the branch hand, the branch's head in f.repo."""
        at = ["-C", str(self.branch_work)]
        _ = _git(
            self.env,
            *at,
            "push",
            "-q",
            "--force",
            str(self.repo),
            f"{sha}:refs/heads/{SPEC}",
        )
        return sha


def _folders(f: feature.Feature) -> set[Path]:
    """Every folder of the state but git's own stores and the deps: a scratch folder left anywhere shows here."""
    skipped = [
        project.main(f.project).resolve(),
        Path(f.repo).resolve(),
        Path(f.deps).resolve(),
    ]
    return {
        p
        for p in conf.state_dir().resolve().rglob("*")
        if p.is_dir() and not any(p == s or p.is_relative_to(s) for s in skipped)
    }


def _read(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


def _logged_git(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put LOGGING_GIT in tmp/bin, first on the PATH kit.home gives, and mark project.run and project.raw; the log."""
    real = shutil.which("git")
    assert real is not None
    calls = tmp / "git-calls.jsonl"
    git = tmp / "bin" / "git"
    git.parent.mkdir(parents=True, exist_ok=True)
    _ = git.write_text(
        LOGGING_GIT.format(python=sys.executable, via=VIA, calls=str(calls), git=real),
        encoding="utf-8",
    )
    git.chmod(0o755)

    def marked(real: Callable[..., object]) -> Callable[..., object]:
        def call(*args: object, **kwargs: object) -> object:
            os.environ[VIA] = "1"
            try:
                return real(*args, **kwargs)
            finally:
                _ = os.environ.pop(VIA, None)

        return call

    monkeypatch.setattr(project, "run", marked(project.run))
    monkeypatch.setattr(project, "raw", marked(project.raw))
    return calls


def test_the_gate_judges_the_branch_merged_with_main_as_it_is_now(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate = _gate()
    git_calls = _logged_git(tmp_path, monkeypatch)
    check = "echo checked-merge; test -f feature.txt && ! test -f broken.txt"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": _settings(check),
        "specs/ORDER.md": ORDER,
        "line.txt": "one\n",
    }
    env, remote, name = _project(tmp_path, files, capsys, monkeypatch)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    # The venv a deps folder gets first costs seconds a run and is not what is judged here.
    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, CLAIM)
    hands = Hands(env, remote, tmp_path, Path(f.repo))
    status_path = Path(f.work) / feature.STATUS
    gate_log = Path(f.work) / "gate.log"
    folders = _folders(f)

    # Every command a sandbox runs is counted; while `clock` is set, its timeout is that many seconds.
    spawned: list[list[str]] = []
    clock: list[float] = []
    real_spawn = sandbox.spawn

    def spawn(
        line: list[str],
        cwd: Path | None,
        env: dict[str, str],
        timeout: float,
        log: Path,
    ) -> int:
        spawned.append(line)
        return real_spawn(line, cwd, env, min([timeout, *clock]), log)

    monkeypatch.setattr(sandbox, "spawn", spawn)

    def judge() -> tuple[str, dict[str, object] | None]:
        """One gate; it writes nothing to the status and leaves no scratch folder."""
        before = status_path.read_bytes()
        line, record = gate.run(f)
        assert status_path.read_bytes() == before
        assert _folders(f) == folders, sorted(map(str, _folders(f) - folders))
        return line, record

    # A branch without feature.txt is red, and the answer quotes the check.
    h1 = hands.head(sha, {"other.txt": "other\n"})
    line, _ = judge()
    assert line.startswith("red") and "checked-merge" in line, line

    # With it, green; the record names the main and the head it judged.
    h2 = hands.head(h1, {"feature.txt": "the feature\n"})
    line, record = judge()
    assert line == "green", line
    assert isinstance(record, dict), record
    assert record["main"] == sha and record["head"] == h2, record
    assert record["verdict"] == "green", record
    assert set(record) == {"main", "head", "merge", "verdict"}, record

    # With that record in the status, the same head on the same main is not judged again.
    with f.hold() as status:
        status["gated"] = record
    ran = len(spawned)
    again, same = judge()
    assert again == "green" and same == record, (again, same)
    assert len(spawned) == ran, spawned[ran:]

    # Main gains broken.txt on the remote: the same head is red, for the merge is judged.
    _ = hands.main({"broken.txt": "broken\n"})
    line, _ = judge()
    assert line.startswith("red") and "checked-merge" in line, line

    # A branch and a main that change one line two ways: the conflict line, and the check's log is untouched.
    _ = hands.main({"line.txt": "main\n"})
    _ = hands.head(h2, {"line.txt": "branch\n"})
    logged = _read(gate_log)
    ran = len(spawned)
    line, _ = judge()
    assert line == CONFLICT, line
    assert _read(gate_log) == logged
    assert len(spawned) == ran, spawned[ran:]

    # A check that sleeps past a clock of one second is out of time: a wait, not a red.
    _ = hands.main({".rudnik.toml": _settings("sleep 30")})
    _ = hands.point(h2)
    clock.append(1.0)
    began = time.monotonic()
    line, record = judge()
    assert time.monotonic() - began < 20
    clock.clear()
    assert line.startswith("wait - out-of-time the check ran past its "), line
    assert record["verdict"] == "out-of-time", record

    # Each answer settled at gated: a wait holds the feature under its code, a `kit` stops it, and no round is spent.
    with f.hold() as status:
        status["step"] = "gated"
    rounds = f.status.get("round")

    def settled(answer: str) -> dict[str, object]:
        loop.settle(f, answer)
        status = f.status
        assert (status.get("step"), status.get("round")) == ("gated", rounds), status
        return status

    held = settled(line).get("wait")
    assert conf.is_table(held) and held.get("code") == "out-of-time", held

    # A check killed by a signal is a wait too; its record's verdict is `killed`.
    _ = hands.main({".rudnik.toml": _settings("kill -9 $$")})
    line, record = judge()
    assert line == "wait - killed the check was killed by signal 9", line
    assert record["verdict"] == "killed" and record["head"] == h2, record
    status = settled(line)
    held = status.get("wait")
    assert conf.is_table(held) and held.get("code") == "killed", held
    assert status.get("stopped") is None, status

    # With that record in the status, a second kill of the same head is the kit's: the feature stops as `kit`.
    with f.hold() as status:
        status["gated"] = record
    line, record = judge()
    assert line == "kit the check was killed twice in a row by signal 9", line
    assert record["verdict"] == "kit", record
    stopped = settled(line).get("stopped")
    assert conf.is_table(stopped) and stopped.get("code") == "kit", stopped
    # Spec 368: a retry lifts that stop back to gated, so the unchanged head is gated again with no build round, and a
    # lift replayed (a retry given on another box, read again) leaves it there; a stop that says something of the
    # branch, as one by hand, lifts to building as before.
    stops.lift(f, "")
    stops.lift(f, "")
    assert (f.status.get("step"), f.status.get("stopped")) == ("gated", None), f.status
    with f.hold() as status:
        status["stopped"] = {**stopped, "code": "by-hand"}
    stops.lift(f, "")
    assert (f.status.get("step"), f.status.get("stopped")) == ("building", None), (
        f.status
    )
    with f.hold() as status:
        status["step"] = "gated"
        for key in ("gated", "stopped", "wait"):
            _ = status.pop(key, None)

    # A red quotes what this check printed, never an earlier run's.
    _ = hands.main({".rudnik.toml": _settings("echo first-run; exit 1")})
    line, _ = judge()
    assert line.startswith("red") and "first-run" in line, line
    _ = hands.main({".rudnik.toml": _settings("echo second-run; exit 1")})
    _ = hands.head(h2, {"next.txt": "a new head\n"})
    line, _ = judge()
    assert line.startswith("red") and "second-run" in line, line
    assert "first-run" not in line, line
    _ = hands.main({".rudnik.toml": _settings("exit 3")})
    line, _ = judge()
    assert line == "red the check exited 3 with no output", line

    # The check is told main's commit and what landing the merge changes: deleted and renamed paths, not main's own.
    seen = tmp_path / "seen"
    seen.mkdir()
    copy = (
        f'printf %s "$RUDNIK_BASE" > {str(seen / "base")!r}; '
        f'printf %s "$RUDNIK_CHANGED" > {str(seen / "changed")!r}'
    )
    based = hands.main(
        {
            ".rudnik.toml": _settings(copy),
            "a.txt": "a\n",
            "b.txt": "b\n",
            "c.txt": "c holds enough lines to be seen as renamed\n" * 4,
        }
    )
    h3 = hands.head(
        based,
        {
            "a.txt": "a, edited\n",
            "b.txt": None,
            "c.txt": None,
            "d.txt": "c holds enough lines to be seen as renamed\n" * 4,
        },
    )
    moved = hands.main({"e.txt": "only main's\n"})
    line, record = judge()
    assert line == "green", line
    assert isinstance(record, dict) and record["main"] == moved, record
    assert record["head"] == h3, record
    assert (seen / "base").read_text(encoding="utf-8") == moved
    changed = (seen / "changed").read_text(encoding="utf-8").split("\n")
    if changed[-1] == "":
        changed.pop()
    assert changed == ["a.txt", "b.txt", "c.txt", "d.txt"], changed

    # A check that rewrites every object of its clone harms none of f.repo's.
    garbage = (
        "chmod -R u+w .git/objects && "
        "find .git/objects -type f -exec sh -c 'for p; do printf garbage > \"$p\"; done' sh {} + ; "
        "exit 0"
    )
    garbled = hands.main({".rudnik.toml": _settings(garbage)})
    line, _ = judge()
    assert line == "green", line
    repo = ["--git-dir", str(f.repo)]
    _ = _git(env, *repo, "fsck", "--full")
    assert (
        _git(env, *repo, "rev-parse", "--verify", "refs/heads/main^{commit}") == garbled
    )
    assert (
        _git(env, *repo, "rev-parse", "--verify", f"refs/heads/{SPEC}^{{commit}}") == h3
    )
    _ = _git(
        env, *repo, "log", "--format=%H%n%T", "refs/heads/main", f"refs/heads/{SPEC}"
    )
    _ = _git(env, *repo, "ls-tree", "-r", f"refs/heads/{SPEC}")

    # The scratch clone borrows no object store.
    listing = seen / "objects-info"
    lister = (
        f"test -d .git/objects && ls -a .git/objects/info > {str(listing)!r}; "
        "test ! -e .git/objects/info/alternates"
    )
    _ = hands.main({".rudnik.toml": _settings(lister)})
    line, _ = judge()
    assert line == "green", line
    assert "alternates" not in listing.read_text(encoding="utf-8").split()

    # A red check may name its failed units in $RUDNIK_FAILED; the gate runs them again, on the merge and on main.
    runs = seen / "runs"
    ledger_path = conf.state_dir() / name / feature.LEDGER
    told_runs = f'echo "run-[${{RUDNIK_ONLY-unset}}]" | tee -a {str(runs)!r}; '

    def rerun() -> tuple[str, dict[str, object], list[str]]:
        """One gate of the branch: its line, its record and the RUDNIK_ONLY of each run, in order."""
        runs.unlink(missing_ok=True)
        line, record = judge()
        assert isinstance(record, dict), record
        said = runs.read_text(encoding="utf-8").split() if runs.exists() else []
        return line, record, [word[5:-1] for word in said]

    def landed(line: str, record: dict[str, object], key: str) -> None:
        """A green that names its units in the record and the ledger, and costs no round at gated."""
        assert line == "green", line
        assert record["verdict"] == "green", record
        assert set(record) == {"main", "head", "merge", "verdict", key}, record
        gates = [
            json.loads(text)
            for text in ledger_path.read_text(encoding="utf-8").splitlines()
        ]
        last = [entry for entry in gates if entry.get("kind") == "gate"][-1]
        assert last["verdict"] == "green" and last[key] == record[key], last
        with f.hold() as status:
            status["step"] = "gated"
        loop.settle(f, line)
        status = f.status
        assert (status.get("step"), status.get("round")) == ("landing", rounds), status
        with f.hold() as status:
            status["step"] = "gated"

    # Flaky: unit_a fails, then passes run again alone on the merge; main is not run.
    flaky = (
        'test -n "${RUDNIK_ONLY-}" && exit 0; echo unit_a > "$RUDNIK_FAILED"; exit 1'
    )
    _ = hands.main({".rudnik.toml": _settings(told_runs + flaky)})
    line, record, only = rerun()
    assert only == ["unset", "unit_a"], only
    assert record.get("flaky") == ["unit_a"], record
    landed(line, record, "flaky")

    # Main's own: unit_b is red on the merge, again alone, and alone on main too, for main carries broken.txt.
    mains = 'if test -f broken.txt; then echo unit_b > "$RUDNIK_FAILED"; exit 1; fi'
    on_main = hands.main(
        {".rudnik.toml": _settings(told_runs + mains), "broken.txt": "broken\n"}
    )
    line, record, only = rerun()
    assert only == ["unset", "unit_b", "unit_b"], only
    assert record.get("main_red") == ["unit_b"], record
    landed(line, record, "main_red")

    # broken.txt on the branch alone: main is green on unit_b, so the answer is the first run's red.
    clean = hands.main({"broken.txt": None})
    assert clean != on_main
    h4 = hands.head(clean, {"broken.txt": "the branch's\n"})
    line, record, only = rerun()
    assert only == ["unset", "unit_b", "unit_b"], only
    assert line.startswith("red") and "run-[unset]" in line, line
    assert "run-[unit_b]" not in line, line
    assert set(record) == {"main", "head", "merge", "verdict"}, record
    assert record["verdict"] == "red" and record["head"] == h4, record

    # Untrusted: a link to a file outside the tree names no unit; red, run once, and the file is untouched.
    named = tmp_path / "named"
    _ = named.write_text("unit_a\n", encoding="utf-8")
    linking = (
        'test -n "${RUDNIK_ONLY-}" && exit 0; '
        f'ln -s {str(named)!r} "$RUDNIK_FAILED"; exit 1'
    )
    _ = hands.main({".rudnik.toml": _settings(told_runs + linking)})
    line, record, only = rerun()
    assert only == ["unset"], only
    assert line.startswith("red"), line
    assert set(record) == {"main", "head", "merge", "verdict"}, record
    assert named.read_text(encoding="utf-8") == "unit_a\n"

    # Stale: a .rudnik-failed the commit carries names no unit; red, run once.
    _ = hands.head(h4, {".rudnik-failed": "unit_a\n"})
    _ = hands.main({".rudnik.toml": _settings(told_runs + "exit 1")})
    line, record, only = rerun()
    assert only == ["unset"], only
    assert line.startswith("red"), line
    assert "flaky" not in record and "main_red" not in record, record
    _ = hands.point(h3)

    # A plug-in checks any commit of the project's repository in its own folder under the project's state folder.
    project.fetch(name)
    base = project.git(name, "rev-parse", "origin/main").stdout.strip()
    told = 'echo "only=[${RUDNIK_ONLY-unset}] base=[$RUDNIK_BASE]"; ! test -f fails.txt'
    head_of_main = hands.main({".rudnik.toml": _settings(told)})
    project.fetch(name)
    mine = project.main(name)
    folder = conf.state_dir() / name / "night"
    folder.mkdir(parents=True, exist_ok=True)
    night_log = folder / "gate.log"
    line = gate.check(name, mine, head_of_main, base, folder)
    assert line == "green", line
    assert (folder / "deps").is_dir(), sorted(map(str, folder.iterdir()))
    assert not (folder / "tree").exists(), sorted(map(str, folder.iterdir()))
    said = night_log.read_text(encoding="utf-8")
    assert f"only=[unset] base=[{base}]" in said, said
    assert "checked-merge" not in said, said

    # A commit whose check fails is red; the tree is gone after it too.
    broken = hands.main({"fails.txt": "fails\n"})
    project.fetch(name)
    line = gate.check(name, mine, broken, head_of_main, folder)
    assert line.startswith("red"), line
    assert not (folder / "tree").exists(), sorted(map(str, folder.iterdir()))

    # The units asked for reach the check as RUDNIK_ONLY, joined by one space.
    line = gate.check(name, mine, head_of_main, base, folder, only=("a", "b"))
    assert line == "green", line
    said = night_log.read_text(encoding="utf-8")
    assert f"only=[a b] base=[{base}]" in said, said

    # A folder outside the project's state folder: cannot, and nothing is cloned there.
    outside = tmp_path / "outside"
    outside.mkdir()
    line = gate.check(name, mine, head_of_main, base, outside)
    assert line.startswith("cannot"), line
    assert not (outside / "tree").exists(), sorted(map(str, outside.iterdir()))

    # One installed `rudnik.runners` plug-in runs the gate's check its own way; the core judges its answer as a line.
    asked = tmp_path / "asked"
    asked.mkdir()
    only_seen = asked / "only"
    ran_check = (
        f'printf %s "${{RUDNIK_ONLY-unset}}" > {str(only_seen)!r}; '
        'echo "only=[${RUDNIK_ONLY-unset}]"; exit 1'
    )
    _ = hands.main({".rudnik.toml": _settings(ran_check), "fails.txt": None})
    runner_text = (
        "import json\n"
        "def run(project_name, spec, merge, base, check):\n"
        '    said = check(["unit-a"])\n'
        "    with open({out!r}, 'w', encoding='utf-8') as out:\n"
        "        json.dump([project_name, spec, merge, base, said], out)\n"
        "    return said\n"
    )
    runners = {
        "units": runner_text.format(out=str(asked / "runner.json")),
        "greens": "def run(project_name, spec, merge, base, check):\n    return 'green\\n'\n",
        "maybes": "def run(project_name, spec, merge, base, check):\n    return 'maybe'\n",
    }
    sites: dict[str, Path] = {}
    for entry, text in runners.items():
        site = tmp_path / f"site-{entry}"
        site.mkdir()
        module = f"gate_runner_{entry}"
        _ = kit.package(
            site, f"gate-{entry}", text, {"rudnik.runners": [f"{entry} = {module}"]}
        )
        monkeypatch.delitem(sys.modules, module, raising=False)
        sites[entry] = site

    def installed(*entries: str) -> None:
        for site in sites.values():
            while str(site) in sys.path:
                sys.path.remove(str(site))
        for entry in entries:
            monkeypatch.syspath_prepend(str(sites[entry]))

    def gated() -> tuple[str, dict[str, object]]:
        """One gate with whatever runners are on the path: its line and its record."""
        line: str
        record: dict[str, object]
        line, record = gate.run(f)
        return line, record

    # A runner that checks one unit: the gate answers the line its check gave, and the check saw only that unit.
    installed("units")
    line, record = gated()
    told_runner: list[str] = json.loads(
        (asked / "runner.json").read_text(encoding="utf-8")
    )
    assert told_runner[:2] == [name, SPEC], told_runner
    assert isinstance(record, dict), record
    assert told_runner[2:4] == [record["merge"], record["main"]], (told_runner, record)
    assert only_seen.read_text(encoding="utf-8") == "unit-a"
    assert line == told_runner[4].strip(), (line, told_runner)
    assert line.startswith("red") and "only=[unit-a]" in line, line
    assert record["verdict"] == "red", record

    # A runner's "green\n" is the line `green` and the verdict `green`, though the check itself would be red.
    installed("greens")
    only_seen.unlink()
    line, record = gated()
    assert line == "green", repr(line)
    assert isinstance(record, dict) and record["verdict"] == "green", record
    assert not only_seen.exists()

    # A runner that answers `maybe` gave no verdict.
    installed("maybes")
    line, record = gated()
    assert line.startswith("raised runner "), line
    assert "gate-maybes maybes" in line, line
    assert isinstance(record, dict) and record["verdict"] == "raised", record
    assert not only_seen.exists()

    # Two runners installed: cannot, and nothing runs.
    installed("units", "greens")
    (asked / "runner.json").unlink()
    line, record = gated()
    assert line.startswith("cannot two gate runners"), line
    assert "gate-greens, gate-units" in line, line
    assert not only_seen.exists()
    assert not (asked / "runner.json").exists()

    # Spec 380: every git run through project.run or project.raw, from `rudnik add` on, carries DURABLE first.
    logged = [
        " ".join(json.loads(text))
        for text in git_calls.read_text(encoding="utf-8").splitlines()
    ]
    assert len(logged) > 20, logged
    loose = [text for text in logged if not text.startswith(DURABLE + " ")]
    assert not loose, loose


def test_a_retry_regates_only_a_stop_whose_table_names_a_regate_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec 368: a malformed stopped (not a table, null too) at gated lifts to building, even one reading as a REGATE code;
    # only an absent stopped (a replayed lift) or a table with a REGATE code stays at gated.
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    f = feature.Feature("lift-project", SPEC)
    f.work.mkdir(parents=True, exist_ok=True)
    (f.work / feature.STATUS).write_text("{}\n", encoding="utf-8")
    with f.hold() as status:
        status["step"] = "gated"
        status["stopped"] = {"code": "kit"}
    stops.lift(f, "")
    assert (f.status.get("step"), f.status.get("stopped")) == ("gated", None), f.status
    for stopped in (None, "kit", ["kit"], 0, False, {"by": "kit"}):
        with f.hold() as status:
            status["step"] = "gated"
            status["stopped"] = stopped
        stops.lift(f, "")
        assert (f.status.get("step"), f.status.get("stopped")) == ("building", None), (
            stopped,
            f.status,
        )


def test_a_failed_file_is_read_by_line_stripped_and_main_must_name_its_red(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate = _gate()
    files = {"justfile": JUSTFILE, ".rudnik.toml": _settings("exit 0")}
    files |= {"specs/ORDER.md": ORDER}
    env, remote, name = _project(tmp_path, files, capsys, monkeypatch)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, CLAIM)
    hands = Hands(env, remote, tmp_path, Path(f.repo))
    _ = hands.head(sha, {"branch.txt": "the branch's\n"})

    # Main is red too, but its run names no unit: main never said unit_a is red, so the first red stands.
    names_on_branch = 'test -f branch.txt && echo unit_a > "$RUDNIK_FAILED"; exit 1'
    _ = hands.main({".rudnik.toml": _settings(names_on_branch)})
    line, record = gate.run(f)
    assert line.startswith("red"), line
    assert set(record) == {"main", "head", "merge", "verdict"}, record

    # A control character inside a line is no line break: the file names no unit, and the red stands.
    joined = (
        'test -n "${RUDNIK_ONLY-}" && exit 0; '
        "printf 'unit_a\\034unit_b\\n' > \"$RUDNIK_FAILED\"; exit 1"
    )
    _ = hands.main({".rudnik.toml": _settings(joined)})
    line, record = gate.run(f)
    assert line.startswith("red"), line
    assert set(record) == {"main", "head", "merge", "verdict"}, record

    # Unicode whitespace at a line's edge is stripped as space is: no-break space padding still names unit_a.
    padded = (
        'test "${RUDNIK_ONLY-}" = unit_a && exit 0; '
        "printf '\\302\\240unit_a\\302\\240\\n' > \"$RUDNIK_FAILED\"; exit 1"
    )
    _ = hands.main({".rudnik.toml": _settings(padded)})
    line, record = gate.run(f)
    assert line == "green", line
    assert record.get("flaky") == ["unit_a"], record

    # Spec 383: main carries a file that makes unit_b red on main as on the merge; the gate carries it green,
    # and `rudnik status` says main is red from the ledger's newest green gate record.
    carried = 'test -f red.txt || exit 0; echo unit_b > "$RUDNIK_FAILED"; exit 1'
    _ = hands.main({".rudnik.toml": _settings(carried), "red.txt": "red\n"})
    line, record = gate.run(f)
    assert line == "green", line
    assert record.get("main_red") == ["unit_b"], record
    main = str(record["main"])
    _ = capsys.readouterr()
    assert cli.main(["status", name]) == 0
    out = capsys.readouterr().out
    said = [row for row in out.splitlines() if "main is red at " in row]
    assert len(said) == 1, out
    assert f"main is red at {main[:12]}" in said[0], out
    assert "unit_b" in said[0].split(f"main is red at {main[:12]}", 1)[1], out

    # Main drops the file: the next gate is green with no carry, and status says nothing of a red main.
    _ = hands.main({"red.txt": None})
    line, record = gate.run(f)
    assert line == "green", line
    assert "main_red" not in record, record
    _ = capsys.readouterr()
    assert cli.main(["status", name]) == 0
    out = capsys.readouterr().out
    assert "main is red" not in out, out


def test_the_gate_installs_anew_with_the_network_and_checks_without(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate = _gate()
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": _settings("true", "true"),
        "specs/ORDER.md": ORDER,
        "wants": "six\nother\n",
    }
    env, remote, name = _project(tmp_path, files, capsys, monkeypatch)
    monkeypatch.setattr(sandbox, "VENV_FIRST", ":")
    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, sha, CLAIM)
    hands = Hands(env, remote, tmp_path, Path(f.repo))
    head = hands.head(sha, {"work.txt": "the build\n"})
    deps = Path(f.deps) / "gate"
    folders = _folders(f)

    # A fake podman records every call.
    calls = tmp_path / "podman-calls.jsonl"
    fake = tmp_path / "bin" / "podman"
    fake.write_text(
        FAKE_RUNTIME.format(python=sys.executable, calls=str(calls), broke=SETUP_BROKE),
        encoding="utf-8",
    )
    fake.chmod(0o755)
    conf.write_found(
        {
            "image": "rudnik:test",
            "image_from": "debian:stable-slim",
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {
                "slots": 1,
                "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60},
                "build": {"mem_gb": 3, "cpus": 1, "minutes": 30},
            },
        }
    )
    for variable in CREDENTIALS:
        monkeypatch.setenv(variable, SECRET)

    def started() -> list[dict[str, object]]:
        if not calls.exists():
            return []
        found = [
            json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()
        ]
        return [record for record in found if list(record["argv"])[:1] == ["run"]]

    def options(argv: list[str], flag: str) -> list[str]:
        return [argv[i + 1] for i, arg in enumerate(argv[:-1]) if arg == flag] + [
            arg[len(flag) + 1 :] for arg in argv if arg.startswith(flag + "=")
        ]

    def mounts(argv: list[str]) -> dict[str, Path]:
        """Each mount's target and its source, the kit's link followed."""
        found: dict[str, Path] = {}
        for spec in options(argv, "--mount"):
            fields = dict(part.partition("=")[::2] for part in spec.split(","))
            target = (
                fields.get("target") or fields.get("destination") or fields.get("dst")
            )
            source = fields.get("source") or fields.get("src") or ""
            found[str(target)] = Path(source).resolve()
        return found

    # Two containers, in this order: setup with the network, then the gate with none, on one tree and deps/gate.
    line, _ = gate.run(f)
    assert line == "green", line
    runs = [list(map(str, record["argv"])) for record in started()]  # type: ignore[call-overload]
    assert len(runs) == 2, runs
    setup_run, gate_run = runs
    assert options(setup_run, "--name")[0].startswith("rudnik-setup-"), setup_run
    assert options(gate_run, "--name")[0].startswith("rudnik-gate-"), gate_run
    assert "none" not in options(setup_run, "--network") + options(
        setup_run, "--net"
    ), setup_run
    assert options(gate_run, "--network") == ["none"], gate_run
    set_up, checked = mounts(setup_run), mounts(gate_run)
    assert set(set_up) == set(checked) == {sandbox.WORK, sandbox.DEPS}, (
        set_up,
        checked,
    )
    assert set_up[sandbox.WORK] == checked[sandbox.WORK], (set_up, checked)
    scratch = checked[sandbox.WORK]
    assert scratch.is_relative_to(Path(f.folder).resolve()), scratch
    assert scratch != Path(f.tree).resolve(), scratch
    assert set_up[sandbox.DEPS] == checked[sandbox.DEPS] == deps.resolve(), (
        set_up,
        checked,
    )
    for argv in runs:
        passed = {
            value.partition("=")[0]
            for value in options(argv, "--env") + options(argv, "-e")
        }
        assert "HOME" not in passed and not passed & set(CREDENTIALS), passed
        assert sandbox.CONTAINER_HOME not in mounts(argv), argv
    for record in started():
        assert SECRET not in json.dumps(record), record
    assert _folders(f) == folders, sorted(map(str, _folders(f) - folders))

    # A setup that fails: cannot, and no gate container ran.
    _ = hands.main({".rudnik.toml": _settings("true", f"echo {SETUP_BROKE}; exit 1")})
    before = len(started())
    line, _ = gate.run(f)
    assert line.startswith("cannot setup failed"), line
    after = [list(map(str, record["argv"])) for record in started()[before:]]  # type: ignore[call-overload]
    assert len(after) == 1, after
    assert options(after[0], "--name")[0].startswith("rudnik-setup-"), after
    assert _folders(f) == folders, sorted(map(str, _folders(f) - folders))

    # With no sandbox: each gate installs anew, so what main no longer wants is gone; the download caches stay.
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    install = 'for n in $(cat wants); do : > "$RUDNIK_DEPS/$n"; done'
    _ = hands.main({".rudnik.toml": _settings('test -f "$RUDNIK_DEPS/six"', install)})
    line, record = gate.run(f)
    assert line == "green", line
    assert isinstance(record, dict) and record["head"] == head, record
    (deps / "pip").mkdir(exist_ok=True)
    (deps / "pip" / "kept-download.whl").write_bytes(b"wheel\n")
    _ = hands.main({"wants": "other\n"})
    line, record = gate.run(f)
    assert line.startswith("red"), line
    assert not (deps / "six").exists()
    assert (deps / "pip" / "kept-download.whl").read_bytes() == b"wheel\n"
    assert _folders(f) == folders, sorted(map(str, _folders(f) - folders))

    # The project names its own base: a plug-in's check in <state>/<project>/night/ runs that project's image.
    conf.write_atomic(conf.mine_path(), "")
    own_base, own_tag = "alpine:3.20", "rudnik-own:test"
    based = _settings("true", "true") + f"from = {json.dumps(own_base)}\n"
    own_main = hands.main({".rudnik.toml": based})
    project.fetch(name)
    found = conf.found()
    found["images"] = {name: {"from": own_base, "tag": own_tag}}
    conf.write_found(found)
    night = conf.state_dir() / name / "night"
    night.mkdir(parents=True, exist_ok=True)
    before = len(started())
    line = gate.check(name, project.main(name), own_main, sha, night)
    assert line == "green", line
    after = [list(map(str, record["argv"])) for record in started()[before:]]  # type: ignore[call-overload]
    assert len(after) == 2, after
    setup_run, gate_run = after
    assert options(setup_run, "--name")[0].startswith("rudnik-setup-"), setup_run
    assert options(gate_run, "--name")[0].startswith("rudnik-gate-"), gate_run
    assert "none" not in options(setup_run, "--network") + options(
        setup_run, "--net"
    ), setup_run
    assert options(gate_run, "--network") == ["none"], gate_run
    for argv in after:
        assert own_tag in argv and "rudnik:test" not in argv, argv
        assert mounts(argv)[sandbox.DEPS] == (night / "deps").resolve(), argv
    assert not (night / "tree").exists(), sorted(map(str, night.iterdir()))


@pytest.mark.parametrize(
    "said",
    [
        "wait - killed the check was killed by signal 9",
        "wait - out-of-time the check ran past its 1 minutes",
    ],
)
def test_a_runner_passes_on_the_wait_its_check_gave(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, said: str
) -> None:
    gate = _gate()
    module = "gate_runner_passes_on"
    (tmp_path / f"{module}.py").write_text(
        "def run(project_name, spec, merge, base, check):\n    return check([])\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, module, raising=False)
    monkeypatch.setattr(gate, "check", lambda *_: said)
    entry = EntryPoint("passes", module, cli.PLUGIN_RUNNERS)
    f = feature.Feature("runner-project", SPEC)
    line = gate._run_by(entry, f, "main-sha", "merge-sha", tmp_path)  # pyright: ignore[reportPrivateUsage]
    assert line == said, line


def test_a_runner_s_wait_stands_only_when_its_check_gave_that_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = _gate()
    killed = "wait - killed the check was killed by signal 9"
    clock = "wait - out-of-time the check ran past its 1 minutes"
    # Each runner: the line its check gives, then the runner's own body; and what the gate must answer.
    runners = {
        "invents_a_kill": ("green", "    return 'wait - killed fabricated'\n", None),
        "invents_a_clock": (
            "green",
            "    return 'wait - out-of-time fabricated'\n",
            None,
        ),
        "kills_a_red": (
            "red 1 failed",
            f"    check([])\n    return {killed!r}\n",
            None,
        ),
        "swaps_the_wait": (killed, f"    check([])\n    return {clock!r}\n", None),
        "passes_on_its_kill": (killed, "    return check([]) + '\\n'\n", killed),
    }
    monkeypatch.syspath_prepend(str(tmp_path))
    f = feature.Feature("runner-project", SPEC)
    for name, (gave, body, answer) in runners.items():
        module = f"gate_runner_{name}"
        (tmp_path / f"{module}.py").write_text(
            f"def run(project_name, spec, merge, base, check):\n{body}",
            encoding="utf-8",
        )
        monkeypatch.delitem(sys.modules, module, raising=False)
        # A finder caches its folder's listing by the folder's mtime, which four writes in one clock tick leave unchanged.
        importlib.invalidate_caches()
        monkeypatch.setattr(gate, "check", lambda *_, gave=gave: gave)
        entry = EntryPoint(name, module, cli.PLUGIN_RUNNERS)
        line = gate._run_by(entry, f, "main-sha", "merge-sha", tmp_path)  # pyright: ignore[reportPrivateUsage]
        if answer is None:
            assert line.startswith(f"raised runner {module} {name}: "), (name, line)
        else:
            assert line == answer, (name, line)
