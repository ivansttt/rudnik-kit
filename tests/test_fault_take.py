"""A full box still takes one fault spec (spec 321).

The box is tests/test_loop.py's `_Box` with one slot; each take is the loop's own, `take.take`, in this process."""

import sys
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    BOX,
    JUSTFILE,
    _Box,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import conf, order, project, take

FIRST, SECOND = "001-a-first-feature", "002-a-second-feature"
FAULT, AGAIN = "003-fault-building-the-sandbox-left-files", "004-fault-gated-no-runner"
SPECS = (FIRST, SECOND, FAULT, AGAIN)


def test_a_full_box_takes_one_fault_spec_and_no_other_spec(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": 'check = "true"\n',
        order.ORDER: "next 5\n" + "".join(f"{s} ready\n" for s in SPECS),
        **{f"specs/{s}.md": f"# {s}\n\n## Files\n- {s[:3]}.txt\n" for s in SPECS},
    }
    box = _Box(tmp_path, files, capsys, monkeypatch)
    mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
    mine["limits"] = {"slots": 1}
    conf.write_atomic(conf.mine_path(), conf.dump(mine))

    def tick() -> None:
        take.take(box.name, order.read(project.main(box.name)), BOX)

    # The one slot is free: the first ready spec is taken, as before.
    tick()
    assert box.held() == [FIRST], box.held()

    # The box is full: it passes over the second feature and takes the first fault spec.
    tick()
    assert box.held() == [FIRST, FAULT], box.held()
    assert (box.line(FAULT) or [])[:2] == [BOX, "building"], box.line(FAULT)
    assert box.line(SECOND) == ["ready"], box.line(SECOND)

    # Full and holding a fault spec: it takes nothing more, neither the next fault spec nor the second feature.
    tick()
    assert box.held() == [FIRST, FAULT], box.held()
    assert box.line(AGAIN) == ["ready"] and box.line(SECOND) == ["ready"]
