"""The loop: a tick moves each feature this box holds one step and takes a ready spec while a slot is free (spec 026).

A step runs as a child process, `rudnik step <project> <spec>`, that answers one line in work/step.result; the tick
never waits on it. A child is named by its pid and its `ps` start time, so a pid reused after an exit or a reboot is
never signalled.
"""

import importlib
import pkgutil
import shutil
import subprocess

from rudnik import cli, conf, feature, land, order, project, stops, take, ticks
from rudnik.children import (  # Cannot, Listing, ZOMBIE, ps_listing and end are read as loop.<name> too
    ZOMBIE,  # noqa: F401
    Cannot,
    Listing,
    _adopt,  # pyright: ignore[reportPrivateUsage]
    _gating,  # pyright: ignore[reportPrivateUsage]
    _live,  # pyright: ignore[reportPrivateUsage]
    _started,  # pyright: ignore[reportPrivateUsage]
    end,
    ps_listing,
)
from rudnik.feature import Feature, Status

# BOX, WAITS, STOPS, ISO_Z, ISO_Z_SHAPE, wait, stop, lift and end_ending are read as loop.<name> too.
from rudnik.stops import (  # noqa: F401
    BOX,
    ISO_Z,
    ISO_Z_SHAPE,
    STOPS,
    WAITS,
    Seen,
    _end_wait,  # pyright: ignore[reportPrivateUsage]
    _moment,  # pyright: ignore[reportPrivateUsage]
    _stop_finishing,  # pyright: ignore[reportPrivateUsage]
    _unfinished,  # pyright: ignore[reportPrivateUsage]
    _wait_over,  # pyright: ignore[reportPrivateUsage]
    end_ending,
    given,
    lift,
    stop,
    wait,
)

# ONE_FAMILY, free_slots and two_families are read as loop.<name> too.
from rudnik.take import ONE_FAMILY, free_slots, say, two_families  # noqa: F401

RESULT = "step.result"
STEP_LOG = "step.log"
DIED = "failed the step died"
# A child that died with no answer at gated: a judge that died says nothing about the review.
DIED_AT_GATE = "raised the step died"
# (step, the first word of its answer) -> the next step; an answer that leads to building costs a round (spec 027).
NEXT = {
    ("building", "built"): "gated",
    ("building", "again"): "building",
    ("gated", "green"): "landing",
    ("gated", "red"): "building",
    ("gated", "findings"): "building",
    ("landing", "moved"): "gated",
}
# step -> the failures that leave it where it is, each a turn of its stop code, "in a row" (spec 185).
FAILURES = {
    "building": {"failed": "no-commit"},
    "gated": {"failed": "no-review", "raised": "no-verdict"},
    "landing": {"failed": "cannot-check"},
}
# The first word of an answer that stops the feature at once -> its stop code.
STOPPING = {
    "blocked": "blocked",
    "cannot": "cannot-check",
    "cannot-land": "cannot-land",
    "kit": "kit",
    "rounds": "rounds",
    "no-commit": "no-commit",
}
FINISHING_STARTS = 3
# Starts of one step that may end with no pid recorded and no answer before the step is judged died.
PIDLESS_STARTS = 2


def tick(project_name: str) -> None:
    """One tick of a project: its features one step each, then the takes, then every module of rudnik.ticks."""
    _started[:] = [child for child in _started if child.poll() is None]
    try:
        _move(project_name)
    finally:
        _extensions(project_name)


def _move(name: str) -> None:
    project.fetch(name)
    repo = project.main(name)
    current = order.read(repo)
    root = conf.state_dir() / name / "features"
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        if not (folder / "work" / feature.STATUS).is_file():
            shutil.rmtree(folder)
    try:
        listing = ps_listing()
    except Cannot as err:
        say(name, f"no feature is touched: {err}")
        listing = None
    seen = _seen(name)
    gating = listing is not None and _gating(listing)
    for f in feature.features(name) if listing is not None else []:
        try:
            gating = _one(f, current, listing or {}, seen, gating)
        except (Cannot, OSError, cli.Refused) as err:
            if f.folder.exists():
                say(name, f"{f.spec}: {err}")
    take._take(name, current, BOX)  # pyright: ignore[reportPrivateUsage]


def _seen(name: str) -> Seen | None:
    """What the ledger holds, by kind, spec, claim and stop; None when it cannot be read.

    Unread, it is not said: a take or a stop record it may owe waits for a tick that reads it, and a tick that owes
    nothing says nothing (spec 62)."""
    try:
        records = feature.records(name)
    except OSError:
        return None
    return {
        (record["kind"], record["spec"], record.get("claim"), record.get("stopped"))
        for record in records
    }


def _one(
    f: Feature,
    current: order.Order,
    listing: Listing,
    seen: Seen | None,
    gating: bool,
) -> bool:
    """Move f one step; whether a gated child runs on this box now."""
    status = f.status
    claim = status.get("claim")
    held = current.held(f.spec)
    if held is None or held[2] != claim:
        _not_mine(f, status, current.specs().get(f.spec), listing, gating)
        return gating
    if seen is not None and ("take", f.spec, claim, None) not in seen:
        f.log("take", claim=claim)
    if "ending" in status:
        # Before a stop is published, and before any start: a child a stop took is ended first.
        end_ending(f)
    stopped = status.get("stopped")
    if given(f, current.specs()[f.spec], stopped):
        return gating
    if stopped is not None:
        _unfinished(f, held, stopped, seen)
        if held[:2] == (BOX, "stopped"):
            _landed_after_stop(f, status.get("head"), held[2])
        return gating
    live = _live(f, status.get("child"), listing)
    if live is not None:
        _adopt(f, status.get("child"), live, listing)
        return gating
    if "child" in status:
        ended = _ended(f, status, gating)
        if ended is not None:
            return ended
    if not _wait_over(f):
        return gating
    return _start(f, str(f.status.get("step")), gating)


def _landed_after_stop(f: Feature, head: object, claim: str) -> None:
    """A stopped feature whose own head landed on main: its line reads landed; a later tick finishes it (spec 206)."""
    if not (isinstance(head, str) and land._found_again(f, "origin/main", head)):  # pyright: ignore[reportPrivateUsage]
        return
    sha = head[: land.SHORT]

    def landed_line(line: order.Order) -> None:
        # Only this box's stopped line under claim, as main holds it now: another box's line or a retry is Lost.
        if line.held(f.spec) != (BOX, "stopped", claim):
            raise order.Lost(f"{f.spec} is not stopped on {BOX} under {claim}")
        line.land(f.spec, sha, claim, "stopped")

    _ = order.change(
        project.main(f.project),
        landed_line,
        f"{f.spec} landed {sha}, found on main after its stop on {BOX}",
    )


def _ended(f: Feature, status: Status, gating: bool) -> bool | None:
    """Settle f's ended child; whether a gated child runs, when that ended f's tick, else None to start its step."""
    step = str(status.get("step"))
    said = _answer(f)
    starts = _pidless_starts(status.get("child"))
    if said is None and 0 < starts < PIDLESS_STARTS:
        # No pid and no answer: the start may never have run, so it is tried again, not judged.
        return _start(f, step, gating, starts + 1)
    if said is None and starts:
        # A step that keeps dying before its pid is known stops (spec 60-026), under its step's failure code.
        stop(f, FAILURES[step][_known(f, step, "")], DIED)
        return gating
    answer = said or ""
    if answer.split(maxsplit=1)[:1] == ["lost"]:
        end(f, status.get("child"))
        f.remove()
        return gating
    settle(f, answer)
    return gating if f.status.get("stopped") is not None else None


def settle(f: Feature, answer: str) -> None:
    """Move f by its finished child's answer, by the table of spec 027: the next step, a round, or a stop."""
    status = f.status
    step = str(status.get("step"))
    said = answer.strip() or (DIED_AT_GATE if step == "gated" else DIED)
    word, why = [*said.split(maxsplit=1), ""][:2]
    if word == "wait":
        until, code, reason = [*why.split(maxsplit=2), "", ""][:3]
        wait(f, code, reason, _moment(until))
        return
    if word in STOPPING:
        stop(f, STOPPING[word], why)
        return
    _go_on(f, status, _known(f, step, word), said)


def _known(f: Feature, step: str, word: str) -> str:
    """word, when a row of the table names it at step; else the step's failure: no unknown answer reads as a pass."""
    failures = FAILURES.get(step)
    if failures is None:
        raise ValueError(f"{f.spec} is at no step the loop settles: {step!r}")
    if (step, word) in NEXT or word in failures:
        return word
    return "raised" if step == "gated" else "failed"


def _after(f: Feature, step: str, word: str, said: str) -> str:
    """The step a turn that did not fail goes to; the last round's findings land, a spec of their own (land.left)."""
    if word == "findings" and land.left(f, said):
        return "landing"
    return NEXT[(step, word)]


def _go_on(f: Feature, status: Status, word: str, said: str) -> None:
    """The next step, a failure and a move to building each a turn (spec 185), or the stop of a turn at its cap."""
    step = str(status.get("step"))
    failing = FAILURES[step].get(word)
    after = step if failing else _after(f, step, word, said)
    costs = after == "building"
    turned = failing or ("moved" if word == "moved" else None)  # a move, a turn (186)
    for kind in (turned, "rounds" if costs else None):
        if kind and stops.turn(f, kind, said.splitlines()[0]):
            return
        if f.status.get("mend") != status.get("mend"):  # this settle's turn set it
            break
    with f.hold() as moved:
        _ = moved.pop("child", None)
        _ = moved.pop("backoff", None)
        _end_wait(moved)
        counts = None if failing else moved.pop("failures", None)  # `moved` stays (185)
        if conf.is_table(counts) and "moved" in counts:
            moved["failures"] = {"moved": counts["moved"]}
        moved["step"] = after
        if costs:
            # `again <why>` briefs its why; a red, a finding or a failure briefs the whole answer.
            moved["brief"] = (
                [*said.split(maxsplit=1), ""][1] if word == "again" else said
            )


def _not_mine(
    f: Feature, status: Status, line: list[str] | None, listing: Listing, gating: bool
) -> None:
    """A feature whose line lost its claim ends, unless it is a landing whose push went: that one
    is finished. A withdrawn line (spec 238) ends it always."""
    if "ending" in status:
        end_ending(f)
    head = status.get("head")
    if line == ["withdrawn"] or not (
        isinstance(head, str) and _on_main(f.project, head)
    ):
        end(f, status.get("child"))
        f.remove()
        return
    stopped = status.get("stopped")
    if (
        conf.is_table(stopped)
        and stopped.get("claim") == status.get("claim")
        and line == ["landed", head[: land.SHORT]]
    ):
        # A stop under its claim whose line main now reads landed (spec 206): the landing step finishes it.
        with f.hold() as cleared:
            _ = cleared.pop("stopped", None)
            _ = cleared.pop("finishing", None)
        status = f.status
    if status.get("stopped") is not None or _live(f, status.get("child"), listing):
        return
    count = status.get("finishing", 0)
    count = count if isinstance(count, int) else 0
    if count >= FINISHING_STARTS:
        _stop_finishing(f, count)
        return
    with f.hold() as held:
        held["finishing"] = count + 1
        held["step"] = "landing"
    _ = _start(f, "landing", gating)


def _on_main(name: str, head: str) -> bool:
    """Whether origin/main holds a commit with the trailer `Branch-Commit: <head>`."""
    done = project.git(
        name,
        *("log", "--first-parent", "--fixed-strings", f"--grep=Branch-Commit: {head}"),
        *("--format=%(trailers:key=Branch-Commit,valueonly,unfold)", "origin/main"),
    )
    if done.returncode != 0:
        raise cli.Refused(f"git log origin/main in {name}: {done.stderr.strip()}")
    return head in done.stdout.split()


def _answer(f: Feature) -> str | None:
    """The child's answer in work/step.result; None when it left none."""
    try:
        said = (f.work / RESULT).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    return said or None


def _pidless_starts(child: object) -> int:
    """How many starts a child record with no pid counts; 0 for a record that holds a pid."""
    if not conf.is_table(child) or "pid" in child:
        return 0
    starts = child.get("starting")
    # A record with no count was written before counts were: it is a first start.
    return starts if isinstance(starts, int) and not isinstance(starts, bool) else 1


def _start(f: Feature, step: str, gating: bool, starts: int = 1) -> bool:
    """Start step's child for f, in its own process group, unless a gated child runs already or f is stopped; whether
    one runs now. The spawn is inside one hold, so a stop never finds a child it cannot name: the status records
    `{"pid": pid, "starting": starts}`, or `{"starting": starts}` when the spawn raised."""
    if step == "gated" and gating:
        with f.hold() as held:
            held["waiting"] = "for the gate: one gated child runs on a box at a time"
        return gating
    (f.work / RESULT).unlink(missing_ok=True)
    # Written before the spawn: a spawn that raises leaves it, and the next tick counts the start.
    with f.hold() as held:
        if _stopping(held):
            return gating
        held["child"] = {"starting": starts}
        _ = held.pop("waiting", None)
        # The wait ends when its step really starts, so a start the gate refused is still waited.
        _end_wait(held)
    with f.hold() as held:
        # A stop between the two holds took the record: nothing is spawned.
        if _stopping(held):
            return gating
        with (f.work / STEP_LOG).open("ab") as log:
            child = subprocess.Popen(
                ["rudnik", "step", f.project, f.spec],
                cwd=f.folder,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        _started.append(child)
        record = {"pid": child.pid, "starting": starts}
        held["child"] = record
    # A ps that fails here signals nothing: the record names the child by its pid and its command line.
    _adopt(f, record, child.pid, ps_listing())
    return gating or step == "gated"


def _stopping(status: Status) -> bool:
    """Whether a stop stands, or the child a stop by hand took is still to be ended: no child starts then."""
    return status.get("stopped") is not None or "ending" in status


def _extensions(name: str) -> None:
    """Every module of rudnik.ticks runs its tick, then every plug-in's (spec 037); one that raises is one line on stderr."""
    for info in pkgutil.iter_modules(ticks.__path__):
        try:
            importlib.import_module(f"{ticks.__name__}.{info.name}").tick(name)
        except Exception as err:  # noqa: BLE001 - a module's trouble is its own line; the tick goes on
            say(name, f"tick {info.name}: {err}")
    for entry in cli.plugins(cli.PLUGIN_TICKS):
        try:
            entry.load().tick(name)
        except (
            cli.PLUGIN_FAULTS
        ) as err:  # a plug-in's trouble is its own line; the core's ticks already ran
            say(name, f"tick {cli.package(entry)} {entry.name}: {cli.fault(err)}")
