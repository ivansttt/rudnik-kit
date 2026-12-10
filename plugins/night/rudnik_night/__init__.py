"""Show the newest night of each project; the tick takes main's daily check and starts it as a child.

Spec 95.
"""

import json
import re
import shutil
import tempfile
import time
from pathlib import Path

from rudnik import children, cli, conf, gate, order, project, stops

NIGHT = "refs/rudnik/night/"
GREEN = NIGHT + "green"
MAIN = "refs/heads/main"
DEFAULT_BLAME = 8  # landings a red night looks at, newest first
MAIN_AGAIN = {"green": "fixed", "cannot": "main cannot be checked"}
REVERT_BLAME = {"red": "revert stays red", "cannot": "revert cannot be checked"}
NOT_SENT = ("revert conflicts", "landed again")  # _revert's whys
# A core landing in `git log --format=%H %P %s`, a merge whose subject is `Land <spec>`; as a tuple, sha, parents, spec.
LANDING = re.compile(r"(\w+) (\w+) (\w+) Land (\d+-\S+)")
Convicted = tuple[str, str, str, str]  # the second parent is its Branch-Commit
DEFAULT_AT = "03:00"
TAKEN_OVER_SECONDS = 3 * 3600
CHECKED = ("green", "red", "flaky")
VERDICT_TRIES = 3
Records = dict[str, tuple[str, conf.Table]]
LOG = "night.log"
LISTED = "%(refname) %(objectname) %(contents:subject)"
RUN_WORDS = 4  # run <project> <date> <record sha>
Judged = dict[str, str]  # the gate's line on each sha of main checked tonight


def now() -> float:
    """The one clock the plug-in reads: epoch seconds; the box's local date and time of day are time.localtime of it."""
    return time.time()


def tick(name: str) -> None:
    """Take today's night when it is due and no box has it, and start the child that checks main; never wait for it."""
    project.fetch(name)
    started = now()
    local = time.localtime(started)  # the box's local date and time of day
    if time.strftime("%H:%M", local) < _at(name):
        return
    day = time.strftime("%Y-%m-%d", local)
    records = _records(name)
    main = project.out(project.main(name), "rev-parse", "origin/main")
    if not _due(records, day, main, started):
        return
    record: dict[str, object] = {
        "box": stops.BOX,
        "main": main,
        "started": int(started),
    }
    taken = _record_commit(name, record)
    old = records.get(day, ("", {}))[0]
    if not _push(name, [(NIGHT + day, old, taken)]):
        return
    # A lease guards one date's ref, and boxes in other zones date their nights otherwise: a take that finds any other
    # night running once pushed is given back. Of two takes, the later push always sees the earlier one.
    if _running(_records(name), started, day):
        _ = _push(name, [(NIGHT + day, taken, old)])
        return
    start(["rudnik", "night", "run", name, day, taken])


def start(argv: list[str]) -> None:
    """The child argv in its own session, stdin closed, its output appended to the project's night.log, in its night
    folder; never waited for: a child that dies leaves its record running, and the three-hour takeover runs it again."""
    folder = conf.state_dir() / argv[3] / "night"
    folder.mkdir(parents=True, exist_ok=True)
    _ = children.start(argv, folder, folder / LOG)


def run(name: str, date: str, taken: str) -> None:
    """The child: check the main of the record taken (its sha), then push the verdict leased on that sha."""
    held, record = _records(name).get(date, ("", {}))
    started, main = record.get("started"), record.get("main")
    if held != taken or not isinstance(main, str):
        return  # taken over: its verdict push would be refused, so it is not checked
    if isinstance(started, int | float):
        record.update(_run(name, main))
        if record["verdict"] != "red" or not _blame(name, date, taken, record):
            _push_verdict(name, NIGHT + date, taken, record)


def _blame(name: str, date: str, taken: str, record: conf.Table) -> bool:
    """Convict the landing that made main red and send it back in one push with the verdict; False: the record goes alone."""
    ref, on = NIGHT + date, str(record["main"])
    green = _remote(name, GREEN)
    judged = {on: str(record["line"])}  # spec 95's runs on the red main are its verdict
    convicted = _convict(name, green, on, judged) if green else None
    record["blame"] = "none" if green else "no green night"
    if convicted is None:
        return False
    for _ in range(VERDICT_TRIES):
        on, record["blame"], reverted = _attempt(name, date, convicted, on, judged)
        if not reverted:
            return False
        record["seconds"] = round(now() - _started_at(record))
        sent = _record_commit(name, record | {"reverted": reverted})
        moves = [(ref, taken, sent), (MAIN, on, reverted)]
        if _push(name, moves) or _remote(name, ref) != taken:
            return True
    record["blame"] = "main kept moving"
    return False


def _judged(name: str, sha: str, judged: Judged) -> str:
    """The gate's line on sha of main, checked at most once a night."""
    if sha not in judged:
        folder = conf.state_dir() / name / "night"
        judged[sha] = gate.check(name, project.main(name), sha, sha, folder)
    return judged[sha]


def _candidates(name: str, green: str, red: str) -> list[Convicted]:
    """The core's landings on the first-parent line from green (not included) to red, newest first, `[night] blame` of them."""
    limit = _night(name).get("blame", DEFAULT_BLAME)
    if not isinstance(limit, int) or limit < 1:
        raise cli.Refused(f"{name}: [night] blame = {limit!r} is not a count")
    listed = project.out(
        project.main(name),
        "log",
        "--first-parent",
        "--format=%H %P %s",
        f"{green}..{red}",
    )
    found = [LANDING.fullmatch(line) for line in listed.splitlines()]
    return [(m[1], m[2], m[3], m[4]) for m in found if m][:limit]


def _convict(name: str, green: str, red: str, judged: Judged) -> Convicted | None:
    """The newest landing red on its tree and green on its first parent; None at a `cannot` or with no such landing."""
    for sha, parent, head, spec in _candidates(name, green, red):
        word = _word(_judged(name, sha, judged))
        if word == "cannot":
            return None
        before = "green" if parent == green else _word(_judged(name, parent, judged))
        if word == "red" and before == "green":
            return sha, parent, head, spec
        if before == "cannot":
            return None
    return None


def _attempt(
    name: str, date: str, convicted: Convicted, red: str, judged: Judged
) -> tuple[str, str, str]:
    """Main again, then the revert made on it: (that main, the blame, the verified revert or '' when none)."""
    head = _remote(name, MAIN)
    if head != red:
        project.fetch(name)
        word = _word(_judged(name, head, judged))
        if word != "red":
            return head, MAIN_AGAIN[word], ""
    folder = conf.state_dir() / name / "night"
    folder.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="revert-", dir=folder))
    try:
        reverted = _revert(name, date, convicted, head, judged[convicted[0]], scratch)
        if reverted in NOT_SENT:
            return head, reverted, ""
        word = _word(gate.check(name, scratch, reverted, reverted, folder))
        if word != "green":
            return head, REVERT_BLAME[word], ""
        with conf.locked(project.main(name)):
            _ = project.out(
                project.main(name),
                "fetch",
                "-q",
                str(scratch),
                "HEAD",
                env=project.env(name),
            )
        return head, convicted[0], reverted
    finally:
        shutil.rmtree(scratch)


def _revert(
    name: str, date: str, convicted: Convicted, on: str, line: str, scratch: Path
) -> str:
    """In a scratch clone of on, the one commit that reverts the landing and sends its spec back; else why not."""
    landing, parent, head, spec = convicted
    at = ("-C", str(scratch))  # after the main clone's -C: git in the scratch clone
    _ = project.out(
        project.main(name),
        "clone",
        "-q",
        "--shared",
        "--no-checkout",
        ".",
        str(scratch),
    )
    _ = project.out(scratch, "checkout", "-q", "--detach", on)
    undo = ("revert", "-m", "1", "--no-edit", "--no-commit", landing)
    if project.git(name, *at, *undo).returncode != 0:
        return "revert conflicts"
    # The order as it is on that main: no such file holds no line landed by the landing.
    lines = order.Order(project.git(name, "show", f"{on}:{order.ORDER}").stdout)
    try:
        lines.reopen(spec, head[:12])
    except order.Lost:
        return "landed again"
    _ = (scratch / order.ORDER).write_text(lines.text(), encoding="utf-8")
    path = scratch / "specs" / f"{spec}.md"
    text = path.read_text(encoding="utf-8").rstrip() if path.exists() else ""
    evidence = f"Land {spec} ({landing[:12]}) is red: {line}\nIts first parent {parent[:12]} is green."
    sent = f"{text}\n\n## Sent back by the night of {date}\n\n{evidence}\n"
    _ = path.write_text(sent, encoding="utf-8")
    _ = project.out(scratch, "add", "-A")
    message = ("-m", f"Night {date}: send back {spec}", "-m", evidence)
    _ = project.out(scratch, "commit", "-q", *message, env=project.IDENTITY)
    return project.out(scratch, "rev-parse", "HEAD")


def _due(records: Records, day: str, main: str, started: float) -> bool:
    """Whether today's night is due: not finished today, main not checked yet, no night running."""
    held = records.get(day)
    if held is not None and held[1].get("verdict") not in (None, "cannot"):
        return False
    checked = [
        record for record in _by_start(records) if record.get("verdict") in CHECKED
    ]
    if checked and checked[-1].get("main") == main:
        return False
    return not _running(records, started)


def _started_at(record: conf.Table) -> float:
    """The record's `started`, 0 when it has none."""
    at = record.get("started")
    return float(at) if isinstance(at, int | float) else 0.0


def _by_start(records: Records) -> list[conf.Table]:
    """The records oldest first by `started`: a ref's date is the local date of the box that took it, so boxes in
    other zones date the same moment otherwise, and only `started` orders their nights."""
    return sorted((record for _, record in records.values()), key=_started_at)


def _running(records: Records, started: float, but: str = "") -> bool:
    """Whether any record but the one of date `but` runs: no verdict, started under three hours before, whatever the
    date in its ref (one night runs at a time on the project)."""
    for day, (_, record) in records.items():
        if (
            day != but
            and record.get("verdict") is None
            and started - _started_at(record) < TAKEN_OVER_SECONDS
        ):
            return True
    return False


def _night(name: str) -> conf.Table:
    """`[night]` of the project's settings at origin/main, empty when it has none."""
    night = project.settings(name).get("night", {})
    return night if conf.is_table(night) else {}


def _at(name: str) -> str:
    """`[night] at` of the project's settings at origin/main, as HH:MM."""
    at = _night(name).get("at", DEFAULT_AT)
    try:
        return time.strftime("%H:%M", time.strptime(str(at), "%H:%M"))
    except ValueError as err:
        raise cli.Refused(f'{name}: [night] at = "{at}" is not "HH:MM"') from err


def _run(name: str, main: str) -> dict[str, str]:
    """The check on main: green, red run once more (green then is flaky), cannot."""
    folder = conf.state_dir() / name / "night"  # made by start: the child runs in it
    line = gate.check(name, project.main(name), main, main, folder)
    if _word(line) == "red":
        again = gate.check(name, project.main(name), main, main, folder)
        if _word(again) == "green":
            return {"verdict": "flaky", "line": line}
        line = again
    return {"verdict": _word(line), "line": line}


def _word(line: str) -> str:
    """The verdict a gate line names: its first word when green or red, else cannot."""
    word = line.split(" ", 1)[0]
    return word if word in ("green", "red") else "cannot"


def _push_verdict(name: str, ref: str, taken: str, record: dict[str, object]) -> None:
    """One atomic push of the record leased on taken, and of the green ref when green; retried while the record holds taken."""
    record["seconds"] = round(now() - _started_at(record))
    done = _record_commit(name, record)
    for _ in range(VERDICT_TRIES):
        moves = [(ref, taken, done)]
        if record["verdict"] == "green":
            moves.append((GREEN, _remote(name, GREEN), str(record["main"])))
        if _push(name, moves) or _remote(name, ref) != taken:
            return


def _push(name: str, moves: list[tuple[str, str, str]]) -> bool:
    """Push each (ref, expected, new) leased on expected ('' when the ref must not exist), all or none."""
    leases = [f"--force-with-lease={ref}:{expected}" for ref, expected, _ in moves]
    specs = [f"{new}:{ref}" for ref, _, new in moves]
    done = project.git(name, "push", "-q", "--atomic", *leases, "origin", *specs)
    return done.returncode == 0


def _remote(name: str, ref: str) -> str:
    """The ref's value on the remote now, '' when it does not exist."""
    for line in project.out(
        project.main(name), "ls-remote", "origin", ref, env=project.env(name)
    ).splitlines():
        sha, _, named = line.partition("\t")
        if named == ref:
            return sha
    return ""


def _record_commit(name: str, record: dict[str, object]) -> str:
    tree = project.out(
        project.main(name), "hash-object", "-w", "-t", "tree", "/dev/null"
    )
    return project.out(
        project.main(name),
        "commit-tree",
        tree,
        "-m",
        json.dumps(record),
        env=project.IDENTITY,
    )


def _records(name: str) -> Records:
    """Every day's record on the remote, by date: its commit and its message's object."""
    with conf.locked(project.main(name)):
        _ = project.out(
            project.main(name),
            "fetch",
            "-q",
            "--prune",
            "origin",
            f"+{NIGHT}*:{NIGHT}*",
            env=project.env(name),
        )
    listed = project.out(
        project.main(name), "for-each-ref", f"--format={LISTED}", NIGHT
    )
    found: Records = {}
    for line in listed.splitlines():
        # partition, not split: an empty subject (the green ref on a commit of main) loses its separator to strip.
        ref, _, rest = line.partition(" ")
        sha, _, message = rest.partition(" ")
        try:
            loaded: object = json.loads(message)  # pyright: ignore[reportAny]
        except json.JSONDecodeError:
            continue  # the green ref names a commit of main, not a record
        if ref != GREEN and conf.is_table(loaded):
            found[ref.removeprefix(NIGHT)] = (sha, loaded)
    return found


def main(args: list[str]) -> int:
    """`rudnik night`: the newest record of each project, `<project> <date> <verdict or running> <main 12>`."""
    if args[:1] == ["run"] and len(args) == RUN_WORDS:
        run(*args[1:])
        return 0
    if args:
        raise cli.Refused("night takes no words; `night run ...` is the tick's child")
    for name in project.projects():
        records = _records(name)
        if records:
            day, (_, record) = max(
                records.items(), key=lambda item: (_started_at(item[1][1]), item[0])
            )
            said = record.get("verdict") or "running"
            print(name, day, said, str(record.get("main"))[:12])
    return 0
