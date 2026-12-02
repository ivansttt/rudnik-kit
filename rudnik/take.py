"""Taking a ready spec while a slot is free (spec 026), out of loop.py (spec 127); box is stops.BOX as the tick reads it."""

import functools
import re
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime

from rudnik import cli, conf, feature, order, project, role, route, spec

ONE_FAMILY = "one-family"
DEFAULT_SLOTS = 1
PAUSE = "pause"  # <state>/pause: until when this box takes nothing new (spec 259)
PAUSE_MAX = 7 * 24 * 60  # the longest pause in minutes, a week (spec 259)
Reader = Callable[[str], str | None]
FAULT = re.compile(r"\d+-fault-")  # a fault spec of the kit (spec 320)


def free_slots(name: str) -> int:
    """The slots of the box's limits the project's features leave free; none or fewer is 0 or less."""
    return int(conf.limit("slots", default=DEFAULT_SLOTS)) - len(feature.features(name))


def two_families() -> bool:
    """Whether a builder could start here: the seats ready on this box are of two families."""
    why = route.why_none("build", role.seats_here(), route.load_ranks())
    return why is None or why[0] != ONE_FAMILY


def take(name: str, current: order.Order, box: str) -> None:
    """While a slot is free and a builder could start, take the first ready spec that waits for nothing; a full box
    holding no fault spec takes one fault spec (spec 321)."""
    free = free_slots(name)
    full = free == 0
    fixing = any(FAULT.match(f.spec) for f in feature.features(name))
    if free < 0 or (full and fixing) or not two_families():
        return
    repo = project.main(name)
    passed: set[str] = set()
    for _ in range(max(free, 1)):
        read = functools.cache(functools.partial(project.show, name))
        found = _first_ready(name, current, read, passed, full)
        if found is None:
            return
        _take_one(name, *found, box)
        current = order.read(repo)


class _Pass(Exception):
    """A plug-in failed, or a start cannot be used: the tick passes over the spec, saying why on stderr."""


def _first_ready(
    name: str, lines: order.Order, read: Reader, passed: set[str], full: bool = False
) -> tuple[str, str] | None:
    """The first ready spec free to take on lines that no plug-in holds, a fault spec alone when full, with the commit
    its branch starts at; a spec passed over joins passed and is not asked about again this tick."""
    for each, w in lines.specs().items():
        fits = not full or FAULT.match(each) is not None
        if w[:2] not in order.READY or each in passed or not fits:
            continue
        if not _free(each, lines, read):
            continue
        try:
            if held(name, each) is None:
                return each, _start_at(
                    name, each, _asked(name, cli.PLUGIN_STARTS, each)
                )
        except _Pass as why:
            say(name, str(why))
        passed.add(each)
    return None


def held(name: str, each: str) -> str | None:
    """Why each is held: this box's pause, the project's hold line (spec 259), else "<package>: <answer>" of the first
    plug-in that holds it or a plug-in's fault; None when free."""
    if (until := paused()) is not None:
        return f"this box's pause, until {datetime.fromtimestamp(until).astimezone():%H:%M}"
    if (hold := order.read(project.main(name)).holding()) is not None:
        return f"the project's hold: {hold or 'held'}"
    try:
        said = _asked(name, cli.PLUGIN_HOLDS, each)
    except _Pass as why:
        say(name, str(why))
        return str(why)
    return next((f"{who}: {answer}" for who, answer in said), None)


def paused() -> float | None:
    """Until when this box takes nothing new (`rudnik pause`, spec 259); None when it is not paused."""
    try:
        until = float((conf.state_dir() / PAUSE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return until if time.time() < until <= time.time() + 60 * PAUSE_MAX else None


def _asked(name: str, group: str, each: str) -> list[tuple[str, str]]:
    """(package, answer) of every plug-in in group that answers a string for each; one that fails holds it."""
    kind = group.removeprefix("rudnik.").removesuffix("s")
    said: list[tuple[str, str]] = []
    for entry in cli.plugins(group):
        who = f"{kind} {cli.package(entry)} {entry.name}"
        try:
            answer = getattr(entry.load(), kind)(name, each)
        except cli.PLUGIN_FAULTS as err:
            raise _Pass(f"{who}: {cli.fault(err)}") from err
        if not isinstance(answer, str | None):
            raise _Pass(f"{who}: answered {type(answer).__name__}, no str or None")
        if answer is not None:
            said.append((cli.package(entry), answer))
    return said


def _start_at(name: str, each: str, said: list[tuple[str, str]]) -> str:
    """The commit the one start that answered names, fetched into the clone; origin/main when none answered."""
    if len(said) > 1:
        raise _Pass(
            f"start {' '.join(sorted({p for p, _ in said}))}: two or more starts for {each}"
        )
    if not said:
        return "origin/main"
    (owner, ref), here = said[0], f"refs/rudnik/starts/{each}"
    who = f"start {owner}: {ref} for {each}"
    try:
        with conf.locked(project.main(name)):
            done = project.git(name, "fetch", "-q", "origin", f"+{ref}:{here}")
        if done.returncode == 0:
            done = project.git(
                name, "rev-parse", "--verify", "-q", f"{here}^{{commit}}"
            )
    except (subprocess.SubprocessError, OSError, ValueError) as err:
        raise _Pass(f"{who}: {err}") from err
    if done.returncode != 0:
        raise _Pass(f"{who} is no commit: {done.stderr.strip()}")
    return done.stdout.strip()


def _free(each: str, lines: order.Order, read: Reader) -> bool:
    """Whether each's spec is on main, its ## Depends on have all landed and its ## Files no building spec names."""
    text = read(f"specs/{each}.md")
    if text is None:
        return False
    specs = lines.specs()
    if any(specs.get(dep, [""])[0] != "landed" for dep in spec.depends(text)):
        return False
    building = [other for other, words in specs.items() if words[1:2] == ["building"]]
    busy = {
        path
        for other in building
        for path in spec.files(read(f"specs/{other}.md") or "")
    }
    return not busy & set(spec.files(text))


def _take_one(name: str, ready: str, base: str, box: str) -> None:
    """The folder first, its branch at base, then the claim's push, judged again on the main it goes on; a
    refused push removes the folder, an accepted one is recorded."""
    with conf.locked(conf.state_dir() / name / "features"):
        if not (project.main(name) / ".git").exists():
            return  # a remove got there first
        done = project.git(name, "rev-parse", "--verify", f"{base}^{{commit}}")
        if done.returncode != 0:
            raise cli.Refused(f"rev-parse {base} in {name}: {done.stderr.strip()}")
        claim = order.claim()

        def make(read: Reader) -> dict[str, str]:
            text = read(order.ORDER)
            if text is None:
                raise cli.Refused(f"{name}: origin/main has no {order.ORDER}")
            lines = order.Order(text)
            if not _free(ready, lines, functools.cache(read)):
                raise order.Taken(f"{ready} is no longer free to take on main")
            if lines.holding() is not None:
                raise order.Taken(f"{name} is held on main")
            lines.take(ready, box, claim)
            return {order.ORDER: lines.text()}

        f = feature.start(name, ready, done.stdout.strip(), claim)
        try:
            _ = order.commit(project.main(name), make, f"{box} takes {ready}")
        except order.Taken:
            f.remove()
            return
        except cli.Refused:
            f.remove()
            raise
        f.log("take", claim=claim)


def say(name: str, text: str) -> None:
    print(f"rudnik: {name}: {cli.one_line(text)}", file=sys.stderr)
