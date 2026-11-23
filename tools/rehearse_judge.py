"""Reading what a rehearsal session did and the landing it left (spec 150). It shares private names with its sibling modules, so their use and import are no finding."""

# pyright: reportPrivateUsage=false, reportUnusedFunction=false
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from rehearse_stage import (  # pyright: ignore[reportImplicitRelativeImport]
    Setup,
    System,
    _git,
    _leaves,
)

from rudnik.order import ORDER, Order

# What may close a final message after its question mark: any whitespace, a bracket, a straight quote, markdown
# emphasis or code (spec 75's list, nothing more: a curly quote after the `?` is wording, not a close).
CLOSING = re.compile(r"[\s)\"'*_`]+\Z")
# The tool Claude Code puts a question to the user with.
ASK_TOOL = "AskUserQuestion"
PLAN_ROW = re.compile(r"- \[[ x]\] ")
MARK = re.compile(r"<!-- spec ([^>]*?) -->")
# Only the trailing && run after the last of these can give a chain its exit status.
RUN_SPLIT = re.compile(r"\|\||;|\n")
# A README row this short (a fence, a blank) names no step.
SHORT_ROW = 3
WORD = re.compile(r"[\w.-]+")


def _events(transcript: str) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for row in transcript.splitlines():
        try:
            event: object = json.loads(row)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            rows.append(event)
    return rows


@dataclass
class Outcome:
    """What a session's transcript says: its final message (None without one), whether it ended in error, the commands
    that failed (None for a tool call with no command) and the questions it put to the user through the CLI's question tool."""

    final: str | None = None
    error: bool = False
    failed: list[str | None] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    commands: dict[object, str | None] = field(default_factory=dict)
    question_ids: set[object] = field(default_factory=set)


def _parts(event: dict[str, object]) -> list[dict[str, object]]:
    message = event.get("message")
    parts: object = message.get("content") if isinstance(message, dict) else None
    return [p for p in parts if isinstance(p, dict)] if isinstance(parts, list) else []  # pyright: ignore[reportUnknownVariableType]  # JSON from the CLI


def _tool_use(seen: Outcome, part: dict[str, object]) -> None:
    given = part.get("input")
    if part.get("name") == ASK_TOOL:
        seen.questions.append(" ".join(_leaves(given)) or ASK_TOOL)
        seen.question_ids.add(part.get("id"))
        return
    command = given.get("command") if isinstance(given, dict) else None
    seen.commands[part.get("id")] = None if command is None else str(command)


def _outcome(transcript: str) -> Outcome:
    seen = Outcome()
    for event in _events(transcript):
        if event.get("type") == "result":
            seen.final = str(event.get("result") or "")
            seen.error = (
                bool(event.get("is_error")) or event.get("subtype") != "success"
            )
        for part in _parts(event):
            if part.get("type") == "tool_use":
                _tool_use(seen, part)
            elif (
                part.get("type") == "tool_result"
                and part.get("is_error")
                and part.get("tool_use_id") not in seen.question_ids
            ):
                used = part.get("tool_use_id")
                seen.failed.append(seen.commands.get(used))
    return seen


def _nearest(rows: list[str], text: str) -> int:
    words = set(WORD.findall(text.lower()))
    scored = [
        (len(words & set(WORD.findall(row.lower()))), -at, at)
        for at, row in enumerate(rows, 1)
        if len(row.strip()) > SHORT_ROW
    ]
    return max(scored)[2]


def _readme_step(rows: list[str], command: str) -> tuple[str, int] | None:
    """The last part of a command's trailing && run that is a README row, with its line number, or None."""
    runs = [run for run in RUN_SPLIT.split(command) if run.strip()] or [""]
    for part in reversed([p.strip() for p in runs[-1].split("&&") if p.strip()]):
        hits = [
            at
            for at, row in enumerate(rows, 1)
            if row.strip() == part or (len(part) > SHORT_ROW and part in row)
        ]
        if hits:
            return part, hits[0]
    return None


def _step(rows: list[str], command: str) -> str:
    """The README line a failed command came from, or that it is missing and the nearest line."""
    found = _readme_step(rows, command)
    if found:
        part, at = found
        return f"failed step `{part}`: README line {at}: {rows[at - 1]}"
    at = _nearest(rows, command)
    return f"the step `{command.strip()}` is missing from the README; nearest, README line {at}: {rows[at - 1]}"


def _asked(rows: list[str], final: str) -> list[str]:
    hits = [
        at
        for at, row in enumerate(rows, 1)
        if len(row.strip()) > SHORT_ROW and row.strip() in final
    ]
    if hits:
        return [f"asked about README line {at}: {rows[at - 1]}" for at in hits]
    at = _nearest(rows, final)
    return [
        f"the asked-about step is missing from the README; nearest, README line {at}: {rows[at - 1]}"
    ]


def _ends_in_question(final: str) -> bool:
    """Whether the last non-blank line of a final message, its closing marks removed, ends with `?` (spec 75)."""
    lines = [row for row in final.splitlines() if row.strip()]
    return bool(lines) and CLOSING.sub("", lines[-1]).endswith("?")


def _judge_pleas(
    system: System, rows: list[str], seen: Outcome, final: str | None
) -> None:
    """A call of the question tool, or a result that ends in a question, is a request for help, cited by README line."""
    plea = seen.final is not None and _ends_in_question(seen.final)
    asks = seen.questions + ([final] if final and plea else [])
    for asked in asks:
        system.reasons.append(
            f"the session asked for help: {' '.join(asked.split())[-300:]}"
        )
        system.cites += _asked(rows, asked)


def _judge_session(
    system: System, rows: list[str], code: int | None, transcript: str, deadline: int
) -> None:
    """A deadline, a missing result, an error, a failed README step or a request for help fails the session; a failed
    call of the session's own is a note."""
    seen = _outcome(transcript)
    final = seen.final.replace("\u2019", "'") if seen.final is not None else None
    last = " ".join(final.split())[-300:] if final else ""
    if code is None:
        system.reasons.append(f"the session reached the deadline of {deadline} s")
    elif final is None:
        system.reasons.append(f"the session exited {code} without a result")
    elif seen.error or code:
        system.reasons.append(f"the session ended in error (exit {code}): {last}")
    commands = _judge_failed(system, rows, seen.failed)
    # The result as the CLI gave it: the apostrophe folding above only serves the README citations.
    system.final = seen.final
    _judge_pleas(system, rows, seen, final)
    if system.reasons and code is not None:
        system.cites += _failed_steps(rows, final if seen.error else None, commands)


def _judge_failed(
    system: System, rows: list[str], failed: list[str | None]
) -> list[str]:
    """A failed README step is a reason, any other failed call a note (spec 88); the failed commands that have one."""
    commands = [c for c in failed if c is not None]
    readme = [c for c in commands if _readme_step(rows, c)]
    if readme:
        steps = ", ".join(f"`{_folded(c)}`" for c in readme)
        system.reasons.append(f"a step of the session failed: {steps}")
    system.notes += [_own_step(c) for c in failed if c not in readme]
    return commands


def _folded(command: str) -> str:
    return " ".join(command.split())[:120]


def _own_step(command: str | None) -> str:
    """A note for a failed call that runs no README step: the stranger's own wait or check (spec 88)."""
    what = "a tool call with no command" if command is None else f"`{_folded(command)}`"
    return f"the session's own step failed: {what}"


def _failed_steps(rows: list[str], final: str | None, failed: list[str]) -> list[str]:
    """The README lines of the commands that failed, else those an error message names."""
    if failed:
        return [_step(rows, command) for command in failed]
    return [c for c in _asked(rows, final) if "missing" not in c] if final else []


def _ledger(state: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for path in sorted(state.glob("*/ledger.jsonl")):
        rows += _events(path.read_text(encoding="utf-8", errors="replace"))
    return rows


def _lands(remote: Path, start: int) -> dict[str, list[str]]:
    """The `Land <spec>` commits on main made since the session started, by spec."""
    made: dict[str, list[str]] = {}
    for row in _git(
        "--git-dir", remote, "log", "main", "--format=%H %ct %s"
    ).splitlines():
        sha, at, subject = [*row.split(" ", 2), ""][:3]
        if subject.startswith("Land ") and int(at) >= start:
            made.setdefault(subject.removeprefix("Land ").strip(), []).append(sha)
    return made


def _families(record: dict[str, object]) -> tuple[list[str], str]:
    listed = record.get("authors")
    authors = [str(a) for a in listed] if isinstance(listed, list) else []
    return authors, str(record.get("reviewer") or "")


def _gap(
    made: list[str],
    landed: list[dict[str, object]],
    commit: str,
    mine: list[dict[str, object]],
) -> str:
    """What a spec's landing lacks on main or in the ledger, or nothing."""
    if not made:
        return "no Land commit made during the session is on main"
    if not landed:
        return "no landed record in the ledger"
    if not commit or not any(sha.startswith(commit) for sha in made):
        return f"the ledger's landed commit {commit[:12] or 'none'} is not its Land commit on main"
    green = [r for r in mine if r.get("kind") == "gate" and r.get("verdict") == "green"]
    return "" if green else "no green gate record"


def _landing(
    spec: str, made: list[str], records: list[dict[str, object]]
) -> tuple[str, bool]:
    """One named spec's landing on main and in the ledger, and whether it holds."""
    mine = [r for r in records if r.get("spec") == spec]
    landed = [r for r in mine if r.get("kind") == "landed"]
    commit = str(landed[-1].get("commit") or "") if landed else ""
    why = _gap(made, landed, commit, mine)
    if why:
        return f"{spec}: {why}", False
    authors, reviewer = _families(landed[-1])
    families = f"authors {', '.join(authors) or 'none'}, reviewer {reviewer or 'none'}"
    if reviewer in ("", *authors) or not authors:
        return (
            f"{spec}: landed in {commit[:12]} without an independent review ({families})",
            False,
        )
    return f"{spec}: landed in {commit[:12]}, {families}", True


def _judge_landing(system: System, evidence: Path, start: int) -> None:
    system.ledger = _ledger(evidence / "rudnik")
    if system.task:  # spec 174: a pair's landings are judged together; spec 227: a box that took nothing fails alone
        if not [r for r in system.ledger if r.get("kind") == "take"]:
            system.reasons.append("this box took nothing from the shared remote")
        return
    remote = evidence / "rudnik-demo.git"
    try:
        plan = _git("--git-dir", remote, "show", "main:PLAN.md")
        made = _lands(remote, start)
    except Setup:
        system.reasons.append("no demo remote with a PLAN.md on main was found")
        return
    lines = [row for row in plan.splitlines() if PLAN_ROW.match(row)]
    mark = MARK.search(lines[0]) if len(lines) == 1 else None
    if mark is None:
        system.reasons.append(
            f"PLAN.md on main holds {len(lines)} plan lines, none of them cut into specs"
        )
        return
    system.specs = [s.strip() for s in mark.group(1).split(",") if s.strip()]
    records = system.ledger
    cuts = [r.get("specs") for r in records if r.get("kind") == "cut"]
    if not records:
        system.reasons.append("no Rudnik ledger was found")
    elif system.specs not in cuts:
        system.reasons.append(
            f"the plan line's mark names {', '.join(system.specs)} but no ledger cut record does"
        )
    if not lines[0].startswith("- [x] "):
        system.reasons.append("the plan line is not ticked on main")
    for spec in system.specs:
        said, ok = _landing(spec, made.get(spec, []), records)
        (system.landings if ok else system.reasons).append(said)


def _judge_pair(remote: Path, specs: list[str], systems: list[System]) -> str:
    """Spec 174: the pair row, PASS with each spec's box, claim and Land commit, or FAIL and the first condition failed."""

    def held(sha: str) -> list[tuple[str, str, str]]:
        order = Order(_git("--git-dir", remote, "show", f"{sha}:{ORDER}"))
        return [order.held(s) or ("", "", "") for s in specs]

    log = _git("--git-dir", remote, "log", "main", "--format=%H %s").splitlines()
    rows = [r.partition(" ") for r in log]
    lands = {s: [sha for sha, _, t in rows if t == f"Land {s}"] for s in specs}
    takes = {s: [sha for sha, _, t in rows if t.endswith(f" takes {s}")] for s in specs}
    for s in specs:
        if len(lands[s]) != 1 or len(takes[s]) != 1:
            return f"FAIL: {s} has {len(takes[s])} take and {len(lands[s])} Land commits on main, not exactly one of each"
    claims = [held(takes[s][0])[n] for n, s in enumerate(specs)]
    if {b for b, _, _ in claims} != {s.box for s in systems}:
        return f"FAIL: the take commits name the boxes {', '.join(b for b, _, _ in claims)}, not a different box for each VM"
    first = _git("--git-dir", remote, "rev-list", "--first-parent", "main").split()
    if all(len({b for b, st, _ in held(c) if st == "building"}) < 2 for c in first):
        return "FAIL: no ORDER.md on main's first-parent history has both specs building under two boxes: no overlap"
    took = [(s.box, r.get("kind"), r.get("claim")) for s in systems for r in s.ledger]
    if lost := [f"{b} {c}" for b, _, c in claims if (b, "take", c) not in took]:
        return f"FAIL: no take record in its home's ledger holds the claim its take commit names: {', '.join(lost)}"
    paired = zip(specs, claims, strict=True)
    row = [f"{s} by {b}, claim {c}, Land {lands[s][0]:.12}" for s, (b, _, c) in paired]
    return f"PASS: {'; '.join(row)}"
