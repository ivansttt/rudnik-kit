"""The gate spreads its units over idle boxes (spec 118): the workers plug-in's `rudnik.runners` entry point splits a project's
named units into parts, posts all but part 0 for idle boxes (spec 117's parts.py), checks part 0 itself, and joins the parts'
lines into one gate line. Walked with two homes on the kit's remote: home a is the asker, whose runner is loaded and called as
rudnik/gate.py calls it with a recording `check`; home b is an idle box whose tick takes a part and whose child answers it.
A far box's answer is otherwise pushed by hand, as another box's child leaves it on the remote.

The plug-in is installed by hand here, not with kit.plugin: its entry points name both rudnik_workers and rudnik_workers.spread,
and kit.package takes one module only."""

import io
import json
import os
import runpy
import shlex
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Sequence
from importlib.metadata import entry_points
from pathlib import Path
from types import ModuleType

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import children, cli, conf, feature, project

TICKS = "rudnik.ticks"
SPEC = "200-a-spread-spec"
NEEDS = "201-a-spec-that-needs-a-gpu"
CLAIM = "0a1b2c3d"
NEEDS_CLAIM = "4e5f6a7b"
UNITS = [f"tests/unit_{i}.py" for i in range(8)]
HERE_UNITS = tuple(UNITS[0::2])  # part 0: unit i goes to part i % 2
FAR_UNITS = tuple(UNITS[1::2])  # part 1, posted as <claim>-1
# The check a far box's child runs prints the units it was told to its log.
CHECK = 'echo "RUDNIK_ONLY=[${RUDNIK_ONLY-unset}]"; ! test -f fails.txt'
# A child's whole run (fetch, set-up, check, push) is seconds; the bound is far under the conftest's 60 for the whole walk.
WAIT_SECONDS = 40
RUDNIK = """#!/bin/sh
exec {python} -c 'import sys; from rudnik import cli; sys.exit(cli.main(sys.argv[1:]))' "$@"
"""


def _settings(parts: int, reach: bool = False) -> str:
    """The project's .rudnik.toml: the check, and the units named as a glob split into parts (and reach asked for)."""
    asked = "reach = true\n" if reach else ""
    return f'check = {json.dumps(CHECK)}\n\n[workers]\nunits = "tests/unit_*.py"\nparts = {parts}\n{asked}'


# Spec 283: Python a unit imports, itself or through another module, and what each unit imports; a fixture a unit names
# by its folder and file, and a module a unit loads by its name.
APP = {
    "tests/data/rows.json": "[]\n",
    "src/app/greet.py": "HELLO = 1\n",
    "tests/unit_3.py": 'from pathlib import Path\nROWS = Path(__file__).parent / "data" / "rows.json"\n',
    "tests/unit_4.py": 'import importlib\nGREET = importlib.import_module("app." + "greet")\n',
    "src/app/__init__.py": "",
    "src/app/core.py": "from . import util\n",
    "src/app/util.py": "X = 1\n",
    "src/app/other.py": "import os\n",
    "tests/helper.py": "import app.other\n",
    "tests/unit_0.py": "from app import core\n",
    "tests/unit_1.py": "import helper\n",
    "tests/unit_2.py": "from app.core import util\n",
}


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
LONG = 30.0  # a wait the case never reaches


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _install(site: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """plugins/workers as `uv tool install --with` installs it: a dist-info in site with its assembled entry points."""
    source = kit.PLUGINS / "workers"
    meta = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf-8"))
    groups = runpy.run_path(str(source / "hatch_build.py"))["entry_points"](source)
    info = site / "rudnik_workers-0.1.dist-info"
    info.mkdir(parents=True)
    _ = (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {meta['project']['name']}\nVersion: 0.1\n",
        encoding="utf-8",
    )
    text = "".join(
        f"[{group}]\n" + "".join(f"{k} = {v}\n" for k, v in entries.items()) + "\n"
        for group, entries in groups.items()
    )
    _ = (info / "entry_points.txt").write_text(text, encoding="utf-8")
    for loaded in [m for m in sys.modules if m.partition(".")[0] == "rudnik_workers"]:
        monkeypatch.delitem(sys.modules, loaded)
    monkeypatch.syspath_prepend(str(source))
    monkeypatch.syspath_prepend(str(site))
    return os.pathsep.join(
        filter(None, [str(site), str(source), str(ROOT), os.environ.get("PYTHONPATH")])
    )


class Walk:
    """The two homes, the remote, a hand clone of it and the runner, with what each case needs of them."""

    def __init__(
        self,
        tmp: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        self.tmp, self.monkeypatch = tmp, monkeypatch
        python_path = _install(tmp / "site", monkeypatch)
        files = {
            ".rudnik.toml": _settings(2),
            "specs/ORDER.md": f"{SPEC} ready\n{NEEDS} ready\n",
            f"specs/{SPEC}.md": "# A spread spec\n\n## What\nSpread it.\n",
            f"specs/{NEEDS}.md": "# A gpu spec\n\n## Needs\n- gpu\n\n## What\nOn a gpu.\n",
            "tests/helper.txt": "no unit\n",
        } | {unit: f"# {unit}\n" for unit in UNITS}
        self.remote = Path(kit.remote(tmp, files))
        self.name = self.remote.name.removesuffix(".git")
        self.homes: dict[str, dict[str, str]] = {}
        for which in ("a", "b"):
            env = kit.home(tmp / which) | {"PYTHONPATH": python_path}
            stand_in = Path(env["HOME"]).parent / "bin" / "rudnik"
            _ = stand_in.write_text(
                RUDNIK.format(python=shlex.quote(sys.executable)), encoding="utf-8"
            )
            stand_in.chmod(0o755)
            self.homes[which] = env
            self.use(which)
            conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
            _ = capsys.readouterr()
            code = cli.main(["add", str(self.remote), "--yes"])
            said = capsys.readouterr()
            assert code == 0, said.out + said.err
        self.env = self.homes["a"]
        self.hand = kit.clone(self.remote, tmp / "hand", self.env)
        self.main = self.hand_git("rev-parse", "origin/main")
        self.use("a")
        project.fetch(self.name)
        for spec, claim in ((SPEC, CLAIM), (NEEDS, NEEDS_CLAIM)):
            _ = feature.start(self.name, spec, self.main, claim)

    def use(self, which: str) -> None:
        for key, value in self.homes[which].items():
            self.monkeypatch.setenv(key, value)

    def hand_git(self, *args: str) -> str:
        return _git(self.env, "-C", str(self.hand), *args)

    def bare(self, *args: str) -> str:
        return _git(self.env, "--git-dir", str(self.remote), *args)

    def refs(self) -> dict[str, str]:
        """Every part, taken and done ref on the remote, as `<kind>/<x>` to oid."""
        listed = self.bare(
            "for-each-ref", "--format=%(objectname) %(refname)", "refs/rudnik/"
        )
        found: dict[str, str] = {}
        for line in listed.splitlines():
            oid, _, ref = line.partition(" ")
            kind, _, x = ref.removeprefix("refs/rudnik/").partition("/")
            if kind in ("part", "taken", "done"):
                found[f"{kind}/{x}"] = oid
        return found

    def push_said(self, ref: str, said: dict[str, object]) -> str:
        """An empty-tree commit holding said as JSON, set as ref on the remote, as another box's push leaves it."""
        commit = self.bare("commit-tree", EMPTY_TREE, "-m", json.dumps(said))
        _ = self.bare("update-ref", ref, commit)
        return commit

    def new_main(
        self, parts: int, reach: bool = False, files: dict[str, str] | None = None
    ) -> None:
        """origin/main with `parts = <parts>` (and reach) in its .rudnik.toml, and files written."""
        _ = self.hand_git("checkout", "-q", "--detach", self.main)
        for path, text in {
            ".rudnik.toml": _settings(parts, reach),
            **(files or {}),
        }.items():
            (self.hand / path).parent.mkdir(parents=True, exist_ok=True)
            _ = (self.hand / path).write_text(text, encoding="utf-8")
        _ = self.hand_git("add", "-A")
        _ = self.hand_git("commit", "-q", "-am", f"parts = {parts}")
        _ = self.hand_git("push", "-q", "origin", "HEAD:refs/heads/main")
        self.main = self.hand_git("rev-parse", "HEAD")

    def merge(
        self,
        label: str,
        add: Sequence[str] = (),
        drop: Sequence[str] = (),
        note: str = "feature.txt",
    ) -> str:
        """The merge of a branch off main with main, as the gate makes it, on the remote as refs/heads/<label>."""
        _ = self.hand_git("checkout", "-q", "--detach", self.main)
        for path in (note, *add):
            text = f"{label}\n" if not path.endswith(".py") else f"LABEL = {label!r}\n"
            _ = (self.hand / path).write_text(text, encoding="utf-8")
        for path in drop:
            (self.hand / path).unlink()
        _ = self.hand_git("add", "-A")
        _ = self.hand_git("commit", "-q", "-m", f"the branch {label}")
        head = self.hand_git("rev-parse", "HEAD")
        tree = f"{head}^{{tree}}"
        merge = self.hand_git(
            "commit-tree", tree, "-p", self.main, "-p", head, "-m", "merged"
        )
        _ = self.hand_git("push", "-q", "origin", f"{merge}:refs/heads/{label}")
        return merge

    def run(
        self,
        merge: str,
        answer: Callable[[tuple[str, ...]], str],
        spec: str = SPEC,
        times: tuple[float, float] = (LONG, LONG),
    ) -> tuple[str, list[tuple[str, ...]], list[float]]:
        """The runner's line, as gate.py would take it, with each check's units and seconds into the run; then no ref is left.

        times are UNTAKEN_SECONDS and what taken_seconds() gives."""
        self.use("a")
        project.fetch(self.name)
        repo = feature.Feature(self.name, spec).repo
        pushed = project.git(
            self.name, "push", "-q", str(repo), f"+{merge}:refs/heads/merged"
        )
        assert pushed.returncode == 0, pushed.stderr
        found = [
            e for e in entry_points(group=cli.PLUGIN_RUNNERS) if e.name == "workers"
        ]
        assert len(found) == 1, (
            f"no single {cli.PLUGIN_RUNNERS} entry point workers: {found}"
        )
        entry = found[0]
        runner: ModuleType = entry.load()
        self.monkeypatch.setattr(runner, "POLL_SECONDS", 0.1)
        self.monkeypatch.setattr(runner, "UNTAKEN_SECONDS", times[0])
        self.monkeypatch.setattr(runner, "taken_seconds", lambda: times[1])
        calls: list[tuple[str, ...]] = []
        seconds: list[float] = []
        began = time.monotonic()

        def check(units: Sequence[str]) -> str:
            calls.append(tuple(units))
            seconds.append(time.monotonic() - began)
            return answer(tuple(units))

        said: object = runner.run(self.name, spec, merge, self.main, check)  # pyright: ignore[reportAny]
        self.use("a")
        assert isinstance(said, str), said
        assert self.refs() == {}, (said, calls, self.refs())
        return said.strip(), calls, seconds

    def far_answer(
        self, line: str, here: str = "green"
    ) -> Callable[[tuple[str, ...]], str]:
        """A check whose part 0 run sees a far box take part 1 and answer it with line; any other part answers here."""

        def answer(units: tuple[str, ...]) -> str:
            if units == HERE_UNITS:
                x = f"{CLAIM}-1"
                oid = self.refs().get(f"part/{x}")
                at = int(time.time())
                _ = self.push_said(
                    f"refs/rudnik/taken/{x}", {"box": "box-far", "at": at}
                )
                said = {"box": "box-far", "part": oid, "line": line, "seconds": 1.0}
                _ = self.push_said(f"refs/rudnik/done/{x}", said)
                return "green"
            return here

        return answer

    def stale_done(self, claim: str) -> None:
        """A done of the claim from an earlier run, as a late child pushes it after that run's cleanup."""
        said = {"box": "box-old", "part": self.main, "line": "green"}
        _ = self.push_said(f"refs/rudnik/done/{claim}-1", said)


def _an_idle_box_answers_the_far_half(walk: Walk, merge: str) -> None:
    folder = Path(walk.homes["b"]["RUDNIK_STATE"]) / walk.name / "workers"
    x = f"{CLAIM}-1"

    def answer(units: tuple[str, ...]) -> str:
        # While part 0 runs here, home b ticks as an idle box: it takes part 1 and its child answers it.
        walk.use("b")
        (tick,) = [e for e in entry_points(group=TICKS) if e.name == "workers"]
        tick.load().tick(walk.name)
        walk.use("a")
        deadline = time.monotonic() + WAIT_SECONDS
        while f"done/{x}" not in walk.refs() and time.monotonic() < deadline:
            time.sleep(0.2)
        return "green"

    line, calls, _ = walk.run(merge, answer, times=(LONG, WAIT_SECONDS))
    assert (line, calls) == ("green", [HERE_UNITS]), (line, calls)
    pid = int((folder / "child").read_text(encoding="utf-8").split()[0])
    deadline = time.monotonic() + WAIT_SECONDS
    while (
        state := children.ps_listing().get(pid, ("", "", ""))[0]
    ) and not state.startswith(children.ZOMBIE):
        assert time.monotonic() < deadline, ("its child's exit", state)
        time.sleep(0.2)
    log = (folder / x / "gate.log").read_text(encoding="utf-8")
    assert f"RUDNIK_ONLY=[{' '.join(FAR_UNITS)}]" in log, log


def _with_no_box_both_halves_run_here(walk: Walk, merge: str) -> None:
    # A stale done says green for part 1; it is deleted before the post and never counted: part 1 runs here, red.
    walk.stale_done(CLAIM)
    seen: list[dict[str, str]] = []

    def answer(units: tuple[str, ...]) -> str:
        seen.append(walk.refs())
        return "green" if units == HERE_UNITS else "red tests/unit_1.py failed here"

    line, calls, _ = walk.run(merge, answer, times=(0.5, LONG))
    assert calls == [HERE_UNITS, FAR_UNITS], calls
    assert sorted(unit for units in calls for unit in units) == UNITS, calls
    assert set(seen[0]) == {f"part/{CLAIM}-1"}, seen
    assert line.startswith("red part 1:"), line


def _far_lines_join_into_one(walk: Walk, merge: str) -> None:
    # A far red is final: never run here again.
    line, calls, _ = walk.run(
        merge, walk.far_answer("red tests/unit_3.py failed there")
    )
    assert calls == [HERE_UNITS] and line.startswith("red part 1:"), (line, calls)

    # A far `maybe` is no answer: the taken part runs here once taken_seconds() has passed, and its red stands.
    taken = 1.5
    answer = walk.far_answer("maybe", here="red tests/unit_5.py failed here")
    line, calls, seconds = walk.run(merge, answer, times=(LONG, taken))
    assert calls == [HERE_UNITS, FAR_UNITS], calls
    assert seconds[1] >= taken, seconds
    assert line.startswith("red part 1:"), line

    # A far `cannot` is rerun here, and the local green replaces it.
    answer = walk.far_answer("cannot the far box had no disk")
    line, calls, _ = walk.run(merge, answer)
    assert (line, calls) == ("green", [HERE_UNITS, FAR_UNITS]), (line, calls)


def _too_small_or_unsendable_runs_whole(walk: Walk) -> None:
    whole = walk.merge("three", drop=UNITS[3:])
    spaced = walk.merge("spaced", add=["tests/unit_8 b.py"])
    full = walk.merge("full-again")
    cases: list[tuple[str, str, str]] = [
        ("three units", whole, SPEC),
        ("a unit with a space", spaced, SPEC),
        ("a spec with ## Needs", full, NEEDS),
    ]
    for what, merge, spec in cases:
        walk.stale_done(NEEDS_CLAIM if spec == NEEDS else CLAIM)
        line, calls, _ = walk.run(merge, lambda _: "green", spec=spec)
        assert (line, calls) == ("green", [()]), (what, line, calls)
    walk.new_main(parts=1)
    walk.stale_done(CLAIM)
    line, calls, _ = walk.run(walk.merge("one-part"), lambda _: "green")
    assert (line, calls) == ("green", [()]), ("parts = 1", line, calls)


def _a_change_runs_the_units_it_reaches(walk: Walk) -> None:
    """Spec 283: with `reach = true` the gate runs the units the branch's files reach: through imports and a helper, a
    fixture a unit names, a module a unit loads by name; four or more are still spread; a change it cannot follow (a file
    nothing names, a conftest.py) runs every unit, spread as without reach."""
    walk.new_main(parts=2, reach=True, files=APP)
    md, whole = "feature.md", [HERE_UNITS, FAR_UNITS]
    cases: list[tuple[str, str, list[tuple[str, ...]]]] = [
        (
            "util, imported by core",
            walk.merge("util", add=["src/app/util.py"], note=md),
            [("tests/unit_0.py", "tests/unit_2.py")],
        ),
        (
            "other through a helper, and a unit",
            walk.merge("other", add=["src/app/other.py", "tests/unit_5.py"], note=md),
            [("tests/unit_1.py", "tests/unit_5.py")],
        ),
        (
            "four units, spread: part 1 runs here when no box takes it",
            walk.merge(
                "four",
                add=["src/app/core.py", "tests/helper.py", "tests/unit_6.py"],
                note=md,
            ),
            [
                ("tests/unit_0.py", "tests/unit_2.py"),
                ("tests/unit_1.py", "tests/unit_6.py"),
            ],
        ),
        (
            "a fixture named by a unit, a module loaded by its name",
            walk.merge(
                "named", add=["tests/data/rows.json", "src/app/greet.py"], note=md
            ),
            [("tests/unit_3.py", "tests/unit_4.py")],
        ),
        (
            "a file nothing names",
            walk.merge("text", add=["src/app/core.py"]),
            whole,
        ),
        (
            "a module no unit reaches",
            walk.merge("lone", add=["src/app/lone.py"], note=md),
            whole,
        ),
        (
            "a conftest.py",
            walk.merge("conf", add=["tests/conftest.py"], note=md),
            whole,
        ),
    ]
    for what, merge, wanted in cases:
        walk.stale_done(CLAIM)
        line, calls, _ = walk.run(merge, lambda _: "green", times=(0.5, LONG))
        assert (line, calls) == ("green", wanted), (what, line, calls)


def test_the_gate_spreads_its_units_and_joins_one_line(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    walk = Walk(tmp_path, capsys, monkeypatch)
    merge = walk.merge("full")

    _an_idle_box_answers_the_far_half(walk, merge)
    _with_no_box_both_halves_run_here(walk, merge)
    _far_lines_join_into_one(walk, merge)
    _too_small_or_unsendable_runs_whole(walk)
    _a_change_runs_the_units_it_reaches(walk)
