"""The tools a box runs are kept level (spec 290): the card carries their versions, the board names a box behind, doctor
says the command that levels it, and nothing upgrades a tool by itself.

The board plug-in is installed as `uv tool install --with` would (tests/kit.py's `plugin`), in a kit home of the walk's own
(tests/kit.py's `home`) whose PATH is one folder: stand-in claude, codex, uv and podman that print a version, a stand-in
gemini that prints none, each keeping each run's arguments, and the host's git. Project demo is a clone of a temp remote;
the other boxes' cards are written on that remote as the board's tick writes them."""

import json
import os
import shlex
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

from rudnik import cli, conf, detect, stops
from rudnik.verbs import doctor

PROJECT = "demo"
CARDS = "refs/rudnik/card/"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
HERE_BOX = "mbox"
_TOOL = """#!/bin/sh
printf '%s\\n' "$*" >> {runs}
printf '%s\\n' {said}
"""


def test_the_tools_a_box_runs_are_kept_level_and_never_upgraded_by_themselves(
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
    runs = tmp / "runs"

    def say(tool: str, line: str) -> None:
        """The stand-in tool on PATH, printing line to `<tool> --version`."""
        path = tools / tool
        text = _TOOL.format(runs=shlex.quote(str(runs)), said=shlex.quote(line))
        _ = path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    say("claude", "2.1.0 (Claude Code)")
    say("codex", "codex-cli 0.50.0")
    say("uv", "uv 0.9.0 (x86_64-unknown-linux-gnu)")
    say("podman", "podman version 5.2.0")
    say("gemini", "gemini: no version to say")
    git = detect.version(real_git, env)
    conf.config_path().mkdir(parents=True, exist_ok=True)
    _ = conf.found_path().write_text('[machine]\nos = "Arch Linux"\n', encoding="utf-8")

    site = tmp / "site"
    site.mkdir()
    board = __import__(kit.plugin("board", site, monkeypatch))
    remote = kit.remote(tmp, {"specs/ORDER.md": "next 1\n"})
    _ = kit.clone(remote, conf.state_dir() / PROJECT / "main", env)

    def bare(*args: str) -> str:
        return subprocess.run(
            ["git", "--git-dir", str(remote), *args],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        ).stdout.strip()

    def card(name: str, ago: int, tools_run: dict[str, str]) -> None:
        """Another box's card on the remote, as the board's tick writes it."""
        made, _, made_id = name.rpartition("-")
        body = {
            "box": made,
            "id": made_id,
            "at": int(time.time()) - ago,
            "kit": "0.1.0",
        }
        body |= {"machine": {}, "seats": [], "features": [], "doctor": None}
        sha = bare(
            "commit-tree", EMPTY_TREE, "-m", json.dumps(body | {"tools": tools_run})
        )
        _ = bare("update-ref", f"{CARDS}{name}", sha)

    def tick() -> dict[str, str]:
        """The board's tick a minute after the last; this box's card's tools as the remote has them."""
        for stamp in (conf.state_dir() / "board").glob("*.stamp"):
            os.utime(stamp, (time.time() - 90, time.time() - 90))
        board.tick(PROJECT)
        mine = json.loads(
            bare("log", "-1", "--format=%B", f"{CARDS}{board.card_name()}")
        )
        return mine["tools"]

    def boxes() -> dict[str, dict[str, object]]:
        """The boxes of `rudnik board --json`, by box name."""
        _ = capsys.readouterr()
        assert cli.main(["board", "--json"]) == 0
        (entry,) = json.loads(capsys.readouterr().out)["projects"]
        return {box["box"]: box for box in entry["boxes"]}

    def doctor_line() -> list[tuple[str, bool, str]]:
        return [check for check in doctor._plugins() if check[0] == "plugin-board"]  # pyright: ignore[reportPrivateUsage]

    # The card carries the version of each tool on PATH; gemini gives no version, so it is no entry.
    found = {
        "claude": "2.1.0",
        "codex": "0.50.0",
        "podman": "5.2.0",
        "git": git,
        "uv": "0.9.0",
    }
    assert tick() == found

    # The versions are read once an hour: a newer claude shows on the card once the kept read is an hour old.
    say("claude", "2.2.0 (Claude Code)")
    assert tick() == found
    kept = conf.state_dir() / "board" / "tools.json"
    os.utime(kept, (time.time() - 3700, time.time() - 3700))
    assert tick() == found | {"claude": "2.2.0"}

    # Another live box runs a newer claude and git, an older uv, and gemini; a silent box runs a newer codex and an older uv.
    # The board names what each live box runs older than another live box; the silent box counts for nothing, and is named
    # behind on nothing.
    card(
        "aa-11111111",
        0,
        {"claude": "2.3.0", "uv": "0.8.0", "gemini": "0.70.0", "git": "9999.0"},
    )
    card("zz-22222222", 600, {"codex": "9.9.9", "uv": "0.1.0"})
    shown = boxes()
    assert shown[HERE_BOX]["behind"] == [
        "claude 2.2.0 < 2.3.0 on aa",
        f"git {git} < 9999.0 on aa",
    ]
    assert shown["aa"]["behind"] == [f"uv 0.8.0 < 0.9.0 on {HERE_BOX}"]
    assert shown["zz"]["behind"] == []
    assert shown[HERE_BOX]["tools"] == found | {"claude": "2.2.0"}

    # Doctor names each and the one command that levels it here: claude's own, git's by this box's os.
    levels = "claude 2.2.0 here, 2.3.0 on aa: claude update; "
    levels += f"git {git} here, 9999.0 on aa: sudo pacman -S --needed git"
    assert doctor_line() == [("plugin-board", True, levels)]

    # Level again: doctor says nothing of the tools.
    card("aa-11111111", 0, {"claude": "2.2.0", "git": git})
    assert doctor_line() == []
    assert boxes()[HERE_BOX]["behind"] == []

    # No tool was ever run for anything but its version.
    assert set(runs.read_text(encoding="utf-8").splitlines()) == {"--version"}


def test_a_box_is_behind_a_box_of_any_project_and_never_its_own_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`behind` and doctor's line weigh every live box of every project, and never this box's own card."""
    tmp = tmp_path.resolve()
    env = kit.home(tmp)
    tools = tmp / "tools"
    tools.mkdir()
    real_git = shutil.which("git")
    assert real_git is not None
    (tools / "git").symlink_to(real_git)
    claude = tools / "claude"
    _ = claude.write_text("#!/bin/sh\necho '2.2.0 (Claude Code)'\n", encoding="utf-8")
    claude.chmod(0o755)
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
    remotes = {
        name: kit.remote(tmp, {"specs/ORDER.md": "next 1\n"}) for name in ("one", "two")
    }
    for name, remote in remotes.items():
        _ = kit.clone(remote, conf.state_dir() / name / "main", env)

    def card(project: str, name: str, claude_version: str) -> None:
        made, _, made_id = name.rpartition("-")
        body = {"box": made, "id": made_id, "at": int(time.time()), "kit": "0.1.0"}
        body |= {"tools": {"claude": claude_version}}
        git = ["git", "--git-dir", str(remotes[project])]
        sha = subprocess.run(
            [*git, "commit-tree", EMPTY_TREE, "-m", json.dumps(body)],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        ).stdout.strip()
        _ = subprocess.run(
            [*git, "update-ref", f"{CARDS}{name}", sha], env=env, check=True
        )

    def behind() -> dict[str, list[str]]:
        projects = board.snapshot({})["projects"]
        return {box["box"]: box["behind"] for each in projects for box in each["boxes"]}

    # This box's own card, an hour old in its claude, is newer than what runs here now: doctor says nothing, as no other
    # live box runs a newer claude.
    card("one", f"{HERE_BOX}-33333333", "2.3.0")
    card("one", "aa-11111111", "2.0.0")
    assert [check for check in doctor._plugins() if check[0] == "plugin-board"] == []  # pyright: ignore[reportPrivateUsage]
    assert behind() == {HERE_BOX: [], "aa": [f"claude 2.0.0 < 2.3.0 on {HERE_BOX}"]}

    # A newer claude on a box of project two: the boxes of project one are behind it too.
    card("two", "bb-22222222", "3.0.0")
    assert behind() == {
        HERE_BOX: ["claude 2.3.0 < 3.0.0 on bb"],
        "aa": ["claude 2.0.0 < 3.0.0 on bb"],
        "bb": [],
    }

    # A card's version too long to be a number (int() refuses one over 4300 digits) is no entry: the board and doctor
    # stand, and nothing is behind it.
    card("two", "cc-44444444", "1" * 4301)
    assert behind()["cc"] == []
    assert behind()["aa"] == ["claude 2.0.0 < 3.0.0 on bb"]
    assert [check[0] for check in doctor._plugins()] == ["plugin-board"]  # pyright: ignore[reportPrivateUsage]
