"""Tick every project every 20 seconds, moving each feature one step; `--once` ticks once and returns."""

import sys
import time

from rudnik import cli, loop, project

TICK_SECONDS = 20


def main(args: list[str]) -> int:
    if args not in ([], ["--once"]):
        raise cli.Refused(f"run takes --once at most, got {' '.join(args)!r}")
    while True:
        names = project.projects()
        for name in names:
            try:
                loop.tick(name)
            except Exception as err:  # noqa: BLE001 - one project's trouble is one line; the loop goes on
                print(f"rudnik: {name}: {cli.one_line(str(err))}", file=sys.stderr)
        # No project yet: a plug-in with an `idle` still runs it, so the box takes releases (spec 384).
        for entry in [] if names else cli.plugins(cli.PLUGIN_TICKS):
            try:
                getattr(entry.load(), "idle", lambda: None)()
            except Exception as err:  # noqa: BLE001 - one plug-in's trouble is one line; the loop goes on
                print(
                    f"rudnik: {entry.name}: {cli.one_line(str(err))}", file=sys.stderr
                )
        if args:
            return 0
        time.sleep(TICK_SECONDS)
