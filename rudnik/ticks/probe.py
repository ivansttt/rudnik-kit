"""Once a tick, each ready seat whose reading is older than ten minutes is read again (spec 032).

Only a window share with its reset is kept: a balance or an unknown is not, for quota.note holds a window share.
A window read as spent pauses its seat until that window resets (spec 312): a spent Codex plan runs on bought credits,
and a seat merely sorted last would still be tried when it is the only one left. The pause lasts at least as long as
the reading, so a reset already past, or one that comes sooner, never leaves the seat unpaused and unread.
A window under the reserve pauses its seat the same way, one with no reset while its reading would live, and a Claude
seat the probe cannot read is paused while a reading would live: spent, it would run on extra usage, which is paid
(spec 319). So is a Codex seat whose app-server gives no reading, for a spent plan runs on bought credits (spec 347).
A seat whose endpoint answers 429 with a Retry-After is paused until then, and a seat out until it is read at least
while a reading would live (spec 348).
"""

import os
import time

from rudnik import probe, quota, role, route

SPENT = "the probe read its window as spent"
LOW = "the probe read its window as under its reserve"
UNREAD = "the probe could not read it"
THROTTLED = "its endpoint answered 429 until its Retry-After"
# The readers whose seat is out until it is read (specs 319, 347). The kit's own walks, which set probe.NO_CLAUDE_USAGE,
# run a `codex` with no app-server, so there an unread Codex seat is not held.
READ_FIRST = ("claude-usage", "codex-app-server")


def tick(_project: str) -> None:
    """Read every ready, unpaused seat with no fresh reading, and keep each window it names; every project reads the same seats."""
    now = time.time()
    held = quota.paused(now)
    fresh = quota.readings(now)
    for seat, row in role.seats_here().items():
        if row.get("state") != "ready" or seat in held or seat in fresh:
            continue
        try:
            got = probe.reading(seat, row)
        except probe.Throttled as said:
            read = time.time()
            least = read + quota.READING_LIFETIME if _first(seat, row) else read
            quota.pause(
                seat, "throttled", THROTTLED, read, until=max(said.until, least)
            )
            continue
        if got is None:
            if _first(seat, row):
                read = time.time()
                until = read + quota.READING_LIFETIME
                quota.pause(seat, "quota", UNREAD, read, until=until)
            continue
        left, resets = got["left"], got["resets"]
        if left is None or got["unit"] != "window":
            continue
        if resets is not None:
            quota.note(seat, left, resets, "window")
        if route.under(left):
            read = time.time()  # after the note: the pause outlives the reading, however long the probe took
            until = max(resets or 0.0, read + quota.READING_LIFETIME)
            quota.pause(seat, "quota", SPENT if left <= 0 else LOW, read, until=until)


def _first(seat: str, row: dict[str, object]) -> bool:
    """The seat is out until it is read."""
    reader = (probe.reader_of(seat, row) or {}).get("reader")
    walk = reader == READ_FIRST[1] and os.environ.get(probe.NO_CLAUDE_USAGE)
    return reader in READ_FIRST and not walk
