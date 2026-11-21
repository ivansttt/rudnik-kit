"""The night plug-in checks main once a day (spec 95): its tick walked by two homes of the test kit on one bare remote, in this
process, installed from plugins/night as `uv tool install --with` would.

The plug-in reads the time in one place, `rudnik_night.now()` (epoch seconds; the box's local date and time of day are
`time.localtime` of it), and the test sets that clock, with the process's zone UTC. The tick starts its child through one
function, `rudnik_night.start(argv)`, which the test replaces with one that notes the argv and returns at once. The walk then
runs the noted `night run <project> <date> <sha>` through the `night` verb in this process, as that box, where `gate.check`
(spec 93), called as `rudnik.gate.check`, is a stand-in: each call is noted and answers the test's next line, or, with none
queued, the test's judge of the commit as the real check would see it in the repository it is given.

A red night sends back the landing that made it red (spec 96): the remote's post-receive hook notes every push, so the walk
sees which refs arrived together and that a night that sends nothing back never touches main."""

import calendar
import contextlib
import importlib
import json
import os
import shlex
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from importlib.metadata import entry_points
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import gate

NIGHT = "refs/rudnik/night/"
GREEN_REF = NIGHT + "green"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
# Not the default 03:00: the plug-in reads `[night] at` from .rudnik.toml at origin/main.
SETTINGS = 'check = "just check"\n\n[night]\nat = "00:30"\n'
RED = "red tests/test_x.py::test_y failed"
CANNOT = "cannot setup failed: the network went away"
HOMES = ("HOME", "RUDNIK_CONFIG", "RUDNIK_STATE")
ORDER = "specs/ORDER.md"
# The breaking file: the stand-in's judge is red on a tree that holds it, green on one that does not.
BREAKS = "breaks.txt"
# The order as the specs' first landing writes it; a withdrawn line between two specs' lines keeps a revert of one from
# touching the lines another landing changed.
ORDER_TEXT = """001-base ready
005-later ready
002-one ready
010-gap withdrawn
003-two ready
011-gap withdrawn
004-three ready
012-gap withdrawn
007-four ready
013-gap withdrawn
008-five ready
006-last ready
next 14
"""
SPEC_TWO = "# Two\n\n## What\nThe middle landing; it breaks the check.\n"


def _at(day: int, hour: int, minute: int) -> float:
    """Epoch seconds of day (day 1 is 2 November 2026) at hour:minute, UTC."""
    return float(calendar.timegm((2026, 11, 1 + day, hour, minute, 0, 0, 0, 0)))


def _date(day: int) -> str:
    return f"2026-11-{1 + day:02d}"


def _git(where: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(where), *args], check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


@contextlib.contextmanager
def _utc() -> Iterator[None]:
    """The process's local zone is UTC while the walk runs."""
    before = os.environ.get("TZ")
    os.environ["TZ"] = "UTC"
    time.tzset()
    try:
        yield
    finally:
        if before is None:
            del os.environ["TZ"]
        else:
            os.environ["TZ"] = before
        time.tzset()


def _breaks(repo: Path, commit: str) -> str:
    """The judge of the check: red when commit's tree holds the breaking file, green when not, cannot when repo lacks it."""
    done = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", "--name-only", commit, "--", BREAKS],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        return f"cannot {commit} is not in {repo}"
    return RED if done.stdout.strip() else "green"


def _subject(repo: Path, commit: str) -> str:
    """commit's subject in repo, '' when repo lacks it."""
    done = subprocess.run(
        ["git", "-C", str(repo), "log", "-1", "--format=%s", commit],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip() if done.returncode == 0 else ""


class _Checks:
    """The stand-in for gate.check: every call noted as (commit, base, folder), each answered by the next answer, or with
    none queued by the judge, given the repository and commit the check was asked for."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Path]] = []
        self.answers: list[str] = []
        self.judge: Callable[[Path, str], str] | None = None

    def __call__(
        self,
        project_name: str,
        repo: Path,
        commit: str,
        base: str,
        folder: Path,
        only: object = (),
    ) -> str:
        self.calls.append((commit, base, Path(folder)))
        if self.answers:
            return self.answers.pop(0)
        if self.judge is not None:
            return self.judge(Path(repo), commit)
        return "cannot the test expected no check here"

    def took(self, *answers: str) -> list[tuple[str, str, Path]]:
        """The calls made since the last took, the answers left dropped; then answers queued."""
        made, self.calls = self.calls, []
        self.answers[:] = answers
        return made


class _Box:
    """One home: its own HOME, config and state under tmp/<name>, the project cloned into its state folder."""

    def __init__(self, tmp: Path, name: str, remote: Path, project: str) -> None:
        self.env: dict[str, str] = kit.home(tmp / name)
        self.state: Path = Path(self.env["RUDNIK_STATE"])
        _ = kit.clone(remote, self.state / project / "main", self.env)


class _Walk:
    def __init__(
        self, tmp: Path, monkeypatch: pytest.MonkeyPatch, module: object
    ) -> None:
        self.remote: Path = kit.remote(
            tmp, {".rudnik.toml": SETTINGS, "README.md": "a night\n"}
        )
        self.project: str = self.remote.name.removesuffix(".git")
        self.log: Path = tmp / "pushes.log"
        hook = self.remote / "hooks" / "post-receive"
        _ = hook.write_text(
            f"#!/bin/sh\n{{ cat; echo; }} >> {shlex.quote(str(self.log))}\n",
            encoding="utf-8",
        )
        hook.chmod(0o755)
        self.work: Path = kit.clone(self.remote, tmp / "work", kit.home(tmp))
        self.a: _Box = _Box(tmp, "a", self.remote, self.project)
        self.b: _Box = _Box(tmp, "b", self.remote, self.project)
        self.clock: list[float] = [0.0]
        self.started: list[list[str]] = []
        self.monkeypatch: pytest.MonkeyPatch = monkeypatch
        monkeypatch.setattr(module, "now", lambda: self.clock[0])
        monkeypatch.setattr(
            module, "start", lambda argv: self.started.append([str(w) for w in argv])
        )
        ticks = [e for e in entry_points(group="rudnik.ticks") if e.name == "night"]
        verbs = [e for e in entry_points(group="rudnik.verbs") if e.name == "night"]
        assert [(e.dist and e.dist.name) for e in ticks + verbs] == ["rudnik-night"] * 2
        self.ticker: Callable[[str], None] = ticks[0].load().tick
        self.verb: Callable[[list[str]], int] = verbs[0].load().main

    def on(self, box: _Box, when: float) -> None:
        for name in HOMES:
            self.monkeypatch.setenv(name, box.env[name])
        self.clock[0] = when

    def tick(self, box: _Box, when: float) -> list[list[str]]:
        """box's tick at when; the argvs it started."""
        self.on(box, when)
        self.ticker(self.project)
        made, self.started = self.started, []
        return made

    def child(self, argv: list[str], day: int) -> list[str]:
        """The started argv's words from `night`: `night run <project> <date> <sha of the day's record as pushed>`."""
        words = argv[len(argv) - 1 - argv[::-1].index("night") :]
        assert words == [
            "night",
            "run",
            self.project,
            _date(day),
            self.refs()[NIGHT + _date(day)],
        ], argv
        return words[1:]

    def run(self, box: _Box, when: float, words: list[str]) -> None:
        """The child's `rudnik night run ...`, through the verb in this process, as box at when."""
        self.on(box, when)
        _ = self.verb(words)

    def listed(self, box: _Box, capsys: pytest.CaptureFixture[str]) -> list[str]:
        """`rudnik night` with no words, as box."""
        self.on(box, self.clock[0])
        _ = capsys.readouterr()
        assert self.verb([]) == 0
        return capsys.readouterr().out.splitlines()

    def refs(self) -> dict[str, str]:
        listed = _git(
            self.remote, "for-each-ref", "--format=%(refname) %(objectname)", NIGHT
        )
        return dict(line.split(" ", 1) for line in listed.splitlines())

    def record(self, day: int) -> dict[str, object]:
        """The day's record on the remote: a commit of the empty tree with no parent, one JSON message."""
        shown = _git(self.remote, "cat-file", "-p", NIGHT + _date(day))
        head, _, message = shown.partition("\n\n")
        assert head.splitlines()[0] == f"tree {EMPTY_TREE}", shown
        assert "\nparent " not in head, shown
        return json.loads(message)

    def main(self) -> str:
        return _git(self.remote, "rev-parse", "main")

    def land(self, n: int) -> str:
        """A new commit on the remote's main; its sha."""
        _ = (self.work / f"change-{n}.txt").write_text(f"{n}\n", encoding="utf-8")
        _ = _git(self.work, "add", "-A")
        _ = _git(self.work, "commit", "-q", "-m", f"change {n}")
        _ = _git(self.work, "push", "-q", "origin", "HEAD:main")
        return self.main()

    def _write(self, files: dict[str, str]) -> None:
        """The work clone at the remote's main as it is now, files written over it and added."""
        _ = _git(self.work, "fetch", "-q", "origin")
        _ = _git(self.work, "reset", "-q", "--hard", "origin/main")
        for name, text in files.items():
            (self.work / name).parent.mkdir(parents=True, exist_ok=True)
            _ = (self.work / name).write_text(text, encoding="utf-8")
        _ = _git(self.work, "add", "-A")

    def fix(self, message: str, gone: str) -> str:
        """A commit on the remote's main as it is now that removes the file gone; the new main."""
        self._write({})
        _ = _git(self.work, "rm", "-q", gone)
        _ = _git(self.work, "commit", "-q", "-m", message)
        _ = _git(self.work, "push", "-q", "origin", "HEAD:main")
        return self.main()

    def landing(self, spec: str, files: dict[str, str]) -> str:
        """The core's landing of spec on the remote's main: its branch commit of files merged as `Land <spec>`, the
        merge's order line `<spec> landed <branch commit 12>` and its trailer `Branch-Commit: <branch commit>`; its sha."""
        self._write(files)
        _ = _git(self.work, "commit", "-q", "-m", f"{spec}: built")
        head = _git(self.work, "rev-parse", "HEAD")
        _ = _git(self.work, "reset", "-q", "--hard", "HEAD~1")
        _ = _git(self.work, "merge", "-q", "--no-ff", "--no-commit", head)
        order = self.work / ORDER
        lines = order.read_text(encoding="utf-8").split("\n")
        assert lines.count(f"{spec} ready") == 1, lines
        lines[lines.index(f"{spec} ready")] = f"{spec} landed {head[:12]}"
        _ = order.write_text("\n".join(lines), encoding="utf-8")
        _ = _git(self.work, "add", "-A")
        message = f"Land {spec}\n\nBranch-Commit: {head}\n"
        _ = _git(self.work, "commit", "-q", "-m", message)
        _ = _git(self.work, "push", "-q", "origin", "HEAD:main")
        return self.main()

    def pushes(self) -> list[dict[str, tuple[str, str]]]:
        """Every push the remote took, oldest first: each ref it moved, to (old, new)."""
        if not self.log.exists():
            return []
        blocks = self.log.read_text(encoding="utf-8").split("\n\n")
        found: list[dict[str, tuple[str, str]]] = []
        for block in blocks:
            moved = [line.split(" ") for line in block.splitlines() if line]
            if moved:
                found.append({ref: (old, new) for old, new, ref in moved})
        return found

    def show(self, commit: str, path: str) -> str:
        return _git(self.remote, "show", f"{commit}:{path}")


def test_one_box_checks_main_once_a_night_and_a_flaky_red_blames_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = kit.home(tmp_path)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")) and name not in env:
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    site = tmp_path / "site"
    site.mkdir()
    module = importlib.import_module(kit.plugin("night", site, monkeypatch))
    checks = _Checks()
    monkeypatch.setattr(gate, "check", checks)

    with _utc():
        walk = _Walk(tmp_path, monkeypatch, module)
        a, b = walk.a, walk.b
        main1 = walk.main()

        # Before `at` (00:30 by the project's settings) neither box starts anything.
        assert walk.tick(a, _at(1, 0, 15)) == [] and walk.tick(b, _at(1, 0, 20)) == []
        assert walk.refs() == {}

        # After it both tick: one record is pushed and one child started; no check has run when the tick returns, and
        # `rudnik night` says the night is running.
        started = walk.tick(a, _at(1, 0, 45))
        assert walk.tick(b, _at(1, 0, 46)) == [] and len(started) == 1
        assert list(walk.refs()) == [NIGHT + _date(1)]
        running = walk.record(1)
        assert (running.get("main"), running.get("started")) == (main1, _at(1, 0, 45))
        assert "box" in running and "verdict" not in running, running
        assert checks.took("green") == []
        assert walk.listed(b, capsys) == [
            f"{walk.project} {_date(1)} running {main1[:12]}"
        ]

        # The child runs the check in a's night folder on main with base main: the record ends green and the green ref
        # names its main.
        walk.run(a, _at(1, 0, 46), walk.child(started[0], 1))
        night_a = (a.state / walk.project / "night").resolve()
        assert [(c, base, f.resolve()) for c, base, f in checks.took()] == [
            (main1, main1, night_a)
        ]
        first = walk.record(1)
        assert {k: first.get(k) for k in ("main", "started", "verdict", "line")} == {
            "main": main1,
            "started": _at(1, 0, 45),
            "verdict": "green",
            "line": "green",
        }, first
        assert isinstance(first.get("seconds"), int | float), first
        assert set(walk.refs()) == {NIGHT + _date(1), GREEN_REF}
        assert walk.refs()[GREEN_REF] == main1

        # A second tick on the same main starts nothing, that night or the next.
        assert walk.tick(a, _at(1, 1, 30)) == [] and walk.tick(b, _at(2, 0, 45)) == []
        assert set(walk.refs()) == {NIGHT + _date(1), GREEN_REF}

        # A check that fails once and then passes on the same main is flaky: the green ref stays, main is not touched.
        main2 = walk.land(2)
        (started,) = walk.tick(b, _at(3, 0, 45))
        checks.took(RED, "green")
        walk.run(b, _at(3, 0, 46), walk.child(started, 3))
        assert [c[:2] for c in checks.took()] == [(main2, main2), (main2, main2)]
        assert walk.record(3)["verdict"] == "flaky" and walk.record(3)["main"] == main2
        assert walk.refs()[GREEN_REF] == main1 and walk.main() == main2

        # A day that ended `cannot` is started again at the next tick, by either box, and its record replaced.
        main3 = walk.land(3)
        (started,) = walk.tick(a, _at(4, 0, 45))
        checks.took(CANNOT)
        walk.run(a, _at(4, 0, 46), walk.child(started, 4))
        assert walk.record(4)["verdict"] == "cannot"
        (started,) = walk.tick(b, _at(4, 0, 50))
        assert [c[:2] for c in checks.took("green")] == [(main3, main3)]
        walk.run(b, _at(4, 0, 51), walk.child(started, 4))
        assert [c[:2] for c in checks.took()] == [(main3, main3)]
        again = walk.record(4)
        assert (again["verdict"], again["main"], again["started"]) == (
            "green",
            main3,
            _at(4, 0, 50),
        ), again
        assert walk.refs()[GREEN_REF] == main3

        # While a's record of yesterday has no verdict and is an hour old, b, its clock on the next day past `at`, starts
        # nothing.
        main4 = walk.land(4)
        (started,) = walk.tick(a, _at(5, 23, 45))
        assert walk.tick(b, _at(6, 0, 45)) == []
        assert NIGHT + _date(6) not in walk.refs() and "verdict" not in walk.record(5)
        checks.took("green")
        walk.run(a, _at(6, 0, 50), walk.child(started, 5))
        assert [c[:2] for c in checks.took()] == [(main4, main4)]
        assert walk.record(5)["verdict"] == "green" and walk.refs()[GREEN_REF] == main4

        # A record with no verdict started four hours ago is taken over; its first runner's green verdict push is refused
        # and leaves the green ref where it was.
        main5 = walk.land(5)
        (first_runner,) = walk.tick(a, _at(7, 0, 45))
        first_words = walk.child(first_runner, 7)
        (taker,) = walk.tick(b, _at(7, 4, 45))
        assert walk.record(7)["started"] == _at(7, 4, 45)
        checks.took(RED, RED)
        walk.run(b, _at(7, 4, 46), walk.child(taker, 7))
        assert [c[:2] for c in checks.took("green")] == [(main5, main5)] * 2
        walk.run(a, _at(7, 4, 50), first_words)
        assert {c[:2] for c in checks.took()} <= {(main5, main5)}
        taken = walk.record(7)
        assert (taken["verdict"], taken["main"], taken["started"]) == (
            "red",
            main5,
            _at(7, 4, 45),
        ), taken
        assert walk.refs()[GREEN_REF] == main4 and walk.main() == main5

        # `rudnik night`: the newest record of the project, one line.
        assert walk.listed(a, capsys) == [f"{walk.project} {_date(7)} red {main5[:12]}"]

        # With no green night nothing is blamed: the record says so, nothing is checked after spec 95's two runs on the red
        # main, though a landing lies below it, and main is not touched.
        _ = _git(walk.remote, "update-ref", "-d", GREEN_REF)
        specs = {f"specs/{n}.md": f"# {n}\n" for n in ("002-one", "004-three")}
        specs.update({f"specs/{n}.md": f"# {n}\n" for n in ("007-four", "008-five")})
        specs.update({ORDER: ORDER_TEXT, "specs/003-two.md": SPEC_TWO})
        base = walk.landing("001-base", specs)
        (started,) = walk.tick(a, _at(8, 0, 45))
        _ = checks.took(RED, RED)
        walk.run(a, _at(8, 0, 46), walk.child(started, 8))
        assert [c[0] for c in checks.took()] == [base, base]
        alone = walk.record(8)
        assert (alone["verdict"], alone["main"], alone.get("blame")) == (
            "red",
            base,
            "no green night",
        ), alone
        assert "reverted" not in alone and walk.main() == base
        assert GREEN_REF not in walk.refs()

        # From here the check is red on a tree that holds the breaking file. A green night, then three landings of which
        # the middle one breaks the check, then a red night.
        checks.judge = _breaks
        main6 = walk.land(6)
        (started,) = walk.tick(b, _at(9, 0, 45))
        walk.run(b, _at(9, 0, 46), walk.child(started, 9))
        assert [c[0] for c in checks.took()] == [main6]
        assert walk.record(9)["verdict"] == "green" and walk.refs()[GREEN_REF] == main6
        one = walk.landing("002-one", {"one.txt": "one\n"})
        two = walk.landing("003-two", {BREAKS: "two breaks the check\n"})
        three = walk.landing("004-three", {"three.txt": "three\n"})
        two_head = _git(walk.remote, "rev-parse", f"{two}^2")
        order_red = walk.show(three, ORDER)
        mark = len(walk.pushes())
        (started,) = walk.tick(a, _at(10, 0, 45))
        walk.run(a, _at(10, 0, 50), walk.child(started, 10))

        # The red main is never checked again past spec 95's two runs and no sha twice: the newest landing is the red
        # main, its parent red, the middle landing's tree already checked, its parent green; then the revert, once.
        sent = walk.main()
        assert [c[0] for c in checks.took()] == [three, three, two, one, sent]
        assert _git(walk.remote, "rev-list", "--parents", "-n", "1", sent).split() == [
            sent,
            three,
        ]
        assert _subject(walk.remote, sent) == f"Night {_date(10)}: send back 003-two"
        assert two[:12] in _git(walk.remote, "log", "-1", "--format=%b", sent)
        # Its tree no longer holds the middle landing's change and keeps the others'.
        changed = _git(walk.remote, "diff", "--name-only", three, sent).splitlines()
        assert sorted(changed) == [BREAKS, "specs/003-two.md", ORDER], changed
        names = _git(walk.remote, "ls-tree", "-r", "--name-only", sent).splitlines()
        assert {"one.txt", "three.txt"} <= set(names) and BREAKS not in names
        # The order is the red main's with that spec's one line ready, just above the first ready line.
        lines = order_red.split("\n")
        assert lines[4] == f"003-two landed {two_head[:12]}", lines
        del lines[4]
        lines.insert(1, "003-two ready")
        assert walk.show(sent, ORDER) == "\n".join(lines)
        # The spec ends with the night's section: the gate's red line and the two shas.
        spec = walk.show(sent, "specs/003-two.md")
        assert spec.startswith(SPEC_TWO.rstrip("\n")), spec
        heads = [line for line in spec.splitlines() if line.startswith("## ")]
        assert heads[-1] == f"## Sent back by the night of {_date(10)}", spec
        section = spec[spec.rindex("\n## ") :]
        assert RED in section and two[:12] in section and one[:12] in section, spec
        # The record and the revert arrived in one push.
        night = walk.record(10)
        assert (night["verdict"], night["line"], night.get("reverted")) == (
            "red",
            RED,
            sent,
        ), night
        assert "blame" in night and isinstance(night.get("seconds"), int | float)
        to_main = [p for p in walk.pushes()[mark:] if "refs/heads/main" in p]
        assert to_main == [
            {
                "refs/heads/main": (three, sent),
                NIGHT + _date(10): (
                    to_main[0][NIGHT + _date(10)][0],
                    walk.refs()[NIGHT + _date(10)],
                ),
            }
        ], to_main
        assert walk.refs()[GREEN_REF] == main6

        # A revert whose check is `cannot` is never pushed: main stays red and the record says why.
        four = walk.landing("007-four", {BREAKS: "four breaks it again\n"})
        tonight = f"Night {_date(11)}: "
        checks.judge = lambda repo, commit: (
            CANNOT
            if _subject(repo, commit).startswith(tonight)
            else _breaks(repo, commit)
        )
        mark = len(walk.pushes())
        (started,) = walk.tick(b, _at(11, 0, 45))
        walk.run(b, _at(11, 0, 50), walk.child(started, 11))
        made = [c[0] for c in checks.took()]
        assert made[:3] == [four, four, sent] and len(made) == 4, made
        unverified = walk.record(11)
        assert (unverified["verdict"], unverified.get("blame")) == (
            "red",
            "revert cannot be checked",
        ), unverified
        assert "reverted" not in unverified and walk.main() == four
        assert [p for p in walk.pushes()[mark:] if "refs/heads/main" in p] == []

        # A red that a later landing fixed while the blame ran: main moved and is green, so nothing is sent back.
        five = walk.landing("008-five", {"five.txt": "five\n"})
        fixed: list[str] = []

        def forward(repo: Path, commit: str) -> str:
            if commit == sent and not fixed:
                fixed.append(walk.fix("the fix goes forward", BREAKS))
            return _breaks(repo, commit)

        checks.judge = forward
        mark = len(walk.pushes())
        (started,) = walk.tick(a, _at(12, 0, 45))
        walk.run(a, _at(12, 0, 50), walk.child(started, 12))
        assert [c[0] for c in checks.took()] == [five, five, four, sent, *fixed]
        forward_night = walk.record(12)
        assert (forward_night["verdict"], forward_night.get("blame")) == (
            "red",
            "fixed",
        ), forward_night
        assert "reverted" not in forward_night and walk.main() == fixed[0]
        assert [p for p in walk.pushes()[mark:] if "refs/heads/main" in p] == [
            {"refs/heads/main": (five, fixed[0])}
        ]
