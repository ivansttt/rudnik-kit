"""Show every model account this box can use, and what each one still needs."""

import time

from rudnik import cli, creds, seats

# A login is named in the list when it ends within this many days (spec 015).
SHOWN_DAYS = 14


def main(args: list[str]) -> int:
    if args:
        raise cli.Refused(f"seats takes no arguments, got {' '.join(args)!r}")
    now = time.time()
    for name, seat in sorted(seats.found().items()):
        status = seat.need or seat.state
        line = f"{name}  {seat.family}  {seat.via}  {seat.version}  {status}"
        print(f"{line if seat.pinned else f'{line}  unpinned'}{login_ends(name, now)}")
    return 0


def login_ends(name: str, now: float) -> str:
    """`  login ends in <N> days` for a login known to end within SHOWN_DAYS; "" else."""
    end = creds.expires(name)
    if end is None or end - now >= SHOWN_DAYS * creds.DAY_SECONDS:
        return ""
    return f"  login ends in {round((end - now) / creds.DAY_SECONDS)} days"
