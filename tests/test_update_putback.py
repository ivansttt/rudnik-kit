"""The update plug-in never puts back a running tree that has local changes (spec 119).

The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand` and tests/test_update_switch.py's
`withs`, imported. The loop's pass is the plug-in's `rudnik.ticks` entry point `update`, ticked as the loop ticks it, in a
process whose sys.argv is `rudnik run`; os.execv and os._exit are stubbed to record their calls and return. The loop first
switches to v0.2.0; from then on the running kit is the one `uv tool install` put in from `<state>/update/v0.2.0/tree`: the
`rudnik` and `rudnik-extra` dist-infos name that tree and its plugins/extra, and the version is read from its pyproject.toml."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
    EXTRA,
    PROVED,
    RED_LINE,
    Box,
    mentioned,
)
from test_update_switch import withs  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli
from rudnik.verbs import version

PROJECT = "demo"


def test_a_running_tree_with_local_changes_is_never_put_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand
    tools = (box.tmp / "tools").resolve()
    tools.mkdir()
    box.env["UV_TOOL_BIN_DIR"] = str(tools)
    installed = tools / "rudnik"
    main = box.state / PROJECT / "main"
    main.mkdir(parents=True)
    _ = box.git(main, "init", "-q")

    execs: list[tuple[str, list[str]]] = []
    exits: list[int] = []

    def execv(path: str, args: list[str]) -> None:
        execs.append((str(path), [str(arg) for arg in args]))

    def exit_(code: int) -> None:
        exits.append(code)

    monkeypatch.setattr(os, "execv", execv)
    monkeypatch.setattr(os, "_exit", exit_)
    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])

    def age() -> None:
        stamp = box.updates / "stamp"
        if stamp.exists():
            then = stamp.stat().st_mtime - 3660
            os.utime(stamp, (then, then))

    def tick() -> str:
        """One loop pass, an hour after the last: the plug-in's `update` tick; what it printed."""
        age()
        _ = capsys.readouterr()
        with box.use():
            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
            assert len(found) == 1, f"no rudnik.ticks entry point update: {found}"
            found[0].load().tick(PROJECT)
        said = capsys.readouterr()
        return said.out + said.err

    def tool_installs(since: int) -> list[dict[str, object]]:
        return [
            call
            for call in stand.uv_calls()[since:]
            if call["argv"][:2] == ["tool", "install"]  # pyright: ignore[reportIndexIssue]
        ]

    def installs_tree(call: dict[str, object], tag: str) -> None:
        tree = (box.updates / tag / "tree").resolve()
        assert "--force" in call["argv"], call  # pyright: ignore[reportOperatorIssue]
        assert tree in mentioned(call), (tag, call)
        assert withs(call) == {tree / EXTRA}, (tag, call)

    # The loop switches to v0.2.0: proved by hand, then a pass with a green installed doctor runs it in the loop's place.
    code, said = box.update(capsys)
    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
    said = tick()
    (switch,) = tool_installs(0)
    installs_tree(switch, "v0.2.0")
    assert box.log()[-1]["result"] == "switched", (said, box.log())
    assert len(execs) == 1 and Path(execs[0][0]) == installed, execs

    # From now on the running kit is the one installed from <state>/update/v0.2.0/tree.
    tree = (box.updates / "v0.2.0" / "tree").resolve()
    site = box.tmp / "site"
    Box._direct_url(site / "rudnik-0.1.0.dist-info", tree)  # pyright: ignore[reportPrivateUsage]
    Box._direct_url(site / "rudnik_extra-0.1.dist-info", tree / EXTRA)  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(version, "CHECKOUT_PYPROJECT", tree / "pyproject.toml")
    assert 'version = "0.2.0"' in (tree / "pyproject.toml").read_text(encoding="utf-8")
    origin_v020 = box.git(box.origin, "rev-parse", "refs/tags/v0.2.0^{commit}")
    assert box.git(tree, "rev-parse", "HEAD") == origin_v020

    # Origin releases v0.3.0; by hand it is proved, green in its venv.
    box.release("v0.3.0")
    code, said = box.update(capsys)
    assert code == 0 and PROVED.format(tag="v0.3.0") in said, said

    # Its installed doctor will be red. A tracked file of the running tree is edited and not committed.
    stand.doctor("red")
    source = tree / EXTRA / "pyproject.toml"
    clean = source.read_bytes()
    edited = clean + b"# a local edit, never committed\n"
    _ = source.write_bytes(edited)
    line = (
        f"update: v0.3.0 not yet: the running kit's checkout {tree} has local changes"
    )

    def held(said: str, lines: int, calls: int, runs: int) -> None:
        """The pass ended not-yet naming the local changes: nothing installed, v0.3.0 still proved and never rejected."""
        assert line in said, said
        assert len(box.log()) == lines + 1, box.log()
        assert (box.log()[-1]["result"], box.log()[-1]["to"]) == ("not-yet", "v0.3.0")
        assert tool_installs(calls) == [], stand.uv_calls()[calls:]
        assert stand.doctor_runs()[runs:] == [], stand.doctor_runs()[runs:]
        assert (box.updates / "v0.3.0" / "proved").is_file()
        assert "v0.3.0" not in box.rejected(), box.rejected()
        assert len(execs) == 1 and exits == [], (execs, exits)

    calls, runs, lines = len(stand.uv_calls()), len(stand.doctor_runs()), len(box.log())
    said = tick()
    held(said, lines, calls, runs)
    assert source.read_bytes() == edited

    # The edit undone, an untracked file in the tree, with status.showUntrackedFiles=no in the tree's own git config: the same.
    _ = source.write_bytes(clean)
    note = tree / "notes.txt"
    _ = note.write_bytes(b"the user's own notes\n")
    _ = box.git(tree, "config", "status.showUntrackedFiles", "no")
    assert box.git(tree, "status", "--porcelain") == ""
    calls, runs, lines = len(stand.uv_calls()), len(stand.doctor_runs()), len(box.log())
    said = tick()
    held(said, lines, calls, runs)
    assert note.read_bytes() == b"the user's own notes\n"
    assert source.read_bytes() == clean

    # With the file removed the next pass switches; the red installed doctor rejects v0.3.0 and puts back the v0.2.0 tree,
    # which has no change against origin's v0.2.0.
    note.unlink()
    calls, runs, lines = len(stand.uv_calls()), len(stand.doctor_runs()), len(box.log())
    said = tick()
    switch, back = tool_installs(calls)
    installs_tree(switch, "v0.3.0")
    installs_tree(back, "v0.2.0")
    assert f"update: v0.3.0 rejected: {RED_LINE}" in said, said
    assert "v0.3.0" in box.rejected(), box.rejected()
    assert len(box.log()) == lines + 1 and box.log()[-1]["result"] == "rejected"
    assert len(execs) == 1 and exits == [], (execs, exits)
    assert box.git(tree, "rev-parse", "HEAD") == origin_v020
    status = subprocess.run(
        [
            "git",
            "-C",
            str(tree),
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--ignore-submodules=none",
        ],
        env=box.env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert status.stdout == "", status.stdout
    assert box.git(tree, "diff", "--stat", origin_v020) == ""
