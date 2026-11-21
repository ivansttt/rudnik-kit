"""`rudnik plan [project]` runs one cut and prints what it did in one line (spec 035); a name it cannot use is refused.
`rudnik push [project] <file.md>...` numbers, checks and lands specs written by hand (spec 167)."""

import importlib
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_plan import (
    ONE_LINE,
    ONE_PLAN,
    _box,
    _fake,
    _head,
    _pair,
    _project,
    _show,
    _spec,
    _specs_answer,
    _text,
)

# The sources this file tests, opened at collection and in every test: a module imported from a warm __pycache__
# never opens its .py, and the gate's load record names only what was opened (rule 4).
SOURCES = ("rudnik/verbs/plan.py", "rudnik/plan.py")


def _read_sources() -> dict[str, str]:
    return {name: (ROOT / name).read_text(encoding="utf-8") for name in SOURCES}


SOURCE_TEXT = _read_sources()


@pytest.fixture(autouse=True)
def _sources_opened() -> dict[str, str]:
    return _read_sources()


def test_rudnik_plan_cuts_the_one_project_and_says_so_in_one_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _box(tmp_path, monkeypatch)
    cli = importlib.import_module("rudnik.cli")
    bare = _project(tmp_path, "notes", ONE_PLAN)
    _fake(tmp_path, _specs_answer(_spec("a", "alpha-part", [], _pair("alpha-part"))))

    assert cli.main(["plan"]) == 0

    out = capsys.readouterr().out
    assert out == "notes: cut into 001-alpha-part\n", out
    plan = _show(bare, "PLAN.md")
    assert plan is not None
    assert f"{ONE_LINE} <!-- spec 001-alpha-part -->" in plan.splitlines(), plan

    assert cli.main(["plan", "notes"]) == 0
    assert capsys.readouterr().out == "notes: no plan line to cut\n"

    # Specs written by hand land through `rudnik push`, judged by the bar a planner's answer meets (spec 167).
    assert "push" in cli.verb_names(), "push is no verb of the kit"
    _ = (ROOT / "rudnik" / "verbs" / "push.py").read_text(encoding="utf-8")
    depends = "\n## Depends on\n- 001-alpha-part\n"
    beta = tmp_path / "beta-part.md"
    beta.write_text(_text("beta-part", _pair("beta-part")) + depends, encoding="utf-8")
    gamma = tmp_path / "gamma-part.md"
    gamma_text = _text("gamma-part", _pair("gamma-part"))
    gamma.write_text(gamma_text[: gamma_text.index("## Acceptance")], encoding="utf-8")
    before = _head(bare)

    for args, said in (
        ([str(gamma), str(beta)], ("gamma-part", "## Acceptance")),
        ([str(tmp_path / "missing.md")], ("missing.md",)),
    ):
        assert cli.main(["push", *args]) == cli.EXIT_REFUSED, args
        err = capsys.readouterr().err
        assert all(word in err for word in said), err
        assert _head(bare) == before, f"a refused push {args} moved main"

    assert cli.main(["push", str(beta)]) == 0
    assert capsys.readouterr().out == "notes: specs/002-beta-part.md ready\n"
    order = _show(bare, "specs/ORDER.md")
    assert order is not None
    assert {"002-beta-part ready", "next 3"} <= set(order.splitlines()), order
    landed = _show(bare, "specs/002-beta-part.md")
    assert landed is not None
    assert landed.endswith("## Depends on\n- 001-alpha-part\n"), landed


def test_rudnik_push_reads_a_spaced_depends_heading_and_says_each_fault_on_its_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _box(tmp_path, monkeypatch)
    cli = importlib.import_module("rudnik.cli")
    bare = _project(tmp_path, "notes", ONE_PLAN)
    bare_spec = tmp_path / "gamma-part.md"
    _ = bare_spec.write_text("# Gamma\n", encoding="utf-8")
    before = _head(bare)

    assert cli.main(["push", str(bare_spec)]) == cli.EXIT_REFUSED
    lines = capsys.readouterr().err.splitlines()
    for missing in ("## What", "## Acceptance", "## Files"):
        said = [line for line in lines if missing in line]
        assert len(said) == 1, lines
        assert "gamma-part" in said[0], lines
    assert len({line for line in lines if "has no ##" in line}) >= 3, lines
    assert _head(bare) == before

    alpha = tmp_path / "alpha-part.md"
    _ = alpha.write_text(_text("alpha-part", _pair("alpha-part")), encoding="utf-8")
    beta = tmp_path / "beta-part.md"
    spaced = "\n## Depends on \n- alpha-part\n"
    _ = beta.write_text(
        _text("beta-part", _pair("beta-part")) + spaced, encoding="utf-8"
    )

    assert cli.main(["push", str(alpha), str(beta)]) == 0
    out = capsys.readouterr().out
    assert (
        out
        == "notes: specs/001-alpha-part.md ready\nnotes: specs/002-beta-part.md ready\n"
    )
    landed = _show(bare, "specs/002-beta-part.md")
    assert landed is not None
    assert landed.count("## Depends on") == 1, landed
    assert landed.endswith("## Depends on\n- 001-alpha-part\n"), landed


def test_rudnik_plan_refuses_an_unknown_project_two_names_and_a_box_of_two(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _box(tmp_path, monkeypatch)
    cli = importlib.import_module("rudnik.cli")
    _ = _project(tmp_path, "notes", ONE_PLAN)
    _ = _project(tmp_path, "other", ONE_PLAN)
    _fake(tmp_path)

    for args, said in (
        (["plan"], "plan needs a project's name: this box holds notes, other"),
        (["plan", "nowhere"], "no project 'nowhere'"),
        (["plan", "notes", "other"], "plan takes one project at most"),
    ):
        assert cli.main(args) == cli.EXIT_REFUSED, args
        err = capsys.readouterr().err
        assert said in err, err
    calls = tmp_path / "models" / "calls" / "claude"
    assert not list(calls.glob("*.claim")), "a refused plan asked the model"


def test_rudnik_plan_prints_one_line_when_a_seat_says_several(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _box(tmp_path, monkeypatch)
    cli = importlib.import_module("rudnik.cli")
    plan = importlib.import_module("rudnik.plan")
    _ = _project(tmp_path, "notes", ONE_PLAN)
    said = "notes: the planner answered quota claude: quota\ncodex: quota"
    monkeypatch.setattr(plan, "cut", lambda _name: plan.Cut("quota", said))

    assert cli.main(["plan", "notes"]) == 0

    out = capsys.readouterr().out
    assert out == "notes: the planner answered quota claude: quota codex: quota\n", out
