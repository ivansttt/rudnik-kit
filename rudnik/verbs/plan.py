"""Cut the first open line of a project's PLAN.md into specs, or one question."""

from rudnik import cli, plan, project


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
    print(cli.one_line(plan.cut(chosen("plan", args)).said))
    return 0
