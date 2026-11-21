"""The fleet's alarms (spec 169): a box gone silent, a box left on an older kit, told once from the fleet.

The box whose live card sorts first by `<box>-<id>` sends; the cards are all it reads, and state.json's `fleet` keeps,
per card and condition, when it was first seen and whether this box sent it."""

import contextlib
import json
import re
import time
from collections.abc import Callable
from pathlib import Path

from rudnik import conf

DRIFT_AFTER_SECONDS = 7200
KIT_NUMBERS = re.compile(r"\d+(\.\d+)*")
Fleet = dict[str, dict[str, list[float]]]  # card: condition: [first seen, sent]
Alarm = tuple[str, str, str, str]  # card, condition, title, priority
Words = dict[str, str]  # condition: title
Read = tuple[list[conf.Table], str]  # the cards, this home's card


def cards(project_name: str) -> Read | None:
    """The cards the board reads and this home's card; None with no board or a failed read: no fleet alarm then."""
    with contextlib.suppress(ImportError):
        import rudnik_board  # pyright: ignore[reportMissingImports]  # a plug-in beside this

        with contextlib.suppress(*rudnik_board.READ_FAULTS):
            return rudnik_board.entry(project_name)["boxes"], rudnik_board.card_name()
    return None


def kept(path: Path, queued: dict[str, object]) -> str:
    """state.json's text with the queue's part as given and the fleet's part as it is on disk."""
    state = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return json.dumps({"fleet": state.get("fleet", {})} | queued) + "\n"


def sound(
    project_name: str,
    path: Path,
    read: Read | None,
    post: Callable[[str, str, str], bool],
) -> None:
    """Judge the cards against state.json's fleet and post what this box owes, under the caller's lock."""
    if read is None:
        return
    state = json.loads(path.read_text(encoding="utf-8"))
    state["fleet"], due = _judge(*read, state.get("fleet", {}))
    conf.write_atomic(path, json.dumps(state) + "\n")
    for card, kind, title, priority in due:
        if not post(f"{project_name}: {title}", "rudnik board", priority):
            return
        said = state["fleet"][card]
        if said[kind][1]:  # its clear went out: the condition is done with
            del said[kind]
        else:
            said[kind][1] = True
        conf.write_atomic(path, json.dumps(state) + "\n")


def _judge(boxes: list[conf.Table], me: str, kept: Fleet) -> tuple[Fleet, list[Alarm]]:
    """The conditions the cards show, first seen when, and the alarms owed if this card sorts first among the live."""
    named = {f"{card.get('box')}-{card.get('id')}": card for card in boxes}
    live = sorted(name for name, card in named.items() if card.get("silent") is False)
    newest = max((named[name].get("kit") for name in live), key=_numbers, default="")
    now, fleet, due, sender = time.time(), Fleet(), list[Alarm](), live[:1] == [me]
    for ref in sorted(named.keys() | kept.keys()):
        stands, clears = _kinds(named.get(ref, {}), ref in live, newest)
        for kind in sorted(stands.keys() | kept.get(ref, {}).keys()):
            at, sent = kept.get(ref, {}).get(kind, [now, False])
            say = _say(kind, now - at, bool(sent), (stands, clears))
            if kind in stands or (sender and say):
                # A box that is not the sender keeps no sent mark: once it sends again, what stands goes once more.
                fleet.setdefault(ref, {})[kind] = [at, sent and sender]
            if sender and say:
                due.append((ref, kind, say, "low" if sent or kind == "kit" else "high"))
    return fleet, due


def _say(kind: str, age: float, sent: bool, said: tuple[Words, Words]) -> str | None:
    """What a condition says now: its clear once sent, else itself once ripe (silent at once, kit after the drift wait)."""
    stands, clears = said
    if sent:
        return clears.get(kind)
    return stands.get(kind) if kind == "silent" or age >= DRIFT_AFTER_SECONDS else None


def _kinds(card: conf.Table, live: bool, newest: object) -> tuple[Words, Words]:
    """A card's standing conditions and the words each says once it clears, both by condition."""
    box, numbers, top = card.get("box"), _numbers(card.get("kit")), _numbers(newest)
    stands = {"silent": f"{box} is silent"} if card.get("silent") is True else {}
    clears = {"silent": f"{box} is back"} if live else {}
    if live and () < numbers < top:
        stands["kit"] = f"{box} runs {card.get('kit')}, the newest is {newest}"
    if live and () < numbers == top:
        clears["kit"] = f"{box} runs {newest}"
    return stands, clears


def _numbers(kit: object) -> tuple[int, ...]:
    """A kit's release: its leading run of dot-separated integers, any suffix ignored; () for a kit with none."""
    found = KIT_NUMBERS.match(kit) if isinstance(kit, str) else None
    return tuple(int(n) for n in found.group(0).split(".")) if found else ()
