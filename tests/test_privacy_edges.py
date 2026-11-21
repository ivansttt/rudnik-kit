"""Edges of the privacy rules: a name is read whole, in any script, whatever ends it.

Every planted string is built from parts (`{AT}`, `{HOME}`), so this file passes the check it tests.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "privacy", Path(__file__).resolve().parent.parent / "tools" / "privacy.py"
)
assert _SPEC is not None
assert _SPEC.loader is not None
privacy = importlib.util.module_from_spec(_SPEC)
sys.modules["privacy"] = privacy
_SPEC.loader.exec_module(privacy)


def _rules(text: str) -> list[str]:
    line = text.replace("{AT}", "@").replace("{HOME}", "/ho" + "me/")
    return list(privacy.line_rules(line, []))


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        ("{HOME}yo\u0301/code", "home-path"),
        ("{HOME}\u0430\u043d\u044f", "home-path"),
        ("C:\\\\Us" + "ers\\\\bob", "home-path"),
        ("c:\\us" + "ers\\bob", "home-path"),
        ('" alice "{AT}gmail.com', "email"),
        ('email="alice smith"{AT}gmail.com', "email"),
        ('"to \\"a b\\"{AT}gmail.com"', "email"),
        ("o'{AT}gmail.com", "email"),
        ("alice{AT}exa\u0308mple.de", "email"),
        ("alice{AT}example.com\u0301x", "email"),
        ("bob.ivansttt{AT}users.noreply.github.com", "email"),
        ("10.1.2" + ".3", "private-ip"),
        ("192.168" + ".7.0/24", "private-ip"),
        ("AKIA" + "A1B2" * 4, "secret"),
        ("-----BEGIN RSA " + "PRIVATE KEY-----", "secret"),
    ],
)
def test_a_name_is_refused_whatever_it_holds(text: str, rule: str) -> None:
    assert _rules(text) == [rule]


@pytest.mark.parametrize(
    "text",
    [
        "{HOME}<name>/code",
        "{HOME}you.",
        "{HOME}X and {HOME}*/",
        "/Us" + "ers/user)",
        "\u201cbob{AT}sub.example.org\u201d, kit{AT}host.test",
        "`{AT}pytest.mark.skip`, pkg{AT}1.2.3, a{AT}b.T",
        "<12+ivansttt{AT}users.noreply.github.com>",
        "EMAIL=ivansttt{AT}users.noreply.github.com",
        "1.10.0" + ".0.1, 172.32.0" + ".1, 10.0.0" + ".0/8",
        "a host ending in `.ts.net`",
    ],
)
def test_a_placeholder_or_an_example_passes(text: str) -> None:
    assert _rules(text) == []


def test_a_private_word_in_a_path_is_never_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    words = tmp_path / "words"
    _ = words.write_text("# a comment\n\nzelv(oran\n", encoding="utf-8")
    monkeypatch.setenv("RUDNIK_PRIVATE_WORDS", str(words))
    monkeypatch.chdir(tmp_path)
    _ = Path("notes-zelv(oran.md").write_text("clean\n", encoding="utf-8")
    assert privacy.main(["notes-zelv(oran.md"]) == 1
    out = capsys.readouterr()
    assert out.out == "notes-***.md:0: private-list\n"
    assert "zelv" not in out.err
