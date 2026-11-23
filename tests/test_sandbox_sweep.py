"""Spec 46: a container ends with what started it. Each names its owner, and a dead owner's are ended before the next starts.

The runtime is test_sandbox's fake. Here a wrapper stands in front of it. At each `ps` it records whether the
processes the test watches are still running, so the order of the kill and the listing can be seen.
"""

import builtins
import errno
import io
import json
import os
import signal
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import kit
from test_sandbox import Runtime, _removes, _sub

from rudnik import conf, sandbox, sweep

OWNER = "rudnik.owner"
IMAGE = "rudnik:test"
LONG = 300
WAIT_SECONDS = 15.0

# In front of the fake: at a `ps` it writes, for each pid in watch.json, whether that process still runs (its
# /proc entry is there and its state is not Z). Then it hands the call to the fake unchanged.
WATCHER = r"""#!{python}
import json, os, sys
from pathlib import Path

HOME = Path({home!r})
words = [a for a in sys.argv[1:] if not a.startswith("-")]
if words[:1] == ["container"]:
    words = words[1:]


def running(pid):
    try:
        stat = Path(f"/proc/{{pid}}/stat").read_text()
    except OSError:
        return False
    return stat.rpartition(")")[2].split()[0] != "Z"


if words[:1] == ["ps"]:
    watch = HOME / "watch.json"
    pids = json.loads(watch.read_text()) if watch.exists() else []
    with open(HOME / "seen.jsonl", "a") as seen:
        seen.write(json.dumps({{str(pid): running(pid) for pid in pids}}) + "\n")
os.execv({python!r}, [{python!r}, str(HOME / "fake.py"), *sys.argv[1:]])
"""


class Watched(Runtime):
    """The fake runtime with the watcher in front of it."""

    def __init__(self, tmp: Path) -> None:
        super().__init__(tmp)
        fake = tmp / "bin" / "podman"
        (self.home / "fake.py").write_text(
            fake.read_text(encoding="utf-8"), encoding="utf-8"
        )
        for tool in ("podman", "docker"):
            front = tmp / "bin" / tool
            front.write_text(
                WATCHER.format(python=sys.executable, home=str(self.home)),
                encoding="utf-8",
            )
            front.chmod(0o755)

    def seed(self, owners: dict[str, str]) -> None:
        """The runtime lists exactly these containers, each labelled with its owner, and has been asked nothing."""
        boxes = {
            name: {
                "id": f"{n:064x}",
                "labels": {OWNER: owner},
                "pid": None,
                "after_rm": None,
            }
            for n, (name, owner) in enumerate(owners.items(), start=0xBEEF)
        }
        (self.home / "state.json").write_text(json.dumps(boxes), encoding="utf-8")
        (self.home / "calls.jsonl").unlink(missing_ok=True)

    def watch(self, *pids: int) -> None:
        (self.home / "watch.json").write_text(json.dumps(pids), encoding="utf-8")

    def seen(self) -> list[dict[str, bool]]:
        """Each `ps`: whether each watched pid was still running when it was asked."""
        path = self.home / "seen.jsonl"
        if not path.exists():
            return []
        return [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]

    def removed(self) -> list[list[str]]:
        return [call for call in self.calls() if _sub(call) == "rm"]

    def started(self) -> list[list[str]]:
        return [call for call in self.calls() if _sub(call) == "run"]


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The kit's home for this process, on podman, with build and gate limits."""
    for name, value in kit.home(tmp_path).items():
        monkeypatch.setenv(name, value)
    conf.write_found(
        {
            "image": IMAGE,
            "image_from": "debian:stable-slim",
            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
            "limits": {
                "slots": 1,
                "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60},
                "build": {"mem_gb": 3, "cpus": 1, "minutes": 30},
            },
        }
    )
    return tmp_path


def _start(pid: int | str) -> int:
    """Field 22 of /proc/<pid>/stat: the process's start in clock ticks since boot."""
    stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    return int(stat.rpartition(")")[2].split()[22 - 3])


def _me() -> str:
    return f"{os.getpid()}-{_start('self')}"


def _labelled(line: list[str]) -> list[str]:
    """Every value the line passes as the two arguments `--label` <value>, before the image."""
    upto = line.index(IMAGE) if IMAGE in line else len(line)
    return [line[i + 1] for i in range(upto - 1) if line[i] == "--label"]


def _gone_owner() -> str:
    """The owner label of a process that has started and exited."""
    child = subprocess.Popen(["sleep", str(LONG)], stdin=subprocess.DEVNULL)
    try:
        owner = f"{child.pid}-{_start(child.pid)}"
    finally:
        child.kill()
        _ = child.wait()
    return owner


def _tree() -> tuple[Path, Path]:
    tree = conf.state_dir() / "trees" / "one"
    tree.mkdir(parents=True, exist_ok=True)
    return tree.resolve(), conf.state_dir() / "sweep.log"


def _ended_before_start(runtime: Watched, *names: str) -> None:
    calls = runtime.calls()
    first_run = next(
        (i for i, call in enumerate(calls) if _sub(call) == "run"), len(calls)
    )
    for name in names:
        ended = [i for i, call in enumerate(calls) if _removes(call, name)]
        assert ended and ended[0] < first_run, (name, calls)


def _deny_reading(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    """Any open of path, by any of Python's ways to open a file, raises PermissionError."""

    def denied(file: object) -> bool:
        return isinstance(file, str | bytes | os.PathLike) and os.fsdecode(file) == path  # pyright: ignore[reportUnknownArgumentType]

    def refuse() -> PermissionError:
        return PermissionError(errno.EACCES, os.strerror(errno.EACCES), path)

    def guarded(real: Callable[..., object]) -> Callable[..., object]:
        def opener(file: object, *args: object, **kwargs: object) -> object:
            if denied(file):
                raise refuse()
            return real(file, *args, **kwargs)

        return opener

    for owner in (builtins, io, os):
        monkeypatch.setattr(owner, "open", guarded(owner.open))
    for method in ("open", "read_text", "read_bytes"):
        monkeypatch.setattr(Path, method, guarded(getattr(Path, method)))


def test_a_container_whose_owner_is_gone_is_ended_before_the_next_starts(
    box: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = Watched(box)
    tree, log = _tree()
    me = _me()
    mine = f"{OWNER}={me}"

    # The line command gives names this process, start and all, as the owner of its container and its client.
    assert mine in _labelled(sandbox.command(["true"], tree, "gate")), mine

    # sweep ends the containers of a gone process and of this pid with another start, leaves this process's own,
    # and returns the names it ended.
    another_start = f"{os.getpid()}-{_start('self') + 1}"
    runtime.seed(
        {
            "rudnik-build-gone": _gone_owner(),
            "rudnik-build-reused": another_start,
            "rudnik-build-mine": me,
        }
    )
    assert sorted(sandbox.sweep()) == ["rudnik-build-gone", "rudnik-build-reused"]
    assert not any(_removes(call, "rudnik-build-mine") for call in runtime.calls())

    # run sweeps the same way before it starts its own container, and that container carries this owner.
    runtime.seed(
        {
            "rudnik-gate-gone": _gone_owner(),
            "rudnik-gate-reused": another_start,
            "rudnik-gate-mine": me,
        }
    )
    assert sandbox.run(["true"], tree, "gate", timeout=30, log=log) == 0
    _ended_before_start(runtime, "rudnik-gate-gone", "rudnik-gate-reused")
    assert not any(_removes(call, "rudnik-gate-mine") for call in runtime.calls())
    started = runtime.started()
    assert len(started) == 1 and mine in _labelled(started[0]), started
    assert "rudnik-gate-mine" in runtime.known()

    # Entering a wrapper sweeps before its block runs, and each line wrap gives carries this owner.
    runtime.seed(
        {
            "rudnik-read-gone": _gone_owner(),
            "rudnik-read-reused": another_start,
            "rudnik-read-mine": me,
        }
    )
    with sandbox.wrapper(tree, "build") as wrap:
        _ended_before_start(runtime, "rudnik-read-gone", "rudnik-read-reused")
        assert not any(_removes(call, "rudnik-read-mine") for call in runtime.calls())
        assert mine in _labelled(wrap(["true"], {"LANG": "C.UTF-8"}))

    # An owner that cannot be judged is never taken as dead: sweep, run and wrapper raise Cannot naming its
    # container and label, and end nothing and start nothing. First a label that is not <pid>-<start>.
    runtime.seed({"rudnik-gate-dead": _gone_owner(), "rudnik-gate-unjudged": "garbage"})
    with pytest.raises(sandbox.Cannot) as cannot:
        _ = sandbox.sweep()
    assert "rudnik-gate-unjudged" in str(cannot.value) and "garbage" in str(
        cannot.value
    )
    with pytest.raises(sandbox.Cannot, match="rudnik-gate-unjudged"):
        _ = sandbox.run(["true"], tree, "gate", timeout=30, log=log)
    with (
        pytest.raises(sandbox.Cannot, match="rudnik-gate-unjudged"),
        sandbox.wrapper(tree, "gate"),
    ):
        pytest.fail("a wrapper whose sweep could not judge an owner ran its block")
    assert runtime.removed() == [] and runtime.started() == [], runtime.calls()
    assert "rudnik-gate-dead" in runtime.known()

    # Then a well-formed owner, alive, whose stat cannot be read.
    living = subprocess.Popen(["sleep", str(LONG)], stdin=subprocess.DEVNULL)
    try:
        hidden = f"{living.pid}-{_start(living.pid)}"
        runtime.seed({"rudnik-gate-dead": _gone_owner(), "rudnik-gate-hidden": hidden})
        with monkeypatch.context() as patch:
            _deny_reading(patch, f"/proc/{living.pid}/stat")
            with pytest.raises(sandbox.Cannot) as cannot:
                _ = sandbox.sweep()
            assert "rudnik-gate-hidden" in str(cannot.value) and hidden in str(
                cannot.value
            )
            with pytest.raises(sandbox.Cannot, match="rudnik-gate-hidden"):
                _ = sandbox.run(["true"], tree, "gate", timeout=30, log=log)
        assert runtime.removed() == [] and runtime.started() == [], runtime.calls()
        assert "rudnik-gate-dead" in runtime.known()
    finally:
        living.kill()
        _ = living.wait()

    # With no sandbox, sweep asks no runtime and ends nothing.
    runtime.seed({"rudnik-gate-dead": _gone_owner()})
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    assert sandbox.sweep() == []
    assert runtime.calls() == []


def test_a_dead_owners_client_is_killed_before_the_listing(
    box: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = Watched(box)
    # `& wait` keeps sh itself running with the label in its argv: a lone `sleep` would be exec'd in sh's place.
    script = f"sleep {LONG} & wait"
    dead_owner = f"{os.getpid()}-{_start('self') + 1}"
    orphan = subprocess.Popen(
        ["sh", "-c", script, "x", "--label", f"{OWNER}={dead_owner}"],
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )
    own = subprocess.Popen(
        ["sh", "-c", script, "x", "--label", f"{OWNER}={_me()}"],
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )
    orphans = [orphan]
    try:
        runtime.watch(orphan.pid, own.pid)
        runtime.seed({})

        assert sandbox.sweep() == []

        # The orphaned client was killed, and was no longer running when the runtime was asked for its list.
        assert orphan.wait(timeout=WAIT_SECONDS) == -signal.SIGKILL
        seen = runtime.seen()
        assert seen, runtime.calls()
        assert all(not one[str(orphan.pid)] for one in seen), seen
        # A client of this living process is left alone.
        assert own.poll() is None
        assert all(one[str(own.pid)] for one in seen), seen

        # The same case on a Python without os.pidfd_open (some managed CPython builds): the client still ends.
        monkeypatch.delattr(os, "pidfd_open", raising=False)
        second = subprocess.Popen(
            ["sh", "-c", script, "x", "--label", f"{OWNER}={dead_owner}"],
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
        orphans.append(second)
        runtime.watch(second.pid, own.pid)
        runtime.seed({})
        before = len(runtime.seen())

        assert sandbox.sweep() == []

        assert second.wait(timeout=WAIT_SECONDS) == -signal.SIGKILL
        seen = runtime.seen()[before:]
        assert seen, runtime.calls()
        assert all(not one[str(second.pid)] for one in seen), seen
        assert own.poll() is None
        assert all(one[str(own.pid)] for one in seen), seen
    finally:
        for process in (*orphans, own):
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            _ = process.wait()


def test_the_pidless_watch_never_sleeps_past_its_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Spec 237: without os.pidfd_open, a client still in state D after SIGKILL, each read of its stat 0.02 s long.

    No sleep ends past the kill + END_SECONDS, no read starts at or past it, and Cannot comes at most one read past it.
    """
    pid, start, read_seconds = 424242, 4242, 0.02
    clock = {"now": 1000.0}
    killed: list[float] = []
    reads: list[float] = []
    sleeps: list[float] = []

    def monotonic() -> float:
        return clock["now"]

    def sleep(seconds: float) -> None:
        if seconds < 0:
            raise ValueError("sleep length must be non-negative")
        clock["now"] += seconds
        sleeps.append(clock["now"])

    def kill(target: int, sig: int) -> None:
        assert (target, sig) == (pid, signal.SIGKILL)
        killed.append(clock["now"])

    def stat(target: int) -> tuple[str, int]:
        assert target == pid
        reads.append(clock["now"])
        clock["now"] += read_seconds
        return "D", start

    class Faked:
        """The module's own time and os, so nothing outside rudnik.sweep sees the fakes."""

        def __init__(self, **names: object) -> None:
            self.__dict__.update(names)

    # Its os has no pidfd_open, so the wait takes the fallback that watches the stat.
    monkeypatch.setattr(sweep, "time", Faked(monotonic=monotonic, sleep=sleep))
    monkeypatch.setattr(sweep, "os", Faked(kill=kill))
    monkeypatch.setattr(sweep, "_stat", stat)

    with pytest.raises(sweep.Cannot) as cannot:
        sweep._kill_and_wait(pid)  # pyright: ignore[reportPrivateUsage]

    assert str(cannot.value) == sweep.STILL_RUNS.format(pid, sweep.END_SECONDS)
    assert len(killed) == 1, killed
    deadline = killed[0] + sweep.END_SECONDS
    watched = [at for at in reads if at >= killed[0]]
    assert watched and sleeps, (reads, sleeps)
    late_sleeps = [end - killed[0] for end in sleeps if end > deadline + 1e-9]
    assert not late_sleeps, (sweep.END_SECONDS, late_sleeps)
    late_reads = [at - killed[0] for at in watched if at >= deadline]
    assert not late_reads, (sweep.END_SECONDS, late_reads)
    # Cannot comes once the deadline is reached, and at most the one read in flight past it.
    assert deadline - 1e-9 <= clock["now"] <= deadline + read_seconds + 1e-9, (
        sweep.END_SECONDS,
        clock["now"] - killed[0],
    )


def test_the_pidless_watch_ends_without_a_sleep_once_a_read_crosses_its_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A watch read of a client in state D that ends past kill + END_SECONDS gives Cannot, no sleep after it."""
    pid, start, overrun = 424243, 4243, 0.02
    clock = {"now": 500.0}
    killed: list[float] = []
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(clock["now"])
        clock["now"] += seconds

    def kill(target: int, sig: int) -> None:
        killed.append(clock["now"])
        assert (target, sig) == (pid, signal.SIGKILL), (target, sig)

    def stat(target: int) -> tuple[str, int]:
        assert target == pid
        if killed:
            clock["now"] = killed[0] + sweep.END_SECONDS + overrun
        return "D", start

    # No pidfd_open in this os, so the wait takes the fallback that watches the stat.
    monkeypatch.setattr(sweep, "_stat", stat)
    monkeypatch.setattr(sweep, "os", SimpleNamespace(kill=kill))
    fake_time = SimpleNamespace(monotonic=lambda: clock["now"], sleep=sleep)
    monkeypatch.setattr(sweep, "time", fake_time)

    with pytest.raises(sweep.Cannot) as cannot:
        sweep._kill_and_wait(pid)  # pyright: ignore[reportPrivateUsage]

    assert len(killed) == 1, killed
    assert str(cannot.value) == sweep.STILL_RUNS.format(pid, sweep.END_SECONDS)
    assert sleeps == [], [at - killed[0] for at in sleeps]
    assert clock["now"] == pytest.approx(killed[0] + sweep.END_SECONDS + overrun)
