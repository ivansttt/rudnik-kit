"""`note` tells a feature that builds, `reject` sends a landed one back (spec 245): spec 027's walk, ticked by
`rudnik run --once` in this process, with the user's `rudnik note` and `rudnik reject` given between ticks.

The fakes are spec 164's (tests/test_hand.py). The first build waits for the test's go file, so the feature's child,
`rudnik step <project> <spec>`, runs while the notes are given."""

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_hand import (  # pyright: ignore[reportImplicitRelativeImport]
    _Hand,  # pyright: ignore[reportPrivateUsage]
    _stopped_unpushed,  # pyright: ignore[reportPrivateUsage]
)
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
    _commit,  # pyright: ignore[reportPrivateUsage]
    _spec,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import cli, conf, order

PARSER = "001-the-parser"
ELSEWHERE = "002-built-elsewhere"
GONE = "002-gone-from-specs"
OTHER_BOX = "elsewhere"
OTHER_CLAIM = "feedbeef"
HERE_NOTE = "keep the old parser"
AFAR_NOTE = "and name it plainly"
WHY = "the parser drops the last line"
STOPPED_WHY = "stopped here first"
LANDED_SHA = "0123abcd"
README_LINES = 152


def _subject(box: _Hand) -> str:
    """The subject of the remote's main."""
    return _git("--git-dir", str(box.remote), "log", "-1", "--format=%s", "main")


def _child_pid(box: _Hand, spec: str) -> int:
    child = box.status(spec).get("child")
    pid = child.get("pid") if conf.is_table(child) else None
    assert isinstance(pid, int), box.status(spec)
    return pid


def test_a_note_reaches_the_builder_and_a_reject_sends_a_landing_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        f"specs/{PARSER}.md": _spec(PARSER, "001.txt"),
        f"specs/{ELSEWHERE}.md": _spec(ELSEWHERE, "002.txt"),
        order.ORDER: f"next 3\n{PARSER} ready\n{ELSEWHERE} withdrawn\n",
    }
    box = _Hand(tmp_path, files, capsys, monkeypatch)
    go = box.control / "go"
    try:
        # The first build waits for go and commits nothing (round 1); the second builds; the third builds once more.
        box.builds(
            PARSER,
            f'until [ -e "{go}" ]; do sleep 0.1; done\necho "I waited and changed nothing"',
            _commit("001.txt", "the parser"),
            _commit("001.txt", "the parser, sent back"),
        )
        _ = box.tick()
        claim = _claim(box, PARSER)
        _ = box.tick()
        assert _until(lambda: box.called("claude", PARSER) == 1), box.model_calls()
        pid = _child_pid(box, PARSER)
        assert _alive(pid), box.status(PARSER)

        # A note here is a ruling on the status and nothing else: the line still builds and the child runs on.
        code, said = box.hand("note", PARSER, *HERE_NOTE.split())
        assert code == 0, said
        assert box.status(PARSER).get("rulings") == [HERE_NOTE], box.status(PARSER)
        assert box.line(PARSER) == [BOX, "building", claim], box.line(PARSER)
        assert _alive(pid), box.status(PARSER)

        # A note to a line another box builds travels on the line, noted, under that box's claim; a second note
        # before the holder reads the first is refused.
        box.set_line({ELSEWHERE: [OTHER_BOX, "building", OTHER_CLAIM]})
        code, said = box.hand("note", ELSEWHERE, *AFAR_NOTE.split())
        assert code == 0, said
        assert box.line(ELSEWHERE) == [
            OTHER_BOX,
            "noted",
            OTHER_CLAIM,
            *AFAR_NOTE.split(),
        ]
        assert _subject(box) == f"{ELSEWHERE}: a hand from {BOX}", _subject(box)
        code, said = box.hand("note", ELSEWHERE, "once", "more")
        assert code == cli.EXIT_REFUSED, (code, said)
        assert "is not building" in said, said

        # A note given elsewhere reaches this box as a noted line: one tick adds its ruling, no stop, the line back to
        # building under the claim, and the same child runs on.
        box.set_line({PARSER: [BOX, "noted", claim, *AFAR_NOTE.split()]})
        _ = box.tick()
        status = box.status(PARSER)
        assert status.get("rulings") == [HERE_NOTE, AFAR_NOTE], status
        assert status.get("stopped") is None, status
        assert box.line(PARSER) == [BOX, "building", claim], box.line(PARSER)
        assert _subject(box) == f"{PARSER} noted on {BOX}", _subject(box)
        assert _child_pid(box, PARSER) == pid and _alive(pid), status

        # The first build ends with nothing; the next round's prompt opens with both rulings, and it lands.
        go.touch()
        box.until(
            lambda: (box.line(PARSER) or [""])[0] == "landed",
            lambda: (box.line(PARSER), box.status(PARSER), box.model_calls()),
        )
        assert box.prompt(PARSER, 2).startswith(f"{HERE_NOTE}\n\n{AFAR_NOTE}"), (
            box.prompt(PARSER, 2)
        )
        landed = box.line(PARSER)
        assert landed is not None and len(landed) == 2, landed
        box.until(lambda: not box.folder(PARSER).exists(), lambda: box.held())

        # Refused, and main does not move: a note with no words, a note to a landed line, a reject of a line that is
        # not landed, and a reject with no spec.
        before = box.main()
        for args in (
            ["note", PARSER],
            ["note", PARSER, "late"],
            ["reject", ELSEWHERE],
            ["reject"],
        ):
            code, said = box.hand(*args)
            assert code == cli.EXIT_REFUSED, (args, code, said)
        assert box.main() == before, box.line(PARSER)
        assert box.line(PARSER) == landed, box.line(PARSER)

        # A reject sends the landed line back to ready, its note appended to the spec in the same commit; the next
        # build takes it again and lands it anew.
        code, said = box.hand("reject", PARSER, *WHY.split())
        assert code == 0, said
        assert box.line(PARSER) == ["ready"], box.line(PARSER)
        assert _subject(box) == f"{PARSER} sent back on {BOX}: {WHY}", _subject(box)
        text = _git("--git-dir", str(box.remote), "show", f"main:specs/{PARSER}.md")
        assert text.endswith(f"## Sent back by hand\n\n{WHY}"), text
        box.until(
            lambda: (
                (w := box.line(PARSER)) is not None and w[0] == "landed" and w != landed
            ),
            lambda: (box.line(PARSER), box.held(), box.model_calls()),
        )
        assert box.called("claude", PARSER) == 3, box.model_calls()
    finally:
        _end_ours(box.tmp)

    # The README names both verbs on its `rudnik retry` line and grows by no line.
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert len(readme.splitlines()) == README_LINES, len(readme.splitlines())
    retry_lines = [
        row for row in readme.splitlines() if row.startswith("rudnik retry <spec>")
    ]
    assert len(retry_lines) == 1, retry_lines
    assert "rudnik note <spec>" in retry_lines[0], retry_lines
    assert "rudnik reject <spec>" in retry_lines[0], retry_lines


def test_a_note_leaves_a_stop_made_here_and_a_reject_keeps_its_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        f"specs/{PARSER}.md": _spec(PARSER, "001.txt"),
        order.ORDER: f"next 3\n{PARSER} ready\n{GONE} landed {LANDED_SHA}\n",
    }
    box = _Hand(tmp_path, files, capsys, monkeypatch)
    try:
        # A tick takes the spec; it is stopped here before any builder starts, and the stop's push failed.
        _ = box.tick()
        claim = _claim(box, PARSER)
        f = box.feature(PARSER)
        _stopped_unpushed(f, STOPPED_WHY)
        stopped = box.stopped(PARSER)

        # A note given elsewhere reaches this box: its ruling is added and the stop made here stands; the line reads
        # building again, so the stop is pushed after, and no builder ever starts.
        box.set_line({PARSER: [BOX, "noted", claim, *AFAR_NOTE.split()]})
        _ = box.step()
        status = box.status(PARSER)
        assert status.get("rulings") == [AFAR_NOTE], status
        assert status.get("stopped") == stopped, status
        assert "child" not in status and "ending" not in status, status
        box.until(
            lambda: box.line(PARSER) == [BOX, "stopped", claim, *STOPPED_WHY.split()],
            lambda: (box.line(PARSER), box.status(PARSER)),
        )
        status = box.status(PARSER)
        assert status.get("rulings") == [AFAR_NOTE], status
        assert status.get("stopped") == stopped, status
        assert box.called("claude", PARSER) == 0, box.model_calls()

        # A landed line with no spec file on main has nowhere to carry a note: the reject is refused and nothing is
        # sent back. Alone, it sends the line back to ready.
        before = box.main()
        code, said = box.hand("reject", GONE, *WHY.split())
        assert code == cli.EXIT_REFUSED, (code, said)
        assert f"specs/{GONE}.md" in said, said
        assert box.main() == before, box.line(GONE)
        assert box.line(GONE) == ["landed", LANDED_SHA], box.line(GONE)
        code, said = box.hand("reject", GONE)
        assert code == 0, said
        assert box.line(GONE) == ["ready"], box.line(GONE)
        assert _subject(box) == f"{GONE} sent back on {BOX}", _subject(box)
    finally:
        _end_ours(box.tmp)
