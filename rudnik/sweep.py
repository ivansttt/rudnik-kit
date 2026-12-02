"""Ending a container and the sweep of what a dead kit process left, out of sandbox.py (spec 129), with the runtime client it calls."""

import json
import os
import re
import select
import shutil
import signal
import subprocess
import time
from pathlib import Path
from typing import cast

END_SECONDS = 10.0
END_POLL_SECONDS = 0.2
WATCH_SECONDS = 0.05
STILL_RUNS = "process {}, a client of a dead owner, still runs {:g} s after SIGKILL"
QUERY_SECONDS = 30.0
# Every container and every client names the kit process that started it, as <pid>-<start>: its start, field 22 of
# /proc/<pid>/stat, tells that process from a later one that took over its pid.
OWNER_LABEL = "rudnik.owner"
OWNER_FORM = re.compile(r"([0-9]+)-([0-9]+)")
STAT_START_FIELD = 22
# /proc/<pid>/stat's fields after the `)` that closes its name begin at field 3, the state.
STAT_FIRST_AFTER_NAME = 3
ZOMBIE = "Z"
# The listing comes as JSON, so a label is read whole: a label is free text, and any cut of plain text could
# change it. Docker's own json joins the labels with commas, so it encodes the name and the one label instead.
OWNER_FORMATS = {
    "podman": "json",
    "docker": '{{json .Names}}\t{{json (.Label "rudnik.owner")}}',
}


class Cannot(Exception):
    """The container runtime could not start or end a container."""


def executable(runtime: str) -> str:
    """The runtime's path, found on the host's PATH: the client's own PATH may be the container's."""
    found = shutil.which(runtime)
    if found is None:
        raise Cannot(f"{runtime} is not on PATH")
    return found


def ask(
    runtime: str, *args: str, within: float = QUERY_SECONDS
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [executable(runtime), *args],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=within,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        raise Cannot(f"{runtime} {args[0]}: {err}") from err


def _listed(runtime: str, name: str, within: float) -> bool:
    """Whether the runtime lists a container of this name, compared whole: its name filter matches a part."""
    answer = ask(
        runtime,
        "ps",
        "--all",
        "--filter",
        f"name={name}",
        "--format",
        "{{.Names}}",
        within=within,
    )
    if answer.returncode != 0:
        raise Cannot(f"{runtime} ps failed: {answer.stderr.strip()}")
    return name in (line.strip() for line in answer.stdout.splitlines())


def end_named(runtime: str, name: str) -> None:
    """rm --force until the runtime no longer lists name; every query and wait inside END_SECONDS.

    Podman's rm waits ten seconds of stop grace before it kills, the whole of END_SECONDS, so it is told none (--time 0);
    docker's rm kills at once and has no --time."""
    removal = (
        ["rm", "--force", "--time", "0"] if runtime == "podman" else ["rm", "--force"]
    )
    deadline = time.monotonic() + END_SECONDS
    while True:
        _ = ask(runtime, *removal, name, within=_left(deadline, runtime, name))
        if not _listed(runtime, name, _left(deadline, runtime, name)):
            return
        time.sleep(min(END_POLL_SECONDS, _left(deadline, runtime, name)))


def end_all(runtime: str, names: list[str]) -> None:
    """End every name, each tried even when one before it could not be ended."""
    failed: list[str] = []
    for name in names:
        try:
            end_named(runtime, name)
        except Cannot as err:
            failed.append(str(err))
    if failed:
        raise Cannot("; ".join(failed))


def _left(deadline: float, runtime: str, name: str) -> float:
    """The seconds left before deadline; none left raises Cannot."""
    left = deadline - time.monotonic()
    if left <= 0:
        raise Cannot(
            f"{runtime} still lists container {name} after {END_SECONDS:g} s of rm --force"
        )
    return left


def sweep_dead(runtime: str) -> list[str]:
    _kill_left_clients()
    answer = ask(
        runtime,
        "ps",
        "--all",
        "--filter",
        f"label={OWNER_LABEL}",
        "--format",
        OWNER_FORMATS[runtime],
    )
    if answer.returncode != 0:
        raise Cannot(f"{runtime} ps failed: {answer.stderr.strip()}")
    dead: list[str] = []
    for name, owner in owners(runtime, answer.stdout):
        judged = _judge(owner) if isinstance(owner, str) else None
        if judged is None:
            raise Cannot(
                f"container {name}: its owner {OWNER_LABEL}={owner!r} cannot be judged alive or dead, so nothing was ended"
            )
        if not judged:
            dead.append(name)
    end_all(runtime, dead)
    return dead


def owners(runtime: str, listing: str) -> list[tuple[str, object]]:
    """Each listed container's name and its owner label as the runtime holds it.

    An empty listing is no containers; any other listing that does not parse raises.
    """
    if not listing.strip():
        return []
    try:
        if runtime == "podman":
            boxes: object = json.loads(listing)
            if not isinstance(boxes, list):
                raise TypeError(f"a {type(boxes).__name__}, not a list")
            pairs = [_podman_pair(box) for box in cast("list[object]", boxes)]
        else:
            # One container a line; JSON escapes every control character, so a line is cut only at its own end.
            rows = [line.split("\t") for line in listing.split("\n") if line]
            pairs = [(json.loads(name), json.loads(owner)) for name, owner in rows]
    except (ValueError, KeyError, IndexError, TypeError) as err:
        raise Cannot(
            f"{runtime} ps listed its containers in a form the sweep cannot read, so nothing was ended: {err}"
        ) from err
    for name, _ in pairs:
        if not isinstance(name, str):
            raise Cannot(
                f"{runtime} ps listed a container named {name!r}, so nothing was ended"
            )
    return [(str(name), owner) for name, owner in pairs]


def _podman_pair(box: object) -> tuple[object, object]:
    """A podman container's name, the first of its Names, and its owner label; None for a label it lacks."""
    if not isinstance(box, dict):
        raise TypeError(f"a listed container is a {type(box).__name__}, not an object")
    entry = cast("dict[str, object]", box)
    names, labels = entry["Names"], entry["Labels"]
    if not isinstance(names, list) or not isinstance(labels, dict):
        raise TypeError(
            f"Names {names!r} or Labels {labels!r} is not a list or an object"
        )
    return cast("list[object]", names)[0], cast("dict[str, object]", labels).get(
        OWNER_LABEL
    )


def _kill_left_clients() -> None:
    """SIGKILL every process whose argv names a dead owner, and wait inside END_SECONDS until each has exited.

    A client whose owner cannot be judged could still create a container, so it raises Cannot before any kill.
    """
    marker = f"{OWNER_LABEL}=".encode()
    left: list[int] = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            argv = Path(f"/proc/{entry}/cmdline").read_bytes().split(b"\0")
        except (FileNotFoundError, ProcessLookupError):
            continue
        except OSError as err:
            raise Cannot(f"cannot read the argv of process {entry}: {err}") from err
        owners = [
            arg[len(marker) :].decode(errors="replace")
            for arg in argv
            if arg.startswith(marker)
        ]
        judged = [_judge(owner) for owner in owners]
        if None in judged:
            unjudged = owners[judged.index(None)]
            raise Cannot(
                f"process {entry}: its owner {OWNER_LABEL}={unjudged!r} cannot be judged alive or dead, so nothing was ended"
            )
        if False in judged:
            left.append(int(entry))
    for pid in left:
        _kill_and_wait(pid)


def _kill_and_wait(pid: int) -> None:
    if not hasattr(os, "pidfd_open"):
        _kill_and_watch(pid)
        return
    try:
        handle = os.pidfd_open(pid)
    except ProcessLookupError:
        return
    except OSError as err:
        raise Cannot(f"cannot reach process {pid} to end it: {err}") from err
    try:
        signal.pidfd_send_signal(handle, signal.SIGKILL)
        # A pidfd reads as ready once its process has exited, a zombie included.
        waiting = select.poll()
        waiting.register(handle, select.POLLIN)
        if not waiting.poll(int(END_SECONDS * 1000)):
            raise Cannot(STILL_RUNS.format(pid, END_SECONDS))
    except ProcessLookupError:
        return
    except OSError as err:
        raise Cannot(f"cannot end process {pid}: {err}") from err
    finally:
        os.close(handle)


def _kill_and_watch(pid: int) -> None:
    """Without os.pidfd_open (some CPython builds): SIGKILL, then read the stat inside END_SECONDS until gone, a zombie or reused."""
    unread = f"cannot read /proc/{pid}/stat to end process {pid}"
    try:
        before = _stat(pid)
    except (FileNotFoundError, ProcessLookupError):
        return
    except OSError as err:
        raise Cannot(unread) from err
    if before is None:
        raise Cannot(unread)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        return
    except OSError as err:
        raise Cannot(f"cannot end process {pid}: {err}") from err
    deadline = time.monotonic() + END_SECONDS
    while time.monotonic() < deadline:
        try:
            if (now := _stat(pid)) is None or now[0] == ZOMBIE or now[1] != before[1]:
                return
        except (FileNotFoundError, ProcessLookupError):
            return
        except OSError as err:
            raise Cannot(unread) from err
        if (left := deadline - time.monotonic()) > 0:
            time.sleep(min(WATCH_SECONDS, left))
    raise Cannot(STILL_RUNS.format(pid, END_SECONDS))


def me() -> str:
    """This process as an owner: <pid>-<start>."""
    pid = os.getpid()
    stat = _stat(pid)
    if stat is None:
        raise Cannot(f"cannot read /proc/{pid}/stat to name this process as an owner")
    return f"{pid}-{stat[1]}"


def _judge(owner: str) -> bool | None:
    """True when the owner <pid>-<start> is alive, False when it is dead, None when it cannot be judged."""
    form = OWNER_FORM.fullmatch(owner)
    if form is None:
        return None
    try:
        pid, start = int(form[1]), int(form[2])
        stat = _stat(pid)
    except (FileNotFoundError, ProcessLookupError):
        return False
    except (OSError, ValueError):
        return None
    if stat is None:
        return None
    state, its_start = stat
    return state != ZOMBIE and its_start == start


def _stat(pid: int) -> tuple[str, int] | None:
    """The state and start of /proc/<pid>/stat, or None when it does not parse; a failed read raises OSError."""
    text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    fields = text.rpartition(")")[2].split()
    index = STAT_START_FIELD - STAT_FIRST_AFTER_NAME
    if len(fields) <= index or not (
        fields[index].isascii() and fields[index].isdigit()
    ):
        return None
    return fields[0], int(fields[index])
