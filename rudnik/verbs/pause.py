"""Pause this box: `pause <minutes>` takes nothing new here until then; `pause --off` ends it. Features it holds go on."""

import time

from rudnik import cli, conf, take


def main(args: list[str]) -> int:
    path, word = conf.state_dir() / take.PAUSE, args[0] if len(args) == 1 else ""
    minutes = int(word) if word.isascii() and word.isdigit() and len(word) < 6 else 0
    if word == "--off":
        path.unlink(missing_ok=True)
    elif not 1 <= minutes <= take.PAUSE_MAX:
        raise cli.Refused(
            f"pause takes 1 to {take.PAUSE_MAX} minutes to take nothing new for, or --off"
        )
    else:
        conf.write_atomic(path, f"{time.time() + 60 * minutes:.0f}\n")
    print(f"paused for {minutes} minutes" if minutes else "this box takes specs again")
    return 0
