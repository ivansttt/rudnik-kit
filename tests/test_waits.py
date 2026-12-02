"""A wait goes on by itself and is counted by its time (spec 63): the walk of spec 026 with the fakes of spec 027's,
ticked by `rudnik run --once` on a clock the test sets, in this process and once as a new process.

Two features. M is walked by its builder children: nothing, quota words, nothing, nothing; its second wait needs no
child and is given by `settle`. W is driven by `settle` alone, and a tick starts its one child when its last wait is
over. Five children in all.

A wait is read from what the spec names: its `wait` record in the ledger (code, why and until, the moment as a number
or as ISO Z), `status["waited"]`, the counts, and whether a tick started the step again.

Then every wait meets its clock and every kind of turn its cap (spec 185): W walks each wait code past its clock into
the stop `waited`, and five features taken later each spend one kind of turn through `settle` to its stop."""

import json
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    JUSTFILE,
    _claim,  # pyright: ignore[reportPrivateUsage]
    _end_ours,  # pyright: ignore[reportPrivateUsage]
)
from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
    NOTHING,
    QUOTA_SECONDS,
    _plan_role,  # pyright: ignore[reportPrivateUsage]
    _quota,  # pyright: ignore[reportPrivateUsage]
    _spec,  # pyright: ignore[reportPrivateUsage]
    _Walk,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import cli, conf, ledger, loop, order, project, quota, stops
from rudnik.feature import Feature

FAR = 7200  # a timed wait W keeps while M walks
FIRST_WAITED = 90  # the tick that ends M's first wait, where its `until` named 60
SECOND_WAITED = 40  # M's second wait, ended by a loop that is a new process
NO_TIME = 30  # a first wait with no time, and one after a row that is no wait
NO_TIME_AGAIN = 60  # the next wait with no time
HOUR = 3600
CLOCKS = {
    "paused": 168,
    "one-family": 24,
    "no-reviewer": 24,
    "remote": 6,
    "killed": 6,
    "out-of-time": 6,
}  # spec 185: the hours of each wait code
# kind -> (the settles that bring a fresh feature to the kind's step, the settles of one turn of it)
TURNS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "rounds": ((), ("built", "red kit red: the check failed")),
    "no-commit": ((), ("failed the builder committed nothing",)),
    "no-review": (("built",), ("failed the reviewer answered nothing",)),
    "no-verdict": (("built",), ("raised the review holds no verdict",)),
    "cannot-check": (("built", "green"), ("failed the check cannot run",)),
}


def _iso(moment: int) -> str:
    return datetime.fromtimestamp(moment, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _moment(value: object) -> float:
    """A record's `until` as Unix seconds, whether it was kept as a number or as ISO Z."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    assert isinstance(value, str), value
    try:
        return float(value)
    except ValueError:
        return (
            datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
            .replace(tzinfo=UTC)
            .timestamp()
        )


def _counts(f: Feature) -> tuple[object, object, object]:
    """What a wait leaves as it was: the step, the round and the failures in a row."""
    status = f.status
    failures = status.get("failures")
    return (
        status.get("step"),
        status.get("round"),
        dict(failures) if conf.is_table(failures) else {},
    )


def _waited(f: Feature) -> object:
    waited = f.status.get("waited")
    assert conf.is_table(waited), f.status
    return waited.get("paused")


def _turn(f: Feature, answers: tuple[str, ...]) -> None:
    """One turn of a kind: its answers settled one after the other."""
    for answer in answers:
        loop.settle(f, answer)


def _to_main(box: _Walk, files: dict[str, str], ready: Iterable[str] = ()) -> None:
    """Commit files to the walk's main, each spec in ready a new `ready` line of the order."""
    lines = "".join(f"{spec} ready\n" for spec in ready)

    def make(read: Callable[[str], str | None]) -> dict[str, str]:
        text = read(order.ORDER)
        assert text is not None
        return {**files, order.ORDER: text.rstrip("\n") + "\n" + lines}

    assert (
        order.commit(project.main(box.name), make, "the walk's main changes")
        is not None
    )


def test_a_wait_goes_on_by_itself_and_keeps_the_count(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    walked = "001-a-builder-waits-between-nothing"
    settled = "002-a-wait-told-by-settle"
    files: dict[str, str] = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        order.ORDER: f"next 3\n{walked} ready\n{settled} ready\n",
    }
    for spec in (walked, settled):
        files[f"specs/{spec}.md"] = _spec(spec, f"{spec[:3]}.txt")
    start = int(time.time())
    box = _Walk(tmp_path, files, capsys, monkeypatch, clock=start)
    try:
        # Codex's reading is fresh for the whole walk, so no tick spends its two seconds asking the fake for one.
        quota.note("codex", 1.0, start + FAR, "window")
        _plan_role(box, ())  # no planner: the third empty build stops at its cap
        box.builds(walked, NOTHING, _quota(QUOTA_SECONDS), NOTHING)

        # One tick takes both; neither has a child yet.
        _ = box.step()
        for spec in (walked, settled):
            assert _claim(box, spec) and box.started(spec) == 0, (spec, box.line(spec))
        m, w = box.feature(walked), box.feature(settled)

        # The wait codes are a fixed list, each with its clock, and a code outside it raises and writes nothing.
        # `gate-busy` had no producer and is gone; each kind of turn has its cap.
        assert set(ledger.WAITS) == set(ledger.WAIT_HOURS), ledger.WAIT_HOURS
        assert dict(ledger.WAIT_HOURS) == CLOCKS, ledger.WAIT_HOURS
        assert "gate-busy" not in ledger.WAITS and "gate-busy" not in ledger.WAIT_HOURS
        assert {kind: ledger.CAPS.get(kind) for kind in TURNS} == dict.fromkeys(
            TURNS, 3
        )
        with pytest.raises((ValueError, LookupError, cli.Refused)):
            stops.wait(w, "nonsense", "no such cause")
        assert box.records(settled, "wait") == [], box.records(settled, "wait")

        # A time as Unix seconds and the same moment as ISO Z set the same `until`; each new code is one record.
        named = start + FAR
        before = _counts(w)
        loop.settle(w, f"wait {named} no-reviewer x")
        loop.settle(w, f"wait {_iso(named)} remote x")
        records = box.records(settled, "wait")
        assert [r.get("code") for r in records] == ["no-reviewer", "remote"], records
        assert [_moment(r.get("until")) for r in records] == [named, named], records
        # `soon` is no time: a wait all the same, the same code writes no record, and no count moves.
        loop.settle(w, "wait soon remote x")
        assert len(box.records(settled, "wait")) == 2, box.records(settled, "wait")
        assert _counts(w) == before and w.status.get("stopped") is None, w.status

        # M's builder commits nothing: a round. Then quota words: a wait with the vendor's time and the code
        # `paused`, and the round and the failure in a row stay as they were.
        _ = box.step()
        _ = box.step()
        assert box.started(walked) == 2 and box.called("claude", walked) == 2, (
            box.model_calls()
        )
        _ = box.step()
        assert _counts(m) == ("building", 1, {"no-commit": 1}), m.status
        [wait] = box.records(walked, "wait")
        assert wait.get("code") == "paused", wait
        assert _moment(wait.get("until")) == start + QUOTA_SECONDS, wait

        # One record over three ticks, no stop, no child; W's wait with no time is not over at 29 seconds.
        box.set_clock(start + NO_TIME - 1)
        _ = box.step()
        assert box.started(settled) == 0, w.status
        # A timed wait between W's two waits with no time; it holds W while M walks.
        loop.settle(w, f"wait {named} remote between")
        box.set_clock(start + QUOTA_SECONDS - 1)
        _ = box.step()
        assert box.started(walked) == 2 and len(box.records(walked, "wait")) == 1, (
            m.status
        )
        assert m.status.get("stopped") is None and _counts(m) == (
            "building",
            1,
            {"no-commit": 1},
        ), m.status
        assert (box.line(walked) or ["", ""])[1] == "building", box.line(walked)

        # The time passed; the tick that starts the step again came 90 seconds after the wait began: 90 waited.
        box.set_clock(start + FIRST_WAITED)
        _ = box.tick()
        assert box.started(walked) == 3, m.status
        assert _waited(m) == FIRST_WAITED, m.status
        box.settle()

        # Its child committed nothing: the tick's own `settle` of that answer, then a second wait with the same
        # code and no time. The round and the failures in a row stay; no second record.
        answer = (m.work / loop.RESULT).read_text(encoding="utf-8")
        assert answer.startswith("failed"), answer
        loop.settle(m, answer)
        assert _counts(m) == ("building", 2, {"no-commit": 2}), m.status
        loop.settle(m, "wait - paused the seat is out again")
        assert _counts(m) == ("building", 2, {"no-commit": 2}), m.status
        box.set_clock(start + FIRST_WAITED + NO_TIME - 1)
        _ = box.step()
        assert box.started(walked) == 3, m.status

        # 40 seconds on, a loop that is a new process starts the step again: 130 waited, one record.
        box.set_clock(start + FIRST_WAITED + SECOND_WAITED)
        _ = box.tick_apart()
        assert box.started(walked) == 4, m.status
        assert _waited(m) == FIRST_WAITED + SECOND_WAITED, m.status
        assert len(box.records(walked, "wait")) == 1, box.records(walked, "wait")
        box.settle()

        # Nothing a third time: `no-commit` at round 2. The waits kept the count, and the count of time stays.
        _ = box.step()
        held = box.stopped(walked)
        assert held.get("code") == "no-commit" and held.get("round") == 2, held
        assert box.called("claude", walked) == 4, box.model_calls()
        assert _waited(m) == FIRST_WAITED + SECOND_WAITED, m.status
        assert box.started(settled) == 0, w.status

        # W's second wait with no time lasts 60: the timed wait between changed neither the length nor its count.
        began = box.now()
        loop.settle(w, "wait - remote u")
        box.set_clock(began + NO_TIME_AGAIN - 1)
        _ = box.step()
        assert box.started(settled) == 0, w.status

        # A row that is not a wait, and the next wait with no time lasts 30 again.
        loop.settle(w, "failed boom")
        loop.settle(w, "wait - remote v")
        began = box.now()
        _ = (box.control / f"{settled}.answer").write_text(
            "failed the walk is done with it\n", "utf-8"
        )
        box.set_clock(began + NO_TIME - 1)
        _ = box.step()
        assert box.started(settled) == 0, w.status
        box.set_clock(began + NO_TIME)
        _ = box.step()
        assert box.started(settled) == 1, w.status

        # Five children in all.
        assert box.started(walked) + box.started(settled) == 5, box.starts.read_text(
            "utf-8"
        )

        # Every wait code past its clock: its time is what it waited before plus this wait's, and a wait past the clock
        # is no wait but the stop `waited`, its why led by the code. A retry lifts it for the next code.
        for code in ledger.WAITS:
            loop.settle(
                w, f"wait {box.now() + CLOCKS[code] * HOUR + 60} {code} {code} is out"
            )
            held = box.stopped(settled)
            assert held.get("code") == "waited" and str(held.get("why")).startswith(
                f"{code}:"
            ), held
            assert w.status.get("wait") is None, w.status
            stops.lift(w, "")
        # `remote` with no time, once its past waits fill its clock: the backoff is its until, and it stops too.
        with w.hold() as status:
            waited = status.get("waited")
            status["waited"] = {
                **(waited if conf.is_table(waited) else {}),
                "remote": CLOCKS["remote"] * HOUR,
            }
        loop.settle(w, "wait - remote the remote is down")
        held = box.stopped(settled)
        assert held.get("code") == "waited" and str(held.get("why")).startswith(
            "remote:"
        ), held
        assert w.status.get("wait") is None, w.status

        # Five more specs, one for each kind of turn; one tick takes them all, with no child yet.
        kinds = {
            kind: f"{n:03d}-a-turn-of-{kind}" for n, kind in enumerate(TURNS, start=3)
        }
        _to_main(
            box,
            {
                f"specs/{spec}.md": _spec(spec, f"{spec[:3]}.txt")
                for spec in kinds.values()
            },
            kinds.values(),
        )
        _ = box.tick()
        for kind, spec in kinds.items():
            assert _claim(box, spec) and box.started(spec) == 0, (spec, box.line(spec))
            f = box.feature(spec)
            for answer in TURNS[kind][0]:
                loop.settle(f, answer)
            # Two turns cost and go on; the third is the cap, a stop under the kind's own name.
            for turn in (1, 2, 3):
                assert f.status.get("stopped") is None, (kind, turn, f.status)
                _turn(f, TURNS[kind][1])
            assert box.stopped(spec).get("code") == kind, (kind, f.status)

        # A retry keeps the round and the turns: the round stays 2, and the next round is the cap again.
        r = box.feature(kinds["rounds"])
        stops.lift(r, "")
        assert r.status.get("round") == 2 and r.status.get("step") == "building", (
            r.status
        )
        assert r.status.get("stopped") is None, r.status
        _turn(r, TURNS["rounds"][1])
        held = box.stopped(kinds["rounds"])
        assert held.get("code") == "rounds" and held.get("round") == 2, held

        # The planner mends the spec on main: the next turn clears the round and every count, then counts 1; the next
        # round goes on, and the third stops it again.
        spec_file = f"specs/{kinds['rounds']}.md"
        mended = (
            _spec(kinds["rounds"], f"{kinds['rounds'][:3]}.txt")
            + "\nMended: the check is named.\n"
        )
        _to_main(box, {spec_file: mended})
        stops.lift(r, "")
        _turn(r, TURNS["rounds"][1])
        assert r.status.get("stopped") is None and r.status.get("round") == 1, r.status
        _turn(r, TURNS["rounds"][1])
        assert r.status.get("stopped") is None and r.status.get("round") == 2, r.status
        _turn(r, TURNS["rounds"][1])
        assert box.stopped(kinds["rounds"]).get("code") == "rounds", r.status
    finally:
        _end_ours(box.tmp)


def test_a_changed_spec_drops_a_held_wait_and_a_read_that_times_out_still_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 185's turn: a changed spec clears `waited` and the wait held across it, and a spec read that times out
    counts the turn, holds nothing and clears nothing."""
    spec = "001-a-turn-across-a-wait"
    files: dict[str, str] = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        order.ORDER: f"next 3\n{spec} ready\n",
        f"specs/{spec}.md": _spec(spec, "001.txt"),
    }
    start = int(time.time())
    box = _Walk(tmp_path, files, capsys, monkeypatch, clock=start)
    try:
        quota.note("codex", 1.0, start + FAR, "window")
        _ = box.tick()
        assert _claim(box, spec) and box.started(spec) == 0, box.line(spec)
        f = box.feature(spec)
        failed = "failed the builder committed nothing"

        # A first turn holds the blob; then a remote wait is held while the spec is mended on main.
        loop.settle(f, failed)
        loop.settle(f, "wait - remote the remote is down")
        box.set_clock(start + NO_TIME)
        _to_main(box, {f"specs/{spec}.md": _spec(spec, "001.txt") + "\nMended.\n"})
        loop.settle(f, failed)
        status = f.status
        assert status.get("failures") == {"no-commit": 1}, status
        assert status.get("round") == 1, status
        waited = status.get("waited")
        assert not (conf.is_table(waited) and "remote" in waited), status

        # The spec read times out: the turn still counts, and nothing is cleared.
        real_git = project.git

        def slow_rev_parse(name: str, *args: str) -> subprocess.CompletedProcess[str]:
            if args[:1] == ("rev-parse",):
                raise subprocess.TimeoutExpired(["git", *args], timeout=1)
            return real_git(name, *args)

        monkeypatch.setattr(project, "git", slow_rev_parse)
        loop.settle(f, failed)
        status = f.status
        assert status.get("failures") == {"no-commit": 2}, status
        assert status.get("round") == 2 and status.get("stopped") is None, status
    finally:
        _end_ours(box.tmp)
