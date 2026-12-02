"""The near-side ref layer of spreading a gate (spec 117): `rudnik_workers.parts` clears a claim's part, taken and done refs on
the project's remote, posts spec 104's part refs for a merge, and reads their answers back. Walked with two homes on the kit's
remote: home a is the asker, which calls parts; home b is an idle box whose tick takes a part and whose child answers it.

The shapes the walk holds parts to:
- `clear(project, claim)` deletes every refs/rudnik/part|taken|done/<claim>-* ref on the remote;
- `post(project, claim, merge, base, units_by_part)` takes a list of unit lists, pushes the first as `<claim>-1`, the next as
  `<claim>-2`, ..., and returns {x: part oid};
- `answers(project, posted)` takes what post returned and gives {x: (taken, line)}, line None for no counted answer."""

import importlib
import io
import json
import os
import shlex
import subprocess
import sys
import time
from collections.abc import Callable
from importlib.metadata import entry_points
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import children, cli, conf, project

TICKS = "rudnik.ticks"
CLAIM = "0a1b2c3d"
UNITS = [
    ["tests/test_one.py", "tests/test_two.py"],
    ["tests/test_three.py"],
    ["tests/test_four.py"],
]
CHECK = 'echo "RUDNIK_ONLY=[${RUDNIK_ONLY-unset}]"; ! test -f fails.txt'
# A child's whole run (fetch, set-up, check, push) is seconds; the bound is far under the conftest's 60 for the whole walk.
WAIT_SECONDS = 40
RUDNIK = """#!/bin/sh
exec {python} -c 'import sys; from rudnik import cli; sys.exit(cli.main(sys.argv[1:]))' "$@"
"""
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def _git(env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", *args], env=env, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _until(what: str, met: Callable[[], bool], tell: Callable[[], object]) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while not met():
        assert time.monotonic() < deadline, (what, tell())
        time.sleep(0.2)


def test_a_posted_part_is_answered_once_and_leaves_no_refs(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_")):
            monkeypatch.delenv(name)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))

    # The plug-in, installed from plugins/workers. Its child is `rudnik workers part ...`, so the stand-in `rudnik` and
    # PYTHONPATH let a child process find this tree and the plug-in as this process does.
    site = tmp_path / "site"
    site.mkdir()
    assert kit.plugin("workers", site, monkeypatch) == "rudnik_workers"
    parts = importlib.import_module("rudnik_workers.parts")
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
    name = remote.name.removesuffix(".git")

    def use(env: dict[str, str]) -> None:
        for key, value in env.items():
            monkeypatch.setenv(key, value)

    homes: dict[str, dict[str, str]] = {}
    for which in ("a", "b"):
        env = kit.home(tmp_path / which) | {"PYTHONPATH": python_path}
        stand_in = Path(env["HOME"]).parent / "bin" / "rudnik"
        _ = stand_in.write_text(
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

    hand_env = homes["a"]
    bare = ["--git-dir", str(remote)]

    def refs() -> dict[str, str]:
        """Every part, taken and done ref of the claim on the remote, as `<kind>/<x>` to oid."""
        listed = _git(
            hand_env,
            *bare,
            "for-each-ref",
            "--format=%(objectname) %(refname)",
            "refs/rudnik/",
        )
        found: dict[str, str] = {}
        for line in listed.splitlines():
            oid, _, ref = line.partition(" ")
            kind, _, x = ref.removeprefix("refs/rudnik/").partition("/")
            if kind in ("part", "taken", "done") and x.startswith(f"{CLAIM}-"):
                found[f"{kind}/{x}"] = oid
        return found

    def told(ref: str) -> dict[str, object]:
        said: object = json.loads(
            _git(hand_env, *bare, "log", "-1", "--format=%B", ref)
        )  # pyright: ignore[reportAny]
        assert conf.is_table(said), said
        return said

    def push_said(ref: str, said: dict[str, object]) -> str:
        """An empty-tree commit holding said as JSON, set as ref on the remote, as another box's push leaves it."""
        commit = _git(
            hand_env, *bare, "commit-tree", EMPTY_TREE, "-m", json.dumps(said)
        )
        _ = _git(hand_env, *bare, "update-ref", ref, commit)
        return commit

    # The merge of a branch with main, as the gate makes it, in the asker's clone of the remote.
    hand = kit.clone(remote, tmp_path / "hand", hand_env)
    at = ["-C", str(hand)]
    main = _git(hand_env, *at, "rev-parse", "origin/main")
    _ = (hand / "feature.txt").write_text("the feature\n", encoding="utf-8")
    _ = _git(hand_env, *at, "add", "-A")
    _ = _git(hand_env, *at, "commit", "-q", "-m", "the branch")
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
    _ = _git(hand_env, *at, "push", "-q", "origin", f"{merge}:refs/heads/merged")
    use(homes["a"])
    project.fetch(name)
    xs = [f"{CLAIM}-{n}" for n in (1, 2, 3)]

    # An earlier post of the same merge left its parts, a taken and a done naming its own part commit.
    earlier: dict[str, str] = parts.post(name, CLAIM, merge, main, UNITS)
    assert sorted(earlier) == xs, earlier
    for x, oid in earlier.items():
        assert refs()[f"part/{x}"] == oid, (x, refs())
        posted_said = told(f"refs/rudnik/part/{x}")
        assert (
            posted_said.get("base") == main
            and posted_said.get("units") == UNITS[xs.index(x)]
        ), posted_said
        assert _git(hand_env, *bare, "rev-parse", f"{oid}^1") == merge
        assert _git(hand_env, *bare, "rev-parse", f"{oid}^{{tree}}") == _git(
            hand_env, *bare, "rev-parse", f"{merge}^{{tree}}"
        )
    _ = push_said(
        f"refs/rudnik/taken/{xs[0]}", {"box": "box-old", "at": int(time.time())}
    )
    stale = push_said(
        f"refs/rudnik/done/{xs[2]}",
        {"box": "box-old", "part": earlier[xs[2]], "line": "green"},
    )
    assert {"part/" + x for x in xs} | {f"taken/{xs[0]}", f"done/{xs[2]}"} == set(
        refs()
    ), refs()

    # clear takes every one of them off the remote.
    parts.clear(name, CLAIM)
    assert refs() == {}, refs()

    # The same merge posted again: each part commit is new, so the stale done, back on the remote as a late child's would be,
    # names a part no one posted now.
    posted: dict[str, str] = parts.post(name, CLAIM, merge, main, UNITS)
    assert sorted(posted) == xs, posted
    for x in xs:
        assert posted[x] != earlier[x], (x, posted, earlier)
        assert refs()[f"part/{x}"] == posted[x], (x, refs())
    _ = _git(hand_env, *bare, "update-ref", f"refs/rudnik/done/{xs[2]}", stale)
    # A done for this very part commit whose line is no gate line.
    _ = push_said(
        f"refs/rudnik/done/{xs[1]}",
        {"box": "box-d", "part": posted[xs[1]], "line": "maybe"},
    )
    assert parts.answers(name, posted) == {x: (False, None) for x in xs}

    # Home b, idle, ticks once: it takes the oldest part, and its child answers it green.
    use(homes["b"])
    (entry,) = [e for e in entry_points(group=TICKS) if e.name == "workers"]
    entry.load().tick(name)
    use(homes["a"])
    assert f"taken/{xs[0]}" in refs(), refs()
    folder = Path(homes["b"]["RUDNIK_STATE"]) / name / "workers"
    _until(
        "its done",
        lambda: f"done/{xs[0]}" in refs(),
        lambda: (refs(), sorted(folder.rglob("*"))),
    )
    assert told(f"refs/rudnik/done/{xs[0]}").get("part") == posted[xs[0]]
    pid = int((folder / "child").read_text(encoding="utf-8").split()[0])

    def exited() -> bool:
        state = children.ps_listing().get(pid, ("", "", ""))[0]
        return not state or state.startswith(children.ZOMBIE)

    _until("its child's exit", exited, lambda: children.ps_listing().get(pid))

    assert parts.answers(name, posted) == {
        xs[0]: (True, "green"),
        xs[1]: (False, None),
        xs[2]: (False, None),
    }

    # The last clear leaves nothing of the claim on the remote.
    parts.clear(name, CLAIM)
    assert refs() == {}, refs()
