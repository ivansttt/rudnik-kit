"""A ready spec is read by a family other than its builder's before its first build, when config.toml's [review] spec
is true (spec 264): the holes the reader finds are the builder's ruling, and the spec is read once a feature."""

import json
import sys
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_loop import (  # pyright: ignore[reportPrivateUsage]
    CLEAN,
    JUSTFILE,
    _end_ours,
    _until,
)
from test_stops import BUG, _commit, _spec, _Walk  # pyright: ignore[reportPrivateUsage]

from rudnik import conf, order, review

HOLE = "the spec names tests/test_feature.py, which the repository lacks"
READ_HOLE = json.dumps(
    {
        "findings": [
            {
                "severity": "BUG",
                "file": "specs/001-a-hole-is-read-first.md",
                "line": 5,
                "claim": HOLE,
                "scenario": "a builder that runs the named test",
            },
            {
                "severity": "NOTE",
                "file": "specs/001-a-hole-is-read-first.md",
                "line": None,
                "claim": "a word could be plainer",
                "scenario": "",
            },
        ]
    }
)


def test_a_spec_is_read_once_by_another_family_and_its_holes_are_the_builders_ruling(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    holed, sound = "001-a-hole-is-read-first", "002-a-sound-spec-is-built-as-it-is"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "test -f feature.txt || test -f sound.txt"\n',
        f"specs/{holed}.md": _spec(holed, "feature.txt"),
        f"specs/{sound}.md": _spec(sound, "sound.txt"),
        order.ORDER: f"next 3\n{holed} ready\n{sound} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        # No [review] table: the read runs by default. The review ranks put the builder's family first: the read
        # must pass it over, as the review does.
        mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
        del mine["review"]
        roles = mine["roles"]
        assert conf.is_table(roles), mine
        roles["review"] = ["claude", "codex"]
        conf.write_atomic(conf.mine_path(), conf.dump(mine))

        # 001: the reader finds one hole and one note; the review then answers one BUG, then nothing.
        box.reviews(holed, READ_HOLE, BUG, CLEAN)
        box.builds(
            holed,
            _commit("feature.txt", "the feature"),
            _commit("feature.txt", "fixed"),
        )
        # 002: the reader finds nothing; the review neither.
        box.reviews(sound, CLEAN, CLEAN)
        box.builds(sound, _commit("sound.txt", "sound"))

        def landed() -> bool:
            return all((box.line(s) or [""])[0] == "landed" for s in (holed, sound))

        assert _until(landed, box.step), (
            " ".join(box.line(sound) or []),
            box.model_calls(),
        )

        # Codex read each spec once and reviewed each round; Claude only built.
        assert box.called("codex", holed) == 3, box.model_calls()
        assert box.called("claude", holed) == 2, box.model_calls()
        assert box.called("codex", sound) == 2, box.model_calls()
        assert box.called("claude", sound) == 1, box.model_calls()
        ruling = f"{review.READ_RULING}specs/{holed}.md:5 BUG {HOLE} (a builder that runs the named test)"
        for number in (1, 2):
            assert box.prompt(holed, number).startswith(ruling + "\n\n"), box.prompt(
                holed, number
            )
        assert "a word could be plainer" not in box.prompt(holed, 1)
        assert box.prompt(sound, 1).startswith(f"Read specs/{sound}.md"), box.prompt(
            sound, 1
        )
        reads = [r for r in box.records(holed, "call") if "codex" in json.dumps(r)]
        assert len(reads) == 3, box.records(holed, "call")
    finally:
        _end_ours(box.tmp)
