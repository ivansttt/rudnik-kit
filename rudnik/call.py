"""One model on one seat, and exactly how it ended: the kit's one door to a model (spec 007).

No other code starts a model, so a rule in `before` holds for every caller alike. A key stays out of
a Result by never reaching the process (the short environment, the box's one credential), not by
rewriting what the process printed: `text` and `said` are its own words, which the state is read from.
"""

import contextlib
import importlib
import os
import re
import signal
import subprocess
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from pathlib import Path

from rudnik import conf, local, quota

GRACE_SECONDS = 5
POLL_SECONDS = 0.1
SAID_TAIL_CHARS = 2000
ARG_PROMPT_LIMIT_BYTES = 100 * 1024
# XDG_RUNTIME_DIR: a boxed call's process is the runtime client, and rootless podman needs it (sandbox._client_env).
HOST_ENV = ("PATH", "HOME", "LANG", "XDG_RUNTIME_DIR")
KEY_FIELD = "{key}"
# Quota first: a spent plan often also says "rate limit".
WORDS = (
    ("quota", "quota"),
    ("throttle", "throttled"),
    ("logged_out", "login"),
    ("refused", "refused"),
)
UNTIL_STATES = ("quota", "throttled")


@dataclass(frozen=True)
class Result:
    state: str
    text: str
    said: str
    seconds: float
    rc: int | None
    until: float | None = None
    # The session the seat holds after the call: the id read from stderr, else the one it was given.
    session: str | None = None


Row = dict[str, object]
Wrap = Callable[[list[str], dict[str, str]], list[str]]
Box = Callable[[str], AbstractContextManager[Wrap]]
Door = Callable[[str, float], Result | None]


def _metered(seat: str, now: float) -> Result | None:
    """quota's door (spec 030) as a Result: a call it holds starts no process.

    attempt asks it after every door in `before`, not from that list (spec 015 pins `before` to the
    login door): last, so a call another door holds takes none of a key's day.
    """
    held = quota.door(seat, now)
    if held is None:
        return None
    return Result(held.state, "", held.said, 0.0, None, held.until)


before: list[Door] = []


def _words(table: Row, key: str, fill: str, value: str) -> list[str]:
    words = table.get(key)
    if not isinstance(words, list):
        return []
    return [str(word).replace(fill, value) for word in words]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]


def own_id(row: Row) -> str | None:
    """The row's `session.id` pattern, for a CLI that makes its own session id; None when it takes the kit's."""
    sessions = row.get("session")
    pattern = sessions.get("id") if conf.is_table(sessions) else None
    return pattern if isinstance(pattern, str) else None


def _session_after(
    row: Row, session: tuple[str, bool] | None, err: str | None
) -> str | None:
    """The id the seat holds once the call ends; err is the call's stderr, None when no process ran.

    Only stderr is read, where the CLI writes its header: stdout is the model's answer, which may quote an id.
    """
    pattern = own_id(row)
    found = re.search(pattern, err) if pattern is not None and err is not None else None
    if found is not None:
        return found.group(1)
    if session is None:
        return None
    given, start = session
    if not start:
        return given
    return given if pattern is None and err is not None else None


def _by_arg(row: Row) -> bool:
    return row.get("prompt") == "arg"


def _check_prompt(row: Row, prompt: str) -> None:
    size = len(prompt.encode())
    if _by_arg(row) and size > ARG_PROMPT_LIMIT_BYTES:
        raise ValueError(
            f"a prompt of {size} bytes is over the {ARG_PROMPT_LIMIT_BYTES}-byte bound for an argument"
        )


def _command(
    seat: str,
    row: Row,
    model: str,
    prompt: str,
    session: tuple[str, bool] | None,
    effort: str | None,
) -> list[str]:
    cmd = _words(row, "command", "{model}", model)
    if not cmd:
        raise ValueError(f"seat {seat!r}: its row has no command")
    if effort is not None:
        cmd += _words(row, "effort", "{effort}", effort)
    sessions = row.get("session")
    if session is not None and conf.is_table(sessions):
        cmd += _words(sessions, "start" if session[1] else "resume", "{id}", session[0])
    if _by_arg(row):
        cmd.append(prompt)
    return cmd


def _row_env(row: Row) -> dict[str, str]:
    """The row's `env` as written, `{key}` still in it."""
    extra = row.get("env")
    return {k: str(v) for k, v in extra.items()} if conf.is_table(extra) else {}


def _env(row: Row) -> dict[str, str]:
    """HOST_ENV and the row's own; a `{key}` entry is the box's to fill (spec 014), so left out here."""
    env = {name: os.environ[name] for name in HOST_ENV if name in os.environ}
    env.update({k: v for k, v in _row_env(row).items() if KEY_FIELD not in v})
    return env


def _signal(group: int, sig: signal.Signals) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(group, sig)


def _group_runs(group: int) -> bool:
    try:
        os.killpg(group, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def _end_group(proc: subprocess.Popen[bytes]) -> None:
    """TERM what is left of the call's process group, KILL it GRACE_SECONDS later."""
    _signal(proc.pid, signal.SIGTERM)
    deadline = time.monotonic() + GRACE_SECONDS
    while _group_runs(proc.pid):
        _ = proc.poll()  # reap the leader: a zombie still counts as a member
        if time.monotonic() >= deadline:
            _signal(proc.pid, signal.SIGKILL)
            return
        time.sleep(POLL_SECONDS)


def _wait(
    proc: subprocess.Popen[bytes], data: bytes | None, timeout: float
) -> tuple[bytes, bytes] | None:
    """Both outputs when the call ends by itself; None at the clock, or when the leader exited but a child holds its pipes."""
    deadline = time.monotonic() + timeout
    while (left := deadline - time.monotonic()) > 0:
        try:
            return proc.communicate(data, timeout=min(POLL_SECONDS, left))
        except subprocess.TimeoutExpired:
            data = None  # the first call took the prompt; a later one carries on writing it
            if proc.poll() is not None:
                return None
    return None


def _leftover(proc: subprocess.Popen[bytes]) -> tuple[bytes, bytes]:
    """What the pipes still hold once the group has ended."""
    try:
        return proc.communicate(timeout=GRACE_SECONDS)
    except subprocess.TimeoutExpired as err:
        # A process that left the group still holds the pipes: the box's exit ends it.
        out: object = err.output
        said: object = err.stderr
        return (
            out if isinstance(out, bytes) else b"",
            said if isinstance(said, bytes) else b"",
        )


def _run(
    cmd: list[str], env: dict[str, str], data: bytes | None, cwd: Path, timeout: float
) -> tuple[int | None, bytes, bytes]:
    """(rc, stdout, stderr) of cmd in its own process group, rc None at the clock; none of the group outlives it."""
    with subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL if data is None else subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    ) as proc:
        try:
            output = _wait(proc, data, timeout)
            timed_out = output is None and proc.poll() is None
        finally:
            _end_group(proc)
        out, err = _leftover(proc) if output is None else output
        return None if timed_out else proc.returncode, out, err


def _state(row: Row, rc: int | None, text: str, said: str) -> str:
    # An answer that succeeded is not read for words: it may quote a "usage limit" itself.
    if rc == 0 and text.strip():
        return "ok"
    for key, state in WORDS:
        pattern = row.get(key)
        if isinstance(pattern, str) and re.search(pattern, said):
            return state
    return "failed"


def _reason(error: OSError) -> str:
    return os.strerror(error.errno) if error.errno is not None else type(error).__name__


def _same(cmd: list[str], env: dict[str, str]) -> list[str]:
    del env
    return cmd


def attempt(
    seat: str,
    row: Row,
    model: str,
    prompt: str,
    *,
    cwd: Path,
    timeout: float,
    box: Box | None = None,
    session: tuple[str, bool] | None = None,
    effort: str | None = None,
    now: float | None = None,
) -> Result:
    """Run model on seat with prompt and say how it ended; nothing of the call runs once this returns."""
    at = time.time() if now is None else now
    _check_prompt(row, prompt)
    # Before the doors: a row that cannot run must not take one of a key's calls. A `url` seat runs no command.
    asked = local.asks(row)
    cmd = [] if asked else _command(seat, row, model, prompt, session, effort)
    for door in (*before, _metered):
        held = door(seat, at)
        if held is not None:
            return replace(held, session=_session_after(row, session, None))
    env = _env(row)
    data = None if _by_arg(row) else prompt.encode()
    started = time.monotonic()
    if asked:
        rc, out, err = local.ask(row, model, prompt, timeout)
    else:
        with box(seat) if box else contextlib.nullcontext(_same) as wrap:
            given = _row_env(row)
            ran = wrap(cmd, given)
            # What the box filled reaches the process by its environment, never its command (spec 014).
            env.update({k: v for k, v in given.items() if KEY_FIELD not in v})
            try:
                rc, out, err = _run(ran, env, data, cwd, timeout)
            except OSError as error:
                # Exactly the first word and the reason: the error's own message and filename may
                # name the rest of the command or the cwd.
                said = f"{ran[0]}: {_reason(error)}"
                kept = _session_after(row, session, None)
                return Result(
                    "failed", "", said, time.monotonic() - started, None, None, kept
                )
    seconds = time.monotonic() - started
    text = out.decode(errors="replace")
    header = err.decode(errors="replace")
    kept = _session_after(row, session, header)
    said = header + "\n" + text[-SAID_TAIL_CHARS:]
    if rc is None:
        return Result("timeout", text, said, seconds, None, None, kept)
    state = _state(row, rc, text, said)
    wait = quota.reset_in(said, at) if state in UNTIL_STATES else None
    until = None if wait is None else at + wait
    return Result(state, text, said, seconds, rc, until, kept)


# The doors are loaded with the door they guard: creds adds its own (spec 015) once Result and `before` exist above,
# so no caller of attempt passes without them for want of an import.
_ = importlib.import_module("rudnik.creds")
