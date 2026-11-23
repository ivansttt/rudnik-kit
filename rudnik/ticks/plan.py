"""Once a tick, the loop cuts the plan and ticks a plan line whose specs all landed (spec 036).

The cut is a child, `rudnik plan <project>`, in its own process group: cutting is a model call of minutes, and a tick
never waits. Its record, the file `cut` in the project's state folder, is written before the child exists, so a loop
that dies in a start leaves a record, never a running cut with none. With no PLAN.md only a split (spec 255) runs.
"""

import json
import subprocess
from pathlib import Path

from rudnik import conf, loop, order, plan, project, split

RECORD = "cut"
CUT_LOG = "cut.log"
DONE_BOX = "- [x] "
MARK_HEAD, MARK_TAIL = "<!-- spec ", "-->"

# Every cut child this process started and has not reaped.
_started: list[subprocess.Popen[bytes]] = []


def tick(name: str) -> None:
    """Reap the cuts that exited; then, with a PLAN.md on main, start a cut when one is due and tick the lines
    whose specs landed. A `ps` that fails starts no cut and raises, after the lines are ticked."""
    _started[:] = [child for child in _started if child.poll() is None]
    text = project.show(name, plan.PLAN)
    if text is None and split.due(name) is None:
        return
    text = text or ""
    try:
        _cut(name, text)
    finally:
        _tick_lines(name, text)


def _cut(name: str, text: str) -> None:
    """Start `rudnik plan <project>` when the plan has a line to cut, a slot is free, two families are here and no
    cut of the project runs: the record read, the plan read again, the start and the record written under one lock."""
    due = plan.first_line(text) is not None or split.due(name) is not None
    if not due or loop.free_slots(name) <= 0:
        return
    if not loop.two_families():
        return
    record = conf.state_dir() / name / RECORD
    record.parent.mkdir(parents=True, exist_ok=True)
    with conf.locked(record):
        listing = loop.ps_listing()
        # read again after the listing: a cut that ended since `tick` read the plan left its mark in origin/main
        fresh = project.show(name, plan.PLAN)
        line = None if fresh is None else plan.first_line(fresh)
        if not _runs(name, record, listing) and (line or split.due(name)):
            _start(name, record)


def _runs(name: str, record: Path, listing: loop.Listing) -> bool:
    """Whether the project's cut runs, by its record: a cut that ended loses its record, nothing signalled; a start
    whose pid was never written and that still runs gains its pid and start time."""
    try:
        text = record.read_bytes()
    except FileNotFoundError:
        return False
    pid, lstart = _named(text)
    if pid is not None:
        state, started, _ = listing.get(pid, (loop.ZOMBIE, "", ""))
        if not state.startswith(loop.ZOMBIE) and started.split() == lstart.split():
            return True
        record.unlink()
        return False
    tail = f" plan {name}"
    found = (
        each
        for each, (state, _, command) in listing.items()
        if command.endswith(tail) and not state.startswith(loop.ZOMBIE)
    )
    cut = next(found, None)
    if cut is None:
        record.unlink()
        return False
    _write(record, cut, listing)
    return True


def _named(text: bytes) -> tuple[int | None, str]:
    """The record's pid and start time; (None, "") for `starting` and for any record that is not a pid and a time,
    bytes that are not UTF-8 among them."""
    try:
        held: object = json.loads(text)  # pyright: ignore[reportAny]
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None, ""
    if not conf.is_table(held):
        return None, ""
    pid, lstart = held.get("pid"), held.get("lstart")
    if isinstance(pid, int) and not isinstance(pid, bool) and isinstance(lstart, str):
        return pid, lstart
    return None, ""


def _start(name: str, record: Path) -> None:
    conf.write_atomic(record, json.dumps({"starting": True}))
    with (record.parent / CUT_LOG).open("ab") as log:
        child = subprocess.Popen(
            ["rudnik", "plan", name],
            cwd=record.parent,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    _started.append(child)
    try:
        listing = loop.ps_listing()
    except loop.Cannot:
        # The record stays `starting`: the next tick finds the child by its command line.
        return
    _write(record, child.pid, listing)


def _write(record: Path, pid: int, listing: loop.Listing) -> None:
    started = listing.get(pid, ("", "", ""))[1]
    conf.write_atomic(record, json.dumps({"pid": pid, "lstart": started}))


def _tick_lines(name: str, text: str) -> None:
    """Every open plan line whose mark names specs that all landed becomes `- [x]`, in one commit."""
    if _ticked(text, project.show(name, order.ORDER)) == text:
        return

    def make(read: plan.Read) -> dict[str, str] | None:
        now = read(plan.PLAN) or ""
        ticked = _ticked(now, read(order.ORDER))
        return None if ticked == now else {plan.PLAN: ticked}

    _ = order.commit(
        project.main(name),
        make,
        "plan: tick the lines whose specs landed",
        project.env(name),
    )


def _ticked(text: str, order_text: str | None) -> str:
    specs = order.Order(order_text or "").specs()
    landed = {each for each, words in specs.items() if words[:1] == ["landed"]}
    return "".join(_tick_one(body, landed) for body in text.splitlines(keepends=True))


def _tick_one(body: str, landed: set[str]) -> str:
    """body with its open box ticked when its mark names specs that all landed; else body as it is."""
    found = plan.MARK.search(body)
    if not body.startswith(plan.OPEN_BOX) or found is None:
        return body
    inner = found.group(0).strip().removeprefix(MARK_HEAD).removesuffix(MARK_TAIL)
    names = {each.strip() for each in inner.split(",") if each.strip()}
    if not names or not names <= landed:
        return body
    return DONE_BOX + body[len(plan.OPEN_BOX) :]
