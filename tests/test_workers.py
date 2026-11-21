"""The workers plug-in: an idle box takes a part of another box's gate from the project's remote, checks it in a child as the
gate checks it, and puts its answer back on the remote (spec 104). Walked with two homes on the kit's remote, the plug-in
installed from plugins/workers as `uv tool install --with` would, and a stand-in `rudnik` on PATH that runs this tree."""

import io
import json
import os
import shlex
import subprocess
import sys
import time
from importlib.metadata import entry_points
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import cli, conf, feature, project

TICKS = "rudnik.ticks"
VERBS = "rudnik.verbs"
SPEC = "104-an-idle-box-answers-a-gate-part"
CLAIM = "0a1b2c3d"
UNITS = ["tests/test_one.py", "tests/test_two.py"]
# The check prints the units it was told to its log, and fails on a tree that holds fails.txt.
CHECK = 'echo "RUDNIK_ONLY=[${RUDNIK_ONLY-unset}]"; ! test -f fails.txt'
# A child's whole run (fetch, set-up, check, push) is seconds; the bound is far under the conftest's 60 for the whole walk.
WAIT_SECONDS = 40
RUDNIK = """#!/bin/sh
exec {python} -c 'import sys; from rudnik import cli; sys.exit(cli.main(sys.argv[1:]))' "$@"
"""


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def test_a_gate_part_goes_to_an_idle_box_and_its_answer_comes_back(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))

    # The plug-in, installed from plugins/workers: a tick and a verb named workers. Its child is `rudnik workers part ...`,
    # so the stand-in `rudnik` and PYTHONPATH let a child process find this tree and the plug-in as this process does.
    site = tmp_path / "site"
    site.mkdir()
    assert kit.plugin("workers", site, monkeypatch) == "rudnik_workers"
    for group in (TICKS, VERBS):
        found = [
            entry for entry in entry_points(group=group) if entry.name == "workers"
        ]
        assert [entry.dist and entry.dist.name for entry in found] == [
            "rudnik-workers"
        ], (group, found)
    python_path = os.pathsep.join(
        filter(
            None,
            [
                str(site),
                str(kit.PLUGINS / "workers"),
                str(ROOT),
                os.environ.get("PYTHONPATH"),
            ],
        )
    )

    files = {
        ".rudnik.toml": f"check = {json.dumps(CHECK)}\n",
        "specs/ORDER.md": "next 1\n",
        "line.txt": "one\n",
    }
    remote = Path(kit.remote(tmp_path, files))

    def use(env: dict[str, str]) -> None:
        for key, value in env.items():
            monkeypatch.setenv(key, value)

    # Two homes on one remote: each its own state and config, no sandbox, the project brought in by `rudnik add`.
    homes: dict[str, dict[str, str]] = {}
    name = remote.name.removesuffix(".git")
    for which in ("a", "b"):
        env = kit.home(tmp_path / which) | {"PYTHONPATH": python_path}
        stand_in = Path(env["HOME"]).parent / "bin" / "rudnik"
        stand_in.write_text(
            RUDNIK.format(python=shlex.quote(sys.executable)), encoding="utf-8"
        )
        stand_in.chmod(0o755)
        homes[which] = env
        use(env)
        conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
        _ = capsys.readouterr()
        code = cli.main(["add", str(remote), "--yes"])
        said = capsys.readouterr()
        assert code == 0, said.out + said.err

    def tick(which: str) -> None:
        use(homes[which])
        (entry,) = [e for e in entry_points(group=TICKS) if e.name == "workers"]
        entry.load().tick(name)

    def workers(which: str) -> Path:
        return Path(homes[which]["RUDNIK_STATE"]) / name / "workers"

    bare = ["--git-dir", str(remote)]
    hand_env = homes["a"]

    def refs(kind: str) -> list[str]:
        listed = _git(
            hand_env,
            *bare,
            "for-each-ref",
            "--format=%(refname)",
            f"refs/rudnik/{kind}/",
        )
        return sorted(line.rpartition("/")[2] for line in listed.splitlines() if line)

    def told(kind: str, x: str) -> dict[str, object]:
        message = _git(
            hand_env, *bare, "log", "-1", "--format=%B", f"refs/rudnik/{kind}/{x}"
        )
        said = json.loads(message)
        assert isinstance(said, dict), message
        return said

    def left() -> str:
        """What each home's plug-in folder holds, for a walk that waited in vain."""
        lines: list[str] = []
        for which in homes:
            for path in (
                sorted(workers(which).rglob("*")) if workers(which).is_dir() else []
            ):
                if path.is_file() and path.stat().st_size < 20000:
                    lines.append(
                        f"--- {which}: {path}\n{path.read_text(errors='replace')}"
                    )
        return "\n".join(lines)

    def until(kind: str, xs: list[str], ticking: bool) -> None:
        deadline = time.monotonic() + WAIT_SECONDS
        while not set(xs) <= set(refs(kind)):
            assert time.monotonic() < deadline, (
                kind,
                xs,
                refs("taken"),
                refs("done"),
                left(),
            )
            if ticking:
                for which in homes:
                    tick(which)
            time.sleep(0.2)

    # A part posted by hand, as another box's gate posts it: a commit on the merge of a branch with main, holding its tree.
    hand = kit.clone(remote, tmp_path / "hand", hand_env)
    at = ["-C", str(hand)]
    main = _git(hand_env, *at, "rev-parse", "origin/main")

    def post(x: str, base: str, changes: dict[str, str]) -> str:
        _ = _git(hand_env, *at, "checkout", "-q", "--detach", main)
        for path, text in changes.items():
            (hand / path).write_text(text, encoding="utf-8")
        _ = _git(hand_env, *at, "add", "-A")
        _ = _git(hand_env, *at, "commit", "-q", "-m", f"the branch of {x}")
        head = _git(hand_env, *at, "rev-parse", "HEAD")
        merge = _git(
            hand_env,
            *at,
            "commit-tree",
            f"{head}^{{tree}}",
            "-p",
            main,
            "-p",
            head,
            "-m",
            "merged",
        )
        message = json.dumps(
            {"asker": "box-c", "units": UNITS, "base": base, "at": int(time.time())}
        )
        part = _git(
            hand_env,
            *at,
            "commit-tree",
            f"{merge}^{{tree}}",
            "-p",
            merge,
            "-m",
            message,
        )
        _ = _git(hand_env, *at, "push", "-q", "origin", f"{part}:refs/rudnik/part/{x}")
        return part

    green_x, red_x, cannot_x = (f"{CLAIM}-{n}" for n in (1, 2, 3))
    green_part = post(green_x, main, {"feature.txt": "the feature\n"})

    # A home with a feature whose status has a child is busy: its tick takes nothing.
    use(homes["a"])
    f = feature.start(
        name, SPEC, project.git(name, "rev-parse", "origin/main").stdout.strip(), CLAIM
    )
    with f.hold() as status:
        status["child"] = {"pid": os.getpid(), "starting": 1}
    tick("a")
    assert refs("taken") == [], refs("taken")

    # Its child gone, both homes are idle; both tick, and exactly one pushes `taken`.
    with f.hold() as status:
        _ = status.pop("child")
    tick("a")
    tick("b")
    assert refs("taken") == [green_x], refs("taken")
    taken = told("taken", green_x)
    assert isinstance(taken.get("box"), str) and taken["box"], taken

    # That home's child answers `green` for this very part commit, its check told both units.
    until("done", [green_x], ticking=False)
    done = told("done", green_x)
    assert done.get("line") == "green", (done, left())
    assert done.get("part") == green_part, (done, green_part)
    takers = [which for which in homes if (workers(which) / green_x).is_dir()]
    assert len(takers) == 1, (takers, left())
    log = (workers(takers[0]) / green_x / "gate.log").read_text(encoding="utf-8")
    assert f"RUDNIK_ONLY=[{' '.join(UNITS)}]" in log, log

    # A part whose check fails is answered `red`; a part whose base is not the remote's main is answered `cannot`.
    red_part = post(red_x, main, {"fails.txt": "fails\n"})
    cannot_part = post(cannot_x, green_part, {"other.txt": "other\n"})
    until("taken", [red_x, cannot_x], ticking=True)
    until("done", [red_x, cannot_x], ticking=False)
    red, cannot = told("done", red_x), told("done", cannot_x)
    assert str(red.get("line")).startswith("red"), (red, left())
    assert red.get("part") == red_part, (red, red_part)
    assert str(cannot.get("line")).startswith("cannot"), (cannot, left())
    assert cannot.get("part") == cannot_part, (cannot, cannot_part)
