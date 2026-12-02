"""The shipped rankings and the user's [roles] table (spec 009)."""

from pathlib import Path

import pytest

from rudnik import route


def test_a_roles_list_in_the_users_configuration_replaces_the_shipped_one_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RUDNIK_CONFIG", str(tmp_path))
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    (tmp_path / "config.toml").write_text(
        '[roles]\nreview = ["kimi"]\n', encoding="utf-8"
    )
    ranks = route.load_ranks()
    assert ranks["review"] == ["kimi"]
    assert ranks["build"] == [
        "claude",
        "codex",
        "gemini",
        "kimi",
        "cursor-claude",
        "cursor-gpt",
        "deepseek",
    ]


def test_a_roles_list_that_is_not_seat_names_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RUDNIK_CONFIG", str(tmp_path))
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    (tmp_path / "config.toml").write_text("[roles]\nreview = 3\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"roles\.review"):
        route.load_ranks()
