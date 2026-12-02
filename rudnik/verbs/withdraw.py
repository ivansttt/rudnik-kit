"""Drop a spec for good: `withdraw <spec> [why...]` sets its order line to withdrawn when it reads ready or stopped."""

from rudnik import cli, order, project, stops
from rudnik.verbs.retry import named


def main(args: list[str]) -> int:
    if not args:
        raise cli.Refused("withdraw takes a spec and, when you like, why")
    why = " ".join(args[1:])
    name, spec = named(args[0])
    message = f"{spec} withdrawn on {stops.BOX}" + (f": {why}" if why else "")
    if not order.change(
        project.main(name), lambda lines: lines.withdraw(spec), message
    ):
        words = order.read(project.main(name)).specs().get(spec)
        line = " ".join(words) if words else "nothing"
        raise cli.Refused(
            f"{spec} is neither ready nor stopped: its line reads {line}; rudnik stop {spec} stops one that builds"
        )
    print(f"{spec} withdrawn")
    return 0
