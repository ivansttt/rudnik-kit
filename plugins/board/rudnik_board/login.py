"""The https listener's login (spec 372): `rudnik board --pair` makes a code of 4 words of 2048 (44 bits), good for
10 minutes, one login and five tries; a login with it makes a session a phone keeps 400 days. Both are kept as sha256
in board/pair.json and board/sessions.json, read and written under one lock pair, forget and login all hold."""

import hashlib
import json
import re
import secrets
import time
from itertools import product
from pathlib import Path

from rudnik import conf

LETTERS = "bdfghjklmnprstvz", "aeiu", "bdgklmnr", "aeio"  # 16 * 4 * 8 * 4 = 2048 words
WORDS = ["".join(each) for each in product(*LETTERS)]
COOKIE, CODE_SECONDS, TRIES = "rudnik_session", 600, 5
SESSION_SECONDS = 34560000  # 400 days, the longest a browser keeps a cookie
FLAGS = f"Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_SECONDS}"
PAGE = b"""<!doctype html><meta name="viewport" content="width=device-width"><title>rudnik board</title><form onsubmit="
event.preventDefault();fetch('/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
code:this.code.value})}).then(r=>r.ok?location.replace('/'):alert('no such code'))"><input name="code" autofocus
placeholder="the code rudnik board --pair printed" autocomplete="off" size="36"> <button>log in</button></form>\n"""


def _path(name: str) -> Path:
    folder = conf.state_dir() / "board"
    folder.mkdir(mode=conf.PRIVATE_DIR_MODE, parents=True, exist_ok=True)
    return folder / name


def _read(name: str) -> dict[str, object]:
    try:
        found: object = json.loads(_path(name).read_text(encoding="utf-8"))  # pyright: ignore[reportAny]
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}  # pyright: ignore[reportUnknownVariableType]


def _write(name: str, kept: dict[str, object]) -> None:
    conf.write_atomic(_path(name), json.dumps(kept))


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def pair() -> str:
    """A new code, which replaces the old one."""
    code = " ".join(secrets.choice(WORDS) for _ in range(4))
    with conf.locked(_path("login")):
        _write("pair.json", {"hash": _hash(code), "at": time.time(), "tries": 0})
    return code


def forget() -> None:
    """Drop the code and every session: every phone logs in again."""
    with conf.locked(_path("login")):
        _write("pair.json", {})
        _write("sessions.json", {})


def login(code: object) -> str | None:
    """A new session's cookie when code is the code, which it spends; None, and one of its five tries spent, when not."""
    said = " ".join(code.lower().split()) if isinstance(code, str) else ""
    with conf.locked(_path("login")):
        kept = _read("pair.json")
        h, at, n = kept.get("hash"), kept.get("at"), kept.get("tries")
        if not (isinstance(h, str) and isinstance(at, float) and isinstance(n, int)):
            return None
        ok = secrets.compare_digest(_hash(said), h) and time.time() < at + CODE_SECONDS
        n = TRIES if ok else n + 1
        _write("pair.json", {} if n >= TRIES else kept | {"tries": n})
        if not ok:
            return None
        session, now = secrets.token_urlsafe(32), time.time()
        live = {k: v for k, v in _read("sessions.json").items() if _live(v, now)}
        _write("sessions.json", live | {_hash(session): now})
        return f"{COOKIE}={session}; {FLAGS}"


def _live(made: object, now: float) -> bool:
    return isinstance(made, float) and now - made < SESSION_SECONDS


def valid(cookies: str) -> bool:
    """Whether the Cookie header holds a session made here less than 400 days ago: the server ages it itself."""
    sent = re.search(rf"(?:^|;)\s*{COOKIE}=([^;\s]+)", cookies)
    made = _read("sessions.json").get(_hash(sent[1])) if sent else None
    return _live(made, time.time())
