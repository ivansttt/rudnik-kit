"""The loop takes a ready spec and moves it one step a tick (spec 026): `rudnik run --once`, a new process each time,
over a project added from the kit's remote, with no sandbox, a fake `claude` that builds in the tree and a fake
`codex` that reviews clean, while the test moves the remote's order line and the box's folders under it.

A step's child is a process of its own, so nothing here is monkeypatched for it: the fake `claude` is named by its
path in config.toml's `[vendors.claude] command`, the fake `codex` is found on the kit's PATH, and the remote's
pre-receive hook can hold a push while the test copies a landing feature's folder."""

import contextlib
import io
import json
import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from conftest import BOUND  # pyright: ignore[reportImplicitRelativeImport]
from test_steps import _home  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli, conf, feature, order, seats, stops
from rudnik.ticks import tidy
from rudnik.verbs import add

BOX = socket.gethostname().split(".")[0]
CLEAN = '{"findings": []}'
JUSTFILE = "check:\n    echo ok\n"
SLEEP_SECONDS = 120
TICK_SECONDS = 45
MARK = "KIT_LOOP_026"
RAISES = "a_tick_that_raises"
COUNTS = "b_tick_that_counts"
ANOTHER_CLAIM = "feedbeef"
# What a signal sent to this process would be seen by; STOP and KILL cannot be caught, and end the test as loudly.
CATCHABLE = (
    signal.SIGTERM,
    signal.SIGHUP,
    signal.SIGINT,
    signal.SIGQUIT,
    signal.SIGUSR1,
    signal.SIGUSR2,
    signal.SIGCONT,
)

# `rudnik run --once` as the installed command runs it, with one more folder on `rudnik.ticks.__path__` first.
LAUNCH = (
    "import sys\n"
    "import rudnik.ticks\n"
    "rudnik.ticks.__path__.append(sys.argv[1])\n"
    "from rudnik import cli\n"
    "sys.exit(cli.main(sys.argv[2:]))\n"
)

# The installed `rudnik`, for a loop that starts its step children by that name.
RUDNIK = """#!/bin/sh
exec {python} -c 'import sys; from rudnik import cli; sys.exit(cli.main(sys.argv[1:]))' "$@"
"""

# The fake `claude`: finding a seat spends nothing; a call notes itself, then sleeps when told to (its pid noted
# first), else writes the first file of its spec's ## Files in the tree and commits it.
CLAUDE = """#!/bin/sh
if [ "$1" = "--version" ]; then echo "1.0.0"; exit 0; fi
cat > /dev/null
spec=$(git rev-parse --abbrev-ref HEAD) || exit 1
echo "claude $spec" >> {calls}
if [ -e {control}/"$spec".sleep ]; then
    echo $$ > {control}/"$spec".pid.new && mv {control}/"$spec".pid.new {control}/"$spec".pid
    exec sleep {sleep}
fi
file=$(sed -n '/^## Files/,/^## /s/^- //p' "specs/$spec.md" | head -n 1)
echo "the $spec feature" > "$file" && git add -- "$file" \\
    && git -c user.name='Kit Builder' -c user.email=builder@example.invalid commit -q -m "build $spec" \\
    && echo "committed $file"
"""

# The fake `codex` has no app-server: asked for one (each tick's seat reading, spec 032) it ends at once. Reading stdin
# instead, it held every tick for the probe's whole 2 s, and spec 97's ticks put the second walk over the 60 s bound.
CODEX = """#!/bin/sh
if [ "$1" = "--version" ]; then echo "1.0.0"; exit 0; fi
if [ "$1" = "app-server" ]; then exit 0; fi
cat > /dev/null
echo "codex" >> {calls}
printf '%s\\n' {clean}
"""

# The remote holds a push while the test's hold file is there, and says it is holding one.
HOOK = """#!/bin/sh
cat > /dev/null
if [ -e {control}/hold-push ]; then
    : > {control}/push-waiting
    n=0
    while [ -e {control}/hold-push ] && [ $n -lt 300 ]; do sleep 0.1; n=$((n + 1)); done
fi
exit 0
"""

# Spec 97's plug-ins: package A holds and starts, package B only starts; each answers from the test's plan file,
# and a hold the plan says "raise" for raises.
PLUG_A = "rudnik-plug-a"
PLUG_B = "rudnik-plug-b"
PLUG_BROKE = "a hold that raises on purpose"
START_REF = "refs/heads/start-of-the-eighth"
BLOB_TAG = "blob-tag"
PLUG_MODULE = """import json


def _plan(kind, spec):
    with open({plan!r}, encoding="utf-8") as plan:
        said = json.load(plan).get(kind, {{}}).get(spec)
    if said == "raise":
        raise RuntimeError({broke!r} + " " + spec)
    return said


def hold(project_name, spec):
    return _plan("hold", spec)


def start(project_name, spec):
    return _plan("start-" + {package!r}, spec)
"""

TICK_RAISES = "def tick(project):\n    raise RuntimeError('a_tick_that_raises broke on purpose')\n"
TICK_COUNTS = """def tick(project):
    with open({path!r}, "a", encoding="utf-8") as out:
        out.write(str(project) + "\\n")
"""


def _git(*args: str) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _spec(title: str, files: list[str], depends: tuple[str, ...] = ()) -> str:
    text = f"# {title}\n\n## Size: ~10 lines\n\n## What\n{files[0]} says what it is.\n\n## Files\n"
    text += "".join(f"- {name}\n" for name in files)
    if depends:
        text += "\n## Depends on\n" + "".join(f"- {name}\n" for name in depends)
    return text


def _script(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


def _state(pid: int) -> str | None:
    """The process's state letter, or None when there is no such process."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return stat.rpartition(")")[2].split()[0]


def _alive(pid: int) -> bool:
    return _state(pid) not in (None, "Z")


def _lstart(pid: int) -> str | None:
    done = subprocess.run(
        ["ps", "-o", "lstart=", "-p", str(pid)],
        capture_output=True,
        text=True,
        check=False,
    )
    said = " ".join(done.stdout.split())
    return said if done.returncode == 0 and said else None


def _ours(root: Path, within: Path | None = None) -> list[int]:
    """Live processes of this test: run in a folder under root (within, when given) or carrying the test's mark."""
    me = os.getpid()
    mark = f"{MARK}={root}\0".encode()
    found: list[int] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == me:
            continue
        if not _alive(int(entry.name)):
            continue
        try:
            cwd = os.readlink(entry / "cwd")
            environ = (entry / "environ").read_bytes() if within is None else b""
        except OSError:
            continue
        if cwd.startswith(str(within or root)) or mark in environ:
            found.append(int(entry.name))
    return found


def _end_ours(root: Path) -> None:
    for _ in range(20):
        left = _ours(root)
        if not left:
            return
        for pid in left:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        time.sleep(0.1)


def _until(what: Callable[[], bool], step: Callable[[], object] | None = None) -> bool:
    """Wait for what, doing step (a tick) between looks, however long the steps take; False only past the unit's bound."""
    deadline = time.monotonic() + BOUND
    while not what():
        if time.monotonic() > deadline:
            return False
        if step is not None:
            _ = step()
        time.sleep(0.2)
    return True


class _Box:
    """A box with one project added from the kit's remote, its fakes, and `run --once` as a new process."""

    def __init__(
        self,
        tmp: Path,
        files: dict[str, str],
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        self.tmp: Path = tmp.resolve()
        env = _home(self.tmp, monkeypatch)
        monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "kit-claude-token")
        codex_login = Path(env["HOME"]) / ".codex" / "auth.json"
        codex_login.parent.mkdir(parents=True, exist_ok=True)
        _ = codex_login.write_text(
            '{"tokens": {"access_token": "kit-access", "refresh_token": "kit-refresh"}}',
            encoding="utf-8",
        )
        self.control: Path = self.tmp / "control"
        self.control.mkdir()
        self.calls: Path = self.tmp / "model-calls"
        self.calls.touch()
        bin_dir = self.tmp / "bin"
        quoted = {
            "calls": shlex.quote(str(self.calls)),
            "control": shlex.quote(str(self.control)),
        }
        self.claude: Path = bin_dir / "claude"
        self.codex: Path = bin_dir / "codex"
        _script(self.claude, CLAUDE.format(sleep=SLEEP_SECONDS, **quoted))
        _script(self.codex, CODEX.format(clean=shlex.quote(CLEAN), **quoted))
        _script(bin_dir / "rudnik", RUDNIK.format(python=shlex.quote(sys.executable)))

        self.remote: Path = Path(kit.remote(self.tmp, files))
        _script(self.remote / "hooks" / "pre-receive", HOOK.format(**quoted))
        monkeypatch.setattr(sys, "stdin", io.StringIO(""))
        _ = capsys.readouterr()
        code = cli.main(["add", str(self.remote), "--yes"])
        said = capsys.readouterr()
        assert code == 0, said.out + said.err
        self.name: str = self.remote.name.removesuffix(".git")

        # Each fake by its path: a host whose PATH has a real CLI never finds it, and a fake removed is a seat gone.
        named: conf.Table = {}
        for vendor, fake in (("claude", self.claude), ("codex", self.codex)):
            words = _vendor(vendor, "command")
            assert isinstance(words, list), words
            named[vendor] = {"command": [str(fake), *[str(word) for word in words[1:]]]}  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType]
        config: conf.Table = {
            "sandbox": "none",
            "limits": {"slots": 2},
            "vendors": named,
        }
        conf.write_atomic(conf.mine_path(), conf.dump(config))

        self.ticks_dir: Path = self.tmp / "ticks"
        self.ticks_dir.mkdir()
        self.logs: Path = self.tmp / "tick-logs"
        self.logs.mkdir()
        self.cwd: Path = self.tmp / "cwd"
        self.cwd.mkdir()
        python_path = os.pathsep.join(
            filter(None, [str(ROOT), os.environ.get("PYTHONPATH")])
        )
        self.env: dict[str, str] = {
            **os.environ,
            "PYTHONPATH": python_path,
            MARK: str(self.tmp),
        }
        self.ticks: int = 0

    def tick(self) -> str:
        """One `rudnik run --once`, a new process; its stderr."""
        self.ticks += 1
        err = self.logs / f"{self.ticks}.err"
        with (
            err.open("wb") as err_file,
            (self.logs / f"{self.ticks}.out").open("wb") as out_file,
        ):
            done = subprocess.run(
                [sys.executable, "-c", LAUNCH, str(self.ticks_dir), "run", "--once"],
                env=self.env,
                cwd=self.cwd,
                stdin=subprocess.DEVNULL,
                stdout=out_file,
                stderr=err_file,
                timeout=TICK_SECONDS,
                start_new_session=True,
                check=False,
            )
        said = err.read_text(encoding="utf-8", errors="replace")
        assert done.returncode == 0, (f"tick {self.ticks}", done.returncode, said)
        return said

    def main(self) -> str:
        return _git("--git-dir", str(self.remote), "rev-parse", "refs/heads/main")

    def line(self, spec: str) -> list[str] | None:
        text = _git("--git-dir", str(self.remote), "show", f"main:{order.ORDER}")
        return order.Order(text).specs().get(spec)

    def set_line(self, words: dict[str, list[str]]) -> None:
        """Another clone of the remote sets each spec's order line to its words."""
        clone = kit.clone(
            self.remote,
            self.tmp / "clones" / str(time.monotonic_ns()),
            dict(os.environ),
        )

        def make(read: Callable[[str], str | None]) -> dict[str, str]:
            text = read(order.ORDER)
            assert text is not None
            lines = text.split("\n")
            for index, line in enumerate(lines):
                name = line.split(" ")[0]
                if name in words:
                    lines[index] = " ".join([name, *words[name]])
            return {order.ORDER: "\n".join(lines)}

        assert order.commit(clone, make, "the test moves the order") is not None

    def folder(self, spec: str) -> Path:
        return feature.Feature(self.name, spec).folder

    def held(self) -> list[str]:
        root = conf.state_dir() / self.name / "features"
        return sorted(entry.name for entry in root.iterdir()) if root.is_dir() else []

    def records(self, spec: str, kind: str) -> list[dict[str, object]]:
        return [
            record
            for record in feature.records(self.name)
            if record["spec"] == spec and record["kind"] == kind
        ]

    def cut(self, spec: str, kind: str) -> None:
        """The ledger as a process that died before it wrote spec's records of kind would leave it."""
        ledger = conf.state_dir() / self.name / feature.LEDGER
        with conf.locked(ledger):
            kept = [
                line
                for line in ledger.read_text("utf-8").splitlines()
                if not _is(line, spec, kind)
            ]
            _ = ledger.write_text("".join(line + "\n" for line in kept), "utf-8")
        assert self.records(spec, kind) == []

    def model_calls(self) -> list[str]:
        return self.calls.read_text(encoding="utf-8").splitlines()

    def sleeping(self, spec: str) -> int | None:
        """The pid of spec's `claude` once it sleeps, else None."""
        noted = self.control / f"{spec}.pid"
        return int(noted.read_text(encoding="utf-8")) if noted.exists() else None


def _claim(box: _Box, spec: str) -> str:
    words = box.line(spec)
    assert words is not None and len(words) == 3, words
    assert words[0] == BOX and words[1] == "building", words
    return words[2]


def _takes(box: _Box, spec: str, claim: str) -> list[dict[str, object]]:
    return [
        record for record in box.records(spec, "take") if record.get("claim") == claim
    ]


def _child_marks(status: dict[str, object]) -> list[tuple[str, ...]]:
    """The key path of each pid in status that is a live process whose `ps` start time its own table holds."""
    found: list[tuple[str, ...]] = []

    def walk(table: dict[str, object], at: tuple[str, ...]) -> None:
        texts = {" ".join(v.split()) for v in table.values() if isinstance(v, str)}
        for key, value in table.items():
            if isinstance(value, dict):
                walk(value, (*at, key))  # pyright: ignore[reportUnknownArgumentType]
            if isinstance(value, bool) or not (
                isinstance(value, int) or (isinstance(value, str) and value.isdigit())
            ):
                continue
            pid = int(value)
            started = _lstart(pid) if pid > 1 and _alive(pid) else None
            if started is not None and started in texts:
                found.append((*at, key))

    walk(status, ())
    return found


def _at(
    status: dict[str, object], path: tuple[str, ...]
) -> tuple[dict[str, object], str] | None:
    """The table that holds path's last key, and that key; None when the path is gone."""
    table: object = status
    for key in path[:-1]:
        table = table.get(key) if conf.is_table(table) else None
    return (table, path[-1]) if conf.is_table(table) and path[-1] in table else None


def _vendor(name: str, key: str) -> object:
    """A field of the vendor table as config.toml lays it over the shipped one."""
    row = seats.table().get(name)
    assert conf.is_table(row), name
    return row.get(key)


def _models(name: str) -> conf.Table:
    models = _vendor(name, "models")
    assert conf.is_table(models), models
    return models


def _is(line: str, spec: str, kind: str) -> bool:
    """Whether a ledger line is a record of spec and kind."""
    record: object = json.loads(line)  # pyright: ignore[reportAny]
    return (
        conf.is_table(record)
        and record.get("spec") == spec
        and record.get("kind") == kind
    )


def test_a_ready_spec_is_taken_built_gated_reviewed_and_landed_with_nobody_watching(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = "004-the-feature-says-what-it-is"
    second = "002-the-second-lands-then-stops"
    third = "003-the-third-stops-off-main"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "test -f feature.txt"\n',
        f"specs/{second}.md": _spec("The second lands then stops", ["second.txt"]),
        f"specs/{third}.md": _spec("The third stops off main", ["third.txt"]),
        order.ORDER: f"next 4\n{second} withdrawn\n{third} withdrawn\n",
    }
    box = _Box(tmp_path, files, capsys, monkeypatch)
    try:
        # Spec 225: `rudnik add` put the kit's spec skill on main, and it names `rudnik push`.
        skill = _git("--git-dir", str(box.remote), "show", f"main:{add.SKILL}")
        assert skill == add.SKILL_SOURCE.read_text(encoding="utf-8").strip(), skill
        assert "rudnik push" in skill, skill
        # A spec written in the skill's shape, named by its slug, is pushed and numbered after the order's next.
        written = box.tmp / "the-feature-says-what-it-is.md"
        _ = written.write_text(
            _spec(
                "The feature says what it is", ["feature.txt", "tests/test_feature.py"]
            )
            + "\n## Acceptance\n- [ ] `test_feature` finds feature.txt\n",
            encoding="utf-8",
        )
        _ = capsys.readouterr()
        assert cli.main(["push", str(written)]) == 0
        assert capsys.readouterr().out == f"{box.name}: specs/{spec}.md ready\n"

        counted = box.tmp / "counted"
        _ = (box.ticks_dir / f"{RAISES}.py").write_text(TICK_RAISES, encoding="utf-8")
        _ = (box.ticks_dir / f"{COUNTS}.py").write_text(
            TICK_COUNTS.format(path=str(counted)), "utf-8"
        )
        builder = _models("claude").get("build")
        reviewer = _models("codex").get("review")
        assert isinstance(builder, str) and isinstance(reviewer, str)

        lines: list[list[str] | None] = [box.line(spec)]
        claim = None

        def done() -> bool:
            return (box.line(spec) or [""])[0] == "landed" and not box.folder(
                spec
            ).exists()

        def step() -> str:
            nonlocal claim
            said = box.tick()
            raised = [line for line in said.splitlines() if RAISES in line]
            assert len(raised) == 1, (box.ticks, said)
            words = box.line(spec)
            if words != lines[-1]:
                lines.append(words)
            if words and words[1:2] == ["building"]:
                claim = words[2]
            return said

        # Left with no status (a removal cut short): a folder holding a read-only module cache is swept; a file that
        # is no folder and a folder no one may search are said and kept; none stops the tick (spec 363).
        stray = box.folder("001-left-without-a-status")
        cache = stray / "homes" / "build" / "go" / "pkg" / "mod"
        cache.mkdir(parents=True)
        _ = (cache / "go.mod").write_text("module example.com/m\n", "utf-8")
        for folder in (cache, cache.parent):
            folder.chmod(0o555)
        odd = stray.with_name("not-a-folder")
        _ = odd.write_text("", "utf-8")
        shut = stray.with_name("002-shut")
        (shut / "work").mkdir(parents=True)
        shut.chmod(0)
        said = step()
        shut.chmod(0o700)
        assert not stray.exists(), said
        for entry in (odd, shut):
            assert f"{entry.name} cannot be swept and stays: " in said, said
        odd.unlink()
        (shut / "work").rmdir()
        shut.rmdir()

        assert _until(done, step), (lines, box.records(spec, "call"))

        # The order line passed through this box's claim to landed.
        if box.line(spec) != lines[-1]:
            lines.append(box.line(spec))
        assert claim is not None, lines
        land_words = lines[-1]
        assert land_words is not None
        assert lines == [["ready"], [BOX, "building", claim], land_words], lines
        assert land_words[0] == "landed", lines

        # The remote's main holds the Land commit, built by Claude's model and reviewed by Codex's.
        message = _git("--git-dir", str(box.remote), "log", "-1", "--format=%B", "main")
        assert message.splitlines()[0] == f"Land {spec}", message
        trailers = _git(
            "--git-dir",
            str(box.remote),
            "log",
            "-1",
            "--format=%(trailers:only,unfold)",
            "main",
        ).splitlines()
        assert f"Built-By: {builder}" in trailers, message
        assert f"Reviewed-By: {reviewer}" in trailers, message
        branch_commit = [
            line.split()[1] for line in trailers if line.startswith("Branch-Commit:")
        ]
        assert len(branch_commit) == 1 and branch_commit[0].startswith(land_words[1]), (
            message,
            land_words,
        )
        assert (
            _git("--git-dir", str(box.remote), "show", "main:feature.txt")
            == f"the {spec} feature"
        )

        # The ledger: a take, a build call, a gate and a review in either order, then the landing.
        mine = [
            record for record in feature.records(box.name) if record["spec"] == spec
        ]
        kinds = [str(record["kind"]) for record in mine]
        takes = [
            i
            for i, r in enumerate(mine)
            if r["kind"] == "take" and r.get("claim") == claim
        ]
        builds = [
            i
            for i, r in enumerate(mine)
            if r["kind"] == "call" and r.get("role") == "build"
        ]
        assert len(takes) == 1, kinds
        assert builds and builds[0] > takes[0], kinds
        gate = kinds.index("gate", builds[0])
        review = kinds.index("review", builds[0])
        landed = [i for i, r in enumerate(mine) if r["kind"] == "landed"]
        assert len(landed) == 1 and max(gate, review) < landed[0], kinds
        assert mine[landed[0]]["claim"] == claim, mine[landed[0]]

        # No folder is left, and within five seconds no child of the loop runs.
        assert box.held() == []
        assert _until(lambda: not _ours(box.tmp)), [
            Path(f"/proc/{pid}/cmdline").read_bytes() for pid in _ours(box.tmp)
        ]

        # The module added to rudnik.ticks ran once a tick; the one that raised said so each time and stopped nothing.
        assert (
            counted.read_text(encoding="utf-8").splitlines() == [box.name] * box.ticks
        )

        # Spec 200: a stopped feature whose head is not on main stays stopped. The third is built, then stopped by hand.
        box.set_line({third: ["ready"]})
        assert _until(lambda: box.line(third) != ["ready"], box.tick), box.line(third)
        third_claim = _claim(box, third)
        built = feature.Feature(box.name, third)
        assert _until(lambda: "head" in built.status, box.tick), box.records(
            third, "call"
        )
        box.set_line({third: [BOX, "stopped", third_claim, "held", "by", "hand"]})
        assert _until(lambda: built.status.get("stopped") is not None, box.tick)
        third_line = box.line(third)
        assert third_line == [BOX, "stopped", third_claim, "held", "by", "hand"]

        # The second lands through the walk; its folder is copied while its landing push is held.
        box.set_line({second: ["ready"]})
        assert _until(lambda: box.line(second) != ["ready"], box.tick), box.line(second)
        second_claim = _claim(box, second)
        (box.control / "hold-push").touch()
        assert _until((box.control / "push-waiting").exists, box.tick), box.records(
            second, "call"
        )
        backup = box.tmp / "second-before-its-landing"
        _ = shutil.copytree(box.folder(second), backup, symlinks=True)
        (box.control / "hold-push").unlink()
        assert _until(lambda: not box.folder(second).exists()), box.held()
        second_landed = box.line(second)
        assert second_landed is not None and second_landed[0] == "landed", second_landed

        def landings() -> list[dict[str, object]]:
            return [
                r
                for r in box.records(second, "landed")
                if r.get("claim") == second_claim
            ]

        assert len(landings()) == 1 and len(box.records(second, "landed")) == 1

        # It is put back stopped, as when the order write after its landing failed: folder, status and a stopped line.
        _ = shutil.copytree(backup, box.folder(second), symlinks=True)
        box.set_line({second: [BOX, "stopped", second_claim, "cannot-land"]})
        back = feature.Feature(box.name, second)
        stops.stop(back, "cannot-land", "the order write after the landing failed")
        put_back = back.status.get("stopped")
        assert conf.is_table(put_back) and put_back.get("claim") == second_claim
        head = back.status.get("head")
        assert isinstance(head, str) and second_landed == ["landed", head[:12]]
        assert box.line(second) == [BOX, "stopped", second_claim, "cannot-land"]

        # Within a few ticks its line reads landed again, its one landed record stands and its folder goes.
        for _ in range(8):
            if box.line(second) == second_landed and not box.folder(second).exists():
                break
            _ = box.tick()
            assert box.line(third) == third_line and box.folder(third).exists()
            time.sleep(0.2)
        assert box.line(second) == second_landed, (box.ticks, box.line(second))
        assert _until(lambda: not box.folder(second).exists()), box.held()
        assert len(landings()) == 1 and len(box.records(second, "landed")) == 1
        assert box.line(third) == third_line and box.folder(third).exists()
        assert built.status.get("stopped") is not None

        # Spec 192: a day later the tidy ages out the logs, the ledger's old rows and the images no longer recorded.
        state = conf.state_dir() / box.name
        aged, fresh, big = (
            state / "old" / "work" / "step.log",
            state / "cut.log",
            state / "big.log",
        )
        aged.parent.mkdir(parents=True)
        for log in (aged, fresh, big):
            _ = log.write_text("a line\n", encoding="utf-8")
        then = time.time() - 15 * 86400
        os.utime(aged, (then, then))
        os.truncate(big, 51 * 1024 * 1024)
        ledger = state / feature.LEDGER
        before = ledger.read_text(encoding="utf-8").splitlines()

        def row(days: int, name: str) -> str:
            at = datetime.now(UTC) - timedelta(days=days)
            moment = at.isoformat(timespec="seconds").replace("+00:00", "Z")
            return json.dumps({**mine[landed[0]], "spec": name, "at": moment})

        old_row, new_row, not_json = row(91, "000-aged"), row(0, "000-fresh"), "{torn"
        with ledger.open("a", encoding="utf-8") as handle:
            _ = handle.write(f"{old_row}\n{new_row}\n{not_json}\n")
        recorded, stray = "rudnik:bbbbbbbbbbbb", "localhost/rudnik:aaaaaaaaaaaa"
        conf.write_found(
            {
                "machine": {"runtime": "podman"},
                "image": recorded,
                "image_from": "debian:stable-slim",
            }
        )
        asked = box.tmp / "podman-asked"
        asked.touch()
        _script(
            box.tmp / "runtime" / "podman",
            f'#!/bin/sh\necho "$*" >> {shlex.quote(str(asked))}\n'
            + f'if [ "$1" = images ]; then printf "%s\\n" {stray} {recorded}; fi\n',
        )
        box.env["PATH"] = os.pathsep.join([str(box.tmp / "runtime"), box.env["PATH"]])
        # The walk's own ticks tidied today; with their stamp gone the first tick tidies again, the second does not.
        (state / "tidy").unlink(missing_ok=True)
        said = [box.tick(), box.tick()]

        assert not aged.exists() and fresh.exists(), said
        assert big.exists() and big.stat().st_size == 0, said
        after = ledger.read_text(encoding="utf-8").splitlines()
        assert after[: len(before) + 2] == [*before, new_row, not_json], said
        assert old_row not in after, said
        calls = [
            line.split() for line in asked.read_text(encoding="utf-8").splitlines()
        ]
        assert [c[0] for c in calls if c[0] in ("images", "rmi")] == [
            "images",
            "rmi",
        ], calls
        named = [
            [a for a in c[1:] if not a.startswith("-")] for c in calls if c[0] == "rmi"
        ]
        assert named == [[stray]], calls
    finally:
        _end_ours(box.tmp)


def test_a_tidy_keeps_every_recorded_image_and_a_line_too_deep_to_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 192: a tag recorded with or without localhost/ stays, and a line too deep to read is kept while the tidy goes on."""
    _ = _home(tmp_path, monkeypatch)
    recorded, theirs, stray = (
        "localhost/rudnik:aaaaaaaaaaaa",
        "rudnik:cccccccccccc",
        "rudnik:bbbbbbbbbbbb",
    )
    conf.write_found(
        {
            "machine": {"runtime": "podman"},
            "image": recorded,
            "image_from": "debian:stable-slim",
            "images": {"other": {"from": "debian:testing", "tag": theirs}},
        }
    )
    asked = tmp_path / "podman-asked"
    _script(
        tmp_path / "runtime" / "podman",
        f'#!/bin/sh\necho "$*" >> {shlex.quote(str(asked))}\n'
        f'if [ "$1" = images ]; then printf "%s\\n" {recorded} localhost/{theirs} {stray}; fi\n',
    )
    monkeypatch.setenv(
        "PATH", os.pathsep.join([str(tmp_path / "runtime"), os.environ["PATH"]])
    )
    state = conf.state_dir() / "demo"
    state.mkdir()
    deep = "[" * 20000 + "]" * 20000
    aged = json.dumps({"spec": "000-aged", "at": "2000-01-01T00:00:00Z"})
    _ = (state / feature.LEDGER).write_text(f"{deep}\n{aged}\n", encoding="utf-8")

    tidy.tick("demo")

    assert (state / feature.LEDGER).read_text(encoding="utf-8") == f"{deep}\n"
    calls = asked.read_text(encoding="utf-8").splitlines()
    assert [c for c in calls if c.startswith("rmi")] == [f"rmi {stray}"], calls


def test_a_spec_waits_for_what_it_depends_on_for_a_file_it_shares_and_for_a_second_family(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    first = "001-the-first-says-so"
    second = "002-the-second-needs-the-first"
    third = "003-the-third-shares-a-file"
    fourth = "004-the-fourth-names-a-pid-not-its-own"
    fifth = "005-the-fifth-waits-for-a-second-family"
    sixth = "006-the-sixth-starts-again"
    seventh = "007-the-seventh-has-two-starts"
    eighth = "008-the-eighth-is-held"
    ninth = "009-the-ninth-meets-a-hold-that-raises"
    tenth = "010-the-tenth-starts-at-a-tag-on-a-blob"
    eleventh = "011-the-eleventh-is-next"
    twelfth = "012-the-twelfth-starts-at-a-ref"
    later = (seventh, eighth, ninth, tenth, eleventh, twelfth)
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "true"\n',
        f"specs/{first}.md": _spec("The first says so", ["first.txt"]),
        f"specs/{second}.md": _spec(
            "The second needs the first", ["second.txt"], (first,)
        ),
        f"specs/{third}.md": _spec(
            "The third shares a file", ["third.txt", "first.txt"]
        ),
        f"specs/{fourth}.md": _spec("The fourth names a pid", ["fourth.txt"]),
        f"specs/{fifth}.md": _spec("The fifth waits", ["fifth.txt"]),
        f"specs/{sixth}.md": _spec("The sixth starts again", ["sixth.txt"]),
        **{f"specs/{spec}.md": _spec(spec, [f"{spec}.txt"]) for spec in later},
        order.ORDER: (
            f"next 13\n{first} ready\n{second} ready\n{third} ready\n{fourth} withdrawn\n{fifth} withdrawn\n"
            f"{sixth} withdrawn\n" + "".join(f"{spec} withdrawn\n" for spec in later)
        ),
    }
    box = _Box(tmp_path, files, capsys, monkeypatch)
    try:
        for spec in (second, third, fourth, sixth):
            (box.control / f"{spec}.sleep").touch()

        # Slots 2, three ready: one tick takes the first alone.
        _ = box.tick()
        first_claim = _claim(box, first)
        assert box.line(second) == ["ready"] and box.line(third) == ["ready"]
        assert box.held() == [first]
        assert len(_takes(box, first, first_claim)) == 1

        # Until the first lands, neither other is taken; its landing push is held while its folder is copied.
        (box.control / "hold-push").touch()
        backup = box.tmp / "first-before-its-landing"

        def alone() -> None:
            _ = box.tick()
            assert box.line(second) == ["ready"] and box.line(third) == ["ready"], (
                box.ticks
            )
            assert box.held() == [first]

        assert _until((box.control / "push-waiting").exists, alone), box.records(
            first, "call"
        )
        _ = shutil.copytree(box.folder(first), backup, symlinks=True)
        (box.control / "hold-push").unlink()
        assert _until(lambda: not box.folder(first).exists()), box.held()
        landed_words = box.line(first)
        assert landed_words is not None and landed_words[0] == "landed", landed_words
        [landed] = box.records(first, "landed")
        assert landed["claim"] == first_claim
        assert landed["authors"] == ["anthropic"] and landed["reviewer"] == "openai", (
            landed
        )

        # After the first lands, the next tick takes both others.
        _ = box.tick()
        _, third_claim = _claim(box, second), _claim(box, third)
        assert box.held() == [second, third]

        # The first, as a landing child killed after its push and before its record would leave it.
        _ = shutil.copytree(backup, box.folder(first), symlinks=True)
        box.cut(first, "landed")
        assert box.line(first) == landed_words

        def retick() -> None:
            _ = box.tick()
            assert box.folder(first).exists() or box.records(first, "landed"), box.ticks

        assert _until(lambda: not box.folder(first).exists(), retick), box.held()
        [again] = [
            r for r in box.records(first, "landed") if r.get("claim") == first_claim
        ]
        assert len(box.records(first, "landed")) == 1
        for field in ("commit", "claim", "rounds", "authors", "reviewer"):
            assert again[field] == landed[field], (field, again, landed)

        # A line withdrawn on the remote while its claude sleeps: gone after the next tick, its claude with it,
        # and the tick wrote nothing to the order.
        assert _until(lambda: box.sleeping(second) is not None, box.tick), box.held()
        sleeper = box.sleeping(second)
        assert sleeper is not None
        box.set_line({second: ["withdrawn"]})
        before = box.main()
        _ = box.tick()
        assert not box.folder(second).exists()
        assert not _alive(sleeper)
        assert _ours(box.tmp, within=box.folder(second)) == []
        assert box.main() == before

        # So is one whose line carries another claim under this box's own name.
        assert _until(lambda: box.sleeping(third) is not None, box.tick), box.held()
        sleeper = box.sleeping(third)
        assert sleeper is not None and third_claim != ANOTHER_CLAIM
        box.set_line({third: [BOX, "building", ANOTHER_CLAIM]})
        before = box.main()
        _ = box.tick()
        assert not box.folder(third).exists()
        assert not _alive(sleeper)
        assert _ours(box.tmp, within=box.folder(third)) == []
        assert box.main() == before
        assert box.line(third) == [BOX, "building", ANOTHER_CLAIM]

        # A status that names this test's own pid with another start time is a child that ended: no signal comes here.
        box.set_line({fourth: ["ready"]})
        _ = box.tick()
        fourth_claim = _claim(box, fourth)
        assert _until(lambda: box.sleeping(fourth) is not None, box.tick), box.held()
        f = feature.Feature(box.name, fourth)
        with f.hold() as status:
            marks = _child_marks(status)
            assert marks, (
                f"the status records no live child's pid with its `ps -o lstart=` start: {status}"
            )
            children: set[int] = set()
            for path in marks:
                place = _at(status, path)
                assert place is not None
                table, key = place
                children.add(int(str(table[key])))
                table[key] = (
                    os.getpid() if isinstance(table[key], int) else str(os.getpid())
                )
        signalled: list[int] = []
        kept = {
            sig: signal.signal(sig, lambda number, _frame: signalled.append(number))
            for sig in CATCHABLE
        }
        try:
            _ = box.tick()
            status = f.status
            text = json.dumps(status) + " ".join(box.line(fourth) or [])
            places = [_at(status, path) for path in marks]
            names_me = any(
                place and str(place[0][place[1]]) == str(os.getpid())
                for place in places
            )
            assert "the step died" in text or not names_me, (status, box.line(fourth))
            assert signalled == []

            # Its real child ended by the test, and its line withdrawn: gone, and still no signal here.
            for child in children:
                try:
                    os.killpg(child, signal.SIGKILL)
                except OSError:
                    pass
            # Spec 027: a child that died costs a round and the same tick starts the next build, whose short-lived
            # processes may end between the listing and the kill.
            for pid in _ours(box.tmp, within=f.folder):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
            box.set_line({fourth: ["withdrawn"]})
            _ = box.tick()
            assert not f.folder.exists()
            assert signalled == []
        finally:
            for sig, handler in kept.items():
                _ = signal.signal(sig, handler)
        assert fourth_claim

        # A start record with no pid, `{"starting": n}`, no live step process and no answer (spec 60-026): the loop
        # died before Popen, or the child died before its pid was written. Its sleeping claude is ended first.
        box.set_line({sixth: ["ready"]})
        _ = box.tick()
        sixth_claim = _claim(box, sixth)
        f = feature.Feature(box.name, sixth)
        assert _until(lambda: box.sleeping(sixth) is not None, box.tick), box.held()

        def pidless(n: int, answer: str | None) -> None:
            child = f.status.get("child")
            if conf.is_table(child) and isinstance(child.get("pid"), int):
                try:
                    os.killpg(int(str(child["pid"])), signal.SIGKILL)
                except OSError:
                    pass
            for pid in _ours(box.tmp, within=f.folder):
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
            assert _until(lambda: not _ours(box.tmp, within=f.folder)), _ours(
                box.tmp, within=f.folder
            )
            (box.control / f"{sixth}.pid").unlink(missing_ok=True)
            (f.work / "step.result").unlink(missing_ok=True)
            if answer is not None:
                _ = (f.work / "step.result").write_text(answer + "\n", "utf-8")
            with f.hold() as held:
                held["child"] = {"starting": n}

        # n = 1: the step is not judged; the next tick starts the same step's child again and records its pid.
        before = f.status.get("child")
        assert conf.is_table(before) and isinstance(before.get("pid"), int), before
        pidless(1, None)
        _ = box.tick()
        status = f.status
        assert status.get("stopped") is None, status
        assert status.get("step") == "building", status
        assert box.line(sixth) == [BOX, "building", sixth_claim], box.line(sixth)
        again = status.get("child")
        assert conf.is_table(again), status
        new_pid = again.get("pid")
        assert isinstance(new_pid, int) and new_pid != before.get("pid"), status
        assert _alive(new_pid), status
        command = Path(f"/proc/{new_pid}/cmdline").read_bytes().split(b"\0")
        assert b"step" in command and sixth.encode() in command, command
        assert _until(lambda: box.sleeping(sixth) is not None), status

        # A pidless record whose answer is on disk is a finished child: its answer moves the feature, at any n.
        pidless(2, "built the sixth")
        _ = box.tick()
        status = f.status
        assert status.get("stopped") is None, status
        assert status.get("step") == "gated", status
        assert box.line(sixth) == [BOX, "building", sixth_claim], box.line(sixth)
        moved = status.get("child")
        assert conf.is_table(moved) and isinstance(moved.get("pid"), int), status

        # n = 2 with no answer: a step that keeps dying before its pid is known stops, as an ended child does.
        pidless(2, None)
        _ = box.tick()
        status = f.status
        stop = status.get("stopped")
        # Spec 027 holds a stop as a table: its code, at gated `no-verdict`, and its why.
        assert conf.is_table(stop), status
        assert stop.get("why") == "failed the step died", status
        assert stop.get("code") == "no-verdict", status
        assert box.line(sixth) == [
            BOX,
            "stopped",
            sixth_claim,
            *["failed", "the", "step", "died"],
        ], box.line(sixth)
        assert _ours(box.tmp, within=f.folder) == []

        # Withdrawn, the stopped feature goes.
        box.set_line({sixth: ["withdrawn"]})
        _ = box.tick()
        assert not f.folder.exists(), box.held()

        # With the codex seat gone, a tick takes nothing and calls no model; the line stays ready.
        box.set_line({fifth: ["ready"]})
        off = box.tmp / "codex.off"
        _ = box.codex.rename(off)
        calls = box.model_calls()
        _ = box.tick()
        assert box.line(fifth) == ["ready"]
        assert box.held() == []
        assert box.records(fifth, "take") == []
        assert box.model_calls() == calls

        # Back, it is taken; its take record cut after the push: the next tick writes exactly one, and it is built.
        _ = off.rename(box.codex)
        _ = box.tick()
        fifth_claim = _claim(box, fifth)
        assert len(_takes(box, fifth, fifth_claim)) == 1
        box.cut(fifth, "take")
        f = feature.Feature(box.name, fifth)

        def once() -> None:
            _ = box.tick()
            assert len(_takes(box, fifth, fifth_claim)) == 1, box.ticks

        assert _until(lambda: f.status.get("step") != "building", once), f.status
        assert len(box.records(fifth, "take")) == 1
        assert f"claude {fifth}" in box.model_calls()
        assert isinstance(f.status.get("head"), str)
        assert any(
            r.get("role") == "build" and r.get("state") == "ok"
            for r in box.records(fifth, "call")
        ), box.records(fifth, "call")

        # Spec 97: plug-in holds and starts, two packages found on the ticks' path as installed ones are. Each
        # answers from the plan file, so the test sets their answers before a tick.
        for spec in (eleventh, twelfth):
            (box.control / f"{spec}.sleep").touch()
        plan = box.tmp / "plug-in-plan.json"
        site = box.tmp / "site"
        site.mkdir()
        for package, module, kinds in (
            (PLUG_A, "rudnik_plug_a", ("hold", "start")),
            (PLUG_B, "rudnik_plug_b", ("start",)),
        ):
            text = PLUG_MODULE.format(plan=str(plan), package=package, broke=PLUG_BROKE)
            groups = {f"rudnik.{kind}s": [f"{kind}s = {module}"] for kind in kinds}
            assert kit.package(site, package, text, groups) == module
        box.env["PYTHONPATH"] = os.pathsep.join([str(site), box.env["PYTHONPATH"]])

        def answers(table: dict[str, dict[str, str]]) -> None:
            _ = plan.write_text(json.dumps(table), encoding="utf-8")

        def said(err: str) -> list[str]:
            return [line for line in err.splitlines() if line.startswith("rudnik: ")]

        # A ref with one commit on top of main, and a tag on a blob, both pushed to the remote.
        pusher = kit.clone(box.remote, box.tmp / "clones" / "pusher", dict(os.environ))
        _ = (pusher / "on-the-start.txt").write_text("the start\n", encoding="utf-8")
        _ = _git("-C", str(pusher), "add", "on-the-start.txt")
        _ = _git(
            "-C",
            str(pusher),
            *("-c", "user.name=Kit", "-c", "user.email=kit@example.invalid"),
            *("commit", "-q", "-m", "the start of the twelfth"),
        )
        start_sha = _git("-C", str(pusher), "rev-parse", "HEAD")
        assert _git("-C", str(pusher), "rev-parse", "HEAD~1") == box.main()
        blob = _git("-C", str(pusher), "hash-object", "-w", "on-the-start.txt")
        _ = _git("-C", str(pusher), "tag", BLOB_TAG, blob)
        _ = _git(
            "-C",
            str(pusher),
            *("push", "-q", "origin", f"HEAD:{START_REF}", f"refs/tags/{BLOB_TAG}"),
        )

        # The fifth withdrawn, both slots are free: the held spec stays ready and writes nothing, and the one a
        # start names is taken, its branch starting at the ref's commit, not at main.
        answers(
            {"hold": {eighth: "no gpu here"}, "start-" + PLUG_A: {twelfth: START_REF}}
        )
        box.set_line({fifth: ["withdrawn"], eighth: ["ready"], twelfth: ["ready"]})
        err = box.tick()
        assert box.line(eighth) == ["ready"], (box.line(eighth), err)
        _ = _claim(box, twelfth)
        assert box.held() == [twelfth], (box.held(), err)
        assert box.records(eighth, "take") == []
        assert feature.Feature(box.name, twelfth).status["base"] == start_sha, err
        assert said(err) == [], err

        # One slot free. Two packages answer a start for the first ready spec, a hold raises for the next, a start
        # names a tag on a blob for the one after: each is passed over with one line on stderr, the held one with
        # none, and the same tick takes the next ready spec, from main.
        answers(
            {
                "hold": {eighth: "no gpu here", ninth: "raise"},
                "start-" + PLUG_A: {seventh: START_REF, tenth: f"refs/tags/{BLOB_TAG}"},
                "start-" + PLUG_B: {seventh: START_REF},
            }
        )
        box.set_line({spec: ["ready"] for spec in (seventh, ninth, tenth, eleventh)})
        before = box.main()
        err = box.tick()
        for spec in (seventh, eighth, ninth, tenth):
            assert box.line(spec) == ["ready"], (spec, box.line(spec), err)
            assert box.records(spec, "take") == [], spec
        _ = _claim(box, eleventh)
        assert box.held() == [eleventh, twelfth], (box.held(), err)
        assert feature.Feature(box.name, eleventh).status["base"] == before, err
        lines = said(err)
        assert len(lines) == 3, err
        assert (
            f"rudnik: {box.name}: hold {PLUG_A} holds: {PLUG_BROKE} {ninth}" in lines
        ), err
        assert (
            len([line for line in lines if PLUG_A in line and PLUG_B in line]) == 1
        ), err
    finally:
        _end_ours(box.tmp)
