"""`stop` ends a feature by hand (spec 65): spec 027's walk, ticked by `rudnik run --once` in this process, with the
user's `rudnik stop` given between ticks.

The fakes are spec 027's. A build that sleeps notes its pid in control/<spec>.pid and sleeps, so the feature's child,
`rudnik step <project> <spec>`, runs until something ends it. While the test's refuse file is there, the remote refuses
every push; a fetch still works."""

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit  # pyright: ignore[reportImplicitRelativeImport]
from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
    BOX,
    JUSTFILE,
    TICK_SECONDS,
    _alive,  # pyright: ignore[reportPrivateUsage]
    _claim,  # pyright: ignore[reportPrivateUsage]
    _end_ours,  # pyright: ignore[reportPrivateUsage]
    _until,  # pyright: ignore[reportPrivateUsage]
)
from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
    _commit,  # pyright: ignore[reportPrivateUsage]
    _one_stop,  # pyright: ignore[reportPrivateUsage]
    _spec,  # pyright: ignore[reportPrivateUsage]
    _Walk,  # pyright: ignore[reportPrivateUsage]
)
from test_unfinished_stops import (  # pyright: ignore[reportImplicitRelativeImport]
    _ledger_away,  # pyright: ignore[reportPrivateUsage]
    _ledger_back,  # pyright: ignore[reportPrivateUsage]
)

from rudnik import children, cli, conf, order
from rudnik.feature import Status

WHY = "wrong idea"
BY_HAND = "stopped by hand"
OTHER_BOX = "elsewhere"
OTHER_CLAIM = "feedbeef"
REFUSES = "the remote refuses pushes"

# A build that notes its pid, then sleeps until it is ended.
SLEEPS = (
    'echo $$ > "{control}/{spec}.pid.new" && mv "{control}/{spec}.pid.new" "{control}/{spec}.pid"\n'
    "exec sleep 300"
)

# `rudnik <args>` as the installed command runs it, a process of its own.
RUDNIK = "import sys\nfrom rudnik import cli\nsys.exit(cli.main(sys.argv[1:]))\n"


def _sleeps(box: _Walk, spec: str) -> str:
    return SLEEPS.format(control=box.control, spec=spec)


def _hand(box: _Walk, *args: str) -> tuple[int, str]:
    """`rudnik <args>` in this process: its exit code and its stderr."""
    _ = box.capsys.readouterr()
    code = cli.main(list(args))
    return code, box.capsys.readouterr().err


def _apart(box: _Walk, *args: str) -> tuple[int, str]:
    """`rudnik <args>` as a process of its own: its exit code and its stderr."""
    done = subprocess.run(
        [sys.executable, "-c", RUDNIK, *args],
        env=box.env,
        cwd=box.cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=TICK_SECONDS,
        start_new_session=True,
        check=False,
    )
    return done.returncode, done.stderr


def _running(box: _Walk, spec: str) -> tuple[int, int]:
    """Wait until spec's child is recorded and its build sleeps: (the child's pid, the sleeping build's pid)."""
    f = box.feature(spec)
    noted = box.control / f"{spec}.pid"
    found: list[tuple[int, int]] = []

    def came() -> bool:
        child = f.status.get("child")
        pid = child.get("pid") if conf.is_table(child) else None
        if isinstance(pid, int) and noted.exists() and _alive(pid):
            found.append((pid, int(noted.read_text(encoding="utf-8"))))
        return bool(found)

    assert _until(came), (f.status, box.model_calls())
    return found[0]


def _stepping(box: _Walk, spec: str) -> list[int]:
    """Every live `rudnik step` of spec on this box."""
    tail = f" step {box.name} {spec}"
    return [
        pid
        for pid, (state, _, command) in children.ps_listing().items()
        if command.endswith(tail) and not state.startswith("Z")
    ]


def _ended(*pids: int) -> bool:
    """Whether every pid has ended, given a moment for a dying process to go."""
    return _until(lambda: not any(_alive(pid) for pid in pids))


def _no_child(status: Status) -> bool:
    return "child" not in status and "ending" not in status


def test_stop_by_hand_ends_the_child_and_no_tick_starts_another(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    wrong = "001-a-wrong-idea"
    taken = "002-taken-by-another-box"
    shared = "003-two-projects-hold-it"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        f"specs/{wrong}.md": _spec(wrong, "001.txt"),
        f"specs/{taken}.md": _spec(taken, "002.txt"),
        f"specs/{shared}.md": _spec(shared, "003.txt"),
        order.ORDER: f"next 4\n{wrong} ready\n{taken} ready\n{shared} withdrawn\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        box.builds(wrong, _sleeps(box, wrong), _commit("001.txt", "the right idea"))
        box.builds(taken, _sleeps(box, taken))

        # One tick takes both and the next starts their builders; each builds under its claim, its child running.
        _ = box.tick()
        claim = _claim(box, wrong)
        _ = box.tick()
        child, build = _running(box, wrong)
        _ = _running(box, taken)
        assert box.started(wrong) == 1, box.starts.read_text("utf-8")

        # Another box takes a line under a new claim: `stop` travels to it on the line (spec 164), which reads stopped
        # under that box and its claim with the reason; the status here is not touched, for the stop is the holder's.
        box.set_line({taken: [OTHER_BOX, "building", OTHER_CLAIM]})
        status = box.status(taken)
        code, said = _hand(box, "stop", taken, *WHY.split())
        assert code == 0, (code, said)
        assert box.line(taken) == [OTHER_BOX, "stopped", OTHER_CLAIM, *WHY.split()]
        assert box.status(taken) == status
        assert box.records(taken, "stop") == []

        # `stop <spec> wrong idea`: the child and its build are ended, the line reads stopped under the claim with the
        # reason, one `stop` record with the code `by-hand`, and the status holds the stop and no child.
        code, said = _hand(box, "stop", wrong, *WHY.split())
        assert code == 0, said
        assert _ended(child, build), (child, build, _stepping(box, wrong))
        assert _stepping(box, wrong) == []
        assert box.line(wrong) == [BOX, "stopped", claim, *WHY.split()], box.line(wrong)
        stop = _one_stop(box, wrong, claim)
        assert stop.get("code") == "by-hand", stop
        stopped = box.stopped(wrong)
        assert stopped.get("code") == "by-hand" and stopped.get("why") == WHY, stopped
        assert stop.get("stopped") == stopped.get("at"), (stop, stopped)
        assert _no_child(box.status(wrong)), box.status(wrong)

        # A tick after it starts no child, writes no second record, and leaves no `rudnik step` of the spec running.
        _ = box.step()
        assert box.started(wrong) == 1, box.starts.read_text("utf-8")
        assert box.called("claude", wrong) == 1, box.model_calls()
        assert _stepping(box, wrong) == []
        assert _no_child(box.status(wrong)), box.status(wrong)
        _ = _one_stop(box, wrong, claim)
        assert box.line(wrong) == [BOX, "stopped", claim, *WHY.split()], box.line(wrong)

        # `retry <spec>` lifts the stop and says so on stdout (spec 397), and the next tick starts the builder.
        _ = capsys.readouterr()
        code = cli.main(["retry", wrong])
        out, said = capsys.readouterr()
        assert code == 0, said
        assert (
            out
            == f"{wrong}: retried on {BOX}: its stop is lifted, and this box takes it up at its next tick\n"
        ), out
        assert box.line(wrong) == [BOX, "building", claim], box.line(wrong)
        _ = box.step()
        assert box.started(wrong) == 2, box.starts.read_text("utf-8")
        assert box.called("claude", wrong) == 2, box.model_calls()
        assert box.status(wrong).get("stopped") is None, box.status(wrong)
        assert box.line(taken) == [OTHER_BOX, "stopped", OTHER_CLAIM, *WHY.split()]

        # `retry` of the spec the other box holds stopped travels on its line with the note, and says so (spec 397).
        _ = capsys.readouterr()
        code = cli.main(["retry", taken, "try", "the", "other", "way"])
        out, said = capsys.readouterr()
        assert code == 0, said
        assert out == (
            f"{taken}: retry written on its line for {OTHER_BOX}: that box lifts its stop at its next tick, with your note\n"
        ), out
        assert box.line(taken) == [
            OTHER_BOX,
            "retry",
            OTHER_CLAIM,
            "try",
            "the",
            "other",
            "way",
        ]

        # A name that two projects hold is refused, with both `<project>/<spec>` forms.
        second = kit.remote(
            box.tmp,
            {
                "justfile": JUSTFILE,
                ".rudnik.toml": f"check = {json.dumps('true')}\n",
                f"specs/{shared}.md": _spec(shared, "003.txt"),
                order.ORDER: f"next 4\n{shared} ready\n",
            },
        )
        code, said = _hand(box, "add", str(second), "--yes")
        assert code == 0, said
        other = second.name.removesuffix(".git")
        code, said = _hand(box, "stop", shared)
        assert code == cli.EXIT_REFUSED, (code, said)
        assert f"{box.name}/{shared}" in said and f"{other}/{shared}" in said, said
    finally:
        _end_ours(box.tmp)


def test_stop_by_hand_ends_the_child_when_publishing_fails_or_adoption_is_late(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    refused = "001-stopped-while-the-remote-refuses"
    left = "002-a-child-left-ending"
    late = "003-adopted-after-the-stop"
    every = (refused, left, late)
    files: dict[str, str] = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        order.ORDER: "next 4\n" + "".join(f"{spec} ready\n" for spec in every),
    }
    for spec in every:
        files[f"specs/{spec}.md"] = _spec(spec, f"{spec[:3]}.txt")
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        for spec in every:
            box.builds(spec, _sleeps(box, spec))

        # One tick takes all three and the next starts their builders; each builds under its claim, its child
        # running.
        _ = box.tick()
        claims = {spec: _claim(box, spec) for spec in every}
        _ = box.tick()
        running = {spec: _running(box, spec) for spec in every}

        # With the remote refusing every push, `stop <spec>` exits non-zero, yet the child is ended and the stop
        # stands; the line still reads building and no record is written.
        (box.control / "refuse-push").touch()
        code, said = _apart(box, "stop", refused)
        (box.control / "refuse-push").unlink()
        assert code != 0 and REFUSES in said, (code, said)
        assert _ended(*running[refused]), (running[refused], _stepping(box, refused))
        assert _stepping(box, refused) == []
        stopped = box.stopped(refused)
        assert stopped.get("code") == "by-hand", stopped
        assert stopped.get("claim") == claims[refused], stopped
        assert _no_child(box.status(refused)), box.status(refused)
        assert box.line(refused) == [BOX, "building", claims[refused]]
        assert box.records(refused, "stop") == []

        # A tick, the remote back, pushes the stopped line and writes the one `stop` record; it starts no child.
        _ = box.tick()
        assert box.line(refused) == [BOX, "stopped", claims[refused], *BY_HAND.split()]
        stop = _one_stop(box, refused, claims[refused])
        assert stop.get("code") == "by-hand", stop
        assert stop.get("stopped") == stopped.get("at"), (stop, stopped)
        assert box.started(refused) == 1, box.starts.read_text("utf-8")
        assert _stepping(box, refused) == []
        assert _no_child(box.status(refused)), box.status(refused)

        # A stop whose end never ran: the stop in the status and the child moved to `ending`, in one hold, over a
        # running `rudnik step` of the spec. A tick ends that child and removes `ending`, and starts none.
        f = box.feature(left)
        with f.hold() as status:
            status["stopped"] = {
                "code": "by-hand",
                "why": BY_HAND,
                "round": status.get("round"),
                "claim": status.get("claim"),
                "at": time.time(),
            }
            status["ending"] = status.pop("child")
        assert _stepping(box, left) == [running[left][0]]
        _ = box.tick()
        assert _ended(*running[left]), (running[left], _stepping(box, left))
        assert _stepping(box, left) == []
        assert _no_child(f.status), f.status
        assert box.started(left) == 1, box.starts.read_text("utf-8")
        assert box.line(left) == [BOX, "stopped", claims[left], *BY_HAND.split()]

        # A child whose record holds its pid and no `lstart`, as `_start` records it before adoption: `stop` ends it,
        # and an `_adopt` of that pid after the stop writes no child back.
        f = box.feature(late)
        pid = running[late][0]
        record: Status = {"pid": pid, "starting": 1}
        with f.hold() as status:
            status["child"] = dict(record)
        code, said = _hand(box, "stop", late)
        assert code == 0, said
        assert _ended(*running[late]), (running[late], _stepping(box, late))
        assert _stepping(box, late) == []
        children.adopt(f, dict(record), pid, children.ps_listing())
        status = f.status
        assert _no_child(status), status
        assert box.stopped(late).get("code") == "by-hand", status
        assert box.line(late) == [BOX, "stopped", claims[late], *BY_HAND.split()]
        _ = _one_stop(box, late, claims[late])
    finally:
        _end_ours(box.tmp)


def test_a_stop_given_elsewhere_ends_the_child_though_its_record_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    afar = "001-stopped-from-another-box"
    files = {
        "justfile": JUSTFILE,
        ".rudnik.toml": f"check = {json.dumps('true')}\n",
        f"specs/{afar}.md": _spec(afar, "001.txt"),
        order.ORDER: f"next 2\n{afar} ready\n",
    }
    box = _Walk(tmp_path, files, capsys, monkeypatch)
    try:
        box.builds(afar, _sleeps(box, afar))
        _ = box.tick()
        claim = _claim(box, afar)
        _ = box.tick()
        running = _running(box, afar)

        # A stop given on another box reaches this one as its line, while the ledger takes no record: the tick
        # that applies it still ends the child, and the stop stands.
        box.set_line({afar: [BOX, "stopped", claim, *WHY.split()]})
        _ledger_away(box)
        try:
            _ = box.tick()
        finally:
            _ledger_back(box)
        assert _ended(*running), (running, _stepping(box, afar))
        stopped = box.stopped(afar)
        assert stopped.get("code") == "by-hand", stopped
        assert stopped.get("why") == WHY, stopped
        assert _no_child(box.status(afar)), box.status(afar)
    finally:
        _end_ours(box.tmp)
