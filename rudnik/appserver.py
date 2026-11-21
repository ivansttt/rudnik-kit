"""One request to the host's own `codex app-server` (spec 015), which renews a sign-in and reads the account.

The server runs as the host's CLI on the host's login; nothing it prints but the one answer is read or kept.
"""

import contextlib
import json
import os
import selectors
import signal
import subprocess
import time
from collections.abc import Iterator

from rudnik import conf

COMMAND = ("codex", "app-server")
CLIENT = {"name": "rudnik", "version": "1"}
HANDSHAKE_ID = 0
REQUEST_ID = 1
EXIT_GRACE_SECONDS = 2.0
READ_BYTES = 65536
MAX_PENDING_BYTES = 1024 * 1024


def ask(method: str, params: object = None, *, timeout: float = 20) -> object:
    """The result of method, after the handshake; None when the server cannot start, errs or is silent past timeout.

    The server is ended whatever the answer.
    """
    try:
        proc = subprocess.Popen(
            COMMAND,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return None
    try:
        return _exchange(proc, method, params, time.monotonic() + timeout)
    finally:
        _end(proc)


def _exchange(
    proc: subprocess.Popen[bytes], method: str, params: object, deadline: float
) -> object:
    """initialize, its answer, initialized, then the one request and its result."""
    lines = _lines(proc, deadline)
    hello: dict[str, object] = {
        "id": HANDSHAKE_ID,
        "method": "initialize",
        "params": {"clientInfo": CLIENT},
    }
    if not _send(proc, hello):
        return None
    greeted = _answer(lines, HANDSHAKE_ID)
    if greeted is None or "result" not in greeted:
        return None
    request: dict[str, object] = {"id": REQUEST_ID, "method": method, "params": params}
    if not (_send(proc, {"method": "initialized"}) and _send(proc, request)):
        return None
    answer = _answer(lines, REQUEST_ID)
    return None if answer is None else answer.get("result")


def _send(proc: subprocess.Popen[bytes], message: dict[str, object]) -> bool:
    if proc.stdin is None:
        return False
    try:
        _ = proc.stdin.write(json.dumps(message).encode() + b"\n")
        proc.stdin.flush()
    except OSError:
        return False
    return True


def _answer(lines: Iterator[bytes], wanted: int) -> conf.Table | None:
    """The message that answers id wanted; None when the server ends or the clock does first."""
    for line in lines:
        try:
            message: object = json.loads(line)
        except ValueError:
            continue
        if conf.is_table(message) and message.get("id") == wanted:
            return message
    return None


def _lines(proc: subprocess.Popen[bytes], deadline: float) -> Iterator[bytes]:
    """The server's stdout line by line, until it closes, the clock ends or a line outgrows the bound."""
    if proc.stdout is None:
        return
    fd = proc.stdout.fileno()
    pending = b""
    with selectors.DefaultSelector() as selector:
        _ = selector.register(fd, selectors.EVENT_READ)
        while (left := deadline - time.monotonic()) > 0:
            if not selector.select(left):
                continue
            chunk = os.read(fd, READ_BYTES)
            if not chunk:
                return
            *done, pending = (pending + chunk).split(b"\n")
            yield from done
            if len(pending) > MAX_PENDING_BYTES:
                return


def _end(proc: subprocess.Popen[bytes]) -> None:
    """TERM the server's group, KILL it after the grace, and reap it."""
    if proc.stdin is not None:
        with contextlib.suppress(OSError):
            proc.stdin.close()
    for sig in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, sig)
        try:
            _ = proc.wait(timeout=EXIT_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            continue
        break
    if proc.stdout is not None:
        proc.stdout.close()
