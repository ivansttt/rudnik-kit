"""A model server as a seat (spec 249): an OpenAI-compatible endpoint the kit asks itself, with no CLI and no sandbox.

A review is text in and text out, so the kit POSTs the prompt to `<url>/chat/completions` from this box: no process
starts, nothing the model says is run, and a server on 127.0.0.1 is reached where it listens, past no proxy.
"""

import json
import os
import urllib.error
import urllib.request
from http.client import HTTPException

from rudnik import conf, detect

KIND = "url"
NAME = "local"
# `verifier` (spec 334): the model that confirms the seat's blocking findings before they block; the seat's own without it.
KEYS = ("url", "model", "verifier")
# The seat's vendor row, laid into the vendor table once [seats.local] names a url: no CLI, so no command; `hosts`
# names the default endpoint's host, which no proxy ever reads. It reviews (`[roles] plan` may list it too), never builds.
ROW: conf.Table = {
    "family": NAME,
    "writes": False,
    "metered": False,
    "hosts": ["localhost"],
    "throttle": r"(?i)\bHTTP 429\b|\bHTTP 503\b|connection refused|timed out",
    "logged_out": r"(?i)\bHTTP 401\b|\bHTTP 403\b",
    "refused": r"(?i)\bHTTP 404\b|model .{0,40}not found",
    "login": {
        "kind": KIND,
        "make": 'url = "http://127.0.0.1:11434/v1" and model = "<name>" under [seats.local] in config.toml',
    },
}
# Where ollama listens unless OLLAMA_HOST, its own variable, says otherwise.
OLLAMA = "127.0.0.1:11434"
FIND_SECONDS = 2.0
# What a held model takes beyond its size in /api/tags (spec 378): the HP rehearsal's 8.4 GB 14b held 12.5 GB resident.
HELD_GB = 5
SAID_BYTES = 2000
# A process's own proxy variables never carry a call to a server on this box.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def asks(row: conf.Table) -> bool:
    """Whether the kit asks the row's seat itself: its login is a `url` one."""
    login = row.get("login")
    return conf.is_table(login) and login.get("kind") == KIND


def lay(rows: conf.Table, seats: conf.Table) -> conf.Table:
    """rows with the local seat's row when [seats.local] names a url, its url and model laid on it."""
    given, row = seats.get(NAME), rows.get(NAME, ROW)
    if not (
        conf.is_table(given) and "url" in given and conf.is_table(row) and asks(row)
    ):
        return rows
    return {**rows, NAME: {**row, **{key: given[key] for key in KEYS if key in given}}}


def endpoint(row: conf.Table) -> tuple[str, str]:
    """A url row's (url, model); ("", "") for any other row."""
    return (url(row), str(row.get("model") or "")) if asks(row) else ("", "")


def url(row: conf.Table) -> str:
    """The row's endpoint without a trailing slash; "" when it names no http(s) URL."""
    given = row.get("url")
    if not isinstance(given, str) or not given.startswith(("http://", "https://")):
        return ""
    return given.rstrip("/")


def ask(
    row: conf.Table, model: str, prompt: str, timeout: float
) -> tuple[int | None, bytes, bytes]:
    """(rc, answer, said) as a CLI would end: 0 and the reply's text; the HTTP status or 1 and what failed; None at the clock."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        # Every role a model server takes answers one JSON object: the server keeps a small model's reply to one.
        "response_format": {"type": "json_object"},
    }
    request = urllib.request.Request(
        f"{url(row)}/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        with _OPENER.open(request, timeout=timeout) as answer:
            text = json.load(answer)["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as err:
        return err.code, b"", f"HTTP {err.code}: ".encode() + err.read(SAID_BYTES)
    except (OSError, ValueError, LookupError, TypeError, HTTPException) as err:
        reason = err.reason if isinstance(err, urllib.error.URLError) else err
        if isinstance(reason, TimeoutError):
            return None, b"", b""
        return 1, b"", f"{url(row)}: {type(reason).__name__}: {reason}".encode()
    if not isinstance(text, str):
        return 1, b"", b"a reply with no text"
    return 0, text.encode(), b""


def find() -> conf.Table:
    """{"local": {url, model}} when an ollama answers at OLLAMA_HOST (else 127.0.0.1:11434), its first model that is no embedder; {} else."""
    host = os.environ.get("OLLAMA_HOST", "").strip() or OLLAMA
    base = (host if "://" in host else f"http://{host}").rstrip("/") + "/v1"
    try:
        with _OPENER.open(f"{base}/models", timeout=FIND_SECONDS) as answer:
            listed = json.load(answer)["data"]
        ids = [item["id"] for item in listed if isinstance(item, dict)]
    except (OSError, ValueError, LookupError, TypeError, HTTPException):
        return {}
    models = [
        name for name in ids if isinstance(name, str) and name and "embed" not in name
    ]
    return {NAME: {"url": base, "model": models[0]}} if models else {}


def held_gb(row: conf.Table) -> int:
    """The GB the row's model and verifier hold on its server (spec 378): each listed one's size rounded up, plus HELD_GB; 0 unread."""
    base = url(row).removesuffix("/v1")
    names = {row.get(key) for key in ("model", "verifier")} - {None, ""}
    if not base or not names:
        return 0
    try:
        with _OPENER.open(f"{base}/api/tags", timeout=FIND_SECONDS) as answer:
            listed = json.load(answer)["models"]
        sizes = {item["name"]: item.get("size") for item in listed}
    except (OSError, ValueError, LookupError, TypeError, AttributeError, HTTPException):
        return 0
    held = [sizes.get(name) for name in names]
    return sum(
        -(-size // detect.BYTES_PER_GB) + HELD_GB
        for size in held
        if isinstance(size, int) and not isinstance(size, bool)
    )


def short(row: conf.Table) -> str:
    """Why the models a url seat in use holds leave the box under detect.LEAST_GB (spec 378); "" when they do not."""
    if not asks(row) or row.get("use") is False:
        return ""
    machine = conf.found().get("machine")
    ram = machine.get("ram_gb") if conf.is_table(machine) else None
    held = held_gb(row)
    if not isinstance(ram, int) or ram - held >= detect.LEAST_GB:
        return ""
    return (
        f"its models hold {held} GB of the box's {ram} GB, leaving under {detect.LEAST_GB} GB for builds:"
        " name a smaller model or verifier in [seats.local] in config.toml, or set use = false there"
    )
