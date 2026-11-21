"""A case the review found for spec 009: seats as discovery finds them, with no models."""

from dataclasses import asdict

from rudnik import route
from rudnik.seats import Seat

RANKS = {
    "build": ["claude", "codex", "kimi", "deepseek"],
    "review": ["codex", "kimi", "deepseek", "claude"],
    "plan": ["claude", "codex", "kimi", "deepseek"],
    "second": ["deepseek", "kimi", "codex", "claude"],
}


def _found(family: str) -> dict[str, object]:
    """A seat as spec 006 finds it: no models, no switch."""
    seat = Seat(
        family=family,
        writes=True,
        metered=False,
        via="cli",
        version="1.0",
        state="ready",
        need="",
        pinned=True,
    )
    return asdict(seat)


def test_a_discovered_seat_takes_the_vendor_tables_id_for_the_role() -> None:
    pair = {"claude": _found("anthropic"), "codex": _found("openai")}
    build = route.choices("build", pair, RANKS)
    assert build == [
        route.Choice("claude", "claude-opus-5-5", "anthropic"),
        route.Choice("codex", "gpt-6.1-sol", "openai"),
    ]
    review = route.choices("review", pair, RANKS, authors=("anthropic",))
    assert review == [route.Choice("codex", "gpt-6.1-sol", "openai")]
