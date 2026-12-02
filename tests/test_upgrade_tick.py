"""The daily upgrade tick (spec 333): each tool that updates itself, on PATH from inside the home, runs its updater once a
day; a tool outside the home, or a seat config.toml switches off, is left as it is, and a failed updater is one line on
stderr, however it spells it.

The box is tests/test_steps.py's `_home` (HOME the walk's own), with PATH the walk's two folders: the home's
.local/bin and a system folder outside the home. Every stand-in is a /bin/sh script that appends its name and
arguments to one log; `claude` fails, saying why on stderr after a byte no locale decodes, while a `fail` file stands
beside the log."""

import importlib
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_steps import _home  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import conf

STAND = """#!/bin/sh
echo "${{0##*/}} $*" >> {log}
{extra}exit 0
"""
FAILS = (
    "[ -e {fail} ] && {{ printf '\\377 update server unreachable\\n' >&2; exit 1; }}\n"
)


def test_each_self_updating_tool_in_the_home_runs_its_updater_once_a_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tmp = tmp_path.resolve()
    _ = _home(tmp, monkeypatch)
    mine, system = Path.home() / ".local" / "bin", tmp / "system"
    log, fail = tmp / "ran.log", tmp / "fail"
    for folder, tool in (
        (mine, "claude"),
        (mine, "uv"),
        (mine, "ruff"),
        (system, "basedpyright"),
    ):
        folder.mkdir(parents=True, exist_ok=True)
        extra = FAILS.format(fail=fail) if tool == "claude" else ""
        _ = (folder / tool).write_text(
            STAND.format(log=log, extra=extra), encoding="utf-8"
        )
        (folder / tool).chmod(0o755)
    monkeypatch.setenv("PATH", os.pathsep.join([str(mine), str(system)]))
    upgrade = importlib.import_module("rudnik.ticks.upgrade")
    stamp = conf.state_dir() / "upgraded"

    def ran() -> list[str]:
        lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        log.unlink(missing_ok=True)
        return lines

    def a_day_on() -> None:
        then = stamp.stat().st_mtime - 86460
        os.utime(stamp, (then, then))

    # The first tick: claude, uv and the uv-installed ruff updated; basedpyright, outside the home, left as it is.
    upgrade.tick("demo")
    assert ran() == ["claude update", "uv self update", "uv tool upgrade ruff"]

    # Another project's tick the same day runs nothing.
    upgrade.tick("other")
    assert ran() == []

    # A day on, claude's updater fails with a byte no locale decodes: one line naming it, and the rest still run.
    a_day_on()
    fail.touch()
    _ = capsys.readouterr()
    upgrade.tick("demo")
    assert ran() == ["claude update", "uv self update", "uv tool upgrade ruff"]
    said = capsys.readouterr().err
    assert "rudnik: demo: upgrade: claude update failed: " in said, said
    assert "update server unreachable" in said, said

    # A day on with config.toml switching the claude seat off: claude is not run, the rest are.
    _ = conf.mine_path().write_text("[seats.claude]\nuse = false\n", encoding="utf-8")
    a_day_on()
    upgrade.tick("demo")
    assert ran() == ["uv self update", "uv tool upgrade ruff"]


def test_a_clock_set_back_does_not_run_the_updaters_twice_in_a_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp = tmp_path.resolve()
    _ = _home(tmp, monkeypatch)
    mine, log = Path.home() / ".local" / "bin", tmp / "ran.log"
    mine.mkdir(parents=True, exist_ok=True)
    _ = (mine / "uv").write_text(STAND.format(log=log, extra=""), encoding="utf-8")
    (mine / "uv").chmod(0o755)
    monkeypatch.setenv("PATH", str(mine))
    upgrade = importlib.import_module("rudnik.ticks.upgrade")
    upgrade.tick("demo")
    assert log.read_text(encoding="utf-8").splitlines() == ["uv self update"]
    log.unlink()

    # The clock goes back a minute, a day, a year: the stamp, now in the future, still holds the day.
    stamp = conf.state_dir() / "upgraded"
    for back in (60, 86400, 365 * 86400):
        ahead = stamp.stat().st_mtime + back
        os.utime(stamp, (ahead, ahead))
        upgrade.tick("other")
        assert not log.exists(), back

    # The day then counts from the tick that saw the clock go back: a day on, the updaters run once more.
    then = stamp.stat().st_mtime - 86460
    os.utime(stamp, (then, then))
    upgrade.tick("demo")
    upgrade.tick("other")
    assert log.read_text(encoding="utf-8").splitlines() == ["uv self update"]
