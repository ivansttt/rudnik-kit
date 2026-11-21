"""Spec 53's second walk: an answer whose outer array is cut off or broken is a miss, never the object
nested inside it, while a prose bracket before or around a whole object still passes. Spec 59 rules which
is which: a `[` broken at its own level with no `,` before the break is prose, read on from the break; any
other broken `[` is skipped whole, to its own closer or to the end of the text."""

import functools
from pathlib import Path

import pytest
from test_role import _box, _calls, _fake, _prompt, _say, _wants_findings

from rudnik import role

ASKED_ONCE_MORE = 2
CLEAN = '{"findings": []}'
NOT_ACCEPTED = "Your answer was not accepted:"


def test_a_cut_off_outer_array_is_asked_once_more_and_then_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = _box(tmp_path, monkeypatch)
    _fake(tmp_path, "claude", _say(CLEAN))
    _fake(tmp_path, "third", _say(CLEAN))
    review = functools.partial(
        role.ask,
        "review",
        "Review the branch.",
        cwd=tree,
        authors=("anthropic",),
        check=_wants_findings,
    )

    # Cut off, broken after its element, and broken by a closer of the other kind: never the object inside.
    # Spec 59: an array broken after a `,` at its own level is broken JSON, closed or not, whatever its words.
    broken = (
        f"[{CLEAN}",
        f"[{CLEAN}, oops]",
        f"[0, }} {CLEAN}]",
        f'{{"a": ] {CLEAN}}}',
        f"[0, }} {CLEAN}",
        f'[{{"a": 1}}, }} {CLEAN}',
        f"[0, undefined, {CLEAN}",
        f"[1, for context: {CLEAN}]",
    )
    for answer in broken:
        _fake(tmp_path, "codex", _say(answer), _say(answer))
        cut = review()
        assert cut.state == "failed", (answer, cut)
        assert cut.answer is None, (answer, cut)
        assert "holds 0 JSON objects" in cut.why, (answer, cut)
        asked_again = _prompt(tmp_path, "codex", ASKED_ONCE_MORE)
        assert NOT_ACCEPTED in asked_again, answer
        assert "holds 0 JSON objects" in asked_again, answer
        assert _calls(tmp_path, "codex") == ASKED_ONCE_MORE
        assert _calls(tmp_path, "third") == 0
        assert _calls(tmp_path, "claude") == 0

    # A prose bracket before a whole object still passes, whether it closes or not, or starts with a number;
    # so does one that closes around it, even after a value it read with no `,` before its break (spec 59).
    for answer in (
        f"See [note and [1 of 2]:\n{CLEAN}",
        f"See [1 for context:\n{CLEAN}",
        f"See [note: {CLEAN}]",
        f"See [the review below: {CLEAN}] and then land it.",
        f"See [1: {CLEAN}]",
    ):
        _fake(tmp_path, "codex", _say(answer))
        prose = review()
        assert prose.state == "ok", (answer, prose)
        assert prose.answer == {"findings": []}, prose
        assert _calls(tmp_path, "codex") == 1
