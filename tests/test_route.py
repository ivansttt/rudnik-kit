"""A role goes to the best usable seat of another family: one pure function answers who does a job now (spec 009)."""

import sys
import tomllib
from collections.abc import Iterable
from pathlib import Path
from typing import Protocol, cast

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Each seat's family, whether it is billed by use, and the vendor table's id for each role.
VENDORS: dict[str, tuple[str, bool, dict[str, str]]] = {
    "claude": (
        "anthropic",
        False,
        {
            "build": "claude-opus-5-5",
            "review": "claude-opus-5-5",
            "plan": "claude-opus-5-5",
        },
    ),
    "codex": (
        "openai",
        False,
        {"build": "gpt-5.1-codex", "review": "gpt-5.1-codex", "plan": "gpt-5.1-codex"},
    ),
    "kimi": (
        "moonshot",
        False,
        {
            "build": "kimi-k2-0905-preview",
            "review": "kimi-k2-0905-preview",
            "plan": "kimi-k2-0905-preview",
        },
    ),
    "deepseek": (
        "deepseek",
        True,
        {
            "build": "deepseek-chat",
            "review": "deepseek-reasoner",
            "plan": "deepseek-chat",
        },
    ),
}

ROLES = ("build", "review", "plan", "second")
UNTIL = 1_800_000_000.0


class _Choice(Protocol):
    @property
    def seat(self) -> str: ...
    @property
    def model(self) -> str: ...
    @property
    def family(self) -> str: ...


def _seat(name: str, state: str) -> dict[str, object]:
    """A seat as a plain dictionary: what spec 006 finds, with its switch and the vendor table's ids."""
    family, metered, models = VENDORS[name]
    return {
        "family": family,
        "writes": True,
        "metered": metered,
        "via": "key" if name in ("kimi", "deepseek") else "cli",
        "version": "1.0",
        "state": state,
        "need": "" if state == "ready" else "a login",
        "pinned": name != "deepseek",
        "use": True,
        "models": dict(models),
    }


def _box(*names: str, needs: str = "") -> dict[str, dict[str, object]]:
    return {name: _seat(name, "needs" if name == needs else "ready") for name in names}


def _names(choices: Iterable[_Choice]) -> list[str]:
    return [choice.seat for choice in choices]


def _shipped_ranks() -> dict[str, list[str]]:
    text = (ROOT / "rudnik" / "roles.toml").read_text(encoding="utf-8")
    table: dict[str, object] = tomllib.loads(text)
    ranks: dict[str, list[str]] = {}
    for role in ROLES:
        listed = table.get(role)
        assert isinstance(listed, list), role
        ranks[role] = [str(seat) for seat in cast("list[object]", listed)]
    return ranks


def test_a_role_goes_to_the_best_usable_seat_of_another_family(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Pure means pure: no configuration or state of the user's is read on the way.
    monkeypatch.setenv("RUDNIK_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    # Imported here, so that main without the module fails this test rather than its collection.
    from rudnik import route

    ranks = _shipped_ranks()
    assert ranks == {
        "build": [
            "claude",
            "codex",
            "gemini",
            "kimi",
            "cursor-claude",
            "cursor-gpt",
            "deepseek",
        ],
        "review": [
            "codex",
            "gemini",
            "kimi",
            "deepseek",
            "cursor-gpt",
            "cursor-claude",
            "local",
            "claude",
        ],
        "plan": [
            "claude",
            "codex",
            "gemini",
            "kimi",
            "cursor-claude",
            "cursor-gpt",
            "deepseek",
        ],
        "second": ["deepseek", "kimi", "codex", "claude"],
    }
    anthropic = ("anthropic",)

    # Claude alone: nothing is built, and the only branch Claude could have is not reviewed.
    alone = _box("claude")
    assert route.choices("build", alone, ranks) == []
    assert route.choices("review", alone, ranks, authors=anthropic) == []

    # Claude and Codex: Claude builds, Codex reviews what Claude wrote; each with its table's id for the role.
    pair = _box("claude", "codex")
    build = route.choices("build", pair, ranks)
    assert _names(build) == ["claude", "codex"]
    assert (build[0].model, build[0].family) == ("claude-opus-5-5", "anthropic")
    review = route.choices("review", pair, ranks, authors=anthropic)
    assert _names(review) == ["codex"]
    assert (review[0].model, review[0].family) == ("gpt-5.1-codex", "openai")

    # Claude and a DeepSeek key: DeepSeek reviews; with the key switched off the box has one family.
    keyed = _box("claude", "deepseek")
    review = route.choices("review", keyed, ranks, authors=anthropic)
    assert _names(review) == ["deepseek"]
    assert (review[0].model, review[0].family) == ("deepseek-reasoner", "deepseek")
    keyed["deepseek"]["use"] = False
    assert route.choices("build", keyed, ranks) == []
    assert route.choices("review", keyed, ranks, authors=anthropic) == []

    # Claude paused before anyone wrote: Codex builds, and Claude, when it is back, will review.
    claude_out = {"claude": (UNTIL, "usage limit")}
    assert _names(route.choices("build", pair, ranks, paused=claude_out)) == ["codex"]

    # Claude paused after it wrote: Codex may not build, for Claude is the branch's only other family.
    assert (
        route.choices("build", pair, ranks, authors=anthropic, paused=claude_out) == []
    )
    # With Kimi here Codex goes on (Kimi reviews), and Kimi, which Codex could review, stands behind it.
    trio = _box("claude", "codex", "kimi")
    assert _names(
        route.choices("build", trio, ranks, authors=anthropic, paused=claude_out)
    ) == ["codex", "kimi"]

    # Both families wrote: no review, until a third family is here, and then only it.
    both = ("anthropic", "openai")
    assert route.choices("review", pair, ranks, authors=both) == []
    assert _names(route.choices("review", trio, ranks, authors=both)) == ["kimi"]

    # The reserve: Codex under it moves behind Kimi, whose unread seat stays where it is.
    duo = _box("codex", "kimi")
    under = route.choices("review", duo, ranks, left={"codex": 0.1})
    assert _names(under) == ["kimi", "codex"]
    above = route.choices("review", duo, ranks, left={"codex": 0.5})
    assert _names(above) == ["codex", "kimi"]

    # A seat that needs something is never returned, in any role.
    needy = _box("claude", "codex", "kimi", needs="codex")
    for role in ("build", "review", "plan"):
        got = _names(route.choices(role, needy, ranks))
        assert got and "codex" not in got, (role, got)
    assert _names(route.choices("build", needy, ranks)) == ["claude", "kimi"]
    assert _names(route.choices("review", needy, ranks)) == ["kimi", "claude"]

    # The user's [roles] list replaces the shipped one whole.
    mine = {**ranks, "build": ["codex", "claude"]}
    assert _names(route.choices("build", pair, mine)) == ["codex", "claude"]
    mine = {**ranks, "review": ["kimi"]}
    assert _names(route.choices("review", trio, mine)) == ["kimi"]

    # Two families, every seat paused: nothing to try, in either role.
    all_out = {"claude": (UNTIL, "usage limit"), "codex": (UNTIL + 60, "usage limit")}
    for role in ("build", "review"):
        assert route.choices(role, pair, ranks, paused=all_out) == []
