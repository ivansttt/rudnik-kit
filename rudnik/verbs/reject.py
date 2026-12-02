"""Send a landed spec back: `reject <spec> [note...]` sets its line to ready; its next build reads the note in its spec."""

from collections.abc import Callable

from rudnik import cli, order, project, stops
from rudnik.verbs.retry import named


def main(args: list[str]) -> int:
    if not args:
        raise cli.Refused("reject takes a spec and, when you like, a note")
    note = " ".join(args[1:])
    name, spec = named(args[0])
    path = f"specs/{spec}.md"

    def make(read: Callable[[str], str | None]) -> dict[str, str]:
        lines = order.Order(read(order.ORDER) or "")
        # Order.reopen judges the line: anything but one `landed <sha>` line raises Lost (spec 94).
        lines.reopen(spec, (lines.specs().get(spec) or [""])[-1])
        files = {order.ORDER: lines.text()}
        if note:
            text = read(path)
            if text is None:
                # The note's only carrier is the spec file: without one, nothing is sent back, so no reason is lost.
                raise cli.Refused(
                    f"{spec} has no {path} on main to carry the note; reject {spec} alone sends it back"
                )
            files[path] = f"{text.rstrip()}\n\n## Sent back by hand\n\n{note}\n"
        return files

    said = f"{spec} sent back on {stops.BOX}" + (f": {note}" if note else "")
    try:
        _ = order.commit(project.main(name), make, said)
    except order.Lost:
        raise cli.Refused(
            f"{spec} is not landed; rudnik note {spec} <words> tells one that builds"
        ) from None
    print(f"{spec}: sent back to ready; its next build reads {path}")
    return 0
