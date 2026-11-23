"""A held project and a paused box take nothing new (spec 259): spec 65's walk, ticked by `rudnik run --once` in this
process, with the user's `rudnik hold` and `rudnik pause` given between ticks.

The project's hold is one `hold <why>` line of the order file on main, read by every box's take; the box's pause is
one file in this box's state folder. Both are answers of `take.held`, so a held spec stays ready and `rudnik status`
says why."""

import json
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    BOX,
    JUSTFILE,
    _end_ours,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
)
from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
    _commit,  # pyright: ignore[reportPrivateUsage]
    _spec,  # pyright: ignore[reportPrivateUsage]
    _Walk,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import cli, conf, order, take

SPEC = "001-after-the-release"
WHY = "the release goes out first"
GRANT = (
    HERE / "grants" / "259-a-held-project-and-a-paused-box-take-nothing-new-again.txt"
)
README_LINES = 152
MOST_GRANTED = 78


def _hand(box: _Walk, *args: str) -> tuple[int, str, str]:
    """`rudnik <args>` in this process: its exit code, its stdout and its stderr."""
    _ = box.capsys.readouterr()
    code = cli.main(list(args))
    said = box.capsys.readouterr()
    return code, said.out, said.err


def _order(box: _Walk) -> list[str]:
    """The lines of the order file on the remote's main."""
    return _git("--git-dir", str(box.remote), "show", f"main:{order.ORDER}").split("\n")


def _subject(box: _Walk) -> str:
    """The subject of the remote's main."""
    return _git("--git-dir", str(box.remote), "log", "-1", "--format=%s", "main")


def test_a_held_project_and_a_paused_box_take_nothing_new(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        f"specs/{SPEC}.md": _spec(SPEC, "001.txt"),
        order.ORDER: f"next 2\n{SPEC} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        box.builds(SPEC, _commit("001.txt", "after the release"))

        # The project's hold: one line first in the order on main, its why in main's subject. No tick takes the spec,
        # and status says the project's hold holds it.
        code, out, err = _hand(box, "hold", box.name, *WHY.split())
        assert code == 0, (code, out, err)
        assert _order(box)[0] == f"hold {WHY}", _order(box)
        assert _subject(box) == f"{box.name} held on {BOX}: {WHY}", _subject(box)
        _ = box.step()
        _ = box.step()
        assert box.started(SPEC) == 0, box.starts.read_text("utf-8")
        assert box.line(SPEC) == ["ready"], box.line(SPEC)
        code, out, err = _hand(box, "status")
        assert code == 0, (code, out, err)
        assert (
            f"  {SPEC}  ready, held by the project's hold: {WHY}" in out.splitlines()
        ), out

        # Lifted: no hold line is left and main's subject says so. This box paused then takes nothing new either, and
        # status says until when, on its own line and on the ready row.
        code, out, err = _hand(box, "hold", box.name, "--off")
        assert code == 0, (code, out, err)
        assert not any(line.split(" ")[0] == "hold" for line in _order(box)), _order(
            box
        )
        assert _subject(box) == f"{box.name} hold lifted on {BOX}", _subject(box)
        code, out, err = _hand(box, "pause", "30")
        assert code == 0, (code, out, err)
        _ = box.step()
        assert box.started(SPEC) == 0, box.starts.read_text("utf-8")
        assert box.line(SPEC) == ["ready"], box.line(SPEC)
        code, out, err = _hand(box, "status")
        assert code == 0, (code, out, err)
        assert "paused: this box takes nothing new until " in out, out
        assert any(
            line.startswith(f"  {SPEC}  ready, held by this box's pause, until ")
            for line in out.splitlines()
        ), out

        # Refusals: a pause of no whole minutes from 1 to a week, a hold of no project here or of a why on two lines.
        # None of them moves main.
        before = box.main()
        for args in (
            ["pause"],
            ["pause", "0"],
            ["pause", "soon"],
            ["pause", "10081"],
            ["pause", "9" * 5000],
            ["hold"],
            ["hold", "not-here", "why"],
            ["hold", box.name, "two\nlines"],
        ):
            code, out, err = _hand(box, *args)
            assert code == cli.EXIT_REFUSED, (args[:2], code, out, err)
        assert box.main() == before
        assert not any(line.split(" ")[0] == "hold" for line in _order(box)), _order(
            box
        )

        # A pause file whose time lies beyond a week holds nothing.
        conf.write_atomic(conf.state_dir() / take.PAUSE, "1e300\n")
        code, out, err = _hand(box, "status")
        assert code == 0, (code, out, err)
        assert not any(line.startswith("paused:") for line in out.splitlines()), out

        # The pause ended: the next tick takes the spec.
        code, out, err = _hand(box, "pause", "--off")
        assert code == 0, (code, out, err)
        _ = box.step()
        line = box.line(SPEC)
        assert line is not None and line[:2] == [BOX, "building"], line
    finally:
        _end_ours(box.tmp)

    # The README names both verbs on its `rudnik run` line and grows by no line.
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = text.splitlines()
    assert len(rows) == README_LINES, len(rows)
    run_lines = [row for row in rows if row.startswith("rudnik run ")]
    assert len(run_lines) == 1, run_lines
    assert "rudnik pause <minutes>" in run_lines[0], run_lines
    assert "rudnik hold <project>" in run_lines[0], run_lines

    # The spec's lines under rudnik/ are granted by a file of its own (spec 262): one line, at least the two new verbs
    # and at most 78.
    grant = GRANT.read_text(encoding="utf-8")
    granted = re.fullmatch(
        r"rudnik \+([1-9][0-9]*) a project held on every box and a box paused\n", grant
    )
    verbs = sum(
        (ROOT / "rudnik" / "verbs" / each).read_bytes().count(b"\n")
        for each in ("hold.py", "pause.py")
    )
    assert granted and verbs < int(granted[1]) <= MOST_GRANTED, (grant, verbs)
