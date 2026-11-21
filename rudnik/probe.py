"""What a seat has left, where the vendor says so: its own CLI or a documented API with the user's key (spec 032).

No subscription login is lifted out of a CLI's store, so a seat with no row in READERS (Claude) reads unknown.
A reading is None for unknown, never for out: no reader, a reader that fails, an answer off its shape.
"""

import http.client
import json
import math
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TypedDict
from urllib.parse import urlsplit

from rudnik import appserver, conf, role, seats

# One row a vendor: its reader and, for an HTTP reader, the default URL `[seats.<name>] probe_url` replaces.
READERS: dict[str, dict[str, str]] = {
    "codex": {"reader": "codex-app-server"},
    "kimi": {"reader": "kimi-usages", "url": "https://api.kimi.com/coding/v1/usages"},
    "deepseek": {
        "reader": "deepseek-balance",
        "url": "https://api.deepseek.com/user/balance",
    },
}
# The app-server greets and answers from the host in well under this; a silent one holds the loop's tick until it ends.
APP_SERVER_SECONDS = 2.0
HTTP_SECONDS = 10.0
MAX_ANSWER_BYTES = 1024 * 1024
URL_SCHEMES = ("http", "https")
PERCENT = 100.0

Window = tuple[float, float | None]


class _OffShape(ValueError):
    """An answer, or a part of it, that is not the vendor's documented shape: the whole reading is unknown."""


class Reading(TypedDict):
    """A share of the window left (0..1) or None, its reset epoch, `window` or `money`, and the balance."""

    left: float | None
    resets: float | None
    unit: str
    money: float | None


def left(seat: str) -> Reading | None:
    """{"left", "resets", "unit", "money"} of seat as its vendor tells it now; None for unknown."""
    if seat not in READERS:
        return None
    row = role.seats_here().get(seat)
    return reading(seat, row) if row is not None else None


def reading(seat: str, row: conf.Table) -> Reading | None:
    """left() for a seat whose row (role.seats_here()) the caller holds."""
    reader = READERS.get(seat)
    if reader is None:
        return None
    # A metered key with no yes, or a seat config.toml switches off, is shown to nothing, its own endpoint included.
    unasked = row.get("metered") is True and row.get("use") is not True
    if unasked or ((vendor := seats.typed().get(seat)) is not None and vendor.off):
        return None
    kind = reader["reader"]
    if kind == "codex-app-server":
        return _shaped(
            _codex,
            appserver.ask("account/rateLimits/read", timeout=APP_SERVER_SECONDS),
        )
    answer = _fetch(str(row.get("probe_url") or reader["url"]), _key(row))
    if answer is None:
        return None
    return _shaped(_kimi if kind == "kimi-usages" else _deepseek, answer)


def _shaped(
    parse: Callable[[object], Reading | None], answer: object
) -> Reading | None:
    """parse's reading of answer; None when any part of it is off its shape."""
    try:
        return parse(answer)
    except _OffShape:
        return None


def _least(windows: list[Window]) -> Reading | None:
    """The window with the least left counts; None when there is none."""
    if not windows:
        return None
    share, resets = min(windows, key=lambda window: window[0])
    return {
        "left": min(max(share, 0.0), 1.0),
        "resets": resets,
        "unit": "window",
        "money": None,
    }


def _table(item: object) -> conf.Table:
    if not conf.is_table(item):
        raise _OffShape
    return item


def _number(item: object) -> float:
    """item as a finite number, a numeric string included; never a boolean."""
    if isinstance(item, bool) or not isinstance(item, (int, float, str)):
        raise _OffShape
    try:
        number = float(item)
    except (ValueError, OverflowError) as err:
        raise _OffShape from err
    if not math.isfinite(number):
        raise _OffShape
    return number


def _codex(result: object) -> Reading | None:
    """account/rateLimits/read: each window's used percent and reset epoch; a window may be null, never malformed."""
    limits = _table(_table(result).get("rateLimits"))
    windows: list[Window] = []
    for name in ("primary", "secondary"):
        if limits.get(name) is None:
            continue
        window = _table(limits[name])
        resets = window.get("resetsAt")
        used = _number(window.get("usedPercent"))
        windows.append(
            (1 - used / PERCENT, None if resets is None else _number(resets))
        )
    return _least(windows)


def _epoch(said: object) -> float:
    """An ISO time as an epoch; one with no zone is UTC."""
    if not isinstance(said, str):
        raise _OffShape
    try:
        when = datetime.fromisoformat(said)
        return (when if when.tzinfo else when.replace(tzinfo=UTC)).timestamp()
    except (ValueError, OverflowError, OSError) as err:
        raise _OffShape from err


def _kimi_window(detail: object) -> Window:
    detail = _table(detail)
    limit, remaining = _number(detail.get("limit")), _number(detail.get("remaining"))
    if limit <= 0:
        raise _OffShape
    return (remaining / limit, _epoch(detail.get("resetTime")))


def _kimi(answer: object) -> Reading | None:
    """Kimi's usages: `usage` and each of `limits`' `detail`, with `limit`, `remaining` and `resetTime`."""
    answer = _table(answer)
    limits = answer.get("limits", [])
    if not isinstance(limits, list):
        raise _OffShape
    items: list[object] = limits
    details = [_table(item).get("detail") for item in items]
    if answer.get("usage") is not None:
        details.append(answer["usage"])
    return _least([_kimi_window(detail) for detail in details])


def _deepseek(answer: object) -> Reading | None:
    """DeepSeek's balance: money, not a window; an account the vendor calls unavailable has 0 left."""
    answer = _table(answer)
    available, infos = answer.get("is_available"), answer.get("balance_infos")
    if not isinstance(available, bool) or not isinstance(infos, list) or not infos:
        raise _OffShape
    items: list[object] = infos
    balances = [_number(_table(item).get("total_balance")) for item in items]
    return {
        "left": None if available else 0.0,
        "resets": None,
        "unit": "money",
        "money": balances[0],
    }


def _key(row: conf.Table) -> str:
    """The seat's API key, from the environment or keys.env; "" when its login is no key."""
    login = row.get("login")
    if not conf.is_table(login) or login.get("kind") != "key":
        return ""
    name = login.get("name")
    return seats.secret(name) if isinstance(name, str) else ""


def _fetch(url: str, key: str) -> object:
    """The JSON answer of a GET of url with key as bearer token; None for no key, a bad URL, a failure or no JSON."""
    if not key:
        return None
    try:
        # urlsplit and Request raise ValueError on a malformed probe_url; a scheme past http(s) is never opened.
        if urlsplit(url).scheme not in URL_SCHEMES:
            return None
        headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=HTTP_SECONDS) as response:
            body: bytes = response.read(MAX_ANSWER_BYTES + 1)
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return None
    if len(body) > MAX_ANSWER_BYTES:
        return None
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        return None
