"""Beyond the locked walk: every module of `rudnik.verbs` is a verb, and a refusal is one stderr line."""

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

cli = importlib.import_module("rudnik.cli")
verbs = importlib.import_module("rudnik.verbs")

UNDERSCORED = '''"""Answer from a module whose name begins with an underscore."""


def main(args: list[str]) -> int:
    print("underscored", *args)
    return 0
'''

MULTILINE = '''"""Refuse with a reason that spans lines."""

from rudnik import cli


def main(args: list[str]) -> int:
    raise cli.Refused("first\\nsecond\\r\\n  third")
'''


@pytest.fixture
def extra_verbs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "_underscored.py").write_text(UNDERSCORED, encoding="utf-8")
    (tmp_path / "multiline.py").write_text(MULTILINE, encoding="utf-8")
    monkeypatch.setattr(verbs, "__path__", [*verbs.__path__, str(tmp_path)])
    for name in ("rudnik.verbs._underscored", "rudnik.verbs.multiline"):
        monkeypatch.delitem(sys.modules, name, raising=False)


@pytest.mark.usefixtures("extra_verbs")
def test_a_module_beginning_with_an_underscore_is_listed_and_runs(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main([]) == 0
    listed = capsys.readouterr().out.splitlines()
    assert any(line.startswith("_underscored ") for line in listed), listed

    assert cli.main(["_underscored", "x"]) == 0
    assert capsys.readouterr().out.strip() == "underscored x"


@pytest.mark.usefixtures("extra_verbs")
def test_a_reason_with_newlines_is_one_stderr_line(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["multiline"]) == cli.EXIT_REFUSED
    assert capsys.readouterr().err.splitlines() == ["rudnik: first second third"]


def test_an_unknown_verb_with_a_newline_is_one_stderr_line(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["no\nsuch"]) == cli.EXIT_REFUSED
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1, err
    assert err[0].startswith("rudnik: no verb"), err
