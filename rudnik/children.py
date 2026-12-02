"""The children a tick starts and ends (spec 026), out of loop.py (spec 126): who they are by `ps`, and their end."""

import contextlib
import os
import signal
import subprocess
import time
from pathlib import Path

from rudnik import cli, conf, creds, feature, project, sandbox
from rudnik.feature import Feature

END_SECONDS = 10.0
END_POLL_SECONDS = 0.1
PS_SECONDS = 30
ZOMBIE = "Z"
LSTART_WORDS = 5  # Thu Nov 13 10:00:00 2026
ROW_WORDS = 4  # pid ppid pgid stat
# Read against the cwd when relative (conf._home_path): a child started in another folder is given them absolute.
HOME_VARIABLES = ("RUDNIK_STATE", "RUDNIK_CONFIG")

# Every child this process started and has not reaped.
_started: list[subprocess.Popen[bytes]] = []

Listing = dict[int, tuple[str, str, str]]  # pid -> (state, start time, command line)


class Cannot(Exception):
    """`ps` gave no listing, or a child's tree was still there after its kill."""


def adopt(f: Feature, child: object, pid: int, listing: Listing) -> None:
    """Add pid's start time to f's child record, when it has none yet, while f stands unstopped and its child record
    is still the one for pid: a late adoption never brings a child back after a stop."""
    if not conf.is_table(child) or "lstart" in child or pid not in listing:
        return
    with contextlib.suppress(FileNotFoundError), f.hold() as held:
        record = held.get("child")
        if held.get("stopped") is not None or not conf.is_table(record):
            return
        if record.get("pid", pid) != pid:
            return
        held["child"] = {**record, "pid": pid, "lstart": listing[pid][1]}


def ps_listing() -> Listing:
    """Every process `ps` lists: its state, its start time as `ps -o lstart=` gives it and its command line."""
    text = _ps("pid=,stat=,lstart=,args=")
    found: Listing = {}
    for line in text.splitlines():
        words = line.split()
        if len(words) > 2 + LSTART_WORDS and words[0].isdigit():
            started = " ".join(words[2 : 2 + LSTART_WORDS])
            command = " ".join(words[2 + LSTART_WORDS :])
            found[int(words[0])] = (words[1], started, command)
    return found


def _ps(columns: str) -> str:
    """`ps -A -o columns`, at any width: a command line cut at the terminal's width would name no child."""
    try:
        done = subprocess.run(
            ["ps", "-A", "-ww", "-o", columns],
            capture_output=True,
            text=True,
            # A command line need not be UTF-8: one such process must not hide every other.
            errors="replace",
            check=False,
            timeout=PS_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        raise Cannot(f"ps -A -o {columns}: {err}") from err
    if done.returncode != 0:
        raise Cannot(f"ps -A -o {columns}: {cli.one_line(done.stderr)}")
    return done.stdout


def live(f: Feature, child: object, listing: Listing) -> int | None:
    """The pid of f's child while it lives: the recorded pid, listed as no zombie with the recorded start time;
    for a child started with no pid recorded yet, the live process running `step <project> <spec>`; for one with a pid
    and no start time yet, that pid while it runs `step <project> <spec>`: only one runs per spec on a box."""
    if not conf.is_table(child):
        return None
    pid = child.get("pid")
    tail = f" step {f.project} {f.spec}"
    if "pid" not in child:
        found = (
            each
            for each, (state, _, command) in listing.items()
            if command.endswith(tail) and not state.startswith(ZOMBIE)
        )
        return next(found, None)
    if not isinstance(pid, int) or isinstance(pid, bool) or pid not in listing:
        return None
    state, started, command = listing[pid]
    named = (
        started == child.get("lstart") if "lstart" in child else command.endswith(tail)
    )
    return pid if named and not state.startswith(ZOMBIE) else None


def gating(listing: Listing) -> bool:
    """Whether any feature of any project on this box has a gated child running."""
    for name in project.projects():
        for f in feature.features(name):
            with contextlib.suppress(FileNotFoundError):
                status = f.status
                if status.get("step") == "gated" and live(
                    f, status.get("child"), listing
                ):
                    return True
    return False


def spawn(f: Feature, log: Path) -> int:
    """Start `rudnik step <project> <spec>` for f; its pid."""
    return start(["rudnik", "step", f.project, f.spec], f.folder, log).pid


def start(argv: list[str], cwd: Path, log: Path) -> subprocess.Popen[bytes]:
    """Start argv in cwd in its own session, stdin closed, its output appended to log, RUDNIK_STATE and RUDNIK_CONFIG
    made absolute against this process's cwd so they name the folders they name here; never waited for: the loop's
    next tick reaps it (spec 367)."""
    env = os.environ | {
        name: str(Path(os.environ[name]).absolute())
        for name in HOME_VARIABLES
        if os.environ.get(name)
    }
    with log.open("ab") as out:
        child = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    _started.append(child)
    return child


def reap() -> None:
    """Reap every child this process started that has exited."""
    _started[:] = [child for child in _started if child.poll() is None]


def end(f: Feature, child: object) -> None:
    """End f's child of the record child: freeze its tree group by group, kill every group, wait for them; then sweep
    the containers, then the logins its calls left in f's homes."""
    pid = live(f, child, ps_listing())
    if pid is not None:
        _kill_tree(pid)
    _ = sandbox.sweep()
    creds.sweep_homes(f.homes)


def _kill_tree(pid: int) -> None:
    groups: set[int] = set()
    fresh = {pid}
    while fresh:
        for group in fresh:
            _signal(group, signal.SIGSTOP)
        groups |= fresh
        fresh = _groups_below(pid, _rows()) - groups
    for group in groups:
        _signal(group, signal.SIGKILL)
    deadline = time.monotonic() + END_SECONDS
    while any(
        group in groups and not state.startswith(ZOMBIE)
        for _, _, group, state in _rows()
    ):
        if time.monotonic() > deadline:
            raise Cannot(
                f"the tree of child {pid} is still there {END_SECONDS:g} s after KILL"
            )
        time.sleep(END_POLL_SECONDS)
    reap()


def _rows() -> list[tuple[int, int, int, str]]:
    """(pid, ppid, pgid, state) of every process `ps` lists."""
    rows: list[tuple[int, int, int, str]] = []
    for line in _ps("pid=,ppid=,pgid=,stat=").splitlines():
        words = line.split()
        if len(words) == ROW_WORDS and all(word.isdigit() for word in words[:3]):
            rows.append((int(words[0]), int(words[1]), int(words[2]), words[3]))
    return rows


def _groups_below(pid: int, rows: list[tuple[int, int, int, str]]) -> set[int]:
    """The process group of pid and of every process descended from it."""
    below: dict[int, list[int]] = {}
    group_of: dict[int, int] = {}
    for each, parent, group, _ in rows:
        below.setdefault(parent, []).append(each)
        group_of[each] = group
    groups: set[int] = set()
    seen: set[int] = set()
    todo = [pid]
    while todo:
        each = todo.pop()
        if each in seen:
            continue
        seen.add(each)
        if each in group_of:
            groups.add(group_of[each])
        todo.extend(below.get(each, []))
    return groups


def _signal(group: int, number: signal.Signals) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(group, number)
