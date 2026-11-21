"""A paused reason names only a seat that could take the job: a family that wrote the branch never reviews it (spec 45)."""

from rudnik import route

SOON = 1_800_000_000.0
LATE = SOON + 90_000.0
RANKS = {"build": ["claude", "codex"], "review": ["codex", "claude"]}
AUTHORS = ("anthropic",)


def _seat(family: str) -> dict[str, object]:
    roles = ("build", "review")
    return {
        "family": family,
        "writes": True,
        "state": "ready",
        "use": True,
        "models": dict.fromkeys(roles, f"{family}-model"),
    }


PAIR = {"claude": _seat("anthropic"), "codex": _seat("openai")}


def _why(role: str, paused: dict[str, tuple[float, str]]) -> tuple[str, str]:
    got = route.why_none(role, PAIR, RANKS, authors=AUTHORS, paused=paused)
    assert got is not None
    return got


def test_a_review_waits_only_for_a_family_that_did_not_write() -> None:
    # Claude wrote the branch, so only Codex may review it: Codex paused means the review is paused.
    alone = _why("review", {"codex": (LATE, "usage limit")})
    assert alone[0] == "paused"
    assert "codex" in alone[1]
    # Claude back sooner frees nothing: the line still names Codex's return.
    both = _why(
        "review", {"claude": (SOON, "usage limit"), "codex": (LATE, "usage limit")}
    )
    assert both == alone


def test_a_build_waits_only_for_a_builder_that_leaves_a_reviewer() -> None:
    # After Claude wrote, Codex leaves no reviewer, so Codex back sooner frees nothing.
    claude_out = {"claude": (LATE, "usage limit")}
    both = _why("build", {**claude_out, "codex": (SOON, "usage limit")})
    assert both[0] == "paused"
    assert "claude" in both[1]
    moved = _why(
        "build", {"claude": (SOON, "usage limit"), "codex": (LATE, "usage limit")}
    )
    assert moved[0] == "paused"
    assert "claude" in moved[1]
    assert moved[1] != both[1], "the line does not name Claude's return"
    waiting = _why("build", claude_out)
    assert waiting[0] == "no-reviewer"
    assert "claude" in waiting[1]
