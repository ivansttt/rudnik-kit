"""The owner's looks (spec 269): each open `**you:**` box of a landed spec, judged from the board page.

A yes ticks the box in the spec file on main, with its word under it, so every box's page stops asking; a no is
`rudnik reject <spec> <words>` (spec 245), the box named in the note the next build reads.
"""

from collections.abc import Callable

from rudnik import cli, order, project, spec
from rudnik.verbs import reject

OPEN = "- [ ] **you:**"
YOURS = "**you:**"


def looks(name: str, specs: dict[str, list[str]]) -> list[dict[str, str]]:
    """Each open `**you:**` box of a landed spec on origin/main, as {"spec", "box"}; one grep names the files to read."""
    grep = project.git(
        name, "grep", "-l", "-F", "-e", OPEN, "origin/main", "--", "specs/"
    )
    named = set(grep.stdout.splitlines()) if grep.returncode == 0 else set[str]()
    found: list[dict[str, str]] = []
    for each, words in specs.items():
        path = f"origin/main:specs/{each}.md"
        if words[:1] != ["landed"] or path not in named:
            continue
        shown = project.git(name, "show", path)
        if shown.returncode != 0:
            raise cli.Refused(f"board: no {path} for {name}: {shown.stderr.strip()}")
        found += [
            {"spec": each, "box": text}
            for ticked, yours, text in spec.boxes(shown.stdout)
            if yours and not ticked
        ]
    return found


def _end(lines: list[str], i: int) -> int:
    """Where the box on line i ends: after the indented, non-blank lines that follow it."""
    end = i + 1
    while end < len(lines) and lines[end][:1] in " \t" and lines[end].strip():
        end += 1
    return end


def _box(block: str) -> str:
    """The text of the one box in block, joined as spec.boxes joins it."""
    return spec.boxes(f"## Acceptance\n{block}")[0][2]


def judge(name: str, each: str, box: str, yes: bool, words: str) -> None:
    """A yes ticks the one open box reading box in specs/<each>.md on main, the word under it; a no rejects each."""
    said = " ".join(words.split())
    if name not in project.projects():
        raise cli.Refused(f"{name}: no such project")
    if not yes:
        if not said:
            raise cli.Refused("a no takes the words its next build reads")
        note = f"{said} (no to: {box.removeprefix(YOURS).strip()})"
        _ = reject.main([f"{name}/{each}", *note.split()])
        return
    path = f"specs/{each}.md"

    def make(read: Callable[[str], str | None]) -> dict[str, str]:
        state = (order.Order(read(order.ORDER) or "").specs().get(each) or [""])[0]
        if state != "landed":
            raise cli.Refused(
                f"{each} is not landed: only a landed spec's box is yours to judge"
            )
        lines = (read(path) or "").splitlines(keepends=True)
        found = [
            i
            for i, line in enumerate(lines)
            if line.startswith(OPEN) and _box("".join(lines[i : _end(lines, i)])) == box
        ]
        if len(found) != 1:
            raise cli.Refused(
                f"{each}: {len(found)} open **you:** boxes read that; judge it in {path}"
            )
        first, last = found[0], _end(lines, found[0]) - 1
        lines[first] = lines[first].replace("- [ ]", "- [x]", 1)
        ending = lines[last][len(lines[last].rstrip("\r\n")) :] or "\n"
        lines[last] = lines[last].rstrip("\r\n") + ending
        lines.insert(last + 1, (f"  yes: {said}" if said else "  yes") + ending)
        return {path: "".join(lines)}

    _ = order.commit(
        project.main(name), make, f"{each}: yes to a **you:** box", project.env(name)
    )
