"""Cut the first open line of a project's PLAN.md into specs, or one question; a spec stopped three times first."""

from rudnik import cli, plan, project, split


def chosen(verb: str, names: list[str]) -> str:
    """The project a verb acts on: the one name given, or the box's one project."""
    if len(names) > 1:
        raise cli.Refused(f"{verb} takes one project at most, got {' '.join(names)!r}")
    held = project.projects()
    if len(names or held) != 1:
        holds = ", ".join(held) or "none"
        raise cli.Refused(f"{verb} needs a project's name: this box holds {holds}")
    if (picked := (names or held)[0]) not in held:
        raise cli.Refused(f"no project {picked!r}: add it with `rudnik add <url>`")
    return picked


def main(args: list[str]) -> int:
    # A model's or a seat's words may hold line breaks; what the verb prints is one line.
    name = chosen("plan", args)
    stopped = split.due(name)  # a spec stopped three times first (spec 255)
    print(
        cli.one_line((split.split(name, stopped) if stopped else plan.cut(name)).said)
    )
    return 0
