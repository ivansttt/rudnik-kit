"""The kit asks a role, not a vendor: an outage moves a call to the next seat, a bad answer never does (spec 010).

A fallback that shops for a kinder reviewer is not a review, so `failed` returns at once; an answer the
kit half understands is a miss, so a checked answer is one whole JSON object or nothing.
"""

import json
import re
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from rudnik import call, conf, detect, quota, route, seats

REVIEW_SECONDS = 10 * 60.0
ROLES = ("build", "review", "plan")
BRACKET = re.compile(r"[{\[]")
CLOSERS = {"{": "}", "[": "]"}
NOT_ACCEPTED = "Your answer was not accepted:"
PAUSES = ("quota", "throttled", "login")
MOVES = {
    "build": ("quota", "login", "refused"),
    "": ("quota", "throttled", "login", "refused", "timeout"),
}

Check = Callable[[dict[str, object]], list[str]]
Record = Callable[[dict[str, object]], None]
Started = Callable[[route.Choice], None]


@dataclass(frozen=True)
class Result:
    state: str
    text: str = ""
    said: str = ""
    seconds: float = 0.0
    rc: int | None = None
    until: float | None = None
    seat: str = ""
    model: str = ""
    family: str = ""
    answer: dict[str, object] | None = None
    code: str = ""
    why: str = ""


@dataclass
class _Ask:
    role: str
    prompt: str
    cwd: Path
    timeout: float
    check: Check | None
    box: call.Box | None
    sessions: dict[str, str] | None
    started: Started | None
    record: Record | None
    authors: list[str]
    # The faults of the ask's one miss so far: every later prompt carries them, and a second miss fails.
    faults: list[str]


def _seats(rows: conf.Table, versions: bool = True) -> dict[str, conf.Table]:
    """The seats found now, each with its vendor row under it, its yes (quota.answer) and config.toml's [seats.<name>] over it."""
    mine = conf.mine().get("seats", {})
    mine = mine if conf.is_table(mine) else {}
    here: dict[str, conf.Table] = {}
    for name, seat in seats.found(versions=versions).items():
        row = rows.get(name)
        over = mine.get(name)
        here[name] = {
            **(row if conf.is_table(row) else {}),
            **asdict(seat),
            **quota.answer(name),
            **(over if conf.is_table(over) else {}),
        }
    return here


def seats_here(*, versions: bool = True) -> dict[str, conf.Table]:
    """The seats as routing sees them now: found, under their vendor rows, under config.toml.
    Without versions no binary is run: a reader that must answer at once (spec 028) asks none."""
    return _seats(seats.table(), versions)


def _seconds(role: str) -> float:
    if role == "review":
        return REVIEW_SECONDS
    limits = conf.load().get("limits", {})
    build = limits.get("build", {}) if conf.is_table(limits) else None
    minutes = (
        build.get("minutes", detect.BUILD_MINUTES) if conf.is_table(build) else None
    )
    if not isinstance(minutes, int | float) or minutes <= 0:
        raise ValueError(
            f"{conf.mine_path()}: limits.build.minutes is not a positive number"
        )
    return float(minutes) * 60.0


class DuplicateKeyError(ValueError):
    """A JSON object that names one key twice: decoding would keep the last value and drop the rest."""


def _whole(pairs: list[tuple[str, object]]) -> conf.Table:
    table: conf.Table = {}
    for key, value in pairs:
        if key in table:
            raise DuplicateKeyError(key)
        table[key] = value
    return table


def _bare(depth: int, *, comma: bool, quoted: bool) -> bool:
    """A break at the array's own level, outside a string element, with no `,` before it at that level."""
    return depth == 1 and not comma and not quoted


def _brackets(text: str, at: int, broke_at: int) -> tuple[int | None, bool]:
    """Read the brackets from the `{` or `[` at `at`, its JSON broken at `broke_at`: the index past the
    bracket of its kind that closes it (None when none does), and whether the break came at its own level,
    outside a string element and with no `,` before it at that level.

    Brackets match by kind, so a closer of the other kind is part of the broken value and closes nothing; a
    bracket or comma inside a double-quoted string, escapes honoured, does not count.
    """
    expected: list[str] = []
    quoted = False
    escaped = False
    comma = False
    own_level = False
    for index in range(at, len(text)):
        if index == broke_at:
            own_level = _bare(len(expected), comma=comma, quoted=quoted)
        char = text[index]
        if escaped:
            escaped = False
        elif quoted:
            escaped = char == "\\"
            quoted = char != '"'
        elif char == '"':
            quoted = True
        elif char == "," and len(expected) == 1:
            comma = True
        elif char in CLOSERS:
            expected.append(CLOSERS[char])
        elif expected and char == expected[-1]:
            expected.pop()
            if not expected:
                return index + 1, own_level
    if broke_at >= len(text):
        own_level = _bare(len(expected), comma=comma, quoted=quoted)
    return None, own_level


def _passed(text: str, at: int, broke_at: int) -> int:
    """Where the scan goes on after the bracket at `at` failed to decode, its JSON broken at `broke_at`.

    A `[` that broke at its own level with no `,` before the break at that level is prose, as `[note`,
    `[note: {...}]`, `[1 for context: {...}` or a cut-off `[{...}` are: the scan goes on from the break, so
    no object before the break is read. Any other failed bracket is broken JSON, as `[0, undefined, {...}`,
    `[1, for context: {...}]` or `[{...}, oops]` are, and is passed whole, up to the closer of its kind or
    to the end of the text when none comes (spec 59).
    """
    end, prose = _brackets(text, at, broke_at)
    if text[at] == "[" and prose:
        return broke_at
    return len(text) if end is None else end


def scan(text: str) -> tuple[list[conf.Table], str]:
    """The top-level JSON objects in text, read left to right, or the fault that makes the text a miss.

    At each `{` or `[` outside a value already read, a value is decoded with duplicate keys refused at any
    depth; a value read is skipped whole, and a bracket that cannot be read is passed as `_passed` says,
    so no object nested in a cut-off or broken object or array is read.
    Only the objects read at `{` are top-level: one inside an array or another object never is.
    """
    decoder = json.JSONDecoder(object_pairs_hook=_whole)
    found: list[conf.Table] = []
    opened = BRACKET.search(text)
    while opened is not None:
        at = opened.start()
        try:
            item: object
            item, end = decoder.raw_decode(text, at)
        except DuplicateKeyError as err:
            return [], f"the answer names the key {err.args[0]!r} twice"
        except RecursionError:
            return [], f"the JSON at character {at} nests too deep to read"
        except json.JSONDecodeError as err:
            opened = BRACKET.search(text, _passed(text, at, err.pos))
            continue
        if conf.is_table(item):
            found.append(item)
        opened = BRACKET.search(text, end)
    return found, ""


def _faults(text: str, check: Check) -> tuple[dict[str, object] | None, list[str]]:
    found, fault = scan(text)
    if fault:
        return None, [fault]
    if len(found) != 1:
        return None, [
            f"the answer holds {len(found)} JSON objects; it must hold exactly one"
        ]
    return found[0], check(found[0])


def _prompt(ask: _Ask) -> str:
    if not ask.faults:
        return ask.prompt
    return "\n".join((f"{ask.prompt}\n\n{NOT_ACCEPTED}", *ask.faults))


def _session(ask: _Ask, seat: str, row: conf.Table) -> tuple[str, bool] | None:
    """Resume the seat's id, else start: with an id the kit makes, unless the vendor makes its own."""
    if ask.sessions is None:
        return None
    if seat in ask.sessions:
        return ask.sessions[seat], False
    return ("" if call.own_id(row) is not None else str(uuid.uuid4())), True


def _keep(ask: _Ask, seat: str, session: str | None) -> None:
    """The id the call left for seat into the caller's sessions; none left removes the seat's entry."""
    if ask.sessions is None:
        return
    if session is None:
        _ = ask.sessions.pop(seat, None)
    else:
        ask.sessions[seat] = session


def _once(ask: _Ask, choice: route.Choice, row: conf.Table) -> Result:
    """One attempt: announced to `started`, its family an author of a build at once, and recorded."""
    if ask.started is not None:
        ask.started(choice)
    if ask.role == "build" and choice.family not in ask.authors:
        ask.authors.append(choice.family)
    got = call.attempt(
        choice.seat,
        row,
        choice.model,
        _prompt(ask),
        cwd=ask.cwd,
        timeout=ask.timeout,
        box=ask.box,
        session=_session(ask, choice.seat, row),
    )
    _keep(ask, choice.seat, got.session)
    if ask.record is not None:
        ask.record(
            {
                "role": ask.role,
                **choice._asdict(),
                "state": got.state,
                "seconds": got.seconds,
            }
        )
    return Result(
        got.state, got.text, got.said, got.seconds, got.rc, got.until, *choice
    )


def _judged(ask: _Ask, got: Result) -> tuple[Result, bool]:
    """The attempt as the seat ends it, and whether the seat is asked once more (the ask's first miss)."""
    if got.state != "ok" or ask.check is None:
        return got, False
    answer, faults = _faults(got.text, ask.check)
    if not faults:
        return replace(got, answer=answer), False
    if ask.faults:
        return replace(got, state="failed", why="\n".join(faults)), False
    ask.faults = faults
    return got, True


def _seat_answer(ask: _Ask, choice: route.Choice, row: conf.Table) -> Result:
    """The seat's own end: its call's state, or with a check, the one object that passes."""
    got, again = _judged(ask, _once(ask, choice, row))
    if again:
        got, _ = _judged(ask, _once(ask, choice, row))
    return got


def _pause(got: Result) -> Result:
    """Pause the seat for its outage; the result carries the pause's end, a login's `why` how to log in again."""
    relogin = seats.relogin(got.seat) if got.state == "login" else ""
    now = time.time()
    quota.pause(got.seat, got.state, relogin or got.said, now, got.until)
    held = quota.paused(now).get(got.seat)
    # Only a result whose own `until` has already come writes a pause that has lapsed on reading.
    return replace(got, until=got.until if held is None else held[0])


def _none_left(
    ask: _Ask,
    here: route.Seats,
    ranks: route.Ranks,
    tried: list[Result],
    paused: route.Paused,
) -> Result:
    """No untried choice under paused, the pauses that decided it: `wait` with why_none's code, or the last attempt."""
    why = route.why_none(ask.role, here, ranks, authors=ask.authors, paused=paused)
    if why is not None:
        listed = [name for name in ranks.get(ask.role, ()) if name in here]
        held = [paused[name][0] for name in listed if name in paused]
        return Result("wait", until=min(held, default=None), code=why[0], why=why[1])
    if not tried:
        raise RuntimeError(
            f"role: route.choices offered {ask.role} nothing, yet route.why_none named no reason"
        )
    lines = "\n".join(f"{got.seat}: {got.state}" for got in tried)
    return replace(tried[-1], why=lines)


def ask(
    role: str,
    prompt: str,
    *,
    cwd: Path,
    authors: tuple[str, ...] = (),
    check: Check | None = None,
    box: call.Box | None = None,
    sessions: dict[str, str] | None = None,
    started: Started | None = None,
    record: Record | None = None,
) -> Result:
    """Ask role's best usable seat, moving on an outage and never on a bad answer; `wait` when none is left."""
    if role not in ROLES:
        raise ValueError(f"role: {role!r} is not one of {', '.join(ROLES)}")
    job = _Ask(
        role,
        prompt,
        cwd,
        _seconds(role),
        check,
        box,
        sessions,
        started,
        record,
        list(authors),
        [],
    )
    rows = seats.table()
    here = _seats(rows)
    ranks = route.load_ranks()
    left: Mapping[str, float] = {
        name: r.left for name, r in quota.readings(time.time()).items()
    }
    tried: list[Result] = []
    # Each pass tries one seat more, so the passes end before the seats do.
    for _ in range(len(here)):
        # One read a pass: a pause can end between two reads, and they would disagree.
        paused = quota.paused(time.time())
        picked = route.choices(
            role, here, ranks, authors=job.authors, paused=paused, left=left
        )
        done = {got.seat for got in tried}
        fresh = [choice for choice in picked if choice.seat not in done]
        if not fresh:
            return _none_left(job, here, ranks, tried, paused)
        row = rows.get(fresh[0].seat)
        got = _seat_answer(job, fresh[0], row if conf.is_table(row) else {})
        if got.state in PAUSES:
            got = _pause(got)
        if got.state not in MOVES.get(role, MOVES[""]):
            return got
        tried.append(got)
    return _none_left(job, here, ranks, tried, quota.paused(time.time()))
