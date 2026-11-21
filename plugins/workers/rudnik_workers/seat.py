"""Seats of one vendor (spec 106): `rudnik seat add <vendor> <name>` names a second login, `remove <name>` takes it out."""

import re

from rudnik import cli, conf, route, seats, vendors

NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
MARKER = "seat_of"
ADD_ARGS, REMOVE_ARGS = 3, 2  # the verb word and its operands
USAGE = "usage: rudnik seat add <vendor> <name> | rudnik seat remove <name>"


def _table(table: conf.Table, name: str) -> conf.Table:
    inner = table.get(name)
    return inner if conf.is_table(inner) else {}


def _after(names: list[str], vendor: str, name: str) -> list[str]:
    """names with name right after vendor."""
    return [
        n
        for listed in names
        for n in ([listed, name] if listed == vendor else [listed])
    ]


def _seat_table(vendor: str, name: str) -> conf.Table:
    """The vendor's table as a seat of its own: its own key variable, the marker, and the usual name for a token."""
    table = seats.table()
    if vendor not in table:
        raise cli.Refused(f"no vendor {vendor!r} in the seat table")
    if not NAME.fullmatch(name) or name in table:
        raise cli.Refused(f"{name!r} is in use or not a seat name like claude-2")
    entry = _table(table, vendor)
    login = _table(entry, "login")
    kind = login.get("kind")
    if kind == "file":
        raise cli.Refused(
            f"a second seat of {vendor} needs a login home of its own, which the kit cannot carry yet"
        )
    if kind not in ("token", "key"):
        raise cli.Refused(f"{vendor}'s login is not a token or a key")
    variable = f"{login.get('name')}_{name.upper().replace('-', '_')}"
    seat = entry | {MARKER: vendor, "login": login | {"kind": "key", "name": variable}}
    if kind == "token":
        seat["env"] = _table(entry, "env") | {str(login.get("name")): "{key}"}
    return seat


def add(vendor: str, name: str) -> int:
    with conf.locked(conf.mine_path()):
        seat = _seat_table(vendor, name)
        mine = conf.mine()
        mine["vendors"] = _table(mine, "vendors") | {name: seat}
        roles = {
            role: _after(names, vendor, name)
            for role, names in route.load_ranks().items()
            if vendor in names
        }
        mine["roles"] = _table(mine, "roles") | roles
        conf.write_atomic(conf.mine_path(), conf.dump(mine))
    login = _table(seat, "login")
    print(login.get("make"))
    print(f"put its token in {seats.keys_path()} as {login.get('name')}")
    return 0


def remove(name: str) -> int:
    with conf.locked(conf.mine_path()):
        mine = conf.mine()
        listed = _table(mine, "vendors")
        if MARKER not in _table(listed, name) or name in vendors.load():
            raise cli.Refused(f"{name!r} is not a seat `rudnik seat add` made")
        del listed[name]
        roles = _table(mine, "roles")
        for role, names in roles.items():
            if isinstance(names, list) and name in names:
                roles[role] = [n for n in names if n != name]  # pyright: ignore[reportUnknownVariableType]
        conf.write_atomic(conf.mine_path(), conf.dump(mine))
    print(f"removed seat {name}")
    return 0


def main(argv: list[str]) -> int:
    """`rudnik seat add <vendor> <name>` adds a second seat of a vendor; `rudnik seat remove <name>` takes it out."""
    if argv[:1] == ["add"] and len(argv) == ADD_ARGS:
        return add(argv[1], argv[2])
    if argv[:1] == ["remove"] and len(argv) == REMOVE_ARGS:
        return remove(argv[1])
    raise cli.Refused(USAGE)
