"""A reviewer of another family names defects only (spec 023): a built branch is read once by a model that did
not write it, and only a defect sends it back. An answer fits whole or it is no review: it is never `clean`."""

import json
import subprocess
import tempfile
from dataclasses import replace
from functools import partial
from pathlib import Path

from rudnik import cli, conf, creds, local, project, role, route, seats
from rudnik.feature import Feature

# The planner's JSON narrowers, shared rather than copied: a value from a model answer is narrowed item by item.
from rudnik.plan import _fields, _list, _texts  # pyright: ignore[reportPrivateUsage]
from rudnik.stops import rule

BLOCKS = ("BUG", "SECURITY", "DATA-LOSS", "BLOAT")
SEVERITIES = (*BLOCKS, "NOTE")
KEYS = ("severity", "file", "line", "claim", "scenario")
REVIEW_FILE = "review.md"
NOT_BLOCKING = "not blocking:"
NOTES_HEAD = "Notes from the plug-in judges (not defects by themselves):"
NOT_TWO_LISTS = "it returned no two lists of strings"
CONTRACT = """Review the diff below against the spec above it. Report only defects:
- BUG: wrong behaviour or a crash on an input the code allows;
- SECURITY: a path someone else's input can exploit;
- DATA-LOSS: data the change can destroy or lose;
- BLOAT: a new dependency, a copy of what the repository already has, or dead code.
Each finding names the input that goes wrong. Never report style, naming or a missing test. A `**you:**` box is
the owner's to judge and no finding. What does not block is a NOTE.
"""
ANSWER = """Answer one JSON object and nothing else:
{"findings": [{"severity": "BUG|SECURITY|DATA-LOSS|BLOAT|NOTE", "file": "<path>", "line": <number or null>,
"claim": "<the defect>", "scenario": "<the input that goes wrong>"}]}"""
CONTRACT += ANSWER  # pyright: ignore[reportConstantRedefinition]  # the prompt stays byte for byte (spec 264)
CONFIRM = """A reviewer of another family reported the findings below. Check each against the diff: answer with each one
that holds, as it is or corrected, and leave out each that does not.
Report nothing new. When none holds, answer {"findings": []}."""
JUDGE = """The project's check stayed red on this branch when its red units ran again, and main does not fail them. Read
the output below and the repository. Answer {"verdict": "feature", "why": "<one line>"} when the branch broke them, or
{"verdict": "kit", "why": "<one line>"} when what runs the check broke them (the sandbox, the runner, a missing tool)."""
READ = """Read the spec below against this repository before anyone builds it. Report as a BUG each hole its builder
would fall into: a path, name or command the spec says exists that the repository lacks; two statements that
contradict; an acceptance box no test or command can check; a case the code must decide that the spec leaves open.
Style and wording are no findings; what does not block is a NOTE."""
READ_RULING = "A reader of another family found holes in the spec before the build; settle each within the spec, or write BLOCKED when only the user can: "

Finding = dict[str, object]
Record = dict[str, object]


def _text_faults(n: int, finding: Finding) -> list[str]:
    faults = [
        f"finding {n}: {key} is not a string that is not empty"
        for key in ("claim", "file")
        if key in finding and not (isinstance(finding[key], str) and finding[key])
    ]
    line = finding.get("line")
    if isinstance(line, bool) or not isinstance(line, int | None):
        faults.append(f"finding {n}: line {line!r} is not a whole number or null")
    if "scenario" in finding:
        scenario = finding["scenario"]
        if not isinstance(scenario, str):
            faults.append(f"finding {n}: scenario is not a string")
        elif not scenario and finding.get("severity") in BLOCKS:
            faults.append(f"finding {n}: scenario is empty on a blocking finding")
    return faults


def _finding_faults(n: int, finding: object) -> list[str]:
    fields = _fields(finding)
    if fields is None:
        return [f"finding {n} is not an object"]
    faults: list[str] = []
    missing = [key for key in KEYS if key not in fields]
    if missing:
        faults.append(f"finding {n} lacks the keys {', '.join(missing)}")
    faults += [
        f"finding {n} has the key {key!r}, which is none of {', '.join(KEYS)}"
        for key in fields
        if key not in KEYS
    ]
    if "severity" in fields and fields["severity"] not in SEVERITIES:
        faults.append(
            f"finding {n}: severity {fields['severity']!r} is not one of {', '.join(SEVERITIES)}"
        )
    return faults + _text_faults(n, fields)


def check(answer: object) -> list[str]:
    """Every fault of a review answer, one line each; [] when it fits whole."""
    fields = _fields(answer)
    if fields is None:
        return [
            f"the answer is not a JSON object with the one key 'findings': {answer!r}"
        ]
    faults = [
        f"the answer has the key {key!r}; its only key is 'findings'"
        for key in fields
        if key != "findings"
    ]
    findings = _list(fields.get("findings"))
    if findings is None:
        return [*faults, "the answer's 'findings' is missing or is not a list"]
    for n, finding in enumerate(findings, 1):
        faults += _finding_faults(n, finding)
    return faults


def _out(clone: Path, *args: str) -> str:
    done = project.run(clone, *args)
    if done.returncode != 0:
        raise cli.Refused(f"git {args[0]} in the review's clone: {done.stderr.strip()}")
    return done.stdout


def _base(f: Feature, clone: Path, head: str, started: str) -> str:
    """Where main and the head part, so the diff is the branch's own work; the start when main cannot be had."""
    main = str(project.main(f.project))
    # A refused or stalled git for main costs the review its main, never the review itself.
    try:
        project.fetch(f.project)
        fetched = project.run(
            clone, "fetch", "-q", main, "refs/remotes/origin/main:refs/heads/main"
        )
        if fetched.returncode != 0:
            return started
        parted = project.run(clone, "merge-base", "main", head)
    except (cli.Refused, subprocess.TimeoutExpired):
        return started
    return (
        parted.stdout.strip()
        if parted.returncode == 0 and parted.stdout.strip()
        else started
    )


def _spec_text(f: Feature, clone: Path, head: str) -> str:
    path = f"specs/{f.spec}.md"
    text = project.show(f.project, path)
    return text if text is not None else _out(clone, "show", f"{head}:{path}")


def _prompt(
    f: Feature, clone: Path, head: str, base: str, status: Record, notes: list[str]
) -> str:
    said = [str(ruling) for ruling in _list(status.get("rulings")) or []]
    told = "\n".join(f"- {ruling}" for ruling in said) if said else "- none"
    diff = _out(clone, "diff", base, head)
    judged = "\n- ".join([f"\n\n{NOTES_HEAD}", *notes]) + "\n" if notes else ""
    return f"The user's rulings:\n{told}\n\n{CONTRACT}\n\nThe spec:\n{_spec_text(f, clone, head)}\n\nThe diff:\n{diff}{judged}"


def _one_line(text: object) -> str:
    """Text a model wrote, its lines joined by "; ", so it can break no line of the answer it sits in."""
    return "; ".join(part.strip() for part in str(text).splitlines() if part.strip())


def _brief(finding: Finding) -> str:
    """One line a finding: `<file>:<line> <SEVERITY> <claim> (<scenario>)`."""
    file, line = _one_line(finding["file"]), finding["line"]
    where = f"{file}:{line}" if line is not None else file
    scenario = _one_line(finding["scenario"])
    told = f" ({scenario})" if scenario else ""
    return f"{where} {finding['severity']} {_one_line(finding['claim'])}{told}"


def _findings(answer: dict[str, object]) -> tuple[list[str], list[str]]:
    """The briefs of a checked answer: the blocking ones and the notes."""
    # check() passed, so every finding is an object with the five keys.
    fields = [_fields(item) for item in _list(answer["findings"]) or []]
    findings = [finding for finding in fields if finding is not None]
    blocking = [_brief(item) for item in findings if item["severity"] in BLOCKS]
    notes = [_brief(item) for item in findings if item["severity"] not in BLOCKS]
    return blocking, notes


def _two_lists(said: object) -> tuple[list[str], list[str]]:
    """A judge's answer as its blocking lines and notes, each one line; TypeError when it is not two lists of strings."""
    pair = said if isinstance(said, tuple | list) else ()
    match [_texts(part) for part in pair]:
        case [list() as blocking, list() as notes]:
            return [_one_line(x) for x in blocking], [_one_line(x) for x in notes]
        case _:
            raise TypeError(NOT_TWO_LISTS)


def _judge(f: Feature, tree: Path, base: str, head: str) -> tuple[str, int, list[str]]:
    """The plug-in judges' line (empty when none blocks), its count of blocking lines and the notes for the model."""
    blocking: list[str] = []
    notes: list[str] = []
    for entry in cli.plugins(cli.PLUGIN_JUDGES):
        try:
            said = _two_lists(entry.load().judge(f.project, f.spec, tree, base, head))
        except cli.PLUGIN_FAULTS as err:
            who = f"{cli.package(entry)} {entry.name}"
            return f"failed judge {who}: {_one_line(cli.fault(err))}", 0, []
        blocking, notes = blocking + said[0], notes + said[1]
    return (_listed(blocking, notes) if blocking else ""), len(blocking), notes


def _listed(blocking: list[str], notes: list[str]) -> str:
    under = [NOT_BLOCKING, *notes] if notes else []
    return "\n".join(["findings", *blocking, *under])


def _judged(got: role.Result, head: str) -> tuple[str, Record | None, int]:
    """The role's end as one of four answers, its record (only clean has one) and its count of blocking findings."""
    if got.state == "wait":
        until = "-" if got.until is None else str(int(got.until))
        return f"wait {until} {_one_line(got.code)} {_one_line(got.why)}", None, 0
    if got.state != "ok" or got.answer is None:
        return f"failed {got.state}: {_one_line(got.why or got.said)}", None, 0
    blocking, notes = _findings(got.answer)
    if not blocking:
        return "clean", {"head": head, "model": got.model, "family": got.family}, 0
    return _listed(blocking, notes), None, len(blocking)


def run(f: Feature) -> tuple[str, Record | None]:
    """Review the feature's head once by a family that never wrote it; the line and, for `clean`, its record."""
    status = f.status
    head = str(status["head"])
    authors = tuple(str(author) for author in _list(status.get("authors")) or [])
    done = _fields(status.get("reviewed"))
    if (
        done is not None
        and done.get("head") == head
        and done.get("family") not in authors
    ):
        return "clean", done
    with tempfile.TemporaryDirectory(prefix="review-", dir=f.folder) as scratch:
        clone = Path(scratch) / "tree"
        _ = _out(Path(scratch), "clone", "-q", "--no-checkout", str(f.repo), str(clone))
        _ = _out(clone, "checkout", "-q", "--detach", head)
        base = _base(f, clone, head, str(status["base"]))
        line, count, notes = _judge(f, clone, base, head)
        # A plug-in judge that refused the branch, or could not judge it, spends no model on it.
        got: role.Result | None = None
        prompt = _prompt(f, clone, head, base, status, notes)
        ask = partial(
            role.ask,
            "review",
            cwd=clone,
            check=check,
            box=creds.box(clone, "read", f.homes, "review"),
            record=lambda attempt: f.log("call", **attempt),
            only=project.families(f.project),
        )
        if not line:
            got = ask(prompt, authors=authors)
        if got and _judged(got, head)[2]:
            said = f"{prompt}\n\n{CONFIRM}\n{json.dumps(got.answer)}"
            if got.family == local.NAME:
                got = _verified(got, said)
            elif opted("confirm"):
                again = ask(said, authors=(*authors, got.family))
                got = again if again.state == "ok" else got
    line, record, count = _judged(got, head) if got else (line, None, count)
    conf.write_atomic(f.work / REVIEW_FILE, f"{line}\n")
    f.log(
        "review",
        verdict=line.split(maxsplit=1)[0],
        blocking=count,
        head=head,
        line=line,
        # No seat answered: the seat's fields are null.
        seat=(got and got.seat) or None,
        model=(got and got.model) or None,
        family=(got and got.family) or None,
    )
    return line, record


def _verified(got: role.Result, said: str) -> role.Result:
    """A local seat's blocking findings block only as its verifier confirms them (spec 334): the answer of [seats.local]
    verifier's model (else the seat's own) to said is the review, read as role.scan reads any answer (a key named twice
    is no answer); one that does not fit whole fails it, so none blocks."""
    row = seats.table().get(local.NAME)
    row = row if conf.is_table(row) else {}
    model = str(row.get("verifier") or got.model)
    _, out, err = local.ask(row, model, said, role.REVIEW_SECONDS)
    found, fault = role.scan(out.decode(errors="replace"))
    if len(found) == 1 and not check(found[0]):
        return replace(got, answer=found[0])
    why = err.decode(errors="replace") or fault or "no answer that fits whole"
    return replace(got, state="unconfirmed", why=f"the verifier {model}: {why}")


def read(f: Feature, only: frozenset[str] | None = None) -> None:
    """Once a feature, unless config.toml's [review] spec is false: a family other than the builder's reads the spec before
    the first build, and its holes become the builder's ruling (spec 264). An outage or a bad answer reads no hole."""
    if "read" in f.status or not opted("spec", True):
        return
    builders = route.choices("build", role.seats_here(only=only), route.load_ranks())
    text = project.show(f.project, f"specs/{f.spec}.md") or ""
    got = role.ask(
        "review",
        f"{READ}\n{ANSWER}\n\nThe spec:\n{text}",
        cwd=f.tree,
        authors=tuple(choice.family for choice in builders[:1]),
        check=check,
        box=creds.box(f.tree, "read", f.homes, "review"),
        record=lambda attempt: f.log("call", **attempt),
        only=only,
    )
    holes = _findings(got.answer)[0] if got.state == "ok" and got.answer else []
    with f.hold() as status:
        status["read"] = got.family or got.state
        rule(status, READ_RULING + "; ".join(holes) if holes else "")


def opted(key: str, unset: bool = False) -> bool:
    """Whether config.toml's [review] table sets key to true (or leaves it out, and unset is true)."""
    table = conf.load().get("review")
    return (table.get(key, unset) if conf.is_table(table) else unset) is True


def heard(f: Feature, red: str, units: list[str]) -> str:
    """A red the reruns left standing (spec 201) read by a family that did not write it, when [review] red is true (spec
    274): `kit <why>` on its kit verdict, else the red with its why under it; the red as it is when no judge answers."""
    if not opted("red"):
        return red
    text = project.show(f.project, f"specs/{f.spec}.md") or ""
    got = role.ask(
        "review",
        f"{JUDGE}\n\nThe red units: {' '.join(units)}\n\n{red}\n\nThe spec:\n{text}",
        cwd=f.tree,
        authors=tuple(str(author) for author in _list(f.status.get("authors")) or []),
        check=_verdict,
        box=creds.box(f.tree, "read", f.homes, "review"),
        record=lambda attempt: f.log("call", **attempt),
        only=project.families(f.project),
    )
    said = (got.answer or {}) if got.state == "ok" else {}
    why = _one_line(said.get("why", ""))
    if said.get("verdict") == "kit" and why:
        return f"kit a judge of another family read the red as the kit's: {why}"
    return f"{red}\nA judge of another family: {why}" if why else red


def _verdict(answer: object) -> list[str]:
    fields = _fields(answer) or {}
    if set(fields) == {"verdict", "why"} and fields["verdict"] in ("feature", "kit"):
        why = fields["why"]
        return [] if isinstance(why, str) and _one_line(why) else ["why is empty"]
    return [
        'answer {"verdict": "feature" or "kit", "why": "<one line>"} and nothing else'
    ]
