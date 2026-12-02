"""What a seat has left, where the vendor says so: its own CLI or a documented API with the user's key (spec 032).

No subscription login is lifted out of a CLI's store. A Claude seat is read with its own setup-token, the one the CLI
runs on: its windows from the rate-limit headers of a 1-token message (spec 344), else from the usage endpoint Claude
Code itself reads (spec 318), so a spent week pauses it.
A reading is None for unknown, never for out: no reader, a reader that fails, an answer off its shape. An HTTP 429
that names its Retry-After is Throttled instead, so no endpoint of the seat is asked again before it (spec 348).
"""

import http.client
import json
import math
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import TypedDict
from urllib.parse import urlsplit

from rudnik import appserver, conf, quota, role, seats

# One row a vendor: its reader and, for an HTTP reader, the default URL `[seats.<name>] probe_url` replaces.
CLAUDE = {"reader": "claude-usage", "url": "https://api.anthropic.com/api/oauth/usage"}
READERS: dict[str, dict[str, str]] = {
    "claude": CLAUDE,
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
NO_CLAUDE_USAGE = "RUDNIK_NO_CLAUDE_USAGE"
CLAUDE_HEADERS = {"anthropic-beta": "oauth-2025-04-20", "User-Agent": "claude-code"}
CLAUDE_PROBE_MODEL = "claude-haiku-4-5"
UNIFIED = "anthropic-ratelimit-unified-"
PERCENT = 100.0
TOO_MANY = 429

Window = tuple[float, float | None]


class _OffShape(ValueError):
    """An answer, or a part of it, that is not the vendor's documented shape: the whole reading is unknown."""


class Throttled(Exception):
    """A 429 whose Retry-After ends at `until`, an epoch (spec 348)."""

    def __init__(self, until: float) -> None:
        super().__init__(until)
        self.until = until


class Reading(TypedDict):
    """A share of the window left (0..1) or None, its reset epoch, `window` or `money`, and the balance."""

    left: float | None
    resets: float | None
    unit: str
    money: float | None


def left(seat: str) -> Reading | None:
    """{"left", "resets", "unit", "money"} of seat as its vendor tells it now; None for unknown, a throttled seat's too."""
    row = role.seats_here().get(seat)
    try:
        return reading(seat, row) if row is not None else None
    except Throttled:
        return None


def reading(seat: str, row: conf.Table) -> Reading | None:
    """left() for a seat whose row (role.seats_here()) the caller holds; Throttled raises through (spec 348)."""
    reader = reader_of(seat, row)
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
    url, headers = str(row.get("probe_url") or reader["url"]), {}
    if kind == "claude-usage":
        headers = CLAUDE_HEADERS
        if (got := _shaped(_claude_headers, _message(url, _key(row)))) is not None:
            return got
    answer = _fetch(url, _key(row), headers)
    if answer is None:
        return None
    parse = {"claude-usage": _claude, "kimi-usages": _kimi}.get(kind, _deepseek)
    return _shaped(parse, answer)


def reader_of(seat: str, row: conf.Table) -> dict[str, str] | None:
    """seat's row of READERS; a seat `rudnik seat add` made (`seat_of`) has its vendor's HTTP reader, with its own key
    (spec 318)."""
    vendor = READERS.get(str(row.get("seat_of")), {})
    found = READERS.get(seat) or (vendor if "url" in vendor else None)
    # The kit's own walks set NO_CLAUDE_USAGE, so none shows a token to Claude's endpoint.
    return None if found is CLAUDE and os.environ.get(NO_CLAUDE_USAGE) else found


def _shaped(
    parse: Callable[[object], Reading | None], answer: object
) -> Reading | None:
    """parse's reading of answer; None when any part of it is off its shape."""
    try:
        return parse(answer)
    except _OffShape:
        return None


def _least(windows: list[Window]) -> Reading | None:
    """The window with the least left counts, of two as low the one that resets last; None when there is none."""
    if not windows:
        return None
    share, resets = min(
        windows, key=lambda window: (min(max(window[0], 0.0), 1.0), -(window[1] or 0.0))
    )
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


def _claude(answer: object) -> Reading | None:
    """Claude's usage (spec 318): `limits`' `weekly_all` (`percent`, `resets_at`), else the older `seven_day`
    (`utilization`); a reset is an ISO time or epoch seconds."""
    answer = _table(answer)
    limits = answer.get("limits")
    items: list[object] = limits if isinstance(limits, list) else []
    week = next((t for t in map(_table, items) if t.get("kind") == "weekly_all"), None)
    if week is None:
        old = _table(answer.get("seven_day"))
        week = {"percent": old.get("utilization"), "resets_at": old.get("resets_at")}
    said = week.get("resets_at")
    resets = None if said is None else _when(said)
    return _least([(1 - _number(week.get("percent")) / PERCENT, resets)])


def _message(url: str, key: str) -> object:
    """The headers of a 1-token message to the messages endpoint on url's host; None for no answer."""
    body = {
        "model": CLAUDE_PROBE_MODEL,
        "max_tokens": 1,
        "messages": [{"role": "user", "content": "ok"}],
    }
    extra = {
        **CLAUDE_HEADERS,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    got = _ask(
        "/".join(url.split("/", 3)[:3]) + "/v1/messages",
        key,
        extra,
        json.dumps(body).encode(),
    )
    return None if got is None else got[0]


def _claude_headers(answer: object) -> Reading | None:
    """Claude's unified rate-limit headers (spec 344): the 7d and, when given, the 5h utilization (a share of 1, a percent
    past 1) with its reset epoch; a window with no reset is not read, so None when neither has both."""
    if not isinstance(answer, http.client.HTTPMessage):
        return None
    windows: list[Window] = []
    for name in ("5h", "7d"):
        used, said = (
            answer.get(f"{UNIFIED}{name}-utilization"),
            answer.get(f"{UNIFIED}{name}-reset"),
        )
        if used is not None and said is not None:
            share = _number(used)
            share /= PERCENT if share > 1 else 1
            windows.append((1 - share, _when(said)))
    return _least(windows)


def _when(said: object) -> float:
    """A reset as epoch seconds, given as a number, a numeric string or an ISO time."""
    try:
        return _number(said)
    except _OffShape:
        return _epoch(said)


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
    """The seat's API key or token, from the environment or keys.env; "" when its login is neither."""
    login = row.get("login")
    if not conf.is_table(login) or login.get("kind") not in ("key", "token"):
        return ""
    name = login.get("name")
    return seats.secret(name) if isinstance(name, str) else ""


def _fetch(url: str, key: str, extra: dict[str, str]) -> object:
    """The JSON answer of a GET of url with key as bearer token; None for no key, a bad URL, a failure or no JSON."""
    got = _ask(url, key, extra)
    if got is None or len(body := got[1]) > MAX_ANSWER_BYTES:
        return None
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        return None


def _ask(
    url: str, key: str, extra: dict[str, str], data: bytes | None = None
) -> tuple[http.client.HTTPMessage, bytes] | None:
    """The headers and body of a GET (a POST of data) of url with key as bearer token; None for no key, a bad URL or a
    failure; Throttled for a 429 with a Retry-After."""
    if not key:
        return None
    try:
        # urlsplit and Request raise ValueError on a malformed probe_url; a scheme past http(s) is never opened.
        if urlsplit(url).scheme not in URL_SCHEMES:
            return None
        headers = {
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            **extra,
        }
        request = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.urlopen(request, timeout=HTTP_SECONDS) as response:
            return response.headers, response.read(MAX_ANSWER_BYTES + 1)
    except urllib.error.HTTPError as err:
        until = _retry_after(err.headers and err.headers.get("Retry-After"))
        if err.code == TOO_MANY and until is not None:
            raise Throttled(until) from err
        return None
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return None


def _retry_after(said: object) -> float | None:
    """A Retry-After's end as an epoch, given as delay seconds or an HTTP date; None for neither, or for an end not after
    now or past quota.LONGEST_RESET from it."""
    if not isinstance(said, str):
        return None
    now = time.time()
    try:
        if said.strip().isdecimal():
            until = now + int(said)
        else:
            when = parsedate_to_datetime(said)
            # An HTTP date is GMT; an asctime or `-0000` one parses naive, which timestamp() would read as local time.
            until = (when if when.tzinfo else when.replace(tzinfo=UTC)).timestamp()
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    return until if 0 < until - now <= quota.LONGEST_RESET else None
