"""The review's edges (spec 023): an answer of any shape is checked, never crashed on, and a stalled fetch of main
costs the review its main, never the review."""

import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_review import BUILT_LINE, FOUND, _feature
from test_role import _calls, _fake, _prompt, _say

from rudnik import project


def test_an_answer_that_is_no_object_is_a_fault_not_a_crash() -> None:
    review = importlib.import_module("rudnik.review")
    for answer in ([], None, "findings", 7, [{"findings": []}]):
        got = review.check(answer)
        assert len(got) == 1, (answer, got)
        assert "not a JSON object" in got[0], (answer, got)


def test_a_fetch_of_main_that_stalls_still_reviews_from_the_start(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    f, _ = _feature(tmp_path, capsys, monkeypatch)
    review = importlib.import_module("rudnik.review")
    _fake(tmp_path, "claude", _say('{"findings": []}'))
    _fake(tmp_path, "codex", _say(FOUND))

    def stalled(name: str) -> None:
        raise subprocess.TimeoutExpired(
            ["git", "-C", name, "fetch"], project.GIT_TIMEOUT_SECONDS
        )

    monkeypatch.setattr(project, "fetch", stalled)
    line, record = review.run(f)
    assert line.startswith("findings"), line
    assert record is None, record
    assert _calls(tmp_path, "codex") == 1
    assert BUILT_LINE in _prompt(tmp_path, "codex", 1)


def test_a_finding_written_over_several_lines_is_one_line_of_the_brief(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    f, _ = _feature(tmp_path, capsys, monkeypatch)
    review = importlib.import_module("rudnik.review")
    broken = {
        "severity": "BUG",
        "file": "rivets.py",
        "line": 1,
        "claim": "Fails on empty input\nsecond line",
        "scenario": 'parse("")\nand then',
    }
    note = {**broken, "severity": "NOTE", "claim": "a note\nover two lines"}
    _fake(tmp_path, "claude", _say('{"findings": []}'))
    _fake(tmp_path, "codex", _say(json.dumps({"findings": [broken, note]})))
    line, _ = review.run(f)
    assert line.splitlines() == [
        "findings",
        'rivets.py:1 BUG Fails on empty input; second line (parse(""); and then)',
        "not blocking:",
        'rivets.py:1 NOTE a note; over two lines (parse(""); and then)',
    ], line
