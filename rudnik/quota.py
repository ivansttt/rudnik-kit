"""A spent seat is paused until the time it named: its own words give the reset, a pause lasts until then and no longer.

A metered key spends nothing without a yes and no more than its calls a day (spec 030): the door checks
both where every call starts, and takes the day's count under a lock, so no caller and no race gets past.
"""

import json
import os
import re
import stat
import time
from datetime import UTC, date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rudnik import conf, seats

MINUTE = 60.0
HOUR = 60 * MINUTE
DAY = 24 * HOUR
# A reset further away than this is a misread, not a reset.
LONGEST_RESET = 8 * DAY
READING_LIFETIME = 10 * MINUTE
PAUSE_FOR = {"quota": HOUR, "throttled": MINUTE, "login": 10 * MINUTE}
DEFAULT_CALLS_DAY = 50
ANSWER_KEYS = ("use", "calls_day")
DAY_NAME = re.compile(r"\d{4}-\d{2}-\d{2}")
# No symlink is followed out of the state folder, and no FIFO can hold the call.
COUNT_FILE_OPEN = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC

SEAT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
RETRY_AFTER = re.compile(r"retry-after:\s*(\d+)", re.IGNORECASE)
ISO_TIME = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?"
)
SPAN = re.compile(
    r"\bin\s+(\d+\s*[a-z]+(?:[\s,]+(?:and\s+)?\d+\s*[a-z]+)*)", re.IGNORECASE
)
SPAN_PART = re.compile(r"(\d+)\s*([a-z]+)", re.IGNORECASE)
CLOCK = re.compile(
    r"\bresets?\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b(?:\s*\(([^)]+)\))?",
    re.IGNORECASE,
)
UNIT_SECONDS = {
    **dict.fromkeys(("d", "day", "days"), DAY),
    **dict.fromkeys(("h", "hr", "hrs", "hour", "hours"), HOUR),
    **dict.fromkeys(("m", "min", "mins", "minute", "minutes"), MINUTE),
    **dict.fromkeys(("s", "sec", "secs", "second", "seconds"), 1.0),
}


class Reading(NamedTuple):
    left: float
    resets: float
    unit: str
    noted: float


def _folder() -> Path:
    folder = conf.state_dir() / "quota"
    folder.mkdir(mode=conf.PRIVATE_DIR_MODE, exist_ok=True)
    return folder


def _found() -> Path:
    """The folder as it is, never created: for a reader that must write nothing."""
    return conf.state_path() / "quota"


def _file(seat: str, kind: str) -> Path:
    if not SEAT.fullmatch(seat):
        raise ValueError(f"quota: {seat!r} is not a seat name")
    return _folder() / f"{seat}.{kind}.json"


def _span(said: str) -> float | None:
    found = SPAN.search(said)
    if found is None:
        return None
    parts = [
        (int(part.group(1)), part.group(2).lower())
        for part in SPAN_PART.finditer(found.group(1))
    ]
    if not all(unit in UNIT_SECONDS for _, unit in parts):
        return None
    return sum(count * UNIT_SECONDS[unit] for count, unit in parts)


def _iso(said: str, now: float) -> float | None:
    found = ISO_TIME.search(said)
    if found is None:
        return None
    moment = datetime.fromisoformat(found.group(0))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.timestamp() - now


def _clock(said: str, now: float) -> float | None:
    found = CLOCK.search(said)
    if found is None:
        return None
    hour, minute, half, zone_name = found.groups()
    zone: tzinfo | None = None
    if zone_name:
        try:
            zone = ZoneInfo(zone_name.strip())
        except (ZoneInfoNotFoundError, ValueError):
            return None
    hour = int(hour) % 12 + (12 if half.lower() == "pm" else 0)
    # Naive local wall time (zone None) or ZoneInfo: the offset is the target day's, not today's.
    today = datetime.fromtimestamp(now, zone)
    moment = today.replace(hour=hour, minute=int(minute or 0), second=0, microsecond=0)
    if moment.timestamp() <= now:
        moment += timedelta(days=1)
    return moment.timestamp() - now


def reset_in(said: str, now: float) -> float | None:
    """Seconds from now until the reset the text names, or None when it names none (or one over eight days away)."""
    retry = RETRY_AFTER.search(said)
    seconds = float(retry.group(1)) if retry else None
    for read in (_iso, _clock):
        if seconds is None:
            seconds = read(said, now)
    if seconds is None:
        seconds = _span(said)
    if seconds is None or not 0 <= seconds <= LONGEST_RESET:
        return None
    return seconds


def pause(
    seat: str, state: str, said: str, now: float, until: float | None = None
) -> None:
    """Hold a seat: until the caller's time, else the time its words name (quota), else the state's own wait."""
    if state not in PAUSE_FOR:
        raise ValueError(f"quota: cannot pause {seat} for {state!r}")
    if until is None and state == "quota":
        wait = reset_in(said, now)
        until = now + (PAUSE_FOR[state] if wait is None else wait)
    if until is None:
        until = now + PAUSE_FOR[state]
    record = {"until": until, "state": state, "why": said}
    running = pauses(now) if state == "login" else {}
    for held in _one_login(seat) if state == "login" else [seat]:
        if held == seat or running.get(held, (0.0, "", ""))[0] < until:
            conf.write_atomic(_file(held, "pause"), json.dumps(record))


def _one_login(seat: str) -> list[str]:
    """seat, and every seat on its own login: one key, token or file is one account, out for all of them (spec 369)."""
    rows = {
        name: (row.login.kind, row.login.name, row.login.path)
        for name, row in seats.typed().items()
    }
    mine = rows.get(seat)
    if mine is None or not (mine[1] or mine[2]):
        return [seat]
    return sorted({seat} | {name for name, login in rows.items() if login == mine})


def _load(path: Path) -> conf.Table:
    try:
        record: object = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise ValueError(f"quota: {path} is not JSON: {err}") from err
    if not conf.is_table(record):
        raise TypeError(f"quota: {path} is not a JSON object")
    return record


def _number(record: conf.Table, name: str, path: Path) -> float:
    item = record.get(name)
    if not isinstance(item, (int, float)):
        raise TypeError(f"quota: {path} has no number {name!r}")
    return float(item)


def paused(now: float) -> dict[str, tuple[float, str]]:
    """The pauses still running at now, as {seat: (until, why)}; a pause whose time has passed is removed."""
    for path in sorted(_found().glob("*.pause.json")):
        if _number(_load(path), "until", path) <= now:
            path.unlink(missing_ok=True)
    return {seat: (until, why) for seat, (until, _, why) in pauses(now).items()}


def pauses(now: float) -> dict[str, tuple[float, str, str]]:
    """The pauses running at now, as {seat: (until, state, why)}, read only."""
    held: dict[str, tuple[float, str, str]] = {}
    for path in sorted(_found().glob("*.pause.json")):
        record = _load(path)
        until = _number(record, "until", path)
        if until > now:
            held[path.name.removesuffix(".pause.json")] = (
                until,
                str(record.get("state", "")),
                str(record.get("why", "")),
            )
    return held


def note(seat: str, left: float, resets: float, unit: str) -> None:
    """Keep what a probe measured: the share left, when it resets and the window it counts."""
    record = {"left": left, "resets": resets, "unit": unit, "noted": time.time()}
    conf.write_atomic(_file(seat, "left"), json.dumps(record))


def readings(now: float) -> dict[str, Reading]:
    """The probe readings younger than ten minutes at now; a seat with none is absent, for unknown is not out."""
    fresh: dict[str, Reading] = {}
    for path in sorted(_found().glob("*.left.json")):
        record = _load(path)
        noted = _number(record, "noted", path)
        if now - noted >= READING_LIFETIME:
            continue
        fresh[path.name.removesuffix(".left.json")] = Reading(
            _number(record, "left", path),
            _number(record, "resets", path),
            str(record.get("unit", "")),
            noted,
        )
    return fresh


class Untrusted(ValueError):
    """A day's count file the kit cannot read as a count: it is never taken for 0."""

    def __init__(self, path: Path, why: str) -> None:
        super().__init__(f"quota: {path} {why}")


class Held(NamedTuple):
    """Why the door keeps a call from starting: a state of call.Result, its words and, for `quota`, its end."""

    state: str
    said: str
    until: float | None = None


def answer(seat: str) -> conf.Table:
    """The seat's `use` and `calls_day` as set: found.toml's [seats.<seat>] with config.toml's over it, key by key."""
    given: conf.Table = {}
    for source in (conf.found(), conf.mine()):
        tables = source.get("seats")
        table = tables.get(seat) if conf.is_table(tables) else None
        if conf.is_table(table):
            given.update({name: table[name] for name in ANSWER_KEYS if name in table})
    return given


def _local_day(now: float) -> date:
    return date(*time.localtime(now)[:3])


def next_midnight(now: float) -> float:
    """The first local midnight after now; the C library carries a month's end and a clock change."""
    year, month, day = time.localtime(now)[:3]
    return time.mktime((year, month, day + 1, 0, 0, 0, 0, 0, -1))


def _unreadable(path: Path, err: OSError) -> Untrusted:
    return Untrusted(path, f"cannot be read: {err.strerror or type(err).__name__}")


def _count_bytes(path: Path) -> bytes | None:
    """The count file's bytes, None when there is none; Untrusted when the path holds no regular file the kit can read."""
    try:
        descriptor = os.open(path, COUNT_FILE_OPEN)
    except FileNotFoundError:
        return None
    except OSError as err:
        raise _unreadable(path, err) from err
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise Untrusted(path, "is not a regular file")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            return handle.read()
    except OSError as err:
        raise _unreadable(path, err) from err
    finally:
        os.close(descriptor)


def _count_of(path: Path, today: date) -> int:
    """The calls of today the count file holds: 0 for no file or an earlier day; Untrusted for anything else."""
    data = _count_bytes(path)
    if data is None:
        return 0
    try:
        record: object = json.loads(data)
    except (ValueError, RecursionError) as err:
        raise Untrusted(path, "is not JSON") from err
    if not conf.is_table(record):
        raise Untrusted(path, "is not a JSON object")
    day, count = record.get("day"), record.get("count")
    if not isinstance(day, str) or not DAY_NAME.fullmatch(day):
        raise Untrusted(path, "has no YYYY-MM-DD day")
    try:
        counted = date.fromisoformat(day)
    except ValueError as err:
        raise Untrusted(path, f"has no date in day {day!r}") from err
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise Untrusted(path, "has no count of at least 0")
    if counted > today:
        raise Untrusted(path, f"counts {day}, a day after today")
    return count if counted == today else 0


def reserve(seat: str, limit: int, now: float) -> int | None:
    """Take one of the seat's calls of now's local day and return the day's count; None when limit is reached."""
    path = _file(seat, "day")
    today = _local_day(now)
    with conf.locked(path):
        count = _count_of(path, today) + 1
        if count > limit:
            return None
        conf.write_atomic(path, json.dumps({"day": today.isoformat(), "count": count}))
    return count


def _limit(value: object) -> int | None:
    """value as a day's limit: a whole number of at least 1, never a boolean."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return None
    return value


def door(seat: str, now: float) -> Held | None:
    """Keep a metered seat's call from starting without a yes, with a bad limit or count, or past its calls a day."""
    row = seats.table().get(seat)
    if not conf.is_table(row) or row.get("metered") is not True:
        return None
    given = answer(seat)
    if given.get("use") is not True:
        return Held("refused", f"{seat}: no yes for this key: rudnik init")
    asked = given.get("calls_day", DEFAULT_CALLS_DAY)
    limit = _limit(asked)
    if limit is None:
        return Held(
            "refused",
            f"calls_day for {seat} must be a whole number of at least 1, got {conf.value(asked)}: set it in config.toml",
        )
    try:
        count = reserve(seat, limit, now)
    except Untrusted as err:
        return Held("refused", f"{err}: fix or remove it")
    if count is None:
        return Held(
            "quota", f"{seat}: the day's {limit} calls are used", next_midnight(now)
        )
    return None
