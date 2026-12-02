"""Show what this box has and who would do each job, ask once, and write found.toml on yes. Takes --yes.

A metered key is asked about on its own, once (spec 030): --yes never says yes to spending money.
"""

import sys
from dataclasses import asdict

from rudnik import cli, conf, detect, local, quota, route, seats

YES = "--yes"
ONE_FAMILY = "one-family"
MISSING = "none"
# Spending money takes exactly `y`: any other answer, `yes` and `Y` included, leaves the key off (spec 030).
METERED_YES = "y"


def _found_table(here: dict[str, conf.Table]) -> conf.Table:
    """box, [machine], [limits] for the ready writers here, and one [seats.<name>] table a seat."""
    machine = detect.machine()
    writers = sum(
        seat["state"] == seats.READY and seat["writes"] is True
        for seat in here.values()
    )
    # A local seat's models stay in memory beside the builds (spec 378), as routing sees the seat.
    seat = _as_set({"seats": here}).get(local.NAME, {})
    kept = 0 if seat.get("use") is False else local.held_gb(seat)
    return {
        "box": machine["box"],
        "machine": machine,
        "limits": detect.limits(machine, writers, kept),
        "seats": here,
    }


def _route(
    role: str, here: route.Seats, ranks: route.Ranks, authors: list[str]
) -> list[str]:
    picked = route.choices(role, here, ranks, authors=authors)
    if picked:
        return [f"{role} -> {picked[0].seat} ({picked[0].model})"]
    why = route.why_none(role, here, ranks, authors=authors)
    return [f"{role} -> held", *([f"  {why[1]}"] if why else [])]


def _as_set(found: conf.Table) -> dict[str, conf.Table]:
    """The seats as routing sees them (spec 009): what was found with config.toml laid over it, `use = false` included."""
    merged = conf.merge(found, conf.mine()).get("seats", {})
    if not conf.is_table(merged):
        raise cli.Refused(f"{conf.mine_path()}: seats is not a table")
    set_seats: dict[str, conf.Table] = {}
    for name, seat in merged.items():
        if not conf.is_table(seat):
            raise cli.Refused(f"{conf.mine_path()}: seats.{name} is not a table")
        set_seats[name] = seat
    return set_seats


def _answers(found: conf.Table) -> list[str]:
    """One line a seat, as routing takes it (route._on), naming config.toml when it holds a key the line says; a config-only seat is not found."""
    told, lines = _as_set({}), list[str]()
    for name, seat in _as_set(found).items():
        billed = "billed by use; " if seat.get("metered") is True else ""
        use = seat.get("use")
        on = seat.get("state") == seats.READY and (
            use is True if billed else use is not False
        )
        said = {"state", "metered", "use", *_said_keys(on=on, billed=bool(billed))}
        source = " (config.toml)" if said & told.get(name, {}).keys() else ""
        if on:
            calls = f", billed by use, up to {seat.get('calls_day', quota.DEFAULT_CALLS_DAY)} calls a day"
            lines.append(f"{name}: on{calls if billed else ''}{source}")
        else:
            yes = f"{billed}say yes in config.toml with [seats.{name}] use = true"
            need = seat.get("need", "not found") or yes
            lines.append(f"{name}: off{source}: {need}".removesuffix(f": {detect.OFF}"))
    return lines


def _said_keys(*, on: bool, billed: bool) -> set[str]:
    """The keys beyond state, metered and use that a seat's line shows: a key's daily calls when on, the need when off."""
    if not on:
        return {"need"}
    return {"calls_day"} if billed else set()


def _routes(here: route.Seats) -> list[str]:
    """One line a role; the review's author is the builder's family. One family holds build and review, saying why."""
    ranks = route.load_ranks()
    plan = _route("plan", here, ranks, [])
    why = route.why_none("build", here, ranks)
    if why is not None and why[0] == ONE_FAMILY:
        lines = ["build -> held", "review -> held", f"  {why[1]}", *plan]
    else:
        builder = route.choices("build", here, ranks)
        authors = [builder[0].family] if builder else []
        lines = [
            *_route("build", here, ranks, []),
            *_route("review", here, ranks, authors),
            *plan,
        ]
    # A reason two roles share is said once, under the first.
    return [line for at, line in enumerate(lines) if line not in lines[:at]]


def _leaves(table: conf.Table, prefix: str = "") -> dict[str, object]:
    """Every leaf of table by its dotted key."""
    flat: dict[str, object] = {}
    for name, item in table.items():
        dotted = f"{prefix}{conf.key(name)}"
        if conf.is_table(item):
            flat.update(_leaves(item, f"{dotted}."))
        else:
            flat[dotted] = item
    return flat


def _shown(item: object) -> str:
    return MISSING if item is None else conf.value(item)


def _changes(old: conf.Table, new: conf.Table) -> list[str]:
    before, after = _leaves(old), _leaves(new)
    return [
        f"{name}: {_shown(before.get(name))} -> {_shown(after.get(name))}"
        for name in [*after, *(name for name in before if name not in after)]
        if before.get(name) != after.get(name)
    ]


def _old_answer(old: conf.Table | None, name: str) -> conf.Table:
    """The `use` and `calls_day` the old found.toml holds for the seat; empty when it never had a `use`."""
    tables = old.get("seats") if old is not None else None
    seat = tables.get(name) if conf.is_table(tables) else None
    if not conf.is_table(seat) or "use" not in seat:
        return {}
    return {key: seat[key] for key in quota.ANSWER_KEYS if key in seat}


def metered_answer(name: str, old: conf.Table | None, yes: bool) -> conf.Table:
    """A metered seat's answer: carried from the old found.toml, else asked; --yes leaves it no."""
    kept = _old_answer(old, name)
    if kept:
        return kept
    use = False
    if not yes:
        print(
            f"Use {name} (billed by use), up to {quota.DEFAULT_CALLS_DAY} calls a day? [y/N] ",
            end="",
            flush=True,
        )
        use = sys.stdin.readline().strip() == METERED_YES
    return {"use": use, "calls_day": quota.DEFAULT_CALLS_DAY}


def _asked() -> bool:
    print("Use this configuration? [Y/n] ", end="", flush=True)
    answer = sys.stdin.readline()
    return bool(answer) and answer.strip().lower() in ("", "y", "yes")


def main(args: list[str]) -> int:
    if args not in ([], [YES]):
        raise cli.Refused(f"init takes only {YES}, got {' '.join(args)!r}")
    yes = args == [YES]
    if not yes and not sys.stdin.isatty():
        raise cli.Refused(f"stdin is not a terminal, so init cannot ask: pass {YES}")
    found_path, mine_path = conf.found_path(), conf.mine_path()
    old = conf.found() if found_path.exists() else None
    # An ollama that answers is a seat, its url and model written beside it (spec 249).
    endpoints = local.find()
    found = seats.found(endpoints=endpoints)
    here = {name: asdict(seat) for name, seat in sorted(found.items())}
    for name, endpoint in endpoints.items():
        here.get(name, {}).update(endpoint if conf.is_table(endpoint) else {})
    for name, seat in here.items():
        if seat["metered"] is True:
            seat.update(metered_answer(name, old, yes))
    table = _found_table(here)
    print(conf.dump(table))
    changes = _changes(old, table) if old is not None else []
    for group in (_routes(_as_set(table)), changes, _answers(table)):
        if group:
            print("\n".join(group), end="\n\n")
    if not yes and not _asked():
        print(
            f"Nothing written. To override a line, set it in {mine_path} (config.toml), e.g. [limits] slots = 1."
        )
        return 0
    conf.write_found(table)
    print(f"wrote {found_path}; what you set stays in {mine_path}")
    print("next: rudnik doctor")
    return 0
