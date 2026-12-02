"""The tools a box runs, kept level (spec 290): each card carries the versions of the CLIs the kit runs, the board names a
tool a box runs older than another live box, and `rudnik doctor` says the one command that levels it here.

The board upgrades nothing; the daily upgrade tick (rudnik/ticks/upgrade.py, spec 333) runs the updaters. The versions
are read at most once an hour (`<tool> --version`, the first version in what it prints) and kept in
<state>/board/tools.json; a tool not on PATH, or that gives no version, is no entry."""

import json
import os
import re
import shutil
import time
from contextlib import suppress

from rudnik import conf, detect, stops

from .account import tables

TOOLS = ("claude", "codex", "gemini", "podman", "git", "uv")
READ_EVERY_SECONDS = 3600
KEPT = "tools.json"
# A version is a number, bounded: a card is another box's word, and int() refuses a number over 4300 digits.
NUMBERS = re.compile(r"\d{1,9}(?:\.\d{1,9}){0,7}")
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
                return shown(kept)
    read = {
        tool: detect.version(binary, os.environ)
        for tool in TOOLS
        if (binary := shutil.which(tool))
    }
    # A version is a number: a tool whose --version fails or names none (detect's `?`) is no entry.
    found = shown(read)
    path.parent.mkdir(mode=conf.PRIVATE_DIR_MODE, parents=True, exist_ok=True)
    conf.write_atomic(path, json.dumps(found) + "\n")
    return found


def shown(tools: object) -> dict[str, str]:
    """{tool: version} of tools, a card's or a read's, as the board and doctor weigh it: a tool of TOOLS whose version is
    a number; anything else is no entry."""
    held = tools if conf.is_table(tools) else {}
    return {
        tool: each
        for tool, each in held.items()
        if tool in TOOLS and isinstance(each, str) and _numbers(each)
    }


def _numbers(version: object) -> tuple[int, ...]:
    found = NUMBERS.fullmatch(version) if isinstance(version, str) else None
    return tuple(map(int, found.group(0).split("."))) if found else ()


def _boxes(entries: list[conf.Table]) -> list[conf.Table]:
    """Every box of every project's entry: a tool is level across the fleet, not within one project."""
    return [box for each in entries for box in tables(each.get("boxes"))]


def newest(boxes: list[conf.Table], but: str) -> dict[str, tuple[str, str]]:
    """{tool: (the newest version a live box other than `but` runs, the first such box's `<box>`)} over boxes as the
    board shows them: a box is never behind its own card."""
    found: dict[str, tuple[str, str]] = {}
    for box in boxes:
        tools = box.get("tools")
        if box.get("silent") or box.get("box") == but or not conf.is_table(tools):
            continue
        for tool, version in tools.items():
            if _numbers(version) > _numbers(found.get(tool, ("", ""))[0]):
                found[tool] = (str(version), str(box.get("box")))
    return found


def mark(entries: list[conf.Table]) -> None:
    """Each box's `behind` in every project's entry: the tools it runs older than another live box of any project,
    `<tool> <have> < <newest> on <box>`; a silent box counts for nothing, so its own is empty."""
    boxes = _boxes(entries)
    for box in boxes:
        top = newest(boxes, str(box.get("box")))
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


def unset(entries: list[conf.Table]) -> str | None:
    """Doctor's line (spec 219's hook): each tool this box runs older than another live box of any project's entry and
    the command that levels it; None when this box is level."""
    top, mine = newest(_boxes(entries), stops.BOX), here()
    lines = [
        f"{tool} {have} here, {top[tool][0]} on {top[tool][1]}: {level(tool, top[tool][0])}"
        for tool, have in mine.items()
        if tool in top and _numbers(have) and _numbers(have) < _numbers(top[tool][0])
    ]
    return "; ".join(lines) if lines else None
