"""The gate spreads its units over idle boxes (spec 118): the `rudnik.runners` entry point that posts parts and joins one line.

Busy or silent boxes make the gate slower, never skip units: every part no box answers in time runs on the asking box."""

import re
import subprocess
import time
from collections.abc import Callable, Sequence
from fnmatch import fnmatch
from pathlib import Path

from rudnik import cli, conf, feature, gate, project

from . import NAME, parts, reach

POLL_SECONDS: float = 10
UNTAKEN_SECONDS: float = 60  # a part no box has taken by then runs here
DEFAULT_PARTS = 4
FEWEST_PARTS = 2  # nothing ever takes a modulo by less
FEWEST_UNITS_A_PART = 2  # a smaller suite runs whole
UNIT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*")
HELD = (
    "refs/rudnik-spread/"  # the merge in the project clone while its parts are posted
)
NEEDS = re.compile(r"^## Needs\s*$", re.MULTILINE)

Check = Callable[[Sequence[str]], str]


def taken_seconds() -> float:
    """How long a taken part may go unanswered: the gate's own minutes, read as rudnik/gate.py reads them."""
    return gate._minutes() * 60  # pyright: ignore[reportPrivateUsage]  # the one reading of limits.gate.minutes


def run(name: str, spec: str, merge: str, base: str, check: Check) -> str:
    """The gate's one line on merge: part 0 checked here, the other parts posted for idle boxes, or the check here; with
    `reach = true` (spec 283) the units the branch's files reach stand for the whole suite in either."""
    f = feature.Feature(name, spec)
    reached = _reached(name, spec, f.repo, base, merge)
    claim = f.status.get("claim")
    if not isinstance(claim, str) or not NAME.fullmatch(claim):
        return check(reached)
    try:
        parts.clear(name, claim)
        # gate.py makes the merge in f.repo alone
        split = _split(name, spec, f.repo, merge, reached)
        if not split:
            return check(reached)
        _hold(name, claim, f.repo, merge)
        return _spread(name, claim, merge, base, split, check)
    finally:
        parts.clear(name, claim)
        _ = project.git(name, "update-ref", "-d", HELD + claim)


def _reached(
    name: str, spec: str, repo: Path, base: str, merge: str
) -> tuple[str, ...]:
    """The units the change from base to merge reaches when the project asks for it; () (the whole check) else."""
    table = project.settings(name).get("workers")
    if not conf.is_table(table) or table.get("reach") is not True:
        return reach.WHOLE
    glob = table.get("units")
    if (
        not isinstance(glob, str)
        or not glob
        or NEEDS.search(_spec_text(spec, repo, merge))
    ):
        return reach.WHOLE
    changed = _git_in(repo, "diff", "--name-only", "-z", "--no-renames", base, merge)
    every = _paths(repo, merge)
    found = reach.units(str(repo), merge, glob, every, (changed or "").split("\0"))
    return (
        found
        if changed and all(UNIT.fullmatch(unit) for unit in found)
        else reach.WHOLE
    )


def _split(
    name: str, spec: str, repo: Path, merge: str, reached: Sequence[str] = ()
) -> list[list[str]]:
    """The merge's units (or the reached ones) dealt into parts, unit i to part i % parts; none when they must run whole."""
    table = project.settings(name).get("workers")
    if not conf.is_table(table):
        return []
    glob, count = table.get("units"), table.get("parts", DEFAULT_PARTS)
    if not isinstance(glob, str) or not glob:
        return []
    if not isinstance(count, int) or isinstance(count, bool) or count < FEWEST_PARTS:
        return []
    if NEEDS.search(_spec_text(spec, repo, merge)):
        return []
    units = list(reached) or sorted(
        path for path in _paths(repo, merge) if fnmatch(path, glob)
    )
    if len(units) < FEWEST_UNITS_A_PART * count or not all(
        UNIT.fullmatch(unit) for unit in units
    ):
        return []
    return [units[n::count] for n in range(count)]


def _hold(name: str, claim: str, repo: Path, merge: str) -> None:
    """Put the merge in the project clone, which posts the parts on it."""
    held = f"+{merge}:{HELD}{claim}"
    if _git_in(repo, "push", "-q", str(project.main(name)), held) is None:
        raise cli.Refused(f"git push of the merge {merge} from {repo} to {name}")


def _spec_text(spec: str, repo: Path, merge: str) -> str:
    """The spec as the merge has it; empty when the merge has none."""
    return _git_in(repo, "show", f"{merge}:specs/{spec}.md") or ""


def _paths(repo: Path, merge: str) -> list[str]:
    """Every path in the merge's tree, split on NUL and never stripped: a name may begin or end with a space."""
    listed = _git_in(repo, "ls-tree", "-r", "-z", "--name-only", merge)
    if listed is None:
        raise cli.Refused(f"git ls-tree {merge} in {repo}")
    return [path for path in listed.split("\0") if path]


def _git_in(repo: Path, *args: str) -> str | None:
    """Git's output in repo, its bytes that are no UTF-8 kept as surrogates (no unit then); None when git fails."""
    done = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        check=False,
        timeout=project.GIT_TIMEOUT_SECONDS,
    )
    return (
        done.stdout.decode(errors="surrogateescape") if done.returncode == 0 else None
    )


def _spread(
    name: str, claim: str, merge: str, base: str, split: list[list[str]], check: Check
) -> str:
    posted = parts.post(name, claim, merge, base, split[1:])
    began = time.monotonic()
    final = {0: check(split[0])}
    number = {x: n for n, x in enumerate(posted, start=1)}
    while len(final) < len(split):
        found = parts.answers(name, posted)
        for x, (taken, line) in found.items():
            n = number[x]
            if n in final:
                continue
            if line is not None and _word(line) in ("green", "red"):
                final[n] = line
            elif _due(taken, line, time.monotonic() - began):
                final[n] = check(split[n])
        if len(final) < len(split):
            time.sleep(POLL_SECONDS)
    return _one_line([final[n] for n in range(len(split))])


def _due(taken: bool, line: str | None, seconds: float) -> bool:
    """Whether a part with no final line runs here now: a far cannot, or no box took or answered it in time."""
    if line is not None:
        return True  # answers() gives only gate lines; green and red are final, so this is a cannot
    return seconds >= (taken_seconds() if taken else UNTAKEN_SECONDS)


def _word(line: str) -> str:
    return line.split(maxsplit=1)[0] if line.strip() else ""


def _one_line(lines: list[str]) -> str:
    """The parts' final lines, in part order, as one gate line: a cannot first, then a red, then green only when all are."""
    words = [_word(line) for line in lines]
    for line, word in zip(lines, words, strict=True):
        if word == "cannot":
            return line
    for n, (line, word) in enumerate(zip(lines, words, strict=True)):
        if word == "red":
            rest = line.split(maxsplit=1)[1:]
            return f"red part {n}: {''.join(rest)}".rstrip()
    for n, line in enumerate(lines):
        if line != "green":
            return f"cannot part {n} gave no gate line"
    return "green"
