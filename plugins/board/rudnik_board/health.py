"""Say whether every box of the fleet is fit to build, from the cards: `rudnik health`.

Spec 330: one line per box (`<box>-<id>`, its newest card over every project): PASS or FAIL, whether its loop still
pushes its card, its kit, its newest landing over every project, each seat's state, its doctor verdict (spec 263) and
each stopped feature. A box FAILs when it is silent, its doctor missed, a feature of it stopped or no seat of it is ready
and unpaused. A project whose cards cannot be read is named unread and fails the run, for its boxes go unseen. Exit 1
when any box FAILs. It reads what `rudnik board --json` reads, and runs nothing on any box.
"""

import time

from rudnik import cli, conf

from . import _seconds, _tables, snapshot  # pyright: ignore[reportPrivateUsage]


def main(args: list[str]) -> int:
    """Print one PASS or FAIL line per box of every project's cards; exit 1 when any box fails or a project is unread."""
    if args:
        raise cli.Refused("usage: rudnik health")
    boxes: dict[str, conf.Table] = {}
    lands: dict[str, conf.Table] = {}
    stops: dict[str, list[str]] = {}
    entries = _tables(snapshot({}).get("projects"))
    unread = [str(each.get("project")) for each in entries if each.get("stale")]
    for entry in entries:
        for box in _tables(entry.get("boxes")):
            name = f"{box.get('box')}-{box.get('id')}"
            for held in _tables(box.get("features")):
                if held.get("stopped") is not None:
                    said = f"{entry.get('project')}/{held.get('spec')} {held.get('stopped')}"
                    stops.setdefault(name, []).append(said)
            landed = box.get("landed")
            if conf.is_table(landed) and _at(landed) >= _at(lands.get(name, {})):
                lands[name] = landed
            if _at(box) >= _at(boxes.get(name, {})):
                boxes[name] = box
    if not boxes:
        print("fleet health: no box has a card yet")
        return 1
    now, failed = int(time.time()), bool(unread)
    print(f"fleet health: {len(boxes)} boxes")
    for project in unread:
        print(f"  FAIL  {project} unread: its cards could not be fetched")
    for name, box in sorted(boxes.items()):
        bad, said = _box(box, lands.get(name), stops.get(name, []), now)
        failed |= bad
        print(f"  {'FAIL' if bad else 'PASS'}  {name}  " + "  ".join(said))
    print(
        "FAIL: a box above is silent, unfit, stopped or has no seat, or a project is unread"
        if failed
        else "PASS: every box is fit to build"
    )
    return 1 if failed else 0


def _at(table: conf.Table) -> int:
    return _seconds(table.get("at")) or 0


def _box(
    box: conf.Table, land: conf.Table | None, stopped: list[str], now: int
) -> tuple[bool, list[str]]:
    """Whether the box fails, and its parts: loop, kit, landing, seats, doctor and its stops."""
    said = [
        f"loop {'silent' if box.get('silent') else 'alive'} (card {now - _at(box)}s old)",
        f"kit {box.get('kit')}",
    ]
    when = _seconds(land.get("at")) if land else None
    said.append(
        "landed none"
        if land is None or when is None
        else f"landed {land.get('spec')} {(now - when) // 60}m ago"
    )
    seats = _tables(box.get("seats"))
    ready = [
        seat
        for seat in seats
        if seat.get("state") == "ready" and seat.get("paused") is None
    ]
    shown = [
        f"{seat.get('name')} {seat.get('paused') or seat.get('state')}"
        for seat in seats
    ]
    said.append(f"seats {', '.join(shown) or 'none'}")
    doctor = box.get("doctor")
    miss = doctor.get("miss") if conf.is_table(doctor) else None
    said.append("doctor never ran" if doctor is None else f"doctor {miss or 'ok'}")
    said += [f"stopped {each}" for each in stopped]
    return bool(box.get("silent") or miss or stopped or not ready), said
