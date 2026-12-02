"""A planner's answer checked by code, then turned into numbered specs: ids become names from the order's counter."""

import re
import socket
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from rudnik import cli, conf, creds, feature, order, plancheck, project, role, spec
from rudnik.ledger import CAPS
from rudnik.order import Order
from rudnik.plancheck import MAX_FILES, MAX_LINES, MAX_TESTS, check, named
from rudnik.stops import rule, whole

# plan.Faulty and review's narrowers stay reachable here.
Faulty = plancheck.Faulty
_fields, _list, _texts = plancheck._fields, plancheck._list, plancheck._texts  # pyright: ignore[reportPrivateUsage]
PLAN = "PLAN.md"
OPEN_BOX = "- [ ] "
MARK = re.compile(r"<!-- spec [^>]*-->\s*$")
ASKS = "<!-- rudnik asks:"
CUTTING = "cutting"
CUTTING_WORDS = 4  # cutting <box> <claim> <epoch>
LIVE_SECONDS = 30 * 60
ASKED = "asked "  # asked <line>: once for each run that claimed the line (spec 182)
ASKS_AT_MOST = 3
WHITESPACE = re.compile(r"\s+")
KIT_OPTIONS = ("narrow the line to one feature", "split the line into two lines")
LETTERS = "abcdefghijklmnopqrstuvwxyz"
REFUSED_TWICE = 2  # the role asks a faulty answer once more, then fails (spec 010)
MENDED = "The planner, on the builder's stop: "
MEND = """A feature stopped; why is below: BLOCKED is the builder's own words, ROUNDS the last of three red checks or
review findings, NO-COMMIT the last of three builds that left no commit. Read the repository, then answer with one
JSON object of exactly one key, never both: {"note": "a ruling to go on within the spec"} or {"question": "one
question only the user can answer"}. Give a note only when the spec settles it or leaves it to the builder; a note
never weakens, skips or deletes a test."""
SHAPES = """Answer with exactly one JSON object, of one of two shapes:
{"specs": [{"id": "a", "slug": "lower-case-words", "needs": ["ids of this answer or names of open specs"], "text": "the spec"}]}
{"question": "one question for the user", "options": ["2 to 4 answers"]}
Ask a question only when the line leaves a decision open that you must not make yourself.

A spec's text has: a `# title`; `## Size: ~<n> lines`; `## What`, saying why; `## Acceptance`, checkable `- [ ]` boxes
naming at most two tests; `## Files`, a `- <path>` line for each file it changes, a test file among them.
The kit writes `## Depends on` from needs."""


class Cut(NamedTuple):
    """What one run of cut did: its state and one line that says it."""

    state: str
    said: str


Read = Callable[[str], str | None]


def _open_lines(plan: str) -> list[tuple[int, str]]:
    """Every open plan line with no mark at its end and no question under it, with its index."""
    lines = plan.splitlines()
    found: list[tuple[int, str]] = []
    for at, body in enumerate(lines):
        if not body.startswith(OPEN_BOX) or not body[len(OPEN_BOX) :].strip():
            continue
        under = lines[at + 1] if at + 1 < len(lines) else ""
        if not MARK.search(body) and not under.startswith(ASKS):
            found.append((at, body))
    return found


def first_line(plan: str) -> tuple[int, str] | None:
    """The first open plan line, the one a run cuts, and its index."""
    found = _open_lines(plan)
    return found[0] if found else None


def _heading(plan: str, at: int) -> str:
    above = [body for body in plan.splitlines()[:at] if body.startswith("#")]
    return above[-1].lstrip("#").strip() if above else ""


Place = tuple[str, int, int]


def _twins(plan: str, body: str) -> list[int]:
    """The index of every open line whose text is body."""
    return [at for at, line in _open_lines(plan) if line == body]


def _place(plan: str, at: int) -> Place:
    """Line at's heading and its place as occurrence k of n among the open lines with its text."""
    body = plan.splitlines()[at]
    twins = _twins(plan, body)
    return _heading(plan, at), twins.index(at), len(twins)


def _found(plan: str, body: str, place: Place) -> int | None:
    """The index of the open line with text body at place: still n open lines with that text, the k-th under
    the same heading. None in every other case, since then the text cannot tell the line read from a twin."""
    heading, k, n = place
    twins = _twins(plan, body)
    if len(twins) != n or _heading(plan, twins[k]) != heading:
        return None
    return twins[k]


def _edited(plan: str, at: int, body: str, under: str | None = None) -> str:
    """plan with line at's body replaced, and a line under it when under is given; every other byte as it was."""
    lines = plan.splitlines(keepends=True)
    ending = lines[at][len(lines[at].splitlines()[0]) :]
    if under is not None:
        ending = ending or "\n"
        lines.insert(at + 1, under + ending)
    lines[at] = body + ending
    return "".join(lines)


def _safe(text: str) -> str:
    """text on one line with no `--` in it, so it can neither end a comment nor add a line."""
    text = WHITESPACE.sub(" ", text).strip()
    while "--" in text:
        text = text.replace("--", "- -")
    return text


def _comment(question: str, options: list[str]) -> str:
    shown = " ".join(
        f"({letter}) {_safe(option)}"
        for letter, option in zip(LETTERS, options, strict=False)
    )
    return (
        f"{ASKS} {_safe(question)} {shown} "
        "Change the line above and delete this comment to answer. -->"
    )


def order_of(read: Read) -> Order:
    text = read(order.ORDER)
    if text is None:
        raise cli.Refused(f"main has no {order.ORDER}")
    return Order(text)


def _cutting(held: Order) -> list[tuple[int, list[str]]]:
    """Each cutting line's index and words."""
    found = ((at, line.rstrip("\r").split(" ")) for at, line in enumerate(held.lines))
    return [
        (at, words)
        for at, words in found
        if words[0] == CUTTING and len(words) == CUTTING_WORDS
    ]


def _live(words: list[str], now: float) -> bool:
    return words[3].isdigit() and now - int(words[3]) < LIVE_SECONDS


def _release(held: Order, claim: str) -> bool:
    """Remove the cutting line of claim; whether there was one."""
    mine = [at for at, words in _cutting(held) if words[2] == claim]
    for at in reversed(mine):
        del held.lines[at]
    return bool(mine)


def taken(read: Read, held: Order) -> dict[str, set[str]]:
    """Every file an open spec of the order names, with each open spec naming it: the one reader of them, for a cut and a push."""
    paths: dict[str, set[str]] = {}
    for name, words in held.specs().items():
        text = read(f"specs/{name}.md")
        if words[0] not in ("landed", "withdrawn") and text is not None:
            for path in spec.files(text):
                paths.setdefault(path, set()).add(name)
    return paths


def holding(paths: dict[str, set[str]]) -> str:
    """The files open specs name, each with the specs naming it, for a prompt."""
    shown = [f"{p} ({', '.join(sorted(paths[p]))})" for p in sorted(paths)]
    return ", ".join(shown) or "(none)"


def _prompt(
    plan: str, at: int, line: str, held: Order, paths: dict[str, set[str]]
) -> str:
    names = [f"{name} {words[0]}" for name, words in held.specs().items()]
    return "\n".join(
        [
            "Cut this line of the user's plan into specs a builder can land one at a time, or ask one question.",
            f"The line: {line[len(OPEN_BOX) :].strip()}",
            f"Under the heading: {_heading(plan, at) or '(none)'}",
            "",
            SHAPES,
            "",
            f"Bounds: a spec names at most {MAX_FILES} files and {MAX_TESTS} tests, and runs to at most {MAX_LINES} lines.",
            "It names no file another spec of the answer names, and needs only ids of the answer or open specs.",
            "It names a file open specs name only when it needs each of them: it is built once they land.",
            "Cut the whole line: when its change reaches a file an open spec names, one spec needs that open spec.",
            f"The specs of the order: {', '.join(names) or '(none)'}",
            f"Files open specs name: {holding(paths)}",
        ]
    )


def _git(cwd: Path, *args: str) -> None:
    done = project.run(cwd, *args)
    if done.returncode != 0:
        raise cli.Refused(f"git {args[0]} in {cwd}: {done.stderr.strip()}")


def _ask(name: str, prompt: str, check: role.Check) -> role.Result:
    """The plan role asked in a read sandbox on a scratch clone of main as last fetched."""
    scratch = conf.state_dir() / name / "plan"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as folder:
        tree, homes = Path(folder) / "tree", Path(folder) / "homes"
        homes.mkdir()
        _git(Path(folder), "init", "-q", str(tree))
        _git(tree, "fetch", "-q", str(project.main(name)), "refs/remotes/origin/main")
        _git(tree, "checkout", "-q", "--detach", "FETCH_HEAD")
        box = creds.box(tree, "read", homes, "plan")
        return role.ask("plan", prompt, cwd=tree, check=check, box=box, sessions={})


class _Run:
    """One cut: the line it read, its claim, and what it asks and commits."""

    def __init__(self, name: str) -> None:
        self.name: str = name
        self.claim: str = order.claim()
        self.box: str = socket.gethostname().split(".")[0]
        self.line: str = ""
        self.place: Place = ("", 0, 0)
        self.prompt: str = ""
        # The order and the files open specs name as the claim found them: what the ask's check sees.
        self.held: Order = Order("")
        self.taken: dict[str, set[str]] = {}
        self.ended: Cut | None = None
        self.asks: int = 0

    def commit(
        self, make: Callable[[Read], dict[str, str] | None], message: str
    ) -> None:
        _ = order.commit(project.main(self.name), make, message, project.env(self.name))

    def take(self, read: Read) -> dict[str, str] | None:
        """The claim's files, or None with ended set when there is no line or a live run holds the project."""
        plan, held, now = read(PLAN) or "", order_of(read), time.time()
        found = first_line(plan)
        if found is None:
            self.ended = Cut("none", f"{self.name}: no plan line to cut")
            return None
        if any(_live(words, now) for _, words in _cutting(held)):
            self.ended = Cut("busy", f"{self.name}: another run is cutting")
            return None
        self.ended = None
        line_at, self.line = found
        self.place = _place(plan, line_at)
        for dead_at, _ in reversed(_cutting(held)):
            del held.lines[dead_at]
        opened = {ASKED + body for _, body in _open_lines(plan)}
        held.lines = [x for x in held.lines if x in opened or not x.startswith(ASKED)]
        self.asks = held.lines.count(ASKED + self.line) + 1
        ending = len(held.lines) - 1 if held.lines[-1:] == [""] else len(held.lines)
        held.lines.insert(ending, ASKED + self.line)
        held.lines.insert(ending + 1, f"{CUTTING} {self.box} {self.claim} {int(now)}")
        self.held, self.taken = held, taken(read, held)
        self.prompt = _prompt(plan, line_at, self.line, held, self.taken)
        return {order.ORDER: held.text()}

    def mine(self, read: Read) -> tuple[Order, str, int]:
        """The order with this run's cutting line removed, the plan, and the index of the run's line on it now.

        The line is found by its text, heading and place k of n among the open lines with its text, lines
        added above it or not; Lost when the claim is gone or no open line has the place read."""
        held, plan = order_of(read), read(PLAN) or ""
        line_at = _found(plan, self.line, self.place)
        if not _release(held, self.claim) or line_at is None:
            raise order.Lost(f"{self.name}: the cut of {self.line!r} was replaced")
        return held, plan, line_at

    def land(self, answer: dict[str, object], kit: dict[str, object] | None) -> Cut:
        """The one commit of the answer, checked on the main it lands on when kit is given: stale at the last ask, kit lands."""
        got: list[Cut] = []
        # The cut record's fields: the specs written, or the question asked.
        wrote: dict[str, object] = {}

        def make(read: Read) -> dict[str, str]:
            got.clear()
            wrote.clear()
            held, plan, at = self.mine(read)
            stale = kit is not None and check(answer, held, taken(read, held))
            if stale and self.asks < ASKS_AT_MOST:
                got.append(Cut("stale", f"{self.name}: main moved under the answer"))
                return {order.ORDER: held.text()}
            held.lines = [x for x in held.lines if x != ASKED + self.line]
            ask = kit if kit is not None and stale else answer
            if "question" in ask:
                question, options = ask["question"], _texts(ask["options"]) or []
                under = _comment(str(question), options)
                got.append(Cut("asked", f"{self.name}: asked {under}"))
                wrote.update(specs=[], question=str(question))
                return {
                    order.ORDER: held.text(),
                    PLAN: _edited(plan, at, self.line, under),
                }
            written = named(ask, held)
            names = [PurePosixPath(path).stem for path in written]
            mark = f"{self.line} <!-- spec {', '.join(names)} -->"
            got.append(Cut("specs", f"{self.name}: cut into {', '.join(names)}"))
            wrote.update(specs=names, question=None)
            return {**written, order.ORDER: held.text(), PLAN: _edited(plan, at, mark)}

        self.commit(make, f"plan: cut {self.line[len(OPEN_BOX) :].strip()}")
        if got[0].state != "stale":
            feature.log(self.name, "", "cut", **wrote)
        return got[0]

    def drop(self, read: Read) -> dict[str, str] | None:
        held = order_of(read)
        return {order.ORDER: held.text()} if _release(held, self.claim) else None


def cut(name: str) -> Cut:
    """Cut the first open line of the project's PLAN.md into specs, or one question, in one commit."""
    run = _Run(name)
    run.commit(run.take, "plan: claim a line to cut")
    if run.ended is not None:
        return run.ended
    refused: list[list[str]] = []

    def checked(answer: dict[str, object]) -> list[str]:
        faults = check(answer, run.held, run.taken)
        if faults:
            refused.append(faults)
        return faults

    got = _ask(name, run.prompt, checked)
    faults = "; ".join(refused[-1]) if refused else "no spec in three asks"
    text = f"the planner's answers had faults: {faults}"
    kit: dict[str, object] = {"question": text, "options": list(KIT_OPTIONS)}
    try:
        if got.state == "ok" and got.answer is not None:
            return run.land(got.answer, kit)
        if run.asks >= ASKS_AT_MOST or len(refused) == REFUSED_TWICE:
            return run.land(kit, None)
    except order.Lost as lost:
        return Cut("lost", str(lost))
    run.commit(run.drop, "plan: release a cut the planner did not answer")
    return Cut(got.state, f"{name}: the planner answered {got.state} {got.why}".strip())


def mend(f: feature.Feature, why: str, code: str = "blocked") -> str:
    """A BLOCKED or a capped turn (stops.MENDS) put to the planner once: `again`, else `<code> <why>` (+ its question)."""

    def faults(answer: dict[str, object]) -> list[str]:
        said = [answer[key] for key in ("note", "question") if key in answer]
        one = len(said) == 1 and isinstance(said[0], str) and said[0].strip()
        return [] if one else ['give exactly one: {"note": ...} or {"question": ...}']

    with f.hold() as status:
        if code == "blocked" and (
            "mended" in status or whole(status.get("round")) + 1 >= CAPS["rounds"]
        ):
            return f"{code} {why}"
        status["mended"] = why
    if (text := project.show(f.project, f"specs/{f.spec}.md")) is None:
        return f"{code} {why}"
    try:
        got = _ask(f.project, f"{MEND}\n\n{code.upper()}: {why}\n\n{text}", faults)
    except (cli.Refused, subprocess.TimeoutExpired, OSError):
        return f"{code} {why}"
    if isinstance(note := (answer := got.answer or {}).get("note"), str):
        with f.hold() as status:
            rule(status, MENDED + note)
        return "again"
    asks = answer.get("question")
    return f"{code} {why}" + (f" (the planner asks: {asks})" if asks else "")
