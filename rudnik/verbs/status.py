"""The board: every spec of every project and every seat of this box, read from files only.

Spec 028. It spends no call and writes nothing; `--fetch` first fetches each project shown, the only write it makes."""

import functools
import time
from datetime import datetime

from rudnik import (
    cli,
    conf,
    feature,
    order,
    project,
    quota,
    role,
    route,
    seats,
    spec,
    stops,
    take,
)
from rudnik.ticks import tidy
from rudnik.verbs.seats import login_ends

SHOWN = 3  # ready specs and landed specs shown, each
DAY_SECONDS = 24 * 60 * 60
STEP_ROLES = {"building": "build", "gated": "review"}
COUNTED = ("landed", "building", "ready", "stopped")
BY_HAND = "remove it by hand, with podman unshare rm -rf when a container's user owns what is in it"
# Spec 230: a project whose add did not finish has a clone but no order on main; the url may hold a password.
UNSET = "not set up: origin/main has no specs/ORDER.md; rudnik add <its git url> --yes pushes it, or says what main needs first"

Specs = dict[str, list[str]]
Statuses = dict[str, feature.Status | None]


class Seats:
    """What routing reads now: the seats, the ranks, the pauses and the share each has left."""

    def __init__(self, now: float) -> None:
        self.now: float = now
        self.here: dict[str, conf.Table] = role.seats_here(versions=False)
        self.ranks: dict[str, list[str]] = route.load_ranks()
        self.pauses: dict[str, tuple[float, str, str]] = quota.pauses(now)
        self.paused: route.Paused = {s: (u, w) for s, (u, _, w) in self.pauses.items()}
        self.readings: dict[str, quota.Reading] = quota.readings(now)
        self.left: dict[str, float] = {s: r.left for s, r in self.readings.items()}

    def choices(self, job: str, authors: list[str]) -> list[route.Choice]:
        return route.choices(
            job,
            self.here,
            self.ranks,
            authors=authors,
            paused=self.paused,
            left=self.left,
        )

    def why_none(self, job: str, authors: list[str]) -> tuple[str, str] | None:
        return route.why_none(
            job,
            self.here,
            self.ranks,
            authors=authors,
            paused=self.paused,
            left=self.left,
        )


def main(args: list[str]) -> int:
    every, shown = _projects(args)
    for name in shown if "--fetch" in args else ():
        project.fetch(name)
    board = Seats(time.time())
    builder = board.choices("build", [])
    authors = [builder[0].family] if builder else []
    held = _held(board, authors)
    if held:
        print(held)
    if (until := take.paused()) is not None:
        print(
            f"paused: this box takes nothing new until {_when(until, False)}; rudnik pause --off"
        )
    for stamp in sorted(conf.state_dir().glob("*/tidy")):  # spec 329
        for path, since in tidy.left(stamp.parent.name).items():
            print(f"tidy: cannot remove {path} since {since}; {BY_HAND}")
    orders = {
        name: order.read(project.main(name)).specs()
        for name in every
        if project.show(name, order.ORDER) is not None
    }
    for name in shown:
        if name in orders:
            _project(name, orders, board)
        else:
            print(f"{name}: {UNSET}")
    for name in sorted(board.here):
        print(_seat(name, board))
    print(f"build -> {_route(board, 'build', [])}")
    # The review is computed against the builder's family: with no builder there is nothing to review.
    review = _route(board, "review", authors) if builder else "waits for a builder"
    print(f"review -> {review}")
    return 0


def _projects(args: list[str]) -> tuple[list[str], list[str]]:
    """Every project here, and those to show: the one named, else every one."""
    named = [arg for arg in args if arg != "--fetch"]
    every = project.projects() if conf.state_path().is_dir() else []
    if len(named) > 1 or any(name not in every for name in named):
        raise cli.Refused(
            f"status takes one project of {every} and --fetch at most, got {' '.join(args)!r}"
        )
    return every, named or every


def _route(board: Seats, job: str, authors: list[str]) -> str:
    picked = board.choices(job, authors)
    if picked:
        return f"{picked[0].seat} ({picked[0].model})"
    why = board.why_none(job, authors)
    return f"waits: {why[1]}" if why else "waits"


def _held(board: Seats, authors: list[str]) -> str:
    """The first line when nothing can land; "" when something can."""
    whys = [board.why_none("build", []), board.why_none("review", authors)]
    if any(why and why[0] == take.ONE_FAMILY for why in whys):
        add = route.second(board.here, board.ranks) or "add a seat of another family"
        return f"held: nothing is built and nothing lands without a second model family; {add}"
    first = next((why for why in whys if why), None)
    return f"held: {first[1]}" if first else ""


def _statuses(name: str) -> Statuses:
    """Each local feature's status; None for one whose folder went while it was read (a landing removes it)."""
    found: Statuses = {}
    for f in feature.features(name):
        try:
            found[f.spec] = f.status
        except (OSError, ValueError, TypeError):
            found[f.spec] = None
    return found


def _project(name: str, orders: dict[str, Specs], board: Seats) -> None:
    specs = orders[name]
    statuses = _statuses(name)
    kinds = {each: _kind(words, statuses.get(each)) for each, words in specs.items()}
    of = {kind: [each for each in specs if kinds[each] == kind] for kind in COUNTED}
    print(f"{name}: {', '.join(f'{len(of[kind])} {kind}' for kind in COUNTED)}")
    if red := _main_red(name):
        print(f"  {red}")
    for each in of["stopped"]:
        retry = _retry(name, each, orders)
        print(f"  {each}  {_stop(specs[each], statuses.get(each))}  {retry}")
    building = [
        f"  {each}  {_building(specs[each], statuses.get(each), board)}"
        for each in of["building"]
    ]
    for line in sorted(building, key=lambda line: " on " in line):
        print(line)
    read = functools.cache(functools.partial(project.show, name))
    for each in of["ready"][:SHOWN]:
        print(f"  {each}  ready, {_not_started(name, each, specs, read)}")
    for each in of["landed"][-SHOWN:]:
        print(f"  {each}  {' '.join(specs[each])}")


def _main_red(name: str) -> str:
    """The red main the newest green gate carried, else empty (spec 383)."""
    green = [
        r
        for r in feature.records(name)
        if (r["kind"], r.get("verdict")) == ("gate", "green")
    ]
    units = green[-1].get("main_red") if green else None
    if not isinstance(units, list) or not units:
        return ""
    return (
        f"main is red at {str(green[-1].get('main'))[:12]}: {' '.join(map(str, units))}"
    )


def _retry(name: str, each: str, orders: dict[str, Specs]) -> str:
    """The command that resumes a stop: the bare name is refused when another project holds it (spec 029)."""
    twice = any(each in specs for other, specs in orders.items() if other != name)
    return f"rudnik retry {f'{name}/{each}' if twice else each}"


def _kind(words: list[str], status: feature.Status | None) -> str:
    """The spec's place on the board: stopped in its own status counts as stopped whatever its order line says."""
    if status and status.get("stopped"):
        return "stopped"
    return words[1] if words[1:] and words[1] in order.HELD else words[0]


def _why(stopped: object) -> str:
    return str(stopped.get("why", "")) if conf.is_table(stopped) else str(stopped or "")


def _stop(words: list[str], status: feature.Status | None) -> str:
    if words[0] == "landed":
        return f"landed; local finalization stopped: {_why(status and status.get('stopped'))}"
    why = _why(status.get("stopped")) if status else " ".join(words[order.HELD_WORDS :])
    return f"stopped: {why}"


def _building(words: list[str], status: feature.Status | None, board: Seats) -> str:
    box = words[0]
    if box != stops.BOX:
        return f"building on {box}"
    if status is None:
        return "building"
    step = str(status.get("step", ""))
    said = f"{step}, round {status.get('round', 0)}"
    if "waiting" in status:
        return f"{said}, waits {status['waiting']}"
    job = STEP_ROLES.get(step)
    authors = status.get("authors")
    who = [str(author) for author in authors] if isinstance(authors, list) else []  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    why = board.why_none(job, who) if job else None
    return f"{said}, waits: {why[1]}" if why else said


def _not_started(name: str, each: str, specs: Specs, read: take.Reader) -> str:
    """Why a ready spec has not started: what it waits for, else that it is next."""
    text = read(f"specs/{each}.md")
    if text is None:
        return "its spec is not on main"
    after = [dep for dep in spec.depends(text) if specs.get(dep, [""])[0] != "landed"]
    if after:
        return f"after {', '.join(after)}"
    mine = set(spec.files(text))
    building = [other for other, words in specs.items() if words[1:2] == ["building"]]
    for other in building:
        shared = mine & set(spec.files(read(f"specs/{other}.md") or ""))
        if shared:
            return f"shares {', '.join(sorted(shared))} with {other}"
    why = take.held(name, each)
    return "starts when a slot is free" if why is None else f"held by {why}"


def _when(moment: float, day: bool) -> str:
    """Local HH:MM, after the day's name when asked."""
    shape = "%a %H:%M" if day else "%H:%M"
    return datetime.fromtimestamp(moment).astimezone().strftime(shape)


def _seat(name: str, board: Seats) -> str:
    seat = board.here[name]
    pause = board.pauses.get(name)
    if seat.get("need"):
        state = str(seat["need"])
    elif pause:
        until, why_state, why = pause
        relogin = f"; {seats.relogin(name)}" if why_state == "login" else ""
        state = f"paused until {_when(until, until - board.now >= DAY_SECONDS)}: {why}{relogin}"
    else:
        state = str(seat.get("state", ""))
    reading = board.readings.get(name)
    left = "left: unknown"
    if reading:
        left = f"{round(reading.left * 100)} % left, resets {_when(reading.resets, day=True)}"
    return f"seat {name} ({seat.get('family', '')}): {state}{login_ends(name, board.now)}; {left}"
