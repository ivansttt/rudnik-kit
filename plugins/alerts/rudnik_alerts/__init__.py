"""Tell the phone of each stop and planner question; `rudnik alerts --test` sends one message.

Spec 114. Delivery is at least once: a POST whose answer is lost, or a death between a 2xx and saving it, sends that message again.
A record becomes a message once, and a message a server answered 2xx is never sent again."""

import base64
import contextlib
import http.client
import importlib
import json
import os
import socket
import threading
from http import HTTPStatus
from pathlib import Path
from urllib.parse import SplitResult, urlsplit, urlunsplit

from rudnik import cli, conf, feature, seats

from . import fleet

OFF = "RUDNIK_NO_ALERTS"
ROUND_MOST = 20
TIMEOUT_SECONDS = 10
CLOSE_GRACE_SECONDS = 1
CONNECTIONS = {"http": http.client.HTTPConnection, "https": http.client.HTTPSConnection}
Message = tuple[str, str, str]  # title, body, priority
MACHINE = frozenset({"no-commit", "no-review", "no-verdict", "cannot-check"})
DEAD_FAILS = 3  # sends not taken in a row before tick waits for a new message


def tick(project_name: str) -> None:
    """Queue the new records' messages, send the queue oldest first until one is not taken, then the fleet's alarms."""
    if not _config()[0]:
        return
    read = fleet.cards(project_name)
    path = conf.state_dir() / project_name / "alerts" / "state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with conf.locked(path):
        records = feature.records(project_name)
        cursor, queue, fails = _read(path, len(records))
        fresh = [_message(project_name, record) for record in records[cursor:]]
        fresh = [each for each in fresh if each and all(each)]
        queue, fails = queue + fresh, 0 if fresh else fails
        _write(path, len(records), queue, fails)
        for _ in range(0 if fails >= DEAD_FAILS else min(ROUND_MOST, len(queue))):
            taken = post(*queue[0])
            queue, fails = (queue[1:], 0) if taken else (queue, fails + 1)
            _write(path, len(records), queue, fails)
            if not taken:
                break
        held = fails >= DEAD_FAILS  # also when this tick's refusal made it dead
        fleet.sound(project_name, path, read, (lambda *_: False) if held else post)


def main(args: list[str]) -> int:
    if args not in ([], ["--test"]):
        raise cli.Refused("usage: rudnik alerts [--test]")
    if not args:
        states = [
            _read(path, 0)[1:] for path in conf.state_dir().glob("*/alerts/state.json")
        ]
        unsent = sum(len(queue) for queue, fails in states if fails >= DEAD_FAILS)
        queued = sum(len(queue) for queue, _ in states)
        said, code = (f"unsent {unsent}" if unsent else f"{queued} queued"), 0
    elif os.environ.get(OFF) is not None:
        said, code = f"alerts are off: {OFF} is set", 1
    elif missing := unset():
        said, code = missing, 1
    else:
        code = 0 if post("rudnik: a test message", "rudnik: a test message") else 1
        said = "the test message was " + ("not taken" if code else "taken")
    print(f"rudnik alerts: {said}")
    return code


def unset() -> str | None:
    """The lines to add for an alert to be sent (doctor, spec 219); None with a url, or muted on purpose by RUDNIK_NO_ALERTS."""
    if _config()[0] or os.environ.get(OFF) is not None:
        return None
    return f'no alert is sent: add a line url = "https://ntfy.sh/<topic>" under an [alerts] line in {conf.mine_path()}'


def post(title: str, body: str, priority: str = "high") -> bool:
    """POST one message to the [alerts] url; True when a server answered 2xx. Nothing is sent while RUDNIK_NO_ALERTS is set.
    A high one taken goes by Web Push too, to each phone the board keeps (spec 364); a low one rings no phone."""
    url, token = _config()
    if os.environ.get(OFF) is not None or not url:
        return False
    try:
        parts = urlsplit(url)
    except ValueError as err:
        raise ValueError(f"[alerts] url {url!r} is not a URL") from err
    if parts.scheme not in CONNECTIONS or _header(url) != url:
        raise ValueError(f"[alerts] url {url!r} is not a plain ASCII http(s) URL")
    headers = {"Title": _header(title), "Priority": priority, "Tags": "rudnik"}
    if token:
        value = seats.secret(token)
        if not value or _header(value) != value:
            raise ValueError(f"[alerts] token {token} is unset or not plain ASCII")
        headers["Authorization"] = f"Bearer {value}"
    taken = _exchange(parts, body.encode("utf-8"), headers)
    if taken and priority == "high":
        with contextlib.suppress(ImportError):
            importlib.import_module("rudnik_board.webpush").send(title, body)
    return taken


def _exchange(url: SplitResult, body: bytes, headers: dict[str, str]) -> bool:
    """The POST, True on a 2xx, all within TIMEOUT_SECONDS: a socket timeout bounds each read but not the answer, so a
    server trickling bytes is cut off by shutting the socket under the worker. http.client follows no redirect."""
    connection = CONNECTIONS[url.scheme](url.netloc, timeout=TIMEOUT_SECONDS)
    target = urlunsplit(("", "", url.path or "/", url.query, ""))
    taken: list[bool] = []
    cancelled = threading.Event()

    def run() -> None:
        try:
            connection.connect()
            if not cancelled.is_set():
                connection.request("POST", target, body, headers)
                status = connection.getresponse().status
                taken.append(HTTPStatus.OK <= status < HTTPStatus.MULTIPLE_CHOICES)
        except (OSError, http.client.HTTPException):
            taken.append(False)
        finally:
            connection.close()

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(TIMEOUT_SECONDS - CLOSE_GRACE_SECONDS)
    if worker.is_alive():
        cancelled.set()  # a worker still resolving the host then sends nothing
        if (sock := connection.sock) is not None:
            with contextlib.suppress(OSError):  # the worker closed it meanwhile
                sock.shutdown(socket.SHUT_RDWR)
        worker.join(CLOSE_GRACE_SECONDS)
    return taken == [True]


def _header(text: str) -> str:
    """text as it is when printable ASCII, else as an RFC 2047 word, which ntfy decodes: http.client sends only latin-1."""
    word = base64.b64encode(text.encode("utf-8")).decode("ascii")
    return text if text.isascii() and text.isprintable() else f"=?UTF-8?B?{word}?="


def _message(project_name: str, record: dict[str, object]) -> Message | None:
    """The message a record owes the owner, None for one that needs no owner; never a why or a question's words. A stop
    of the machine wants a box mended, not the owner's judgment: it comes low, which ntfy shows without a sound."""
    spec, kind, code = record.get("spec"), record.get("kind"), record.get("code")
    if kind == "stop" and spec and code not in (None, "", "by-hand"):
        title = f"{project_name}: {spec} stopped ({code})"
        return title, f"rudnik retry {spec}", "low" if code in MACHINE else "high"
    if kind == "cut" and record.get("question") is not None:
        return f"{project_name}: the planner asks a question", "rudnik status", "high"
    return None


def _read(path: Path, end: int) -> tuple[int, list[Message], int]:
    """The cursor, the queue (a [title, body] from before spec 166 goes high) and the sends not taken in a row (spec
    189); a first tick starts at the ledger's end."""
    if not path.is_file():
        return end, [], 0
    state = json.loads(path.read_text(encoding="utf-8"))
    queue = [
        (str(m[0]), str(m[1]), str(m[2]) if len(m) > 2 else "high")
        for m in state["queue"]
    ]
    return int(state["cursor"]), queue, int(state.get("fails", 0))


def _write(path: Path, cursor: int, queue: list[Message], fails: int) -> None:
    state: dict[str, object] = {"cursor": cursor, "queue": queue, "fails": fails}
    conf.write_atomic(path, fleet.kept(path, state))


def _config() -> tuple[str, str]:
    """[alerts] url and token, "" for each that is missing or not a string."""
    table = conf.load().get("alerts")
    found = table if conf.is_table(table) else {}
    url, token = found.get("url"), found.get("token")
    return url if isinstance(url, str) else "", token if isinstance(token, str) else ""
