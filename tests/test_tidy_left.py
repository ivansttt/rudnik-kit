"""What the daily tidy cannot remove is said each day and shown by `rudnik status` until it goes (spec 329).

The kit's home is tests/test_steps.py's `_home`; the tidy is the loop's `tidy.tick` and the status the `rudnik status`
verb. A gate's scratch folder whose feature folder the test makes read-only is one the tidy cannot remove."""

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

from rudnik import cli, conf, feature, stops
from rudnik.ticks import tidy
from rudnik.verbs import status


def _day_on(stamp: Path) -> None:
    """The tidy's stamp as a day and more ago, what it names left as it is."""
    row = json.loads(stamp.read_text(encoding="utf-8"))
    row["at"] = time.strftime(stops.ISO_Z, time.gmtime(time.time() - tidy.DAY - 60))
    _ = stamp.write_text(json.dumps(row), encoding="utf-8")


def test_what_the_daily_tidy_cannot_remove_is_said_and_shown_until_it_goes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _ = _home(tmp_path, monkeypatch)
    f = feature.Feature("demo", "one")
    f.work.mkdir(parents=True)  # a feature with no step child
    conf.write_atomic(f.work / feature.STATUS, json.dumps({"step": "building"}))
    scratch = f.folder / "gate-x1"
    (scratch / "tree").mkdir(parents=True)
    _ = (scratch / "tree" / "file").write_text("x", encoding="utf-8")
    two_days = time.time() - 2 * tidy.DAY
    os.utime(scratch, (two_days, two_days))
    f.folder.chmod(0o500)
    stamp = conf.state_dir() / "demo" / "tidy"

    tidy.tick("demo")

    since = tidy.left("demo").get(str(scratch))
    assert since is not None and scratch.exists(), tidy.left("demo")
    said = capsys.readouterr().err
    assert f"tidy: cannot remove {scratch}, left since {since}" in said, said
    assert cli.main(["status"]) == 0
    shown = capsys.readouterr().out
    assert f"tidy: cannot remove {scratch} since {since}; {status.BY_HAND}" in shown, (
        shown
    )

    # The next day it is tried again, though its emptying made it young, and is still named since the first day.
    _day_on(stamp)
    tidy.tick("demo")
    assert tidy.left("demo") == {str(scratch): since}, tidy.left("demo")
    _ = capsys.readouterr()

    # Once it can go, it goes, and neither the tidy nor the status names it any more.
    f.folder.chmod(0o700)
    _day_on(stamp)
    tidy.tick("demo")
    assert not scratch.exists() and tidy.left("demo") == {}, tidy.left("demo")
    assert "tidy:" not in capsys.readouterr().err
    assert cli.main(["status"]) == 0
    assert "tidy:" not in capsys.readouterr().out
