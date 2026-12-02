"""A switched kit whose loop faults soon after the switch is put back by the loop itself (spec 342).

The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported; the stand-in
systemctl's `show` prints the loop unit's restarts from stand/restarts. The switch and the switched kit are set up as in
tests/test_update_byhand_back.py."""

import json
import os
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
    EXTRA,
    PROVED,
    Box,
    mentioned,
)

from rudnik import cli
from rudnik.verbs import version

PROJECT = "demo"


def test_a_switched_kit_whose_loop_restarts_twice_within_the_hour_is_put_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand
    tools = (box.tmp / "tools").resolve()
    tools.mkdir()
    box.env["UV_TOOL_BIN_DIR"] = str(tools)
    execs: list[str] = []
    monkeypatch.setattr(os, "execv", lambda path, _args: execs.append(str(path)))  # pyright: ignore[reportUnknownLambdaType]
    main = box.state / PROJECT / "main"
    main.mkdir(parents=True)
    _ = box.git(main, "init", "-q")
    restarts = stand.folder / "restarts"
    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])

    def tick() -> str:
        """One tick of the loop process (`rudnik run`): what it printed."""
        _ = capsys.readouterr()
        with box.use():
            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
            found[0].load().tick(PROJECT)
        said = capsys.readouterr()
        return said.out + said.err

    # v0.2.0 proved, and the loop switches to it while systemd has restarted the loop 3 times: the switch notes that.
    code, said = box.update(capsys)
    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
    _ = restarts.write_text("3\n", encoding="utf-8")
    then = (box.updates / "stamp").stat().st_mtime - 3660
    os.utime(box.updates / "stamp", (then, then))
    said = tick()
    assert "-> v0.2.0" in said and len(execs) == 1, said
    path = box.updates / "watch.json"
    assert path.is_file(), said
    watch = json.loads(path.read_text(encoding="utf-8"))
    assert (watch["to"], watch["restarts"]) == ("v0.2.0", 3), watch
    old = (box.updates / "v0.1.0" / "tree").resolve()
    new = (box.updates / "v0.2.0" / "tree").resolve()

    # The switched kit runs: installed from the v0.2.0 tree with its carried plug-in.
    site = box.tmp / "site"
    Box._direct_url(site / "rudnik-0.1.0.dist-info", new)  # pyright: ignore[reportPrivateUsage]
    Box._direct_url(site / "rudnik_extra-0.1.dist-info", new / EXTRA)  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(version, "CHECKOUT_PYPROJECT", new / "pyproject.toml")
    calls, lines = len(stand.uv_calls()), len(box.log())

    # Restarts past the hour after the switch are no fault: the watch ends, nothing is put back.
    text = path.read_text(encoding="utf-8")
    _ = path.write_text(
        json.dumps({**watch, "at": time.time() - 3700}), encoding="utf-8"
    )
    _ = restarts.write_text("9\n", encoding="utf-8")
    said = tick()
    assert not path.exists() and "faulted" not in said, said
    assert len(stand.uv_calls()) == calls and box.rejected() == [], said

    # Within the hour, one restart since the switch is no fault yet.
    _ = path.write_text(text, encoding="utf-8")
    _ = restarts.write_text("4\n", encoding="utf-8")
    said = tick()
    assert path.is_file() and "faulted" not in said, said
    assert len(stand.uv_calls()) == calls and box.rejected() == [], said

    # The second is: v0.1.0 put back from its tree with the carried plug-in, v0.2.0 rejected, the put-back logged, and the
    # loop process runs the kit put back.
    _ = restarts.write_text("5\n", encoding="utf-8")
    said = tick()
    faulted = (
        "update: v0.2.0 faulted: rudnik.service restarted 2 times since the switch"
    )
    assert faulted in said and "v0.1.0 put back" in said, said
    (install,) = stand.uv_calls()[calls:]
    assert install["argv"][:2] == ["tool", "install"], install  # pyright: ignore[reportIndexIssue]
    assert old in mentioned(install) and new not in mentioned(install), install
    assert box.rejected() == ["v0.2.0"], box.rejected()
    entry = box.log()[-1]
    assert len(box.log()) == lines + 1, box.log()
    assert (entry["result"], entry["from"], entry["to"]) == (
        "put-back",
        "0.1.0",
        "v0.2.0",
    )
    assert execs == [str(tools / "rudnik")] * 2 and not path.exists(), execs
    board = ["--user try-restart rudnik-board.service"] * 2
    assert stand.systemctl_runs() == board, stand.systemctl_runs()


class Exited(BaseException):
    """os._exit's stand-in: the code the process would have ended with."""


def test_a_faulted_kit_put_back_whose_restart_fails_ends_the_loop_for_systemd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand
    tools = (box.tmp / "tools").resolve()
    tools.mkdir()
    box.env["UV_TOOL_BIN_DIR"] = str(tools)
    execs: list[str] = []

    def execv(path: object, _args: object) -> None:
        """The switch's os.execv returns as in the walk above; the one after the put-back cannot run."""
        execs.append(str(path))
        if len(execs) > 1:
            raise OSError(13, "Permission denied")

    def exit_(code: int) -> None:
        raise Exited(code)

    monkeypatch.setattr(os, "execv", execv)
    monkeypatch.setattr(os, "_exit", exit_)
    main = box.state / PROJECT / "main"
    main.mkdir(parents=True)
    _ = box.git(main, "init", "-q")
    restarts = stand.folder / "restarts"
    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])

    def tick() -> None:
        with box.use():
            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
            found[0].load().tick(PROJECT)

    # The loop switches v0.1.0 to v0.2.0 at 3 restarts, and the switched kit runs from the v0.2.0 tree.
    code, said = box.update(capsys)
    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
    _ = restarts.write_text("3\n", encoding="utf-8")
    then = (box.updates / "stamp").stat().st_mtime - 3660
    os.utime(box.updates / "stamp", (then, then))
    tick()
    path = box.updates / "watch.json"
    assert len(execs) == 1 and path.is_file(), capsys.readouterr()
    old = (box.updates / "v0.1.0" / "tree").resolve()
    new = (box.updates / "v0.2.0" / "tree").resolve()
    site = box.tmp / "site"
    Box._direct_url(site / "rudnik-0.1.0.dist-info", new)  # pyright: ignore[reportPrivateUsage]
    Box._direct_url(site / "rudnik_extra-0.1.dist-info", new / EXTRA)  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(version, "CHECKOUT_PYPROJECT", new / "pyproject.toml")
    calls = len(stand.uv_calls())

    # Two restarts since the switch: v0.1.0 is put back, but the loop process cannot run it, so the loop ends non-zero
    # (os._exit(1), past the loop's own catch of plug-in faults) for systemd to start the kit put back.
    _ = restarts.write_text("5\n", encoding="utf-8")
    _ = capsys.readouterr()
    with pytest.raises(Exited) as ended:
        tick()
    out = capsys.readouterr()
    said = out.out + out.err
    assert ended.value.args == (1,), said
    assert (
        "update: v0.2.0 faulted: rudnik.service restarted 2 times since the switch"
        in said
    ), said
    stops = "update: v0.2.0 put back; restart failed: Permission denied; the loop stops for systemd to start the kit put back"
    assert stops in said, said
    (install,) = stand.uv_calls()[calls:]
    assert old in mentioned(install) and new not in mentioned(install), install
    assert box.rejected() == ["v0.2.0"] and box.log()[-1]["result"] == "put-back", said
    assert execs == [str(tools / "rudnik")] * 2 and not path.exists(), execs


def test_a_watch_whose_numbers_overflow_is_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    box = Box(tmp_path, monkeypatch)
    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])
    box.updates.mkdir(parents=True, exist_ok=True)
    (box.updates / "stamp").touch()
    path = box.updates / "watch.json"
    for text in (
        '{"to": "v0.2.0", "at": 0, "restarts": 1e999}',
        '{"to": "v0.2.0", "at": 1' + "0" * 400 + ', "restarts": 0}',
    ):
        _ = path.write_text(text, encoding="utf-8")
        with box.use():
            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
            found[0].load().tick(PROJECT)
        assert not path.exists(), text
