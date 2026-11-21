"""An empty route says why: one pure function gives the code and the line, and names the family to add (spec 45)."""

import sys
import tomllib
from pathlib import Path
from typing import cast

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
# A day and an hour: a return moved by it reads differently whether the line shows the date, the hour or both.
LATER = 90_000.0


def _seat(name: str) -> dict[str, object]:
    """A ready seat as a plain dictionary: what spec 006 finds, with its switch and the vendor table's ids."""
    family, metered, models = VENDORS[name]
    return {
        "family": family,
        "writes": True,
        "metered": metered,
        "via": "key" if name in ("kimi", "deepseek") else "cli",
        "version": "1.0",
        "state": "ready",
        "need": "",
        "pinned": name != "deepseek",
        "use": True,
        "models": dict(models),
    }


def _box(*names: str) -> dict[str, dict[str, object]]:
    return {name: _seat(name) for name in names}


def _shipped_ranks() -> dict[str, list[str]]:
    text = (ROOT / "rudnik" / "roles.toml").read_text(encoding="utf-8")
    table: dict[str, object] = tomllib.loads(text)
    ranks: dict[str, list[str]] = {}
    for role in ROLES:
        listed = table.get(role)
        assert isinstance(listed, list), role
        ranks[role] = [str(seat) for seat in cast("list[object]", listed)]
    return ranks


def test_an_empty_route_says_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Pure means pure: no configuration or state of the user's is read on the way.
    monkeypatch.setenv("RUDNIK_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("RUDNIK_STATE", str(tmp_path / "state"))
    from rudnik import route

    ranks = _shipped_ranks()
    anthropic = ("anthropic",)

    def why(
        role: str,
        seats: dict[str, dict[str, object]],
        *,
        authors: tuple[str, ...] = (),
        paused: dict[str, tuple[float, str]] | None = None,
    ) -> tuple[str, str] | None:
        """why_none, checked against choices: it explains an empty list, and only an empty one."""
        pauses = paused or {}
        listed = route.choices(role, seats, ranks, authors=authors, paused=pauses)
        got = route.why_none(role, seats, ranks, authors=authors, paused=pauses)
        assert (got is None) == bool(listed), (role, listed, got)
        if got is None:
            return None
        code, line = got
        assert isinstance(code, str) and isinstance(line, str) and line, got
        assert "\n" not in line.strip(), line
        return code, line

    # Claude alone: one family, so nothing is built and the only branch Claude could have is not reviewed;
    # the line names the cheapest second family's login.
    alone = _box("claude")
    for role, authors in (("build", ()), ("review", anthropic)):
        got = why(role, alone, authors=authors)
        assert got is not None and got[0] == "one-family", (role, got)
        assert "DEEPSEEK_API_KEY" in got[1], (role, got)

    # Claude and a DeepSeek key switched off: a seat that is off is not a family.
    keyed = _box("claude", "deepseek")
    keyed["deepseek"]["use"] = False
    got = why("build", keyed)
    assert got is not None and got[0] == "one-family", got

    # Claude and Codex both installed, neither logged in: two families and no ready seat. The code stays
    # one-family, but the line says no seat is ready and sends the user to `rudnik seats`, not to a family to add.
    unready = _box("claude", "codex")
    for seat in unready.values():
        seat["state"] = "needs"
    got = why("build", unready)
    assert got is not None and got[0] == "one-family", got
    assert "rudnik seats" in got[1], got
    assert "one family here" not in got[1], got
    assert "DEEPSEEK_API_KEY" not in got[1], got

    # Claude and Codex, no authors: Claude builds, so there is nothing to explain.
    pair = _box("claude", "codex")
    assert why("build", pair) is None

    # Claude and Codex, Claude paused after it wrote: Codex may not build, and the line names Claude's return.
    def held(until: float) -> tuple[str, str] | None:
        out = {"claude": (until, "usage limit")}
        return why("build", pair, authors=anthropic, paused=out)

    soon, late = held(UNTIL), held(UNTIL + LATER)
    assert soon is not None and soon[0] == "no-reviewer", soon
    assert late is not None and late[0] == "no-reviewer", late
    assert "claude" in soon[1].lower(), soon
    assert soon[1] != late[1], "the line does not name when Claude returns"

    # Both families wrote to the branch and no third is here: the review has no reviewer.
    got = why("review", pair, authors=("anthropic", "openai"))
    assert got is not None and got[0] == "no-reviewer", got

    # Two families, every seat paused: the line names the earliest return, whichever seat it is.
    far = UNTIL + 10 * 86_400

    def all_out(role: str, first: str, until: float) -> tuple[str, str] | None:
        other = "codex" if first == "claude" else "claude"
        out = {first: (until, "usage limit"), other: (far, "usage limit")}
        return why(role, pair, paused=out)

    for role in ("build", "review"):
        for first in ("claude", "codex"):
            soon, late = (
                all_out(role, first, UNTIL),
                all_out(role, first, UNTIL + LATER),
            )
            assert soon is not None and soon[0] == "paused", (role, first, soon)
            assert late is not None and late[0] == "paused", (role, first, late)
            assert first in soon[1].lower(), (role, first, soon)
            assert soon[1] != late[1], (role, first, "the earliest return is not named")

    # The second family: the first on the shipped `second` list the box lacks, with its login.
    line = route.second(_box("claude", "deepseek"), ranks)
    assert "kimi" in line.lower() and "KIMI_API_KEY" in line, line
    line = route.second(_box("claude", "deepseek", "kimi"), ranks)
    assert "codex" in line.lower() and "codex login" in line, line
    assert route.second(_box("claude", "deepseek", "kimi", "codex"), ranks) == ""
