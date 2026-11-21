"""Once a tick, each ready seat whose reading is older than ten minutes is read again (spec 032).

Only a window share with its reset is kept: a balance or an unknown is not, for quota.note holds a window share.
"""

import time

from rudnik import probe, quota, role


def tick(_project: str) -> None:
    """Read every ready, unpaused seat with no fresh reading, and keep each window it names; every project reads the same seats."""
    now = time.time()
    held = quota.paused(now)
    fresh = quota.readings(now)
    for seat, row in role.seats_here().items():
        if row.get("state") != "ready" or seat in held or seat in fresh:
            continue
        got = probe.reading(seat, row)
        if got is None:
            continue
        left, resets = got["left"], got["resets"]
        if left is not None and resets is not None:
            quota.note(seat, left, resets, "window")
