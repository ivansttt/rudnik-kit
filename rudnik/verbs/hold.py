"""Hold a project on every box: `hold <project> [why...]`; `hold <project> --off` lifts it. Features it holds go on."""

from rudnik import cli, order, project, stops


def main(args: list[str]) -> int:
    if not args or args[0] not in project.projects():
        raise cli.Refused("hold takes a project rudnik status lists, then why or --off")
    name, off = args[0], args[1:] == ["--off"]
    why = None if off else " ".join(args[1:])
    if why is not None and not why.isprintable():
        raise cli.Refused("hold takes its why on one line of printable text")
    said = f"{name} held on {stops.BOX}" + (f": {why}" if why else "")
    said = f"{name} hold lifted on {stops.BOX}" if off else said
    _ = order.change(project.main(name), lambda lines: lines.hold(why), said)
    print(said)
    return 0
