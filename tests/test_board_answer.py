"""`rudnik answer` answers the planner's question from the command line (spec 323).

The board plug-in installed as `uv tool install --with` would, and one home of tests/test_board.py's `_Home` on a kit
remote; a clone commits two plan lines with the question plan.py writes under each, as the planner does."""

import os
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_board import (  # pyright: ignore[reportImplicitRelativeImport, reportPrivateUsage]
    _git,
    _Home,
)

from rudnik import cli, order, plan

STORE = "A line about the store"
PORT = "A line about the port"


def test_rudnik_answer_lists_the_open_questions_and_answers_the_one_it_is_told(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tmp = tmp_path.resolve()
    site = tmp / "site"
    site.mkdir()
    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
    remote = kit.remote(
        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
    )
    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
    store = plan._comment("Which store keeps the data?", ["sqlite", "plain files"])  # pyright: ignore[reportPrivateUsage]
    port = plan._comment("Which port?", ["8787", "8080"])  # pyright: ignore[reportPrivateUsage]

    def asked(read: Callable[[str], str | None]) -> dict[str, str]:
        kept = read(plan.PLAN) or ""
        return {plan.PLAN: f"{kept}- [ ] {STORE}\n{store}\n- [ ] {PORT}\n{port}\n"}

    with home.use():
        asker = kit.clone(remote, tmp / "asker", dict(os.environ))
        assert order.commit(asker, asked, "plan: two lines the planner asked about")
        _ = capsys.readouterr()

        # No words: the open questions, numbered, without the comment's marks or hint.
        assert cli.main(["answer", home.name]) == 0
        listed = capsys.readouterr().out.splitlines()
        assert len(listed) == 2, listed
        assert listed[0].startswith(
            f"1. {STORE}: Which store keeps the data? (a) sqlite"
        )
        assert listed[1].startswith(f"2. {PORT}: Which port? (a) 8787"), listed
        assert all(
            "-->" not in each and "Change the line" not in each for each in listed
        )

        # Refused, and main never moves: two are open and no --line, a --line past them, a project that is not here,
        # a bare --line, a --line that is not ASCII digits, one too long to be a line.
        before = _git(remote, "rev-parse", "main")
        for args in (
            [home.name, "sqlite"],
            [home.name, "--line", "3", "sqlite"],
            ["elsewhere", "sqlite"],
            [home.name, "--line"],
            [home.name, "--line", "²", "sqlite"],
            [home.name, "--line", "9" * 5000, "sqlite"],
        ):
            assert cli.main(["answer", *args]) == cli.EXIT_REFUSED, args
            assert _git(remote, "rev-parse", "main") == before, args
        assert "2 questions are open" in capsys.readouterr().err

        # --line 2 answers the second; the one left is then answered without --line.
        assert cli.main(["answer", home.name, "--line", "2", "8080"]) == 0
        assert cli.main(["answer", home.name, "plain", "files"]) == 0
        lines = _git(remote, "show", f"main:{plan.PLAN}").splitlines()
        assert f"- [ ] {PORT} (answer: 8080)" in lines, lines
        assert f"- [ ] {STORE} (answer: plain files)" in lines, lines
        assert not any(each.startswith(plan.ASKS) for each in lines), lines
        _ = capsys.readouterr()
        assert cli.main(["answer", home.name, "sqlite"]) == cli.EXIT_REFUSED
        assert "no open question" in capsys.readouterr().err
