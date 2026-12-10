"""The asker's side of a spread gate (spec 117): clear a claim's refs, post its parts and read their answers."""

import json
import time
import uuid

from rudnik import project, stops

from . import DONE, PART, ROOT, TAKEN, _remote, _said

GATE_WORDS = ("green", "red", "cannot")


def clear(name: str, claim: str) -> None:
    """Delete every part, taken and done ref of the claim on the remote in one pass, part refs first."""
    listed = project.out(
        project.main(name), "ls-remote", "origin", f"{ROOT}*", env=project.env(name)
    ).splitlines()
    refs = [line.partition("\t")[2] for line in listed]
    for kind in (PART, TAKEN, DONE):
        mine = [ref for ref in refs if ref.startswith(f"{kind}{claim}-")]
        if mine:
            _ = project.out(
                project.main(name),
                "push",
                "-q",
                "origin",
                "--delete",
                *mine,
                env=project.env(name),
            )


def post(
    name: str, claim: str, merge: str, base: str, units_by_part: list[list[str]]
) -> dict[str, str]:
    """Push part refs `<claim>-1`, `<claim>-2`, ... on the merge, each a commit unique to this run; {x: part oid}."""
    tree = project.out(project.main(name), "rev-parse", f"{merge}^{{tree}}")
    run = uuid.uuid4().hex
    posted: dict[str, str] = {}
    for n, units in enumerate(units_by_part, start=1):
        x = f"{claim}-{n}"
        said = {
            "asker": stops.BOX,
            "units": units,
            "base": base,
            "at": int(time.time()),
            "run": run,
        }
        posted[x] = project.out(
            project.main(name),
            "commit-tree",
            tree,
            "-p",
            merge,
            "-m",
            json.dumps(said),
            env=project.IDENTITY,
        )
    pushes = [f"{oid}:{PART}{x}" for x, oid in posted.items()]
    if pushes:
        _ = project.out(
            project.main(name),
            "push",
            "-q",
            "--force",
            "origin",
            *pushes,
            env=project.env(name),
        )
    return posted


def answers(name: str, posted: dict[str, str]) -> dict[str, tuple[bool, str | None]]:
    """For each posted x: whether it was taken, and its done line when that done names the posted oid and is a gate line."""
    refs = _remote(name)
    found: dict[str, tuple[bool, str | None]] = {}
    for x, oid in posted.items():
        said = _said(name, DONE + x) if DONE + x in refs else {}
        line = said.get("line")
        if not (
            said.get("part") == oid and isinstance(line, str) and _is_gate_line(line)
        ):
            line = None
        found[x] = (TAKEN + x in refs, line)
    return found


def _is_gate_line(line: str) -> bool:
    """Spec 103's rule: the first word is green, red or cannot, and a green line is the word alone."""
    first = line.split(maxsplit=1)[0] if line.strip() else ""
    return first in GATE_WORDS and (first != "green" or line == "green")
