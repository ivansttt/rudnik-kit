"""A seat's account (spec 170): the vendor account the owner names for a seat, so a pause on one box holds on every box.

`[seats.<name>] account` in config.toml names it; nothing detects it, as two boxes on one vendor may hold two accounts.
On the card it is a code, the first 12 hex of the sha256 of the seat's family, NUL and that label: bound to the vendor, so
one email on a Claude seat and a Codex seat names two accounts, and the label never leaves the box. Unset, a seat shares
nothing. After its card goes out, a box takes the quota pause another box's card holds of a seat of its name and account,
so no box spends a call to find a limit another box already hit; its own card is never read back. A login or throttled
pause is the box's own. The card readers the board shares (`card_of`, `tables`) live here too.
"""

import hashlib
import json
from collections.abc import Mapping

from rudnik import cli, conf, project, quota

ACCOUNT_PAUSED = "paused on another box that shares its account"


def code(row: conf.Table) -> str | None:
    """The seat row's account code, or None when config.toml names no account for it."""
    label = row.get("account")
    made = hashlib.sha256(f"{row.get('family')}\0{label}".encode())
    return made.hexdigest()[:12] if isinstance(label, str) and label else None


def share(name: str, refs: str, own: Mapping[str, object], now: float) -> None:
    """Hold each seat of own, the card just pushed, till the latest quota pause another card under refs holds of it."""
    seats = tables(own.get("seats"))
    accounts = {seat["name"]: seat["account"] for seat in seats if seat.get("account")}
    if not accounts:
        return
    carded = _carded(name, refs, own)
    held = quota.pauses(now)  # after the fetch: a pause set here meanwhile is kept
    for seat in carded:
        here, until = seat.get("name"), seat.get("until")
        if (
            not isinstance(here, str)
            or type(until) is not int
            or seat.get("paused") != "quota"
        ):
            continue
        if (
            here in accounts
            and accounts[here] == seat.get("account")
            and held.get(here, (now,))[0] < until <= now + quota.LONGEST_RESET
        ):
            quota.pause(here, "quota", ACCOUNT_PAUSED, now, until=until)
            held[here] = (until, "quota", ACCOUNT_PAUSED)


def _carded(name: str, refs: str, own: Mapping[str, object]) -> list[conf.Table]:
    """Every seat table on the project's other cards, fetched now; a message that is not a card holds none."""
    with conf.locked(project.main(name)):
        fetched = project.git(
            name, "fetch", "-q", "--prune", "origin", f"+{refs}*:{refs}*"
        )
    listed = project.git(name, "for-each-ref", "--format=%(contents:subject)", refs)
    for done in (fetched, listed):
        if done.returncode != 0:
            raise cli.Refused(
                f"board: no shared pause for {name}: {done.stderr.strip()}"
            )
    mine = (own.get("box"), own.get("id"))
    cards = filter(None, map(card_of, listed.stdout.splitlines()))
    others = [card for card in cards if (card.get("box"), card.get("id")) != mine]
    return [seat for card in others for seat in tables(card.get("seats"))]


def tables(item: object) -> list[conf.Table]:
    """The tables in a list read from a card; anything else holds none."""
    listed: list[object] = list(item) if isinstance(item, list) else []  # pyright: ignore[reportUnknownArgumentType]
    return [each for each in listed if conf.is_table(each)]


def card_of(line: str) -> conf.Table | None:
    """A card's message as its object; a message that is not one is no card."""
    try:
        card: object = json.loads(line)  # pyright: ignore[reportAny]
    except ValueError:
        return None
    return card if conf.is_table(card) else None
