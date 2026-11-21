"""A plan line that moves down while the model answers is still the one marked (spec 035): text above it stays."""

import shlex
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_plan import (
    HEADING,
    ONE_LINE,
    ONE_PLAN,
    _box,
    _fake,
    _first,
    _pair,
    _plan,
    _project,
    _say,
    _show,
    _spec,
    _specs_answer,
    _subject,
)

ADDED = "A paragraph the user adds while the model answers."
MOVED = ONE_PLAN.replace(f"{HEADING}\n", f"{HEADING}\n\n{ADDED}\n", 1)


def _moving(tmp: Path, bare: Path, then: str) -> str:
    """then, after pushing a paragraph above the plan line, so the line moves down two lines."""
    plan = _show(bare, "PLAN.md")
    assert plan == ONE_PLAN, plan
    return _first(
        bare,
        then,
        tmp / f"w-{bare.name}",
        f"printf '%s' {shlex.quote(MOVED)} > PLAN.md",
        "the user adds a paragraph",
    )


@pytest.mark.parametrize("asks", [False, True], ids=["specs", "question"])
def test_a_line_that_moves_while_the_model_answers_is_edited_where_it_is_now(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, asks: bool
) -> None:
    _box(tmp_path, monkeypatch)
    plan = _plan()
    bare = _project(tmp_path, "moved", ONE_PLAN)
    answer = (
        _say({"question": "Which store?", "options": ["sqlite", "files"]})
        if asks
        else _specs_answer(_spec("a", "alpha-part", [], _pair("alpha-part")))
    )
    _fake(tmp_path, _moving(tmp_path, bare, answer))

    got = plan.cut("moved")

    assert got.state == ("asked" if asks else "specs"), got
    after = _show(bare, "PLAN.md")
    assert after is not None
    lines, was = after.splitlines(), MOVED.splitlines()
    at = was.index(ONE_LINE)
    assert ADDED in lines, after
    if asks:
        assert lines[: at + 1] + lines[at + 2 :] == was, after
        assert lines[at + 1].startswith("<!-- rudnik asks: Which store?"), after
    else:
        assert len(lines) == len(was), after
        assert lines[at] == f"{ONE_LINE} <!-- spec 001-alpha-part -->", after
        assert lines[:at] + lines[at + 1 :] == was[:at] + was[at + 1 :], after


def test_a_dead_claim_replaced_leaves_the_prompt_naming_the_lines_own_heading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _box(tmp_path, monkeypatch)
    plan = _plan()
    bare = _project(tmp_path, "dead", ONE_PLAN, "next 1\ncutting old-box 0123abcd 1\n")
    _fake(tmp_path, _specs_answer(_spec("a", "alpha-part", [], _pair("alpha-part"))))

    got = plan.cut("dead")

    assert got.state == "specs", got
    asked = (tmp_path / "models" / "calls" / "claude" / "1.prompt").read_text(
        encoding="utf-8"
    )
    assert f"Under the heading: {HEADING.removeprefix('## ')}" in asked, asked
    order_text = _show(bare, "specs/ORDER.md")
    assert order_text is not None
    assert "old-box" not in order_text, order_text


def test_an_open_line_added_above_while_the_model_answers_leaves_the_cut_its_own_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _box(tmp_path, monkeypatch)
    plan = _plan()
    bare = _project(tmp_path, "above", ONE_PLAN)
    added = "- [ ] another feature"
    above = ONE_PLAN.replace(f"{ONE_LINE}\n", f"{added}\n{ONE_LINE}\n", 1)
    _fake(
        tmp_path,
        _first(
            bare,
            _specs_answer(_spec("a", "alpha-part", [], _pair("alpha-part"))),
            tmp_path / "w-above",
            f"printf '%s' {shlex.quote(above)} > PLAN.md",
            "the user adds a line above",
        ),
    )

    got = plan.cut("above")

    assert got.state == "specs", got
    after = _show(bare, "PLAN.md")
    assert after == above.replace(
        f"{ONE_LINE}\n", f"{ONE_LINE} <!-- spec 001-alpha-part -->\n", 1
    ), after


TWIN = "- [ ] add export"
TWINS = f"# Plan\n\n## Desktop\n{TWIN}\n## Mobile\n{TWIN}\n"


def test_a_claimed_line_changed_or_gone_while_the_model_answers_is_lost_not_its_twin_under_another_heading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run reads Desktop's line; the user rewrites it, or deletes it, while the model answers. Mobile's line
    has the same text but is not the line read: the run commits nothing and answers lost, for specs and a question."""
    _box(tmp_path, monkeypatch)
    plan = _plan()
    specs = _specs_answer(_spec("a", "alpha-part", [], _pair("alpha-part")))
    question = _say({"question": "Which format?", "options": ["csv", "zip"]})
    cases = [
        ("rewritten", TWINS.replace(TWIN, "- [ ] add CSV export", 1), specs),
        ("deleted", TWINS.replace(f"{TWIN}\n", "", 1), question),
        ("rewritten-asked", TWINS.replace(TWIN, "- [ ] add CSV export", 1), question),
        ("deleted-specs", TWINS.replace(f"{TWIN}\n", "", 1), specs),
    ]
    for name, edited, answer in cases:
        bare = _project(tmp_path, name, TWINS)
        assert edited.count(TWIN) == 1 and edited.index(TWIN) > edited.index(
            "## Mobile"
        )
        _fake(
            tmp_path,
            _first(
                bare,
                answer,
                tmp_path / f"w-{name}",
                f"printf '%s' {shlex.quote(edited)} > PLAN.md",
                f"the user edits Desktop: {name}",
            ),
        )

        got = plan.cut(name)

        assert got.state == "lost", (name, got)
        assert _show(bare, "PLAN.md") == edited, (name, _show(bare, "PLAN.md"))
        assert _show(bare, "specs/001-alpha-part.md") is None, name
        assert _subject(bare) == f"the user edits Desktop: {name}", name
