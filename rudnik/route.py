"""Who does a job now: the role's ranked seats, kept to those that leave a branch a reviewer of another family (spec 009).

A branch is reviewed by a family that never had write access to it, or it is not reviewed.
"""

import functools
import tomllib
from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple, cast

from rudnik import conf, vendors

SHIPPED = Path(__file__).resolve().parent / "roles.toml"
DEFAULT_RESERVE = 0.2
# A branch lands only when a family that did not write it reviews it.
FAMILIES_FOR_REVIEW = 2

SeatTable = Mapping[str, object]
Seats = Mapping[str, SeatTable]
Ranks = Mapping[str, Sequence[str]]
Paused = Mapping[str, tuple[float, str]]


class Choice(NamedTuple):
    seat: str
    model: str
    family: str


def load_ranks() -> dict[str, list[str]]:
    """The shipped rankings, each list replaced whole by the user's `[roles]` table; each seat with `seat_of` goes
    right after its vendor in every list that names the vendor and not the seat, oldest seat first (spec 385)."""
    with SHIPPED.open("rb") as handle:
        shipped = tomllib.load(handle)
    loaded = conf.load()
    mine = loaded.get("roles", {})
    if not conf.is_table(mine):
        raise ValueError(f"{conf.mine_path()}: [roles] is not a table")
    listed = loaded.get("vendors", {})
    seats_of: dict[str, list[str]] = {}
    for seat, table in listed.items() if conf.is_table(listed) else ():
        if conf.is_table(table) and isinstance(of := table.get("seat_of"), str):
            seats_of.setdefault(of, []).append(seat)
    ranks = {role: _names(role, names) for role, names in {**shipped, **mine}.items()}
    return {
        role: [
            n
            for name in names
            for n in (name, *(s for s in seats_of.get(name, ()) if s not in names))
        ]
        for role, names in ranks.items()
    }


def _names(role: str, names: object) -> list[str]:
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError(f"roles.{role}: not a list of seat names")
    return [str(name) for name in names]


def _on(seat: SeatTable) -> bool:
    """Ready and not switched off; a metered key only with a yes (spec 030)."""
    if seat.get("state") != "ready":
        return False
    if seat.get("metered") is True:
        return seat.get("use") is True
    return seat.get("use") is not False


@functools.cache
def _vendor_table() -> vendors.VendorTable:
    return vendors.load()


def model(role: str, name: str, seat: SeatTable) -> str:
    """The vendor table's id for the role; a seat that carries the table's `models` itself keeps them, and a seat
    with no `models` takes its one `model` for every role (spec 249)."""
    models = seat.get("models")
    if not isinstance(models, Mapping):
        models = _vendor_table().get(name, {}).get("models")
    named = models.get(role) if isinstance(models, Mapping) else seat.get("model")
    return named if isinstance(named, str) else ""


def _fit(role: str, name: str, seat: SeatTable) -> bool:
    """Usable but for a pause: on, with a model for the role, and a writer if it builds."""
    if not _on(seat) or not model(role, name, seat):
        return False
    return role != "build" or seat.get("writes") is True


def _open_to(role: str, name: str, seat: SeatTable, authors: Collection[str]) -> bool:
    """Usable for this branch but for a pause: a review never goes to a family that wrote to it."""
    if not _fit(role, name, seat):
        return False
    return role != "review" or _family(seat) not in authors


def _listed(role: str, seats: Seats, ranks: Ranks) -> list[str]:
    return [name for name in ranks.get(role, ()) if name in seats]


def _family(seat: SeatTable) -> str:
    return str(seat.get("family", ""))


def _leaves_reviewer(
    family: str, seats: Seats, ranks: Ranks, authors: Collection[str]
) -> bool:
    """Some reviewer, paused or not, of neither the builder's family nor the branch's authors."""
    return any(
        _on(seats[name]) and _family(seats[name]) not in {family, *authors}
        for name in _listed("review", seats, ranks)
    )


def _takes(
    role: str, name: str, seats: Seats, ranks: Ranks, authors: Collection[str]
) -> bool:
    """Would take the job but for a pause: open to the branch, and a builder leaves it a reviewer."""
    seat = seats[name]
    if not _open_to(role, name, seat, authors):
        return False
    return role != "build" or _leaves_reviewer(_family(seat), seats, ranks, authors)


def choices(
    role: str,
    seats: Seats,
    ranks: Ranks,
    *,
    authors: Collection[str] = (),
    paused: Paused | None = None,
    left: Mapping[str, float] | None = None,
    reserve: float = DEFAULT_RESERVE,
) -> list[Choice]:
    """The seats to try for role, in order; empty when the job must wait."""
    paused = paused or {}
    left = left or {}
    picked: list[Choice] = []
    for name in _listed(role, seats, ranks):
        if name in paused or not _takes(role, name, seats, ranks, authors):
            continue
        seat = seats[name]
        picked.append(Choice(name, model(role, name, seat), _family(seat)))
    low = {name for name, share in left.items() if under(share, reserve)}
    # The owner's own seat (`[seats.<name>] owner = true`) is tried last (spec 319).
    return sorted(
        picked,
        key=lambda choice: (
            seats[choice.seat].get("owner") is True,
            choice.seat in low,
        ),
    )


def under(share: float, reserve: float = DEFAULT_RESERVE) -> bool:
    """A share under the reserve; rounded, for 80 % used reads as 0.19999999999999996 left (spec 319)."""
    return round(share, 6) < reserve


def _families(seats: Seats) -> set[str]:
    return {_family(seat) for seat in seats.values() if _on(seat)}


def utc_at(until: float) -> str:
    return datetime.fromtimestamp(until, UTC).strftime("%Y-%m-%d %H:%M UTC")


def _login(login: object) -> str:
    """The variable a `key` or `token` login reads, or the `make` command of a `file` login."""
    if not isinstance(login, dict):
        return ""
    fields = cast("dict[str, object]", login)
    how = fields.get("make") if fields.get("kind") == "file" else fields.get("name")
    return str(how or "")


def second(seats: Seats, ranks: Ranks) -> str:
    """How to add the first family on the `second` list the box lacks; empty when every one is here."""
    here = _families(seats)
    for name in ranks.get("second", ()):
        table = _vendor_table().get(name, {})
        family = str(table.get("family", ""))
        if not family or family in here:
            continue
        how = _login(table.get("login"))
        cost = (
            ", a review costs cents as it is billed by use"
            if table.get("metered") is True
            else ""
        )
        return f"add {name} (family {family}{cost}): log in with {how}"
    return ""


def why_none(
    role: str,
    seats: Seats,
    ranks: Ranks,
    *,
    authors: Collection[str] = (),
    paused: Paused | None = None,
    left: Mapping[str, float] | None = None,
    reserve: float = DEFAULT_RESERVE,
) -> tuple[str, str] | None:
    """Why choices() is empty for role, as (code, line); None when it is not."""
    paused = paused or {}
    if choices(
        role, seats, ranks, authors=authors, paused=paused, left=left, reserve=reserve
    ):
        return None
    if len(here := _families(seats)) < FAMILIES_FOR_REVIEW:
        add = second(seats, ranks) or "add a seat of another family"
        line = f"one family here: nothing is built and nothing lands without a reviewer of another family; {add}"
        if not here:
            line = "no seat is ready yet: nothing is built and nothing lands; `rudnik seats` names what each one needs"
        return ("one-family", line)
    # choices() is empty, so every seat that would take the job is paused.
    listed = _listed(role, seats, ranks)
    takers = [name for name in listed if _takes(role, name, seats, ranks, authors)]
    if takers:
        first = min(takers, key=lambda name: paused[name][0])
        until, reason = paused[first]
        if all(
            name in paused
            for name in listed
            if _open_to(role, name, seats[name], authors)
        ):
            return (
                "paused",
                f"every {role} seat is paused; {first} is back first, at {utc_at(until)} ({reason})",
            )
        return (
            "no-reviewer",
            f"{role} waits for {first}, back at {utc_at(until)} ({reason}): no other seat leaves a reviewer of another family",
        )
    add = second(seats, ranks) or "add a seat of another family"
    return (
        "no-reviewer",
        f"every family here wrote to this branch, so {role} has no reviewer of another family; {add}",
    )
