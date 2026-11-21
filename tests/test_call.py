"""A model call ends in one of seven states, and only through the one door (spec 007).

Each walk runs the kit's scripted model as `claude` under the shipped `claude` table, with the host's
PATH and HOME pointed at the kit's own, so no real CLI or login is ever started.
"""

import contextlib
import errno
import importlib
import os
import shutil
import sys
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import vendors

SEAT = "claude"
LONG = 30
MISSING = "no-such-model-cli-007"
# A fixed clock past 19:00 UTC: Claude's "resets 7pm (UTC)" then names the next day's 19:00.
NOW = datetime(2026, 11, 13, 20, 0, tzinfo=UTC).timestamp()
NEXT_SEVEN_PM = datetime(2026, 11, 14, 19, 0, tzinfo=UTC).timestamp()

Wrap = Callable[[list[str], dict[str, str]], list[str]]


def _call() -> ModuleType:
    return importlib.import_module("rudnik.call")


def _kit(tmp: Path, monkeypatch: pytest.MonkeyPatch, *answers: str) -> Path:
    """The kit's home as the host's, the fake `claude` holding answers, and the caller's folder."""
    env = kit.home(tmp)
    for name in ("HOME", "PATH", "RUDNIK_CONFIG", "RUDNIK_STATE"):
        monkeypatch.setenv(name, env[name])
    kit.model(tmp, SEAT, *answers)
    tree = tmp / "tree"
    tree.mkdir()
    return tree


def _row(**changes: object) -> dict[str, object]:
    row = dict(vendors.load()[SEAT])
    row.update(changes)
    return row


def _missing_row() -> dict[str, object]:
    command = list(_row()["command"])  # type: ignore[arg-type]
    return _row(command=[MISSING, *command[1:]])


def _calls(tmp: Path) -> int:
    return len(list((tmp / "calls" / SEAT).glob("*.claim")))


def _argv(tmp: Path, n: int) -> list[str]:
    return (tmp / "calls" / SEAT / f"{n}.argv").read_text(encoding="utf-8").splitlines()


def _holds(argv: list[str], *run: str) -> bool:
    return any(argv[i : i + len(run)] == list(run) for i in range(len(argv)))


def _running(pid: int) -> bool:
    """A process that exists and is not a zombie."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] not in ("Z", "X")


def _gone(pids: list[int], within: float = 1.0) -> bool:
    """Every pid has ended, allowing within seconds for a signal already sent to land."""
    end = time.monotonic() + within
    while any(_running(pid) for pid in pids):
        if time.monotonic() > end:
            return False
        time.sleep(0.02)
    return True


def _pids(path: Path) -> list[int]:
    return [int(word) for word in path.read_text().split()]


def test_a_call_ends_in_one_of_seven_states_by_its_exit_and_its_words(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = _call()
    late_pids = tmp_path / "late.pids"
    left_pid = tmp_path / "left.pid"
    tree = _kit(
        tmp_path,
        monkeypatch,
        "printf fine",
        "printf 'The reviewer writes: usage limit reached, resets 7pm'",
        'echo "You\'ve hit your session limit · resets 7pm (UTC)" >&2; exit 1',
        "echo 'rate limit' >&2; exit 1",
        "echo 'not logged in' >&2; exit 1",
        "echo 'unknown model' >&2; exit 1",
        "echo 'the tool crashed' >&2; exit 1",
        "exit 0",
        f"echo $$ > {late_pids}; sleep {LONG} & echo $! >> {late_pids}; wait",
        f"sleep 30 & echo $! > {left_pid}; printf fine",
        "printf fine",
        "printf fine",
    )
    row = _row()
    model = row["models"]["build"]  # type: ignore[index]

    def attempt(
        prompt: str = "Say fine.",
        *,
        row: dict[str, object] = row,
        timeout: float = LONG,
        **kw: object,
    ) -> object:
        return call.attempt(
            SEAT, row, model, prompt, cwd=tree, timeout=timeout, now=NOW, **kw
        )

    first = attempt("Say fine, and only fine.")
    assert (first.state, first.text, first.rc) == ("ok", "fine", 0)
    prompt = (tmp_path / "calls" / SEAT / "1.prompt").read_text(encoding="utf-8")
    assert prompt == "Say fine, and only fine."
    assert model in _argv(tmp_path, 1)

    assert attempt().state == "ok", "an answer that succeeded is not read for words"
    spent = attempt()
    assert (spent.state, spent.until) == ("quota", NEXT_SEVEN_PM)
    assert attempt().state == "throttled"
    assert attempt().state == "login"
    assert attempt().state == "refused"
    assert attempt().state == "failed"
    assert attempt().state == "failed", "exit 0 with no output"

    late = attempt(timeout=1)
    assert (late.state, late.rc) == ("timeout", None)
    alive = _pids(late_pids)
    assert len(alive) == 2 and _gone(alive), (
        "a process of the timed-out call still runs"
    )

    started = time.monotonic()
    answered = attempt(timeout=20)
    assert (answered.state, answered.text) == ("ok", "fine")
    assert time.monotonic() - started < 10, (
        "a child left in the background held the call"
    )
    assert _gone(_pids(left_pid)), "a child left in the background outlived the call"

    lost = attempt(row=_missing_row())
    assert (lost.state, lost.rc) == ("failed", None)

    assert attempt(session=("abc", True)).state == "ok"
    assert _holds(_argv(tmp_path, 11), "--session-id", "abc")
    assert attempt(session=("abc", False)).state == "ok"
    assert _holds(_argv(tmp_path, 12), "--resume", "abc")
    assert _calls(tmp_path) == 12


class Ended(Exception):
    """What a box's exit raises when it could not end the call."""


class Unwrapped(Exception):
    """What a box's wrap raises."""


def test_nothing_starts_past_the_door_and_the_host_environment_stays_outside(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = _call()
    envs = tmp_path / "envs"
    envs.mkdir()
    tree = _kit(
        tmp_path,
        monkeypatch,
        f"env > {envs}/1; printf fine",
        "printf fine",
        f"env > {envs}/3; printf fine",
        f"sleep {LONG}",
        "printf fine",
    )
    monkeypatch.setenv("OTHER_KEY", "secret")
    row = _row()
    model = row["models"]["build"]  # type: ignore[index]

    def attempt(
        prompt: str = "Say fine.",
        *,
        row: dict[str, object] = row,
        timeout: float = LONG,
        **kw: object,
    ) -> object:
        return call.attempt(
            SEAT, row, model, prompt, cwd=tree, timeout=timeout, now=NOW, **kw
        )

    events: list[str] = []
    env_bin = shutil.which("env") or "/usr/bin/env"

    def boxed(
        *, prefix: bool = True, wrap_raises: bool = False, exit_raises: bool = False
    ) -> Callable[[str], contextlib.AbstractContextManager[Wrap]]:
        @contextlib.contextmanager
        def box(seat: str) -> Iterator[Wrap]:
            events.append(f"enter {seat}")

            def wrap(cmd: list[str], env: dict[str, str]) -> list[str]:
                if wrap_raises:
                    raise Unwrapped("no sandbox")
                return [env_bin, "X=1", *cmd] if prefix else list(cmd)

            try:
                yield wrap
            finally:
                events.append("exit")
                if exit_raises:
                    raise Ended("the container would not stop")

        return box

    spent = call.Result(
        state="quota",
        text="",
        said="the plan is spent",
        seconds=0.0,
        rc=None,
        until=NOW + 3600,
    )
    asked: list[tuple[str, float]] = []

    def door(seat: str, at: float) -> object:
        asked.append((seat, at))
        return spent

    call.before.append(door)
    try:
        held = attempt(box=boxed())
    finally:
        call.before.remove(door)
    assert held == spent and held.until == NOW + 3600
    assert asked == [(SEAT, NOW)]
    assert events == [], "a box was entered past a door that said no"
    assert _calls(tmp_path) == 0, "a process started past a door that said no"

    assert attempt(row=_row(env={"A": "1", "T": "{key}"})).state == "ok"
    assert _calls(tmp_path) == 1
    seen = (envs / "1").read_text(encoding="utf-8")
    assert "OTHER_KEY" not in seen and "secret" not in seen
    assert "A=1" in seen.splitlines()
    assert not any(line.startswith("T=") for line in seen.splitlines()), (
        "a {key} entry reached a process unfilled"
    )

    by_arg = _row(prompt="arg")
    assert attempt("Say fine as an argument.", row=by_arg).state == "ok"
    assert _argv(tmp_path, 2)[-1] == "Say fine as an argument."

    def opened(seat: str, at: float) -> None:
        asked.append((seat, at))

    asked.clear()
    call.before.append(opened)
    try:
        with pytest.raises(ValueError):
            attempt("x" * (100 * 1024 + 1), row=by_arg)
    finally:
        call.before.remove(opened)
    assert asked == [], "the door was asked about a prompt too long to send"
    assert _calls(tmp_path) == 2

    # The refusal names the two sizes alone: no word of the prompt, none of the command it would have run.
    long_prompt = "sekrit-P " * 12_000
    call.before.append(opened)
    try:
        with pytest.raises(ValueError) as refused:
            attempt(long_prompt, row=by_arg)
    finally:
        call.before.remove(opened)
    assert asked == [] and _calls(tmp_path) == 2
    message = str(refused.value)
    assert "sekrit-P" not in message, "the refusal holds the prompt"
    command = [str(word).replace("{model}", str(model)) for word in by_arg["command"]]  # type: ignore[attr-defined]
    named = [word for word in command if word.startswith("-") or word == model]
    assert named and not any(word in message for word in named), (
        "the refusal holds the command"
    )

    assert attempt(box=boxed()).state == "ok"
    assert events == [f"enter {SEAT}", "exit"]
    assert "X=1" in (envs / "3").read_text(encoding="utf-8").splitlines()

    events.clear()
    assert attempt(box=boxed(), timeout=1).state == "timeout"
    assert events == [f"enter {SEAT}", "exit"]

    events.clear()
    assert attempt(row=_missing_row(), box=boxed(prefix=False)).state == "failed"
    assert events == [f"enter {SEAT}", "exit"]

    events.clear()
    with contextlib.suppress(Exception):
        attempt(box=boxed(wrap_raises=True))
    assert events == [f"enter {SEAT}", "exit"]
    assert _calls(tmp_path) == 4

    events.clear()
    with pytest.raises(Ended):
        attempt(box=boxed(exit_raises=True))
    assert events == [f"enter {SEAT}", "exit"]
    assert _calls(tmp_path) == 5


def test_attempt_composes_no_secret_and_scrubs_nothing_the_process_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = _call()
    tree = _kit(tmp_path, monkeypatch, "cat")
    monkeypatch.setenv("KEY", "sekrit-E")
    row = _row()
    model = row["models"]["build"]  # type: ignore[index]
    secrets = ("sekrit-K", "sekrit-P", "sekrit-E")

    @contextlib.contextmanager
    def box(seat: str) -> Iterator[Wrap]:
        def wrap(cmd: list[str], env: dict[str, str]) -> list[str]:
            return ["/nonexistent/sandbox", "--key", "sekrit-K", *cmd]

        yield wrap

    lost = call.attempt(
        SEAT, row, model, "sekrit-P", cwd=tree, timeout=LONG, box=box, now=NOW
    )
    assert (lost.state, lost.rc) == ("failed", None)
    assert lost.said == f"/nonexistent/sandbox: {os.strerror(errno.ENOENT)}"
    for name in ("state", "text", "said", "seconds", "rc", "until"):
        shown = str(getattr(lost, name))
        assert not any(secret in shown for secret in secrets), (
            f"the result's {name} holds a secret: {shown!r}"
        )
    assert not any(secret in repr(lost) for secret in secrets), (
        "the result's repr holds a secret"
    )
    assert _calls(tmp_path) == 0

    echoed = call.attempt(SEAT, row, model, "sekrit-P", cwd=tree, timeout=LONG, now=NOW)
    assert (echoed.state, echoed.text, echoed.rc) == ("ok", "sekrit-P", 0), (
        "what the process printed was cut"
    )
    assert "sekrit-P" in echoed.said
    assert _calls(tmp_path) == 1


def test_a_boxs_environment_reaches_the_process_and_never_its_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    call = _call()
    tree = _kit(tmp_path, monkeypatch, "env", "env")
    row = _row(env={"A": "1", "T": "{key}"})
    model = row["models"]["build"]  # type: ignore[index]

    @contextlib.contextmanager
    def box(seat: str) -> Iterator[Wrap]:
        def wrap(cmd: list[str], env: dict[str, str]) -> list[str]:
            env["T"] = "sekrit-T"
            env["Y"] = "2"
            return cmd

        yield wrap

    boxed = call.attempt(SEAT, row, model, "Go.", cwd=tree, timeout=LONG, box=box)
    lines = boxed.text.splitlines()
    for pair in ("A=1", "T=sekrit-T", "Y=2"):
        assert pair in lines, f"{pair} did not reach the process"
    assert not any("sekrit-T" in word for word in _argv(tmp_path, 1))

    # Without a box, an entry still holding `{key}` stays out of the process.
    bare = call.attempt(SEAT, row, model, "Go.", cwd=tree, timeout=LONG)
    names = [line.partition("=")[0] for line in bare.text.splitlines()]
    assert "A" in names
    assert "T" not in names, "an entry holding {key} reached the process"
    assert "Y" not in names
