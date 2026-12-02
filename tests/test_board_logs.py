"""A box's step log and stop reach the other boxes of the project when its owner says so (spec 332).

Two kit homes of the walk's own (tests/kit.py's `home`), each with the board plug-in installed as `uv tool install --with`
would (tests/kit.py's `plugin`) and a PATH of the host's git alone, share one temp remote: home b, box `mbox`, holds a
stopped feature with a step log; home a, box `abox`, holds none. b's card goes out with the board's tick."""

import contextlib
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli, conf, feature, loop, stops

PROJECT = "demo"
LOGS = "refs/rudnik/log/"
STOPPED = "007-a-spec-that-stopped"
CLAIM = "c1a1m0a7"
STOP_WHY = "kit-stop-words: tests/test_x.py cannot pass"


def test_logs_on_another_box_prints_the_holders_shipped_lines_and_stop_once_its_owner_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tmp = tmp_path.resolve()
    remote = kit.remote(
        tmp, {"specs/ORDER.md": f"next 8\n{STOPPED} mbox stopped {CLAIM}\n"}
    )
    real_git = shutil.which("git")
    assert real_git is not None
    homes: dict[str, dict[str, str]] = {}
    for box in ("abox", "mbox"):
        env = kit.home(tmp / box)
        tools = tmp / box / "tools"
        tools.mkdir()
        (tools / "git").symlink_to(real_git)
        homes[box] = env | {"PATH": str(tools)}
    site = tmp / "site"
    site.mkdir()
    board = __import__(kit.plugin("board", site, monkeypatch))

    @contextlib.contextmanager
    def on(box: str) -> Iterator[None]:
        with monkeypatch.context() as patch:
            for name in [
                n for n in os.environ if n.startswith(("XDG_", "RUDNIK_", "GIT_"))
            ]:
                patch.delenv(name)
            for name, value in homes[box].items():
                patch.setenv(name, value)
            patch.setattr(stops, "BOX", box)
            yield

    def refs() -> list[str]:
        listed = subprocess.run(
            [
                "git",
                "--git-dir",
                str(remote),
                "for-each-ref",
                "--format=%(refname)",
                LOGS,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return listed.stdout.split()

    def tick() -> None:
        """The board's tick a minute after the last."""
        for stamp in (conf.state_dir() / "board").glob("*.stamp"):
            os.utime(stamp, (time.time() - 90, time.time() - 90))
        board.tick(PROJECT)

    for box, env in homes.items():
        with on(box):
            _ = kit.clone(remote, conf.state_dir() / PROJECT / "main", env)
    with on("mbox"):
        sha = subprocess.run(
            [
                "git",
                "-C",
                str(conf.state_dir() / PROJECT / "main"),
                "rev-parse",
                "HEAD",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        held = feature.start(PROJECT, STOPPED, sha, CLAIM)
        # The step log's last line is cut short, with no newline: its stop still prints on a line of its own.
        lines = [f"kit-step-line {n}" for n in range(1, 46)]
        _ = (held.work / loop.STEP_LOG).write_text("\n".join(lines), encoding="utf-8")
        with held.hold() as status:
            status["stopped"] = {
                "code": "blocked",
                "why": STOP_WHY,
                "round": 1,
                "claim": CLAIM,
                "at": time.time(),
            }
        # Unset, nothing leaves the box: the card goes out, no log does, and a names the holder as before.
        tick()
    assert refs() == [], refs()
    with on("abox"):
        assert cli.main(["logs", STOPPED]) == 1
    said = capsys.readouterr().out
    assert said == f"this box holds no {PROJECT}/{STOPPED}; held on mbox\n", said

    # The owner says so on the holder: its next card is followed by its log, and a prints its last 40 lines and its stop.
    with on("mbox"):
        conf.mine_path().parent.mkdir(parents=True, exist_ok=True)
        _ = conf.mine_path().write_text("[board]\nlogs = true\n", encoding="utf-8")
        tick()
    assert [ref.removeprefix(LOGS).rpartition("-")[0] for ref in refs()] == ["mbox"], (
        refs()
    )
    with on("abox"):
        assert cli.main(["logs", STOPPED]) == 0
    printed = capsys.readouterr().out.splitlines()
    assert (
        printed[0] == f"{PROJECT}/{STOPPED} on mbox, its last lines as it shipped them:"
    ), printed
    assert printed[1:] == [*lines[5:], f"stopped blocked: {STOP_WHY}"], printed
