"""`withdraw` drops a spec for good (spec 238): spec 65's walk, ticked by `rudnik run --once` in this process, with the
user's `rudnik stop` and `rudnik withdraw` given between ticks.

The fakes are spec 027's. A build that sleeps notes its pid in control/<spec>.pid and sleeps, so the feature's child,
`rudnik step <project> <spec>`, runs until something ends it."""

import json
import os
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    BOX,
    JUSTFILE,
    _alive,  # pyright: ignore[reportPrivateUsage]
    _claim,  # pyright: ignore[reportPrivateUsage]
    _end_ours,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _until,  # pyright: ignore[reportPrivateUsage]
)
from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
    _spec,  # pyright: ignore[reportPrivateUsage]
    _Walk,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import cli, conf, order

OTHER_BOX = "elsewhere"
OTHER_CLAIM = "feedbeef"
WHY = "no longer wanted"
HEAD = "feedface" * 5

# A build that notes its pid, then sleeps until it is ended.
SLEEPS = (
    'echo $$ > "{control}/{spec}.pid.new" && mv "{control}/{spec}.pid.new" "{control}/{spec}.pid"\n'
    "exec sleep 300"
)


def _sleeps(box: _Walk, spec: str) -> str:
    return SLEEPS.format(control=box.control, spec=spec)


def _hand(box: _Walk, *args: str) -> tuple[int, str]:
    """`rudnik <args>` in this process: its exit code and its stderr."""
    _ = box.capsys.readouterr()
    code = cli.main(list(args))
    return code, box.capsys.readouterr().err


def _running(box: _Walk, spec: str) -> tuple[int, int]:
    """Wait until spec's child is recorded and its build sleeps: (the child's pid, the sleeping build's pid)."""
    f = box.feature(spec)
    noted = box.control / f"{spec}.pid"
    found: list[tuple[int, int]] = []

    def came() -> bool:
        child = f.status.get("child")
        pid = child.get("pid") if conf.is_table(child) else None
        if isinstance(pid, int) and noted.exists() and _alive(pid):
            found.append((pid, int(noted.read_text(encoding="utf-8"))))
        return bool(found)

    assert _until(came), (f.status, box.model_calls())
    return found[0]


def _subject(box: _Walk) -> str:
    """The subject of the remote's main."""
    return _git("--git-dir", str(box.remote), "log", "-1", "--format=%s", "main")


def test_a_withdrawn_spec_leaves_the_order_and_its_box_lets_it_go(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    wrong = "001-a-wrong-idea"
    elsewhere = "002-held-elsewhere"
    never = "003-never-wanted"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        f"specs/{wrong}.md": _spec(wrong, "001.txt"),
        f"specs/{elsewhere}.md": _spec(elsewhere, "002.txt"),
        f"specs/{never}.md": _spec(never, "003.txt"),
        order.ORDER: f"next 4\n{wrong} ready\n{elsewhere} ready\n{never} withdrawn\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        box.builds(wrong, _sleeps(box, wrong))
        box.builds(elsewhere, _sleeps(box, elsewhere))

        # One tick takes both and the next starts their builders; each builds under its claim, its child running.
        _ = box.tick()
        claim = _claim(box, wrong)
        _ = _claim(box, elsewhere)
        _ = box.tick()
        _ = _running(box, wrong)
        _ = _running(box, elsewhere)

        # A line that builds is not withdrawn: the refusal says to stop it first, and the line is not touched.
        code, said = _hand(box, "withdraw", wrong)
        assert code == cli.EXIT_REFUSED, (code, said)
        assert "neither ready nor stopped" in said and f"rudnik stop {wrong}" in said, (
            said
        )
        assert box.line(wrong) == [BOX, "building", claim], box.line(wrong)
        code, said = _hand(box, "withdraw")
        assert code == cli.EXIT_REFUSED, (code, said)

        # Stopped by hand, with a head main already holds (its landing pushed before the stop): the withdraw sets the
        # line to withdrawn with the why in main's subject, and the next tick ends the feature and removes its folder.
        code, said = _hand(box, "stop", wrong)
        assert code == 0, (code, said)
        clone = kit.clone(
            box.remote, box.tmp / "clones" / str(time.monotonic_ns()), dict(os.environ)
        )
        pushed = order.commit(
            clone,
            lambda _read: {"landed-001.txt": "pushed\n"},
            f"Land {wrong}\n\nBranch-Commit: {HEAD}\n",
        )
        assert pushed is not None
        with box.feature(wrong).hold() as status:
            status["head"] = HEAD
        code, said = _hand(box, "withdraw", wrong, *WHY.split())
        assert code == 0, (code, said)
        assert box.line(wrong) == ["withdrawn"], box.line(wrong)
        assert _subject(box) == f"{wrong} withdrawn on {BOX}: {WHY}", _subject(box)
        # Not `step`: 002's child still sleeps, and `step` waits for every child.
        _ = box.tick()
        assert not box.folder(wrong).exists(), box.held()
        assert box.started(wrong) == 1, box.starts.read_text("utf-8")
        assert box.called("claude", wrong) == 1, box.model_calls()

        # Another box's stopped line is withdrawn, its subject with no why; so is a ready line, which no tick starts.
        box.set_line({elsewhere: [OTHER_BOX, "stopped", OTHER_CLAIM, "wrong", "idea"]})
        code, said = _hand(box, "withdraw", elsewhere)
        assert code == 0, (code, said)
        assert box.line(elsewhere) == ["withdrawn"], box.line(elsewhere)
        assert _subject(box) == f"{elsewhere} withdrawn on {BOX}", _subject(box)
        box.set_line({never: ["ready"]})
        code, said = _hand(box, "withdraw", never)
        assert code == 0, (code, said)
        assert box.line(never) == ["withdrawn"], box.line(never)
        _ = box.step()
        assert box.started(never) == 0, box.starts.read_text("utf-8")
        assert not box.folder(never).exists(), box.held()

        # A line already withdrawn, and a spec no project holds, are refused, and main does not move for either.
        before = box.main()
        code, said = _hand(box, "withdraw", wrong)
        assert code == cli.EXIT_REFUSED, (code, said)
        assert "its line reads withdrawn" in said, said
        code, said = _hand(box, "withdraw", "009-not-there")
        assert code == cli.EXIT_REFUSED, (code, said)
        assert box.main() == before
    finally:
        _end_ours(box.tmp)

    # The README names the verb on its `rudnik stop` line and grows by no line.
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert len(text.split("\n")) - text.endswith("\n") == 152
    stop_lines = [
        row for row in text.split("\n") if row.startswith("rudnik stop <spec>")
    ]
    assert len(stop_lines) == 1 and "rudnik withdraw <spec>" in stop_lines[0], (
        stop_lines
    )
