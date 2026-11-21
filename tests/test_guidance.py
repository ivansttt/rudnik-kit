"""Spec 152: CLAUDE.md says it is for builders in a sandbox.

An agent a stranger points at a checkout opens AGENTS.md first. That file is a link to CLAUDE.md, written for the kit's own
builder working one spec in a sandbox (no push, no merge, the BLOCKED file). Its opening lines must say so and send anyone
installing or using Rudnik to README.md; its outline line is Python's, not Go's; the template's placeholders are gone; and
the file grows by at most two lines over the 46 it had when the build started.
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "AGENTS.md"
OUTLINE = "rg -n '^\\s*(async )?def |^class ' FILE"
LINES_BEFORE = 46


def test_an_agent_opening_agents_md_is_told_it_is_for_builders() -> None:
    # The agent's first read: AGENTS.md, followed through its link.
    assert os.readlink(AGENTS) == "CLAUDE.md", (
        "AGENTS.md is no longer a link to CLAUDE.md"
    )
    text = AGENTS.read_text(encoding="utf-8")
    lines = text.splitlines()

    opening = "\n".join(lines[:6])
    assert "README.md" in opening, (
        f"the first 6 lines do not send a user to README.md:\n{opening}"
    )
    for word in ("builder", "sandbox"):
        assert word in opening, (
            f"the first 6 lines do not say the file is for a {word}:\n{opening}"
        )

    for stale in ("func ", "only things"):
        assert stale not in text, f"{stale!r} is still in CLAUDE.md"
    assert OUTLINE in text, f"the Python outline line {OUTLINE} is not in CLAUDE.md"

    assert len(lines) <= LINES_BEFORE + 2, (
        f"CLAUDE.md has {len(lines)} lines, more than {LINES_BEFORE} + 2"
    )
