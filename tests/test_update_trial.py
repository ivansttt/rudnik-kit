"""One box tries a release first and the others follow its board card (spec 273).

The box, its temp origin and the stand-ins are tests/test_update_release.py's `Box` and `Stand`, imported; the board plug-in is
installed beside the update plug-in, and project demo is a clone of a temp remote whose cards the walk writes as the board's
tick does. The loop's pass is the plug-in's `rudnik.ticks` entry point `update`, ticked as the loop ticks it, in a process whose
sys.argv is `rudnik run`; os.execv and os._exit are stubbed to record their calls and return, so the running kit stays v0.1.0
and every pass after a switch may switch again. The stamp is moved back an hour between passes."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_update_release import (  # pyright: ignore[reportImplicitRelativeImport]
    PROVED,
    Box,
)

from rudnik import cli, stops

PROJECT = "demo"
CARDS = "refs/rudnik/card/"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
HERE_BOX = "mbox"  # this box's name, stops.BOX, for the walk
FIRST = "aa-11111111"  # sorts before this home's `<box>-<id>`
LAST = "zz-22222222"  # sorts after it


def test_one_box_tries_a_release_first_and_the_others_follow_its_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    box = Box(tmp_path, monkeypatch)
    stand = box.stand
    tools = (box.tmp / "tools").resolve()
    tools.mkdir()
    box.env["UV_TOOL_BIN_DIR"] = str(tools)
    assert kit.plugin("board", box.tmp / "site", monkeypatch) == "rudnik_board"
    remote = kit.remote(box.tmp, {"specs/ORDER.md": "next 1\n"})
    _ = kit.clone(remote, box.state / PROJECT / "main", box.env)

    execs: list[object] = []
    exits: list[int] = []
    monkeypatch.setattr(os, "execv", lambda path, args: execs.append((path, args)))  # pyright: ignore[reportUnknownLambdaType]
    monkeypatch.setattr(os, "_exit", exits.append)
    monkeypatch.setattr(sys, "argv", ["rudnik", "run"])
    monkeypatch.setattr(stops, "BOX", HERE_BOX)

    def card(name: str, kit_word: str, ago: int = 0, **more: object) -> None:
        """A card on the remote as the board's tick writes it: an empty-tree commit of one JSON object at refs/rudnik/card/<name>."""
        made, _, made_id = name.rpartition("-")
        body = {
            "box": made,
            "id": made_id,
            "at": int(time.time()) - ago,
            "kit": kit_word,
        }
        body |= {"machine": {}, "seats": [], "features": [], "doctor": None} | more
        bare = ["git", "--git-dir", str(remote)]
        sha = subprocess.run(
            [*bare, "commit-tree", EMPTY_TREE, "-m", json.dumps(body)],
            capture_output=True,
            text=True,
            env=box.env,
            check=True,
        ).stdout.strip()
        _ = subprocess.run(
            [*bare, "update-ref", f"{CARDS}{name}", sha], env=box.env, check=True
        )

    def tick() -> str:
        """One loop pass an hour after the last: the plug-in's `update` tick; what it printed."""
        stamp = box.updates / "stamp"
        if stamp.exists():
            then = stamp.stat().st_mtime - 3660
            os.utime(stamp, (then, then))
        _ = capsys.readouterr()
        with box.use():
            found = [e for e in cli.plugins(cli.PLUGIN_TICKS) if e.name == "update"]
            assert len(found) == 1, f"no rudnik.ticks entry point update: {found}"
            found[0].load().tick(PROJECT)
        said = capsys.readouterr()
        return said.out + said.err

    def installs() -> int:
        return sum(call["argv"][:2] == ["tool", "install"] for call in stand.uv_calls())  # pyright: ignore[reportIndexIssue]

    def waits(why: str) -> None:
        """A pass that switches nothing: logged waiting with why, no `uv tool install`, no execv."""
        before, ran = installs(), len(execs)
        said = tick()
        assert f"update: v0.2.0 proved; {why}" in said, said
        assert box.log()[-1]["result"] == "waiting", box.log()
        assert (installs(), len(execs)) == (before, ran), stand.uv_calls()

    def switches() -> None:
        """A pass that switches: logged switched and one execv more."""
        ran = len(execs)
        said = tick()
        assert "-> v0.2.0" in said, said
        assert box.log()[-1]["result"] == "switched", box.log()
        assert len(execs) == ran + 1, execs

    def seen_back(name: str, seconds: int) -> None:
        """This box's record of since when the card ran clean moved back seconds."""
        path = box.updates / "seen.json"
        seen = json.loads(path.read_text(encoding="utf-8"))
        seen[name][1] -= seconds
        _ = path.write_text(json.dumps(seen), encoding="utf-8")

    code, said = box.update(capsys)
    assert code == 0 and PROVED.format(tag="v0.2.0") in said, said
    with box.use():
        mine = __import__("rudnik_board").card_name()
    assert FIRST < mine < LAST and mine.startswith(f"{HERE_BOX}-"), mine

    # A board that cannot be read is not an empty one: this box waits for it.
    aside = remote.with_name(f"{remote.name}.aside")
    _ = remote.rename(aside)
    waits(f"waits for the board of {PROJECT}, which cannot be read")
    _ = aside.rename(remote)

    # A live card that sorts first and runs v0.1.0 is the trial box: this box waits for it.
    card(FIRST, "0.1.0")
    waits(f"waits for {FIRST} to try it first")

    # The trial box runs v0.2.0: this box waits until it has seen it run an hour clean.
    passed = {"miss": None, "at": int(time.time())}
    card(FIRST, "0.2.0", doctor=passed)
    waits(f"waits for {FIRST} to run it 60 minutes clean")
    seen_back(FIRST, 1800)
    waits(f"waits for {FIRST} to run it 60 minutes clean")
    seen_back(FIRST, 3600)
    # A stopped feature or a failing doctor seen at a pass starts the hour again, however long it ran clean before.
    card(FIRST, "0.2.0", doctor=passed, features=[{"spec": "7-x", "stopped": "rounds"}])
    waits(f"waits for {FIRST} to run it 60 minutes clean")
    card(FIRST, "0.2.0", doctor={"miss": "image", "at": int(time.time())})
    waits(f"waits for {FIRST} to run it 60 minutes clean")
    card(FIRST, "0.2.0", doctor=passed)
    waits(f"waits for {FIRST} to run it 60 minutes clean")

    # An hour clean since: a passing doctor and no stopped feature at each pass. The others switch.
    seen_back(FIRST, 3600)
    switches()

    # The trial box put back to v0.1.0: its record starts again, and this box waits once more.
    card(FIRST, "0.1.0")
    waits(f"waits for {FIRST} to try it first")
    assert (
        json.loads((box.updates / "seen.json").read_text(encoding="utf-8"))[FIRST][0]
        == "0.1.0"
    )

    # `rudnik update --one` makes this box the trial box: the next pass switches it, and the mark is spent.
    with box.use():
        assert cli.main(["update", "--one", "--two"]) == cli.EXIT_REFUSED
        assert cli.main(["update", "--one"]) == 0
    assert (box.updates / "one").exists()
    switches()
    assert not (box.updates / "one").exists()
    waits(f"waits for {FIRST} to try it first")

    # A silent card holds nothing: with the first card silent, a live one after this home's and this home's own card
    # silent, the live one goes first; once this home's card is live, this box goes first.
    card(FIRST, "0.1.0", ago=600)
    card(LAST, "0.1.0")
    card(mine, "0.1.0", ago=600)
    waits(f"waits for {LAST} to try it first")
    card(mine, "0.1.0")
    switches()
    assert exits == [], exits
