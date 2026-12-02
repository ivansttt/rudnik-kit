"""One verb says whether every box of the fleet is fit to build (spec 330): `rudnik health`, read from the cards.

The board plug-in is installed as `uv tool install --with` would (tests/kit.py's `plugin`), in a kit home of the walk's own
(tests/kit.py's `home`) whose PATH holds the host's git alone, so this box finds no seat. Project demo is a clone of a temp
remote; this box's card is its board tick's, the other boxes' are written on that remote as the tick writes them. Project
other is a second clone, whose remote is gone at the end, so its cards cannot be read."""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit  # pyright: ignore[reportImplicitRelativeImport]

from rudnik import cli, conf, feature, stops

PROJECT = "demo"
OTHER = "other"
CARDS = "refs/rudnik/card/"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
HERE_BOX = "mbox"
LANDED = "005-a-spec-this-box-landed"
STOPPED = "007-a-spec-that-stopped"


def test_health_says_per_box_its_loop_kit_landing_seats_doctor_and_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tmp = tmp_path.resolve()
    env = kit.home(tmp)
    tools = tmp / "tools"
    tools.mkdir()
    real_git = shutil.which("git")
    assert real_git is not None
    (tools / "git").symlink_to(real_git)
    env["PATH"] = str(tools)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    for name in [
        n for n in os.environ if n.startswith(("XDG_", "RUDNIK_")) and n not in env
    ]:
        monkeypatch.delenv(name)
    monkeypatch.setattr(stops, "BOX", HERE_BOX)
    site = tmp / "site"
    site.mkdir()
    board = __import__(kit.plugin("board", site, monkeypatch))
    remote = kit.remote(tmp, {"specs/ORDER.md": "next 1\n"})
    _ = kit.clone(remote, conf.state_dir() / PROJECT / "main", env)
    remote_other = kit.remote(tmp, {"specs/ORDER.md": "next 1\n"})
    _ = kit.clone(remote_other, conf.state_dir() / OTHER / "main", env)

    def bare(*args: str, at: Path = remote) -> str:
        return subprocess.run(
            ["git", "--git-dir", str(at), *args],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        ).stdout.strip()

    def card(name: str, ago: int, at: Path = remote, **fields: object) -> None:
        """Another box's card on the remote, as the board's tick writes it."""
        made, _, made_id = name.rpartition("-")
        body: dict[str, object] = {"box": made, "id": made_id, "kit": "0.2.6"}
        body |= {"at": int(time.time()) - ago, "machine": {}, "features": []}
        body |= {"seats": [{"name": "claude", "state": "ready", "paused": None}]}
        body |= {"doctor": {"miss": None, "at": int(time.time())}} | fields
        sha = bare("commit-tree", EMPTY_TREE, "-m", json.dumps(body), at=at)
        _ = bare("update-ref", f"{CARDS}{name}", sha, at=at)

    # This box landed a spec: its card carries the newest landing, its spec and when.
    fields = {"commit": "c0ffee", "claim": "c1a1m0a7", "rounds": 1, "authors": []}
    feature.log(PROJECT, LANDED, "landed", **fields, reviewer="r", waited=0)
    board.tick(PROJECT)
    mine = json.loads(bare("log", "-1", "--format=%B", f"{CARDS}{board.card_name()}"))
    assert mine["landed"]["spec"] == LANDED, mine
    assert abs(mine["landed"]["at"] - time.time()) < 60, mine

    # A fit box, a silent one, an unfit one and one whose feature stopped. The fit box's newest card is project other's,
    # which names no landing: its line still names its landing in demo.
    card("aa-11111111", 0, at=remote_other)
    card("aa-11111111", 30, landed={"spec": LANDED, "at": int(time.time()) - 7200})
    card("bb-22222222", 600)
    card("cc-33333333", 0, doctor={"miss": "podman", "at": int(time.time())})
    card("dd-44444444", 0, features=[{"spec": STOPPED, "stopped": "blocked"}])
    _ = capsys.readouterr()
    assert cli.main(["health"]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "fleet health: 5 boxes", lines
    by_box = {line.split()[1]: line for line in lines[1:-1]}
    tail = "kit 0.2.6  landed none  seats claude ready  doctor ok"
    assert by_box["aa-11111111"].startswith("  PASS  aa-11111111  loop alive (card "), (
        lines
    )
    assert by_box["aa-11111111"].endswith(
        f"kit 0.2.6  landed {LANDED} 120m ago  seats claude ready  doctor ok"
    ), lines
    assert by_box["bb-22222222"].startswith(
        "  FAIL  bb-22222222  loop silent (card 6"
    ), lines
    assert by_box["bb-22222222"].endswith(tail), lines
    assert by_box["cc-33333333"].startswith("  FAIL"), lines
    assert by_box["cc-33333333"].endswith("doctor podman"), lines
    assert by_box["dd-44444444"].startswith("  FAIL"), lines
    assert by_box["dd-44444444"].endswith(
        f"{tail}  stopped {PROJECT}/{STOPPED} blocked"
    ), lines
    # This box: alive, its landing on its card, no seat found and doctor never run here, so it fails.
    here = by_box[board.card_name()]
    assert here.startswith(f"  FAIL  {board.card_name()}  loop alive"), lines
    assert f"  landed {LANDED} 0m ago  seats none  doctor never ran" in here, lines
    assert lines[-1].startswith("FAIL: "), lines

    # Project other's remote is gone and demo keeps only the fit box's card: every box read is fit, yet health fails,
    # for other's boxes go unseen.
    shutil.rmtree(remote_other)
    for name in ("bb-22222222", "cc-33333333", "dd-44444444", board.card_name()):
        _ = bare("update-ref", "-d", f"{CARDS}{name}")
    assert cli.main(["health"]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "fleet health: 1 boxes", lines
    assert f"  FAIL  {OTHER} unread: its cards could not be fetched" in lines, lines
    assert lines[2].startswith("  PASS  aa-11111111  loop alive"), lines
    assert f"landed {LANDED} 120m ago" in lines[2], lines
    assert lines[-1].startswith("FAIL: "), lines
