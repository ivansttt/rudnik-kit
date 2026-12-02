"""The daily tidy takes the kit's temporary trees a day untouched, none a running child may use (spec 328).

The kit's home is tests/test_steps.py's `_home`. Each tree is made where the part that makes it puts it; a feature's
step child that runs is this test's own process, by `ps`; the tidy is the loop's `tidy.tick`."""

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
from rudnik.verbs import version


def test_the_daily_tidy_takes_the_kits_temporary_trees_a_day_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = _home(tmp_path, monkeypatch)
    monkeypatch.setattr(version, "declared_version", lambda: "0.3.0")
    state, one, two = (
        conf.state_dir(),
        feature.Feature("demo", "one"),
        feature.Feature("demo", "two"),
    )
    started = children.ps_listing()[os.getpid()][1]
    for f, child in (
        (one, {}),
        (two, {"child": {"pid": os.getpid(), "lstart": started}}),
    ):
        f.work.mkdir(parents=True)
        status = {"step": "building", **child}
        conf.write_atomic(f.work / feature.STATUS, json.dumps(status))
    update = state / "update"
    update.mkdir(parents=True)
    switched = {"from": "0.2.0", "to": "v0.3.0", "result": "switched"}
    _ = (update / "log.jsonl").write_text(json.dumps(switched) + "\n", encoding="utf-8")
    old = {
        "gate": one.folder / "gate-x1",
        "review": one.folder / "review-x2",
        "review home": one.homes / "review-seat-0a1b2c3d",
        "stuck home": one.homes / "stuck-build-seat-0a1b2c3d",
        "v0.1.0": update / "v0.1.0",
        "builder's home": one.homes / "build-seat",
        "work": one.work,
        "running gate": two.folder / "gate-x3",
        "plan": state / "demo" / "plan" / "tmpx4",
        "v0.2.0": update / "v0.2.0",
        "v0.3.0": update / "v0.3.0",
        "v0.4.0": update / "v0.4.0",
    }
    fresh = {
        "fresh gate": one.folder / "gate-x7",
        "fresh plan": state / "demo" / "plan" / "tmpx8",
    }
    for folder in [*old.values(), *fresh.values()]:
        (folder / "tree").mkdir(parents=True, exist_ok=True)
        _ = (folder / "tree" / "file").write_text("x", encoding="utf-8")
    (old["gate"] / "tree").chmod(0o500)  # a folder the check made read-only
    old["file v0.0.9"] = update / "v0.0.9"  # a file of update/, named as a release
    _ = old["file v0.0.9"].write_text("x", encoding="utf-8")
    two_days = time.time() - 2 * tidy.DAY
    for folder in old.values():
        os.utime(folder, (two_days, two_days))

    tidy.tick("demo")

    # Every kind of temporary tree two days old goes; the builder's kept home, the feature's own folders, the running
    # release's tree, the one it switched from, one above it and a file stay, as does any tree made today. A feature
    # whose step child runs keeps its trees, and the project's plan scratch stays while any of its step children runs.
    left = {what for what, folder in {**old, **fresh}.items() if folder.exists()}
    kept = {"builder's home", "work", "v0.2.0", "v0.3.0", "v0.4.0", "file v0.0.9"}
    assert left == kept | {"running gate", "plan", "fresh gate", "fresh plan"}, left

    # Once that child has ended, the next day's tidy takes its feature's old trees and the plan's.
    conf.write_atomic(two.work / feature.STATUS, json.dumps({"step": "building"}))
    (state / "demo" / "tidy").unlink()
    tidy.tick("demo")
    left = {what for what, folder in {**old, **fresh}.items() if folder.exists()}
    assert left == kept | {"fresh gate", "fresh plan"}, left
