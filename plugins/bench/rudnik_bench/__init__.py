"""The bench judge (spec 287): a spec whose `## Needs` has a line `- bench:<name>` gets that bench measured on the base and
on the branch's head, each in the gate's sandbox (`gate.check` with the project's `[bench] command` in place of its check,
the names as `RUDNIK_ONLY`), and the two compared. The command prints one JSON object a line,
`{"bench": "<name>", "unit": "s" | "ms" | "allocs", "samples": [<number>, ...]}`; any other line is the bench's own talk.
A time median slower by more than `threshold` percent (default 5), or a count any higher, with a one-sided Mann-Whitney
p under 0.01, blocks: the spec asked for the bench. Anything else is a note that names both medians, so the reviewer sees
the number. A bench that cannot run, or that names no samples, is a note and never blocks. A spec that also needs `- gpu`
is taken by a box with one (spec 108), so a GPU bench runs on a GPU.

Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/bench`.
"""

import json
import math
import statistics
from pathlib import Path

from rudnik import conf, gate, project, spec

NEED = "bench:"
NEED_WORDS = 2  # "-" and "bench:<name>"
UNITS = {"s": "time", "ms": "time", "allocs": "count"}
DEFAULT_THRESHOLD = 5.0  # percent
P = 0.01
FEWEST_SAMPLES = 5


def judge(
    project_name: str, spec_name: str, tree: Path, base: str, head: str
) -> tuple[list[str], list[str]]:
    """Spec 89's judge: a blocking line for each asked bench the head made worse, a note for each other one."""
    names = _asked(tree, spec_name)
    if not names:
        return [], []
    table = project.settings(project_name).get("bench")
    table = table if conf.is_table(table) else {}
    command, threshold = table.get("command"), table.get("threshold", DEFAULT_THRESHOLD)
    if not isinstance(command, str) or not command.strip():
        return [], [
            f"bench: {', '.join(names)} asked for, and .rudnik.toml has no [bench] command"
        ]
    if isinstance(threshold, bool) or not isinstance(threshold, int | float):
        return [], [f"bench: [bench] threshold {threshold!r} is not a number"]
    measured = _measured(project_name, spec_name, tree, (base, head), names, command)
    if isinstance(measured, str):
        return [], [measured]
    blocking: list[str] = []
    notes: list[str] = []
    for name in names:
        was, now = measured["main"].get(name), measured["here"].get(name)
        if was is None or now is None or was[0] != now[0]:
            notes.append(
                f"bench {name}: no verdict, it gave no samples of one unit on both main and here"
            )
            continue
        said, slower = _compared(name, was[0], was[1], now[1], float(threshold))
        (blocking if slower else notes).append(said)
    return blocking, notes


def _asked(tree: Path, spec_name: str) -> list[str]:
    """The bench names the spec's `## Needs` asks for at the head, one `- bench:<name>` line each."""
    try:
        text = (tree / "specs" / f"{spec_name}.md").read_text(encoding="utf-8")
    except OSError:
        return []
    words = [line.split() for line in spec.section(text, "Needs")]
    return sorted(
        {
            w[1][len(NEED) :]
            for w in words
            if len(w) == NEED_WORDS and w[0] == "-" and w[1].startswith(NEED)
        }
        - {""}
    )


def _measured(
    project_name: str,
    spec_name: str,
    tree: Path,
    commits: tuple[str, str],
    names: list[str],
    command: str,
) -> dict[str, dict[str, tuple[str, list[float]]]] | str:
    """Each side's benches, run through gate.check on base and head, or the note saying why a run gave none."""
    base, head = commits
    folder = conf.state_dir() / project_name / "bench" / spec_name
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / gate.LOG
    measured: dict[str, dict[str, tuple[str, list[float]]]] = {}
    for side, commit in (("main", base), ("here", head)):
        start = log.stat().st_size if log.exists() else 0
        line = gate.check(project_name, tree, commit, base, folder, names, command)
        if line != "green":
            return f"bench: no verdict, the run on {side} gave: {line}"
        measured[side] = _read(log.read_bytes()[start:].decode(errors="replace"))
    return measured


def _read(output: str) -> dict[str, tuple[str, list[float]]]:
    """Each bench's unit and samples from the lines of the contract; a bench with too few samples is left out."""
    found: dict[str, tuple[str, list[float]]] = {}
    for line in output.splitlines():
        try:
            said = json.loads(line)
            name, unit, samples = said["bench"], said["unit"], said["samples"]
        except (ValueError, TypeError, KeyError):
            continue
        numbers = (
            [float(x) for x in samples if type(x) in (int, float)]
            if isinstance(samples, list)
            else []
        )
        if (
            isinstance(name, str)
            and unit in UNITS
            and len(numbers) == len(samples) >= FEWEST_SAMPLES
        ):
            found[name] = (unit, numbers)
    return found


def _compared(
    name: str, unit: str, was: list[float], now: list[float], threshold: float
) -> tuple[str, bool]:
    """The line naming both medians, and whether the head is worse: slower past threshold or a higher count, at p < P."""
    before, after = statistics.median(was), statistics.median(now)
    change = (
        (after - before) / before * 100
        if before
        else math.inf
        if after > before
        else 0.0
    )
    p = mann_whitney(now, was)
    worse = (change > threshold if UNITS[unit] == "time" else after > before) and p < P
    said = (
        f"bench {name}: median {before:g} {unit} on main, {after:g} {unit} here ({change:+.1f} %, "
        f"Mann-Whitney p = {p:.4f}, {len(was)} and {len(now)} samples)"
    )
    return said, worse


def mann_whitney(head: list[float], base: list[float]) -> float:
    """The one-sided p that head runs higher than base, by the normal approximation with ties counted a half."""
    u = sum((h > b) + (h == b) / 2 for h in head for b in base)
    n, m = len(head), len(base)
    mean, spread = n * m / 2, math.sqrt(n * m * (n + m + 1) / 12)
    return 0.5 * math.erfc((u - 0.5 - mean) / spread / math.sqrt(2))
