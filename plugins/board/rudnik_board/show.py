"""Show where a spec is and what it is doing, from any box's card: `rudnik show [<project>/]<spec>`.

Spec 165: the spec's state, the box that holds it, that box's step, round and wait or stop code from its newest card
that names it, and the card's age; never a stop's words. A held spec's log stays on its box: the second line names that
box and the `rudnik logs` to run there.
"""

import time

from rudnik import cli, conf, project

from . import _seconds, _tables, entry  # pyright: ignore[reportPrivateUsage]


def main(args: list[str]) -> int:
    """Print the spec's row: its state, its box, its step and codes from the card, and where to follow its log."""
    if len(args) != 1:
        raise cli.Refused("show takes a spec, or <project>/<spec>")
    wanted, _, spec = args[0].rpartition("/")
    found: list[tuple[str, conf.Table]] = []
    for name in project.projects():
        if not wanted or name == wanted:
            rows = _tables(entry(name).get("specs"))
            found += [(name, row) for row in rows if row.get("spec") == spec]
    if not found:
        raise cli.Refused(f"no project here holds {args[0]}")
    if len(found) > 1:
        both = " and ".join(f"{name}/{spec}" for name, _ in found)
        raise cli.Refused(f"{spec} is held by more than one project: name it as {both}")
    name, row = found[0]
    print(f"{name}/{spec}  {row.get('state')}" + "".join(_held(row)))
    if row.get("box") is not None:
        print(f"log: on {row.get('box')}, rudnik logs {name}/{spec}")
    return 0


def _held(row: conf.Table) -> list[str]:
    """The parts after the state: the box, then what the card says, each only when its value is there."""
    box = row.get("box")
    if box is None:
        return []
    parts = [f"  on {box}"]
    at = _seconds(row.get("at"))
    if at is None:
        return [*parts, "  no card names it yet"]
    step, turn = row.get("step"), row.get("round")
    stepped = ([f"step {step}"] if step is not None else []) + (
        [f"round {turn}"] if turn is not None else []
    )
    if stepped:
        parts.append("  " + " ".join(stepped))
    until = _seconds(row.get("until"))
    if row.get("wait") is not None:
        when = (
            ""
            if until is None
            else f" until {time.strftime('%H:%M', time.localtime(until))}"
        )
        parts.append(f"  wait {row.get('wait')}{when}")
    elif row.get("stopped") is not None:
        parts.append(f"  stopped {row.get('stopped')}")
    return [*parts, f"  card {max(0, int(time.time()) - at)}s old"]
