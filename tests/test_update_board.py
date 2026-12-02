"""Every install the update plug-in makes restarts a running board on the kit installed (spec 316).

The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported; `systemctl` is
the stand's, which records its arguments. The loop's pass is the plug-in's `rudnik.ticks` entry point `update`, ticked as
the loop ticks it, in a process whose sys.argv is `rudnik run`; os.execv is stubbed to record the systemctl runs at its
call and return, as if the new kit had started. back.sh is run as rudnik-back.service runs it, by /bin/sh, with the
stand's folder and /usr/bin:/bin as its PATH."""

import errno
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
    PROVED,
    Box,
)

from rudnik import cli

PROJECT = "demo"
RESTART = "--user try-restart rudnik-board.service"


def test_a_switch_and_each_put_back_restart_a_running_board(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand
    tools = (box.tmp / "tools").resolve()
    tools.mkdir()
    box.env["UV_TOOL_BIN_DIR"] = str(tools)
    execs: list[list[str]] = []

    def execv(_path: str, _args: list[str]) -> None:
        execs.append(stand.systemctl_runs())

    monkeypatch.setattr(os, "execv", execv)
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

    def tick() -> str:
        """One loop pass an hour after the last: the plug-in's `update` tick; what it printed."""
        stamp = box.updates / "stamp"
        then = stamp.stat().st_mtime - 3660
        os.utime(stamp, (then, then))
        _ = capsys.readouterr()
        with box.use():
            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
            assert len(found) == 1, f"no rudnik.ticks entry point update: {found}"
            found[0].load().tick(PROJECT)
        said = capsys.readouterr()
        return said.out + said.err

    # Proving a release installs nothing for the board: no restart.
    back = fresh("state-one")
    assert stand.systemctl_runs() == [], stand.systemctl_runs()

    # The switch restarts the board once the new kit is installed, before the new kit runs in the loop's place.
    said = tick()
    assert "-> v0.2.0" in said and execs == [[RESTART]], (said, execs)

    # back.sh, run as rudnik-back.service runs it, restarts the board again once it has put the old kit back, within the
    # bound _board() keeps, and goes on to reject and log whatever the restart did.
    assert (
        "\ntimeout 60 systemctl --user try-restart rudnik-board.service || true\n"
        in back.read_text(encoding="utf-8")
    )
    done = subprocess.run(
        ["/bin/sh", str(back)],
        env={"PATH": f"{box.tmp / 'bin'}:/usr/bin:/bin", "HOME": box.env["HOME"]},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert stand.systemctl_runs() == [RESTART, RESTART], stand.systemctl_runs()
    assert box.log()[-1]["result"] == "put-back", box.log()

    # A restart that cannot run: the switch puts the old kit back at once and restarts the board on it too.
    def cannot(path: str, _args: list[str]) -> None:
        raise OSError(errno.ENOEXEC, os.strerror(errno.ENOEXEC), path)

    monkeypatch.setattr(os, "execv", cannot)
    _ = fresh("state-two")
    said = tick()
    assert "restart failed" in said, said
    assert stand.systemctl_runs() == [RESTART] * 4, stand.systemctl_runs()

    # A box with no systemctl: the kit home's PATH is the stand's folder and one holding links to the git and cat the walk
    # runs, so no systemctl can start; the switch goes on, as before.
    monkeypatch.setattr(os, "execv", execv)
    (box.tmp / "bin" / "systemctl").unlink()
    alone = box.tmp / "no-systemctl"
    alone.mkdir()
    for name in ("git", "cat"):
        found = shutil.which(name, path=box.env["PATH"])
        assert found is not None, name
        (alone / name).symlink_to(found)
    box.env["PATH"] = f"{box.tmp / 'bin'}:{alone}"
    assert shutil.which("systemctl", path=box.env["PATH"]) is None, box.env["PATH"]
    _ = fresh("state-three")
    said = tick()
    assert "-> v0.2.0" in said and len(execs) == 2, (said, execs)
