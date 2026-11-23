"""A switched kit that cannot start is put back by the script the switch left (spec 275).

The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported. The loop's pass is
the plug-in's `rudnik.ticks` entry point `update`, ticked as the loop ticks it, in a process whose sys.argv is `rudnik run`;
os.execv is stubbed to record its calls and return, as if the new kit had started. rudnik-back.service runs
`/bin/sh <state>/update/back.sh`; the walk runs it the same way, with a bare PATH, as systemd would."""

import errno
import os
import subprocess
import sys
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
from test_update_switch import withs  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli

PROJECT = "demo"


def test_a_switched_kit_that_cannot_start_is_put_back_by_the_script_it_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand
    tools = (box.tmp / "tools").resolve()
    tools.mkdir()
    box.env["UV_TOOL_BIN_DIR"] = str(tools)
    execs: list[str] = []
    monkeypatch.setattr(os, "execv", lambda path, _args: execs.append(str(path)))  # pyright: ignore[reportUnknownLambdaType]
    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])

    def fresh(name: str) -> Path:
        """A state folder of its own with project demo in it, and v0.2.0 proved there by hand; its back.sh path."""
        box.state = box.tmp / name
        box.updates = box.state / "update"
        box.env["RUDNIK_STATE"] = str(box.state)
        main = box.state / PROJECT / "main"
        main.mkdir(parents=True)
        _ = box.git(main, "init", "-q")
        code, said = box.update(capsys)
        assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
        return box.updates / "back.sh"

    def tick(aged: bool = True) -> str:
        """One loop pass (an hour after the last when aged): the plug-in's `update` tick; what it printed."""
        stamp = box.updates / "stamp"
        if aged and stamp.exists():
            then = stamp.stat().st_mtime - 3660
            os.utime(stamp, (then, then))
        _ = capsys.readouterr()
        with box.use():
            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
            assert len(found) == 1, f"no rudnik.ticks entry point update: {found}"
            found[0].load().tick(PROJECT)
        said = capsys.readouterr()
        return said.out + said.err

    # The switch leaves back.sh before it runs the new kit: the put-back of v0.1.0 from its tree, with the carried plug-in.
    back = fresh("state-one")
    said = tick()
    assert "-> v0.2.0" in said and len(execs) == 1, said
    assert back.is_file(), said
    text = back.read_text(encoding="utf-8")
    old = (box.updates / "v0.1.0" / "tree").resolve()
    assert str(old) in text and str(tools) in text, text

    # The new kit never ticks: rudnik-back.service runs it with a bare PATH. It installs v0.1.0 from its tree with the carried
    # plug-in, rejects v0.2.0, logs the put-back and deletes itself.
    calls = len(stand.uv_calls())
    done = subprocess.run(
        ["/bin/sh", str(back)],
        env={"PATH": "/usr/bin:/bin", "HOME": box.env["HOME"]},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    (install,) = stand.uv_calls()[calls:]
    assert install["argv"][:2] == ["tool", "install"], install  # pyright: ignore[reportIndexIssue]
    assert old in mentioned(install) and withs(install) == {old / EXTRA}, install
    assert box.rejected() == ["v0.2.0"], box.rejected()
    assert box.log()[-1]["result"] == "put-back", box.log()
    assert str(box.log()[-1]["at"]).startswith("20"), box.log()
    assert not back.exists()

    # A rejected release is never switched to again.
    said = tick()
    assert box.log()[-1]["result"] == "none" and len(execs) == 1, said

    # The new kit starts: its first loop tick, within the hour of the switch, deletes back.sh unrun.
    back = fresh("state-two")
    said = tick()
    assert "-> v0.2.0" in said and back.is_file(), said
    calls = len(stand.uv_calls())
    said = tick(aged=False)
    assert not back.exists(), said
    assert stand.uv_calls()[calls:] == [] and box.rejected() == [], said

    # A restart that cannot run leaves no back.sh: the switch puts back at once, as before.
    def cannot(path: str, _args: list[str]) -> None:
        raise OSError(errno.ENOEXEC, os.strerror(errno.ENOEXEC), path)

    monkeypatch.setattr(os, "execv", cannot)
    back = fresh("state-three")
    said = tick()
    assert "restart failed" in said, said
    assert not back.exists(), said
