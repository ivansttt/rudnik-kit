"""Print the last lines of a feature's step log on the box that holds it: `rudnik logs [<project>/]<spec> [-f]`.

Spec 165: a box that holds no such feature names the holder from the order. -f follows. Spec 332: a holder whose
`[board] logs` is true ships its last lines and stop, and a box that holds no such feature prints those.
"""

import codecs
import contextlib
import sys
import time
from collections import deque
from pathlib import Path

from rudnik import cli, loop, order, project
from rudnik.feature import Feature

from . import ship

TAIL_LINES = 40
FOLLOW_EVERY_SECONDS = 0.5


def main(args: list[str]) -> int:
    """Print the step log's last 40 lines here, or follow it with -f; exit 1 when this box holds no such feature."""
    names = [each for each in args if each != "-f"]
    if len(names) != 1:
        raise cli.Refused("logs takes a spec, or <project>/<spec>, and -f to follow it")
    name, spec, words = _which(names[0])
    work = Feature(name, spec).work
    if not work.exists():
        box = words[0] if len(words) >= order.HELD_WORDS else None
        if box is not None and (said := ship.shipped(name, box, spec)) is not None:
            print(
                f"{name}/{spec} on {box}, its last lines as it shipped them:\n{said}",
                end="",
            )
            return 0
        print(f"this box holds no {name}/{spec}" + (f"; held on {box}" if box else ""))
        return 1
    log = work / loop.STEP_LOG
    if not log.exists():
        print(f"no step log yet for {name}/{spec} on this box", flush=True)
    with contextlib.suppress(KeyboardInterrupt):
        _tail(log, follow="-f" in args)
    return 0


def _which(given: str) -> tuple[str, str, list[str]]:
    """(project, spec, its order words) for `<spec>` or `<project>/<spec>`, refused in no project or in two."""
    wanted, _, spec = given.rpartition("/")
    scope = [name for name in project.projects() if not wanted or name == wanted]
    lines = [(name, order.read(project.main(name)).specs().get(spec)) for name in scope]
    found = [(name, words) for name, words in lines if words is not None]
    if not found:
        raise cli.Refused(f"no project here holds {given}")
    if len(found) > 1:
        both = " and ".join(f"{name}/{spec}" for name, _ in found)
        raise cli.Refused(f"{spec} is held by more than one project: name it as {both}")
    return found[0][0], spec, found[0][1]


def _tail(log: Path, follow: bool) -> None:
    """The log's last lines, then with follow what it gains (one decoder: a character split across reads stays whole)."""
    while not log.exists():
        if not follow:
            return
        time.sleep(FOLLOW_EVERY_SECONDS)
    decode = codecs.getincrementaldecoder("utf-8")("replace").decode
    with log.open("rb") as text:
        more = b"".join(deque(text, maxlen=TAIL_LINES))
        while True:
            _ = sys.stdout.write(decode(more, final=not follow))
            _ = sys.stdout.flush()
            if not follow:
                return
            more = text.read()
            if not more:
                time.sleep(FOLLOW_EVERY_SECONDS)
