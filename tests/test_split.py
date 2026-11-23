"""A spec stopped three times is split by the planner (spec 255): spec 036's walk, `rudnik run --once` a new process
each time, over a project with no PLAN.md whose ledger holds a spec's three stops on this box.

The fakes are test_plan_tick's: the fake `claude` answers a plan call (a detached tree) from the test's answer file,
and the kit's `rudnik` notes every start, so the cuts the loop started are counted by the lines `plan <project>`."""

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
    _Box,  # pyright: ignore[reportPrivateUsage]
    _end_ours,  # pyright: ignore[reportPrivateUsage]
    _until,  # pyright: ignore[reportPrivateUsage]
)
from test_plan_tick import (  # pyright: ignore[reportImplicitRelativeImport]
    _answer,  # pyright: ignore[reportPrivateUsage]
    _cuts,  # pyright: ignore[reportPrivateUsage]
    _fakes,  # pyright: ignore[reportPrivateUsage]
    _show,  # pyright: ignore[reportPrivateUsage]
    _spec_text,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import feature, order, project

BIG = "001-too-big-to-land"
TWICE = "002-stopped-twice-and-by-hand"
ONE, TWO = "003-big-part-one", "004-big-part-two"


def test_a_spec_stopped_three_times_is_split_by_the_planner_and_withdrawn(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from rudnik import split

    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "true"\n',
        f"specs/{BIG}.md": _spec_text(
            "too-big-to-land", ["big.txt", "tests/test_big.py"]
        ),
        f"specs/{TWICE}.md": _spec_text(
            "stopped-twice-and-by-hand", ["twice.txt", "tests/test_twice.py"]
        ),
        order.ORDER: f"next 3\n{BIG} ready\n{TWICE} ready\n",
    }
    box = _Box(tmp_path, files, capsys, monkeypatch)
    try:
        starts = _fakes(box, cut_sleeps=False)
        none: list[str] = []
        parts = [
            {
                "id": "a",
                "slug": "big-part-one",
                "needs": none,
                "text": _spec_text("big-part-one", ["big.txt", "tests/test_big.py"]),
            },
            {
                "id": "b",
                "slug": "big-part-two",
                "needs": ["a"],
                "text": _spec_text("big-part-two", ["big2.txt", "tests/test_big2.py"]),
            },
        ]
        _answer(box, {"specs": parts})

        # 001 stopped three times on this box; 002 three times too, one of them by hand.
        box.set_line(
            {
                BIG: [BOX, "stopped", "c1", "red", "three"],
                TWICE: [BOX, "stopped", "c2", "by", "hand"],
            }
        )
        for n in range(3):
            feature.log(
                box.name,
                BIG,
                "stop",
                code="rounds",
                why=f"red {n}",
                round=2,
                claim="c1",
                stopped=n,
            )
        for n, code in enumerate(("rounds", "no-commit", "by-hand")):
            feature.log(
                box.name,
                TWICE,
                "stop",
                code=code,
                why=f"{code} {n}",
                round=2,
                claim="c2",
                stopped=n,
            )
        project.fetch(box.name)
        assert split.due(box.name) == BIG

        # The loop's cut child puts 001 to the planner: its parts are added ready and its line withdrawn, in one commit.
        said: list[str] = []
        assert _until(
            lambda: box.line(BIG) == ["withdrawn"], lambda: said.append(box.tick())
        ), (
            box.line(BIG),
            said[-3:],
            starts.read_text(encoding="utf-8"),
            box.records(BIG, "cut"),
        )
        listed = order.Order(_show(box, order.ORDER) or "").specs()
        assert ONE in listed and TWO in listed, listed
        assert (box.line(TWICE) or [])[:2] == [BOX, "stopped"], box.line(TWICE)
        two = _show(box, f"specs/{TWO}.md") or ""
        assert (
            two.startswith("# The big-part-two") and f"## Depends on\n- {ONE}" in two
        ), two
        cuts = [
            record for record in feature.records(box.name) if record["kind"] == "cut"
        ]
        assert len(cuts) == 1, cuts
        assert cuts[0]["spec"] == BIG, cuts
        assert cuts[0]["specs"] == [ONE, TWO] and cuts[0]["question"] is None, cuts
        assert box.model_calls().count("claude plan") == 1, box.model_calls()

        # Its cut record names 001: two more ticks ask the planner nothing more.
        _ = box.tick()
        _ = box.tick()
        project.fetch(box.name)
        assert split.due(box.name) is None
        assert _cuts(starts, box.name) == 1, starts.read_text(encoding="utf-8")
        assert box.model_calls().count("claude plan") == 1, box.model_calls()

    finally:
        _end_ours(box.tmp)
