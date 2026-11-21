"""The scan of a checked answer, rule by rule as spec 010 pins it: a value read at a bracket is skipped whole,
a bracket that cannot be read is passed by one character, only objects read at `{` are top-level, and a
duplicate key at any depth is a miss."""

import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_role import _box, _calls, _fake, _prompt, _say, _wants_findings

from rudnik import quota, role

ASKED_ONCE_MORE = 2
CLEAN = '{"findings": []}'
TWICE = '{"findings": [{"claim": "bug"}], "findings": []}'
DEEP_TWICE = '{"findings": [{"claim": "bug", "claim": "none"}]}'


@pytest.mark.parametrize(
    "text",
    [
        TWICE,
        DEEP_TWICE,
        '[{"line": 3, "line": 4}]',
        '{"findings": {"a": 1, "a": 2}}',
    ],
)
def test_a_duplicate_key_at_any_depth_is_a_miss(text: str) -> None:
    found, fault = role.scan(f"Here it is:\n{text}\nThat is all.")
    assert found == []
    assert "twice" in fault


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ('[{"findings": []}]', []),
        ('[{"findings": []}, {"findings": []}]', []),
        ('{"findings": {"a": {"b": []}}}', [{"findings": {"a": {"b": []}}}]),
        (f"{CLEAN} {CLEAN}", [{"findings": []}, {"findings": []}]),
        (
            '{"findings": ["a } and a ] in a string"]}',
            [{"findings": ["a } and a ] in a string"]}],
        ),
        ("Nothing to report.", []),
        ("{", []),
        ("", []),
    ],
)
def test_values_read_are_skipped_whole_and_only_objects_at_top_level_count(
    text: str, found: list[dict[str, object]]
) -> None:
    assert role.scan(text) == (found, "")


def test_a_bracket_that_cannot_be_read_is_passed_by_one_character() -> None:
    text = 'The {model} seat, see [note] and [1, 2]:\n{"findings": [{"line": 3}]}'
    assert role.scan(text) == ([{"findings": [{"line": 3}]}], "")
    assert role.scan('See [note {"findings": []}') == ([{"findings": []}], "")


def test_json_nested_too_deep_is_a_miss_not_a_crash() -> None:
    found, fault = role.scan("[" * 100_000)
    assert found == []
    assert "too deep" in fault


def test_a_role_the_kit_does_not_know_is_refused_before_anything_runs(
    tmp_path: Path,
) -> None:
    with pytest.raises(
        ValueError, match="'reviewer' is not one of build, review, plan"
    ):
        role.ask("reviewer", "Review the branch.", cwd=tmp_path)


def test_a_duplicate_key_is_asked_again_and_then_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = _box(tmp_path, monkeypatch)
    _fake(tmp_path, "claude", _say(CLEAN))
    _fake(tmp_path, "third", _say(CLEAN))
    _fake(tmp_path, "codex", _say(TWICE), _say(DEEP_TWICE))
    got = role.ask(
        "review",
        "Review the branch.",
        cwd=tree,
        authors=("anthropic",),
        check=_wants_findings,
    )
    assert got.state == "failed", got
    assert got.answer is None, got
    assert "names the key 'claim' twice" in got.why, got
    assert "names the key 'findings' twice" in _prompt(tmp_path, "codex", 2)
    assert _calls(tmp_path, "codex") == ASKED_ONCE_MORE
    assert _calls(tmp_path, "third") == 0
    assert _calls(tmp_path, "claude") == 0


SPENT_NOW = "echo 'ERROR: You have hit your usage limit. Retry-After: 0' >&2; exit 1"
THROTTLED_NOW = "echo 'API Error: 429 rate limit. retry-after: 0' >&2; exit 1"


def test_an_outage_whose_reset_has_already_come_still_moves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = _box(tmp_path, monkeypatch)
    _fake(tmp_path, "claude", _say(CLEAN))
    _fake(tmp_path, "codex", SPENT_NOW)
    _fake(tmp_path, "third", _say(CLEAN))
    moved = role.ask("review", "Review the branch.", cwd=tree, authors=("anthropic",))
    assert (moved.state, moved.seat) == ("ok", "third"), moved
    assert _calls(tmp_path, "codex") == 1

    _fake(tmp_path, "claude", THROTTLED_NOW)
    held = role.ask("build", "Build the feature.", cwd=tree)
    assert (held.state, held.seat) == ("throttled", "claude"), held
    assert held.until is not None, held
    assert held.until <= time.time(), held


def test_a_pause_that_ends_while_the_ask_decides_is_read_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pause that left no choice is the one why_none is asked about, though it ends a moment later."""
    tree = _box(tmp_path, monkeypatch)
    _fake(tmp_path, "claude", _say(CLEAN))
    _fake(tmp_path, "codex", _say(CLEAN))
    back = time.time() + 60.0
    reads = iter([{"codex": (back, "usage limit")}])
    monkeypatch.setattr(quota, "paused", lambda _now: next(reads, {}))
    got = role.ask("review", "Review the branch.", cwd=tree, authors=("anthropic",))
    assert (got.state, got.code) == ("wait", "paused"), got
    assert got.until == pytest.approx(back), got
    assert _calls(tmp_path, "codex") == 0
