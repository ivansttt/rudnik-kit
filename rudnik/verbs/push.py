"""Land specs written by hand: `rudnik push [project] <file.md>...` checks them as a planner's answer and numbers them."""

import sys
from pathlib import Path

from rudnik import cli, order, plan, plancheck, project, spec
from rudnik.verbs.plan import chosen


def _planned(path: Path) -> dict[str, object]:
    """A file as a planner's spec: its name the slug and id, its `## Depends on` the needs the kit writes again."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise cli.Refused(f"cannot read {path}: {err}") from err
    if path.stem[:1].isdigit():
        raise cli.Refused(f"{path} is already numbered: name it by its slug")
    kept, inside = list[str](), False
    for line in text.splitlines():  # a heading read as spec.depends reads it
        if heading := spec.headings(line):
            inside = heading == ["Depends on"]
        kept += [] if inside else [line]
    needs, body = spec.depends(text), "\n".join(kept) + "\n"
    return {"id": path.stem, "slug": path.stem, "needs": needs, "text": body}


def main(args: list[str]) -> int:
    names = [arg for arg in args if not arg.endswith(".md")]
    if len(names) == len(args) or args[: len(names)] != names:
        raise cli.Refused("push takes [project] <file.md>...: the project first")
    name, paths = chosen("push", names), [Path(arg) for arg in args[len(names) :]]
    answer: dict[str, object] = {"specs": [_planned(path) for path in paths]}
    made: list[dict[str, str]] = []  # the last is the one pushed: a retry numbers again

    def make(read: plan.Read) -> dict[str, str]:
        held = plan.order_of(read)
        if faults := plancheck.check(answer, held, plan.taken(read, held)):
            # cli.main folds a refusal to one line: each fault gets its own.
            sys.stderr.writelines(f"rudnik: {name}: {f}\n" for f in faults)
            raise cli.Refused(f"{name}: the faults above; nothing pushed")
        made.append(plancheck.named(answer, held))
        return {**made[-1], order.ORDER: held.text()}

    _ = order.commit(project.main(name), make, "push: specs by hand", project.env(name))
    print("\n".join(f"{name}: {landed} ready" for landed in made[-1]))
    return 0
