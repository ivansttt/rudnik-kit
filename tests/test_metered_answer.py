"""Only `y` says yes to a metered key at `rudnik init` (spec 030): every other answer leaves it off."""

import io
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rudnik.verbs import init

DEFAULT_CALLS = 50


@pytest.mark.parametrize(
    ("typed", "use"),
    [
        ("y\n", True),
        ("yes\n", False),
        ("Y\n", False),
        ("n\n", False),
        ("\n", False),
        ("", False),
    ],
)
def test_only_y_is_a_yes_to_a_metered_key(
    typed: str, use: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(typed))
    answer = init.metered_answer("deepseek", None, yes=False)
    assert answer == {"use": use, "calls_day": DEFAULT_CALLS}


def test_an_old_answer_is_carried_and_not_asked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("y\n"))
    old: dict[str, object] = {"seats": {"deepseek": {"use": False, "calls_day": 7}}}
    assert init.metered_answer("deepseek", old, yes=False) == {
        "use": False,
        "calls_day": 7,
    }
    assert sys.stdin.read() == "y\n", "init asked although an answer was saved"
