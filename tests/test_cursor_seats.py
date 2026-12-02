"""Cursor's CLI is two seats of two families (spec 369): one Cursor key builds with one family and reviews with the other.

The walk stands on tests/test_doctor.py's box (the kit's home, the fake podman, Claude's token in keys.env and the
kit's scripted `claude`) and adds a `cursor-agent`: the kit's model behind a shim that prints 2026.12.02-5c6ebdc for
`--version`. Each scripted answer first keeps, under tmp/seen/<n>/key, the CURSOR_API_KEY its call saw. `rudnik init
--yes` finds both seats once the key is in keys.env, `rudnik doctor` proves each, a review of Claude's branch goes to
cursor-gpt until the key is logged out, and then both seats on that key are paused, never shortening a longer pause.
"""

import importlib
import re
import shlex
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from rudnik import conf, creds, image, quota, review, role, route, seats

box = importlib.import_module("test_doctor")
kit = importlib.import_module("kit")

VERSION = "2026.12.02-5c6ebdc"
KEY = "kit-cursor-key"
SEATS = {"cursor-claude": ("anthropic", "opus"), "cursor-gpt": ("openai", "gpt-5")}
FLAGS = ["-p", "--force", "--trust", "--sandbox", "disabled", "--model"]
REVIEW_PROMPT = "Review this diff. Answer one JSON object."
LOGGED_OUT = (
    "Error: Authentication required. Please run 'agent login' first, "
    "or set CURSOR_API_KEY environment variable."
)
NEED = "put a User API Key from cursor.com/dashboard in"
TARBALL = (
    f"https://downloads.cursor.com/lab/{VERSION}/linux/$arch/agent-cli-package.tar.gz"
)
GRANT = "tests/grants/369-cursor-cli-is-two-seats-of-two-families.txt"
FRAGMENT = "rudnik/vendors.toml.d/369-cursor-cli-is-two-seats.toml"
QUOTA_BEFORE = 338
DETECT_BEFORE = 210
README_LINES = 152
README_CURSOR = (
    "| cursor-claude, cursor-gpt | a User API Key from cursor.com/dashboard (in `CURSOR_API_KEY`): "
    "one key, two seats, families anthropic and openai; logged out, both pause |"
)
README_METERED = "Cursor reads out no usage left, so each of its two seats is metered."
RANKS = {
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
}


def _keeps(seen: Path, n: int, then: str) -> str:
    """Answer n: keep the CURSOR_API_KEY it saw under seen/<n>/key, then run then (sh, mkdir and printf alone)."""
    where = shlex.quote(str(seen / str(n)))
    return (
        f'mkdir -p {where}\nprintf %s "${{CURSOR_API_KEY-unset}}" > {where}/key\n{then}'
    )


def _cursor(tmp: Path, *answers: str) -> None:
    """tmp/bin/cursor-agent: prints VERSION for --version, else is the kit's model with these answers."""
    real = kit.model(tmp / "models", "cursor-agent", *answers)
    shim = tmp / "bin" / "cursor-agent"
    _ = shim.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = "--version" ]; then echo {VERSION}; exit 0; fi\n'
        f'exec {shlex.quote(str(real))} "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)


def _listed() -> conf.Table:
    """found.toml's [seats], which must be a table."""
    found = conf.found()
    listed = found.get("seats")
    assert conf.is_table(listed), found
    return listed


def _saw(seen: Path, n: int) -> str:
    return (seen / str(n) / "key").read_text(encoding="utf-8")


def test_one_cursor_key_builds_with_one_family_and_reviews_with_the_other(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tmp = tmp_path.resolve()
    _ = box._box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={box.CLAUDE_TOKEN}\n")
    box._fake(tmp, "claude", *[box.OK] * box.ANSWERS)
    # The key is keys.env's alone, never the host's environment.
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    seen = tmp / "seen"
    logged_out = f"echo {shlex.quote(LOGGED_OUT)} >&2\nexit 1"
    _cursor(
        tmp,
        _keeps(seen, 1, "echo ok"),
        _keeps(seen, 2, "echo ok"),
        _keeps(seen, 3, "echo '{\"findings\": []}'"),
        _keeps(seen, 4, logged_out),
    )

    # No key: neither seat is listed, though cursor-agent is on PATH.
    box._quiet(capsys, monkeypatch, "init", "--yes")
    listed = _listed()
    assert "cursor-claude" not in listed and "cursor-gpt" not in listed, listed

    # The key in keys.env: two ready seats of two families, metered and off until a yes, at the version with its hash.
    keys = seats.keys_path()
    _ = keys.write_text(
        keys.read_text(encoding="utf-8") + f"CURSOR_API_KEY={KEY}\n", encoding="utf-8"
    )
    box._quiet(capsys, monkeypatch, "init", "--yes")
    listed = _listed()
    for name, (family, _) in SEATS.items():
        seat = listed.get(name)
        assert conf.is_table(seat), (name, listed)
        assert seat["state"] == "ready", (name, seat)
        assert seat["family"] == family, (name, seat)
        assert seat["version"] == VERSION, (name, seat)
        assert seat["metered"] is True, (name, seat)
        assert seat["use"] is False, (name, seat)
        assert seat["writes"] is True, (name, seat)
    # The image installs the one binary once, from the host's version's own tarball.
    built = image.containerfile(seats.found())
    assert built.count(TARBALL) == 1, built

    # A yes for both: doctor proves each with one call, and Claude has a reviewer of another family on the same key.
    mine = conf.mine_path()
    before = mine.read_text(encoding="utf-8") if mine.exists() else ""
    box.walk.write_private(
        mine,
        before
        + "\n[seats.cursor-claude]\nuse = true\n\n[seats.cursor-gpt]\nuse = true\n",
    )
    _, lines, said = box._doctor(capsys, monkeypatch)
    for name, (_, model) in SEATS.items():
        assert f"ok seat-{name}: {model} answered" in lines, said
    assert "ok families: claude builds, cursor-gpt reviews" in lines, said
    calls = box._calls(tmp, "cursor-agent")
    assert sorted(argv for argv, _ in calls) == sorted(
        [[*FLAGS, "opus"], [*FLAGS, "gpt-5"]]
    ), (calls, said)
    assert [_saw(seen, 1), _saw(seen, 2)] == [KEY, KEY], said

    # A review of Claude's branch, in review.py's own box, goes to cursor-gpt, and its one JSON object is the answer.
    tree = conf.state_dir() / "tree"
    tree.mkdir()
    homes = conf.state_dir() / "homes"
    homes.mkdir()
    boxed = creds.box(tree, "read", homes, "review")
    got = role.ask(
        "review",
        REVIEW_PROMPT,
        cwd=tree,
        authors=("anthropic",),
        check=review.check,
        box=boxed,
    )
    assert got.state == "ok", got
    assert (got.seat, got.family, got.model) == ("cursor-gpt", "openai", "gpt-5"), got
    assert got.answer == {"findings": []}, got

    # The key is logged out: both seats on it are paused with the way to put a key in, and Claude is not.
    again = role.ask(
        "review",
        REVIEW_PROMPT,
        cwd=tree,
        authors=("anthropic",),
        check=review.check,
        box=boxed,
    )
    assert again.state == "wait", again
    paused = quota.paused(time.time())
    for name in SEATS:
        assert name in paused, (name, paused)
        assert NEED in paused[name][1], (name, paused)
    assert "claude" not in paused, paused
    assert [_saw(seen, 3), _saw(seen, 4)] == [KEY, KEY], paused

    # A logged-out sibling never shortens a longer pause: the seat spent until tomorrow keeps its own.
    now = time.time()
    quota.pause("cursor-claude", "quota", "usage limit reached", now, until=now + 86400)
    quota.pause("cursor-gpt", "login", "authentication required", now)
    held = quota.pauses(now)
    assert held["cursor-claude"] == (now + 86400, "quota", "usage limit reached"), held
    assert held["cursor-gpt"][1] == "login", held

    # The shipped rankings place both seats in each role.
    ranks = route.load_ranks()
    assert {name: ranks[name] for name in RANKS} == RANKS, ranks

    # README names both seats and says why both are metered.
    rows = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    assert len(rows) == README_LINES, len(rows)
    assert README_CURSOR in rows, "README has no cursor row"
    assert any(README_METERED in row for row in rows), "README does not say why"

    # The spec's line grant is its own file: one line, granting exactly the lines it adds under rudnik/.
    def _count(path: str) -> int:
        return (ROOT / path).read_bytes().count(b"\n")

    added = (
        _count(FRAGMENT)
        + sum(
            1
            for row in (ROOT / "rudnik" / "roles.toml")
            .read_text(encoding="utf-8")
            .splitlines()
            if re.match(r'\s*"cursor-(claude|gpt)",', row)
        )
        + _count("rudnik/quota.py")
        - QUOTA_BEFORE
        + _count("rudnik/detect.py")
        - DETECT_BEFORE
    )
    grant = (ROOT / GRANT).read_text(encoding="utf-8").splitlines()
    assert grant == [f"rudnik +{added} Cursor CLI is two seats of two families"], (
        grant,
        added,
    )

    # Spec 006's pinning has four exceptions among the shipped tables now: Cursor's two names, which Cursor moves.
    shipped = importlib.import_module("rudnik.vendors").load()
    unpinned = {name for name, entry in shipped.items() if entry.get("pinned") is False}
    assert unpinned == {"deepseek", "kimi", "cursor-claude", "cursor-gpt"}, unpinned
