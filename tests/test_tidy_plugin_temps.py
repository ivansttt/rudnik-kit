"""The daily tidy takes the night's and the analysers' temporary trees a day untouched (spec 336).

The kit's home is tests/test_steps.py's `_home`. Each tree is made where the plug-in that makes it puts it: the night's
`revert-*` clone under <state>/<project>/night/, the analysers' `.rudnik-*` unpacking under <state>/analysers-tools/*/.
A feature's step child that runs is this test's own process, by `ps`; no `night run` child runs; the tidy is the loop's
`tidy.tick`."""

import json
import os
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_steps import _home  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import children, conf, feature
from rudnik.ticks import tidy


def test_the_daily_tidy_takes_the_nights_and_the_analysers_temporary_trees(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = _home(tmp_path, monkeypatch)
    state, running = conf.state_dir(), feature.Feature("demo", "one")
    # demo is a project of this state
    (state / "demo" / "main" / ".git").mkdir(parents=True)
    started = children.ps_listing()[os.getpid()][1]
    running.work.mkdir(parents=True)
    child = {"pid": os.getpid(), "lstart": started}
    conf.write_atomic(
        running.work / feature.STATUS,
        json.dumps({"step": "building", "child": child}),
    )
    night = state / "demo" / "night"
    trees = {
        "revert-x1": night / "revert-x1",
        ".rudnik-x2": state / "analysers-tools" / "tool" / ".rudnik-x2",
        "revert-x4": night / "revert-x4",
    }
    for folder in trees.values():
        (folder / "tree").mkdir(parents=True)
        _ = (folder / "tree" / "file").write_text("x", encoding="utf-8")
    trees["revert-file"] = night / "revert-file"  # a file, named as the night's clone
    _ = trees["revert-file"].write_text("x", encoding="utf-8")
    two_days = time.time() - 2 * tidy.DAY
    for what in ("revert-x1", ".rudnik-x2", "revert-file"):
        os.utime(trees[what], (two_days, two_days))

    tidy.tick("demo")

    # No night child runs, so its old clone goes; a feature's step child runs and may run the analysers' judge, so
    # their unpacking stays; a file and a tree made today stay.
    left = {what for what, path in trees.items() if path.exists()}
    assert left == {".rudnik-x2", "revert-file", "revert-x4"}, left

    # Once that child has ended, the next day's tidy takes the analysers' old unpacking too.
    conf.write_atomic(running.work / feature.STATUS, json.dumps({"step": "building"}))
    (state / "demo" / "tidy").unlink()
    tidy.tick("demo")
    left = {what for what, path in trees.items() if path.exists()}
    assert left == {"revert-file", "revert-x4"}, left
