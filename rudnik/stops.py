"""How a feature waits and stops (specs 027, 62, 63, 65), out of loop.py (spec 128)."""

import re
import shutil
import socket
import subprocess
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from rudnik import cli, conf, faults, feature, order, project, role, route
from rudnik.children import end
from rudnik.feature import Feature, Status
from rudnik.ledger import CAPS, STOPS, WAIT_HOURS, WAITS
from rudnik.take import say

BOX = socket.gethostname().split(".")[0]
FIRST_BACKOFF_SECONDS = 30.0
LAST_BACKOFF_SECONDS = 600.0
# A capped turn of these goes to the planner once first, as a builder's BLOCKED does (spec 229), when a seat can plan.
MENDS = ("rounds", "no-commit")
# A stop at gated of these says nothing of the branch (a kill, a judge that failed or gave no verdict, a wait past its
# clock, main moving): a retry gates the same head again rather than asking a build round for a commit (spec 368).
REGATE = ("kit", "no-review", "no-verdict", "waited", "moved")
ISO_Z = "%Y-%m-%dT%H:%M:%SZ"
# strptime takes unpadded fields too; the producers write only this shape.
ISO_Z_SHAPE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", re.ASCII)

# (kind, spec, claim, stopped) of each ledger record: a take or a stop is found by it.
Seen = set[tuple[object, object, object, object]]


def wait(f: Feature, code: str, why: str, until: float | None = None) -> None:
    """f waits at its step until `until`, or for the backoff; a new code is one `wait` record, one past its clock a stop."""
    if code not in WAITS:
        raise ValueError(f"no wait code {code!r}: one of {', '.join(WAITS)}")
    now = time.time()
    with f.hold() as status:
        new = status.get("wait_code") != code
        held = status.get("wait")
        if conf.is_table(held) and held.get("code") != code:
            end_wait(status)
            held = None
        since = held.get("since") if conf.is_table(held) else None
        if until is None:
            until = now + _backoff(status.get("backoff"))
            status["backoff"] = until - now
        since = since if isinstance(since, (int, float)) else now
        past = sums.get(code) if conf.is_table(sums := status.get("waited")) else None
        past = past if isinstance(past, (int, float)) else 0
        over = past + until - since > timedelta(hours=WAIT_HOURS[code]).total_seconds()
        if not over:
            status["wait"] = {"code": code, "why": why, "until": until, "since": since}
            status["wait_code"] = code
        _ = status.pop("child", None)
    if over:
        stop(f, "waited", f"{code}: {why}")
    elif new:
        f.log("wait", code=code, why=why, until=until)


def _backoff(last: object) -> float:
    """The length of the next wait with no time: 30 s first, then double the last, up to ten minutes."""
    if not isinstance(last, (int, float)) or isinstance(last, bool):
        return FIRST_BACKOFF_SECONDS
    return min(2 * last, LAST_BACKOFF_SECONDS)


def moment(until: str) -> float | None:
    """`until` as Unix seconds, from whole seconds or UTC ISO Z; None for `-` and for anything else."""
    if until.isascii() and until.isdigit():
        return float(until)
    if ISO_Z_SHAPE.fullmatch(until) is None:
        return None
    try:
        return datetime.strptime(until, ISO_Z).replace(tzinfo=UTC).timestamp()
    except ValueError:
        return None


def turn(f: Feature, kind: str, why: str) -> bool:
    """Count one turn of kind, the only place one goes up (a spec changed on main clears them first); whether f stopped."""
    read = _spec_blob(f)
    with f.hold() as status:
        if read and status.setdefault("spec_blob", read) != read:
            status.update(spec_blob=read, round=0, failures={}, waited={}, wait=None)
        counts = dict(held) if conf.is_table(held := status.get("failures")) else {}
        count = 1 + whole(status.get("round") if kind == "rounds" else counts.get(kind))
        capped = count >= CAPS[kind]
        mend = capped and kind in MENDS and "mended" not in status and _planned()
        if mend:  # the next build round asks the planner first (plan.mend)
            status.update(mended=why, mend=f"{kind} {why}")
        elif not capped and kind == "rounds":
            status["round"] = count
        elif not capped:
            status["failures"] = {**counts, kind: count}
    if capped and not mend:
        stop(f, kind, why)
    return capped and not mend


def _spec_blob(f: Feature) -> str | None:
    """The blob of f's spec on origin/main; a read that fails or times out holds nothing and clears nothing."""
    try:
        blob = project.git(f.project, "rev-parse", f"origin/main:specs/{f.spec}.md")
    except (OSError, subprocess.TimeoutExpired):
        return None
    return blob.stdout if blob.returncode == 0 else None


def _planned() -> bool:
    """Whether a seat on this box can fill the plan role; `[roles] plan = []` turns the mend off."""
    seats, ranks = role.seats_here(versions=False), route.load_ranks()
    return bool(route.choices("plan", seats, ranks))


def wait_over(f: Feature) -> bool:
    """Whether f may start its step: no wait, or one whose time has come. It is counted when the step starts."""
    held = f.status.get("wait")
    until = held.get("until") if conf.is_table(held) else None
    return not (isinstance(until, (int, float)) and until > time.time())


def end_wait(status: Status) -> None:
    """Add the seconds since the wait began to `waited[<code>]`: the wait is over."""
    held = status.pop("wait", None)
    if not conf.is_table(held):
        return
    since = held.get("since")
    if not isinstance(since, (int, float)):
        return
    waited = status.get("waited")
    sums = dict(waited) if conf.is_table(waited) else {}
    code = str(held.get("code"))
    before = sums.get(code)
    before = before if isinstance(before, (int, float)) else 0
    sums[code] = before + max(time.time() - since, 0.0)
    status["waited"] = sums


def stop_finishing(f: Feature, count: int) -> None:
    """A landing on main left with no record: step 1 of a stop alone, with no claim and the order untouched (spec 62).
    Its record is tried once; a ledger that will not take it is one line, and no record is owed."""
    with f.hold() as status:
        stopped: Status = {
            "code": "cannot-check",
            "why": f"{count} landings ended and left the landed record unwritten; the order already says landed",
            "round": whole(status.get("round")),
            "claim": None,
            "at": time.time(),
        }
        status["stopped"] = stopped
        _ = status.pop("child", None)
    try:
        _log_stop(f, stopped)
    except OSError as err:
        say(f.project, f"{f.spec}: its stop stands with no record: {err}")


def _caches(f: Feature) -> None:
    """f's npm download caches go (the deps folders keep them across setups, spec 012); the next setup fetches anew."""
    for job in ("build", "gate"):
        shutil.rmtree(f.deps / job / "npm-cache", ignore_errors=True)


# A stop whose why names a fault the box knows a fix for: (its words, the fix, its name). The fix is made at once, once
# a claim, and the step runs again instead of the stop; a second stop of the same fault stops (the kit's KNOWN).
KNOWN = (
    (
        re.compile(r"npm (ERR!|error) .*(EINTEGRITY|ENOTEMPTY|cache)"),
        _caches,
        "npm cache rebuilt",
    ),
)


def _fixed(f: Feature, code: str, why: str) -> bool:
    """Whether a known fix of why was made now, and f goes on at its step."""
    known = [row for row in KNOWN if row[0].search(why)]
    if code == "by-hand" or not known or f.status.get("fixed") == known[0][2]:
        return False
    known[0][1](f)
    with f.hold() as status:
        status["fixed"] = known[0][2]
        _ = status.pop("child", None)
    say(f.project, f"{f.spec}: {known[0][2]}, and its step runs again")
    return True


def stop(f: Feature, code: str, why: str) -> None:
    """Stop f: its status in one hold, then its order line, then its one `stop` record (spec 027).

    Each write is safe to do again: a stop that stands under the feature's claim is kept as it is, its `at` with it,
    so no second record is owed. A push or an append that fails raises, and the stop stands.

    A stop by hand moves the child record to `ending` in the stop's hold, for its caller to end (spec 65); every other
    stop drops it."""
    if code not in STOPS:
        raise ValueError(f"no stop code {code!r}: one of {', '.join(STOPS)}")
    if _fixed(f, code, why):
        return
    with f.hold() as status:
        claim = status.get("claim")
        stopped = status.get("stopped")
        if not (conf.is_table(stopped) and stopped.get("claim") == claim):
            stopped = {
                "code": code,
                "why": why,
                "round": whole(status.get("round")),
                "claim": claim,
                "at": time.time(),
            }
        status["stopped"] = stopped
        end_wait(status)
        _ = status.pop("backoff", None)
        _ = status.pop("mend", None)  # a stop overtook it: no second ask
        child = status.pop("child", None)
        if code == "by-hand" and child is not None:
            status["ending"] = child
    if not isinstance(claim, str) or not _push_stop(f, claim, str(stopped.get("why"))):
        return
    _record_stop(f, claim, stopped)


def _fault(f: Feature, why: str) -> None:
    """A kit stop's fault spec (spec 320); one that cannot be written leaves the stop as it stands."""
    try:
        if (cut := faults.record(f, why)) is not None:
            say(f.project, f"{f.spec}: its kit fault is spec {cut}")
    except (cli.Refused, OSError, subprocess.SubprocessError) as err:
        say(f.project, f"{f.spec}: no fault spec: {err}")


def end_ending(f: Feature) -> None:
    """End the child a stop by hand moved to `ending`, then drop `ending`; when the end raises, `ending` stays."""
    ending = f.status.get("ending")
    if ending is None:
        return
    end(f, ending)
    with f.hold() as status:
        _ = status.pop("ending", None)


def rule(status: Status, note: str) -> None:
    rulings = had if isinstance(had := status.get("rulings"), list) else []
    if note and rulings[-1:] != [note]:
        status["rulings"] = [*rulings, note]


def lift(f: Feature, note: str) -> None:
    """Lift f's stop in one hold: the note its last ruling, at building with its turns kept (at gated, a REGATE stop or
    none, as a lift replayed finds, stays there), a child to `ending`."""
    with f.hold() as status:
        rule(status, note)
        # Absent (a replayed lift) is told by the key, not its value: a null or other non-table stopped is malformed.
        absent = "stopped" not in status
        stopped = status.pop("stopped", None)
        regate = absent or (conf.is_table(stopped) and stopped.get("code") in REGATE)
        if status.get("step") != "gated" or not regate:
            status["step"] = "building"
        child = status.pop("child", None)
        if child is not None:
            status["ending"] = child


def resume(spec: str, claim: str) -> Callable[[order.Order], None]:
    """The line back to building under claim when it reads stopped, retry or noted; nothing when it reads building already."""

    def apply(lines: order.Order) -> None:
        held = lines.held(spec)
        if held is None or held[2] != claim:
            raise order.Lost(f"{spec} no longer carries claim {claim}")
        if held[1] != "building":
            lines.resume(spec, claim)

    return apply


def given(f: Feature, words: list[str], stopped: object) -> bool:
    """A stop or retry given on another box, carried by f's line (spec 164); whether it acted, so no child starts."""
    state, claim, said = words[1], words[2], " ".join(words[3:])
    if state == "stopped" and stopped is None:
        try:
            stop(f, "by-hand", said)
        finally:
            # The stop is written first: a push or a record that fails still ends the child.
            end_ending(f)
        return True
    if state == "noted":
        # A note to a feature that builds (spec 245): a ruling its builder reads at its next round; no child is ended,
        # and a stop made here before it came stands (the line reads building again, so unfinished pushes the stop).
        with f.hold() as status:
            rule(status, said)
        noted = f"{f.spec} noted on {BOX}"
        _ = order.change(project.main(f.project), resume(f.spec, claim), noted)
        return False
    if state == "retry":
        lift(f, said)
        end_ending(f)
        retried = f"{f.spec} retried on {BOX}"
        _ = order.change(project.main(f.project), resume(f.spec, claim), retried)
    return state == "retry"


def unfinished(
    f: Feature, held: tuple[str, str, str], stopped: object, seen: Seen | None
) -> None:
    """Steps 2 and 3 of a stop that stands under the line's claim, each only while owed (spec 62); no child starts."""
    claim = held[2]
    if not (conf.is_table(stopped) and stopped.get("claim") == claim):
        return
    if held[1] == "building" and not _push_stop(f, claim, str(stopped.get("why"))):
        return
    if seen is not None and ("stop", f.spec, claim, stopped.get("at")) not in seen:
        _record_stop(f, claim, stopped)


def _record_stop(f: Feature, claim: str, stopped: dict[str, object]) -> None:
    """The one `stop` record of stopped, unless the ledger holds it; a `kit` stop's fault spec once it is written."""
    # The check and the append under the feature's status lock: two stops of one feature never both find no record.
    with conf.locked(f.work / feature.STATUS):
        written = (
            record["kind"] == "stop"
            and record["spec"] == f.spec
            and record.get("claim") == claim
            and record.get("stopped") == stopped.get("at")
            for record in feature.records(f.project)
        )
        if any(written):
            return
        _log_stop(f, stopped)
    if stopped.get("code") == "kit":
        _fault(f, str(stopped.get("why")))


def _log_stop(f: Feature, stopped: Status) -> None:
    fields = {key: stopped.get(key) for key in ("code", "why", "round", "claim")}
    f.log("stop", **fields, stopped=stopped.get("at"))


def _push_stop(f: Feature, claim: str, why: str) -> bool:
    """The order line stopped under claim, pushed while it reads building; False when it no longer carries the claim."""

    def apply(lines: order.Order) -> None:
        held = lines.held(f.spec)
        if held is None or held[2] != claim:
            raise order.Lost(f"{f.spec} no longer carries claim {claim}")
        if held[1] == "building":
            lines.stop(f.spec, why, claim)

    return order.change(project.main(f.project), apply, f"{f.spec} stopped on {BOX}")


def whole(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0
