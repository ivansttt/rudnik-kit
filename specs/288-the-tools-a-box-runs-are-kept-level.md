# The tools a box runs are kept level: each card carries their versions, the board names a box behind, doctor says the command

## What
Each box runs its own claude, codex, gemini, podman, git and uv. A user with several boxes finds out a box is behind
only when a build there fails on an old CLI. With this change:

- Each box's board card (spec 100) carries `tools`: the version of each of those CLIs on PATH (the first version in
  `<tool> --version`, as `detect.version` reads a seat's), read at most once an hour and kept in
  `<state>/board/tools.json`; a tool not on PATH, or whose `--version` gives no version (`detect.version`'s `?`), is
  no entry.
- The board (`rudnik board --json`, each box) gains `behind`: each tool that box runs older than another live box,
  `<tool> <have> < <newest> on <box>`. A silent card neither counts nor sets the newest, and its own `behind` is empty.
- `rudnik doctor` on a box behind prints one ok line under `plugin-board` (spec 219's `unset()` hook): each tool, its
  version here, the newest and where, and the one command that levels it here: `claude update`,
  `npm install -g @openai/codex@<v>`, `npm install -g @google/gemini-cli@<v>`, `uv self update <v>`, and for podman
  and git the box's package manager by its found os (`sudo pacman -S --needed`, `sudo dnf upgrade`,
  `sudo apt install --only-upgrade`, else "your system's package upgrade of <tool>").
- Nothing upgrades a tool by itself: a user's tools are theirs. The walk proves every stand-in tool was only ever run
  with `--version`.

The card keeps its rule: codes and numbers only; a version is a number.

The new module (plugins/board/rudnik_board/tools.py), whole:
```python
"""The tools a box runs, kept level (spec 288): each card carries the versions of the CLIs the kit runs, the board names a
tool a box runs older than another live box, and `rudnik doctor` says the one command that levels it here.

Nothing is upgraded by itself: a user's tools are theirs. The versions are read at most once an hour (`<tool> --version`,
the first version in what it prints) and kept in <state>/board/tools.json; a tool not on PATH, or that gives no version, is
no entry."""

import json
import os
import re
import shutil
import time
from contextlib import suppress

from rudnik import conf, detect

TOOLS = ("claude", "codex", "gemini", "podman", "git", "uv")
READ_EVERY_SECONDS = 3600
KEPT = "tools.json"
NUMBERS = re.compile(r"\d+(?:\.\d+)*")
# The command that brings a tool to a version on this box; a system package by the box's os (its found.toml name).
LEVEL = {
    "claude": "claude update",
    "codex": "npm install -g @openai/codex@{version}",
    "gemini": "npm install -g @google/gemini-cli@{version}",
    "uv": "uv self update {version}",
}
PACKAGES = {
    "Arch": "sudo pacman -S --needed {tool}",
    "Fedora": "sudo dnf upgrade {tool}",
    "Ubuntu": "sudo apt install --only-upgrade {tool}",
    "Debian": "sudo apt install --only-upgrade {tool}",
}


def here() -> dict[str, str]:
    """{tool: version} of each tool of TOOLS on PATH, read afresh when the kept read is an hour old."""
    path = conf.state_dir() / "board" / KEPT
    if path.is_file() and 0 <= time.time() - path.stat().st_mtime < READ_EVERY_SECONDS:
        with suppress(OSError, ValueError):
            kept: object = json.loads(path.read_bytes())
            if conf.is_table(kept):
                return {tool: str(version) for tool, version in kept.items()}
    read = {
        tool: detect.version(binary, os.environ)
        for tool in TOOLS
        if (binary := shutil.which(tool))
    }
    # A version is a number: a tool whose --version fails or names none (detect's `?`) is no entry.
    found = {tool: each for tool, each in read.items() if each != detect.UNKNOWN_VERSION}
    path.parent.mkdir(mode=conf.PRIVATE_DIR_MODE, parents=True, exist_ok=True)
    conf.write_atomic(path, json.dumps(found) + "\n")
    return found


def _numbers(version: object) -> tuple[int, ...]:
    found = NUMBERS.match(version) if isinstance(version, str) else None
    return tuple(map(int, found.group(0).split("."))) if found else ()


def newest(boxes: list[conf.Table]) -> dict[str, tuple[str, str]]:
    """{tool: (the newest version a live box runs, the first such box's `<box>`)} over boxes as the board shows them."""
    found: dict[str, tuple[str, str]] = {}
    for box in boxes:
        tools = box.get("tools")
        if box.get("silent") or not conf.is_table(tools):
            continue
        for tool, version in tools.items():
            if _numbers(version) > _numbers(found.get(tool, ("", ""))[0]):
                found[tool] = (str(version), str(box.get("box")))
    return found


def mark(boxes: list[conf.Table]) -> None:
    """Each box's `behind`: the tools it runs older than another live box, `<tool> <have> < <newest> on <box>`; a silent
    box counts for nothing, so its own is empty."""
    top = newest(boxes)
    for box in boxes:
        tools = box.get("tools")
        held = tools if conf.is_table(tools) and not box.get("silent") else {}
        box["behind"] = [
            f"{tool} {have} < {top[tool][0]} on {top[tool][1]}"
            for tool, have in held.items()
            if tool in top
            and _numbers(have)
            and _numbers(have) < _numbers(top[tool][0])
        ]


def level(tool: str, version: str) -> str:
    """The one command that brings tool to version on this box."""
    if tool in LEVEL:
        return LEVEL[tool].format(version=version)
    found = conf.found().get("machine")
    name = str(found.get("os", "")) if conf.is_table(found) else ""
    command = next((line for word, line in PACKAGES.items() if word in name), None)
    return (command or "your system's package upgrade of {tool}").format(tool=tool)


def unset(boxes: list[conf.Table]) -> str | None:
    """Doctor's line (spec 219's hook): each tool this box runs older than another live box of boxes and the command
    that levels it; None when this box is level."""
    top, mine = newest(boxes), here()
    lines = [
        f"{tool} {have} here, {top[tool][0]} on {top[tool][1]}: {level(tool, top[tool][0])}"
        for tool, have in mine.items()
        if tool in top and _numbers(have) and _numbers(have) < _numbers(top[tool][0])
    ]
    return "; ".join(lines) if lines else None
```

plugins/board/rudnik_board/__init__.py and the board walk's bound (the trial's diff on main):
```diff
diff --git i/plugins/board/rudnik_board/__init__.py w/plugins/board/rudnik_board/__init__.py
index 50b85e5d..99257b81 100644
--- i/plugins/board/rudnik_board/__init__.py
+++ w/plugins/board/rudnik_board/__init__.py
@@ -32,6 +32,7 @@ from rudnik.ticks.beat import SILENT_AFTER_SECONDS
 from rudnik.verbs import doctor, note, reject, retry, stop, withdraw
 from rudnik.verbs.version import declared_version
 
+from . import tools
 from .account import card_of as _card
 from .account import code, share
 from .account import tables as _tables
@@ -94,6 +95,7 @@ def tick(name: str) -> None:
     card["doctor"] = _doctor()
     # Until when this box takes nothing new (spec 260), else None.
     card["paused"] = take.paused()
+    card["tools"] = tools.here()  # the CLIs' versions (spec 288)
     sha = _git(
         name,
         *("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost"),
@@ -103,6 +105,12 @@ def tick(name: str) -> None:
     share(name, CARDS, card, now)
 
 
+def unset() -> str | None:
+    """Doctor's line (spec 288): each tool this box runs older than another live box, and the command that levels it."""
+    entries = _tables(snapshot({}).get("projects"))
+    return tools.unset([box for each in entries for box in _tables(each.get("boxes"))])
+
+
 def card_name() -> str:
     """This home's card, `<box>-<id>`: the ref name its tick pushes to."""
     return f"{loop.BOX}-{_made_once(conf.state_dir() / 'board' / ID_FILE, 4)}"
@@ -258,6 +266,7 @@ def entry(name: str) -> conf.Table:
     cards.sort(key=lambda card: -(_seconds(card.get("at")) or 0))
     now = time.time()
     boxes = [_box(card, now, withdrawn) for card in cards]
+    tools.mark(boxes)
     rows = [
         _row(name, spec, words, cards)
         for spec, words in specs.items()
@@ -278,6 +287,7 @@ def _box(card: conf.Table, now: float, withdrawn: set[str]) -> conf.Table:
     }
     held = _tables(card.get("features"))
     shown["features"] = [each for each in held if each.get("spec") not in withdrawn]
+    shown["tools"] = card.get("tools")
     shown["silent"] = now - (_seconds(card.get("at")) or 0) > SILENT_AFTER_SECONDS
     return shown
 
diff --git i/tests/test_board.py w/tests/test_board.py
index 914328cd..ac814493 100644
--- i/tests/test_board.py
+++ w/tests/test_board.py
@@ -624,7 +624,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     # the planner's question (spec 240), by 20 more for a row's note, withdraw and reject (spec 256), and by 20 more for
     # the web app manifest and the phone's layout (spec 257), and by 20 more for a box's last doctor verdict (spec 263),
     # and by 4 more for a paused box on its card (spec 260), and by 20 more for the owner's looks, whose own module
-    # looks.py holds 90 lines at most (spec 269).
+    # looks.py holds 90 lines at most (spec 269), and by 10 more for the tools a box runs (spec 288).
     board_pkg = ROOT / "plugins" / "board" / "rudnik_board"
     for module, most in (("show.py", 69), ("logs.py", 69), ("looks.py", 90)):
         size = (board_pkg / module).read_bytes().count(b"\n")
@@ -641,7 +641,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         (board_pkg / each).read_bytes().count(b"\n")
         for each in ("__init__.py", "page.html")
     ]
-    assert sum(sizes) <= 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20, sizes
+    assert sum(sizes) <= 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20 + 10, sizes
 
     # The page: `rudnik board --port N` in a thread, on the loopback address. GET / is the HTML page; GET /board.json the
     # snapshot with an ETag, and 304 when asked again with it; any other method is 405.
```

## Acceptance
- [ ] A new tests/test_board_tools.py holds one walk,
  `test_the_tools_a_box_runs_are_kept_level_and_never_upgraded_by_themselves`, exactly as below: stand-in claude,
  codex, uv and podman, a gemini that gives no version, and the host's git alone on PATH; the card's tools, no gemini;
  the hourly read; another live box and a silent one that runs an older uv and is behind on nothing; `behind` on
  `rudnik board --json`; doctor's line with `claude update` and pacman's line for git; level
  again, no line; only `--version` ever run.
- [ ] `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` (tests/test_board.py): the bound on the
  board's module and page gains ` + 10` at the end of main's sum, and its comment names this spec, as the diff above.
- [ ] tests/test_board_tools.py, tests/test_board.py, tests/test_doctor.py, tests/test_alerts_stop.py and
  tests/test_update_trial.py pass.
- [ ] No line is added under rudnik/ or tools/: no grant file; tests/test_module_budget.py does not change.

The walk (tests/test_board_tools.py), whole:
```python
"""The tools a box runs are kept level (spec 288): the card carries their versions, the board names a box behind, doctor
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

from rudnik import cli, conf, detect, loop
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
    monkeypatch.setattr(loop, "BOX", HERE_BOX)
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
```

## Inputs
- what: each CLI's own `--version`, and the cards the board already reads
- from: this box and the project remotes

## Files
- plugins/board/rudnik_board/tools.py
- plugins/board/rudnik_board/__init__.py
- tests/test_board.py
- tests/test_board_tools.py

## Depends on
-

## Size
+112 in the new board module, +10 in the board's module, +168 in the new walk, +2 in the board walk; nothing under
rudnik/. A trial build on main (after spec 269 landed) passed `just check`: 475 tests. The diff only grows: a fact
nobody carried.

## Out of scope
- The board page showing `behind`: page.html has other writers' ready specs on it; the snapshot carries it, so a page
  line is one small spec once page.html is free.
- `rudnik status` naming it: status is this box's view; the board is the fleet's.
- Upgrading by itself, or a held-back version list (the fleet kit's versions.txt): the user decides.
- The CLIs inside the sandbox image: this reads the host's, as the seats' versions are read today.
