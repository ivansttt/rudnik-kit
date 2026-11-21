"""A reviewer of another family names defects only (spec 023): a built branch is read once by a model that did
not write it, and only a defect sends it back. An answer fits whole or it is no review: it is never `clean`."""

import subprocess
import tempfile
from pathlib import Path

from rudnik import cli, conf, creds, project, role
from rudnik.feature import Feature

# The planner's JSON narrowers, shared rather than copied: a value from a model answer is narrowed item by item.
from rudnik.plan import _fields, _list, _texts  # pyright: ignore[reportPrivateUsage]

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
Answer one JSON object and nothing else:
{"findings": [{"severity": "BUG|SECURITY|DATA-LOSS|BLOAT|NOTE", "file": "<path>", "line": <number or null>,
"claim": "<the defect>", "scenario": "<the input that goes wrong>"}]}"""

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


def _git(clone: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(clone), *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=project.GIT_TIMEOUT_SECONDS,
    )


def _out(clone: Path, *args: str) -> str:
    done = _git(clone, *args)
    if done.returncode != 0:
        raise cli.Refused(f"git {args[0]} in the review's clone: {done.stderr.strip()}")
    return done.stdout


def _base(f: Feature, clone: Path, head: str, started: str) -> str:
    """Where main and the head part, so the diff is the branch's own work; the start when main cannot be had."""
    main = str(project.main(f.project))
    # A refused or stalled git for main costs the review its main, never the review itself.
    try:
        project.fetch(f.project)
        fetched = _git(
            clone, "fetch", "-q", main, "refs/remotes/origin/main:refs/heads/main"
        )
        if fetched.returncode != 0:
            return started
        parted = _git(clone, "merge-base", "main", head)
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
        if not line:
            got = role.ask(
                "review",
                _prompt(f, clone, head, base, status, notes),
                cwd=clone,
                authors=authors,
                check=check,
                box=creds.box(clone, "read", f.homes, "review"),
                record=lambda attempt: f.log("call", **attempt),
            )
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
