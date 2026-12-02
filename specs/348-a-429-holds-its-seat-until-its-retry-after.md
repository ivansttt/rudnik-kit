# 348 — a 429 with a Retry-After holds its seat until then

## What
The probe asks HTTP endpoints through rudnik/probe.py `_ask`: a Claude seat's 1-token message (spec 344) and then its
usage endpoint (spec 318), a Kimi seat's usages and a DeepSeek seat's balance. Today `_ask` turns every HTTP error into
None, a 429 included, whatever its Retry-After says. Measured on main (spec 347 landed): a Claude seat whose message
answers 429 with `Retry-After: 1800` is read from its usage endpoint straight after, in the same tick, and not paused; a
Kimi seat whose usages answer 429 with an HTTP-date Retry-After two hours on is not paused and is asked again the next
tick.

After this spec a 429 that names a Retry-After, as delay seconds or as an HTTP date (`email.utils.parsedate_to_datetime`),
raises `probe.Throttled(until)` from `_ask`, `until` an epoch. `probe.reading` lets it through, so a Claude seat whose
message is throttled is not asked at its usage endpoint. rudnik/ticks/probe.py catches it and pauses the seat in state
`throttled`, why `THROTTLED` ("its endpoint answered 429 until its Retry-After"), until the Retry-After's end; a seat
out until it is read (`READ_FIRST`, specs 319 and 347) is held at least `quota.READING_LIFETIME`, as an unread one is. A
paused seat is not probed (the tick skips `quota.paused`), so neither endpoint of the seat is asked before its end.

A Retry-After counts only when its end is after now and at most `quota.LONGEST_RESET` (eight days) on. One of neither
form, one that ends now or in the past (`0`, a past date however old), one past eight days, or a number too long to
read (`int` refuses over 4300 digits; a long one it reads overflows the float) is no Retry-After, and the 429 is any
other failure. `_retry_after` catches each of those inside `_ask`'s handler, so no header's value escapes the tick.

`probe.reading` has two callers: the probe's tick, which catches `Throttled` as above, and `probe.left`, the reading of
one seat (used by the kit's walks), which turns `Throttled` into None, unknown, like any other failure. So nothing
outside rudnik/probe.py and the tick sees `Throttled`.

With no Retry-After (or one that is none, above) the existing behaviour stands, unchanged: `_ask` gives None. For a
Claude seat a None from its message falls back to its usage endpoint, as today (spec 344); only when that too gives no
reading is the reading unknown, and the seat (as a Codex seat with no reading, spec 347) is then paused in state
`quota`, why `UNREAD`, for `quota.READING_LIFETIME` (600 s) from the read. A usage endpoint that answers 429 with a
Retry-After throttles the seat as above. A Kimi or DeepSeek seat with no reading is not paused and is asked again the
next tick. No other default (such as a fixed 800 s) is taken. Doctor and health show the pause as for any other:
`paused until <utc> (its endpoint answered 429 until its Retry-After)`.

The change adds 52 lines under rudnik/ (net, after `ruff format`), granted by
`tests/grants/348-a-429-holds-its-seat-until-its-retry-after.txt`.

The diff below is relative to main (rudnik-core db6bf013, spec 347 landed). It is exactly that diff, tried:
tests/test_probe_reserve.py's `test_a_429_holds_its_seat_until_its_retry_after_and_no_endpoint_is_asked_before` fails
on main with `AssertionError: {}` (the seat is not paused) and passes with the change; tests/test_probe*.py,
test_module_budget.py, test_loop*.py, test_beat*.py, test_plan_tick*.py, test_unfinished_stops*.py, test_role*.py,
test_route*.py, test_doctor*.py, test_spec*.py, test_privacy*.py and test_seats_add.py pass (102 passed); ruff check
and format clean. Measured on it, `_retry_after` gives `1800` now+1800, `  60 ` now+60 and `691200` now+691200, and
None for `0`, `691201`, 5000 nines, 400 nines, a date a minute past, a date nine days past and `garbage`.

## Acceptance
- [x] tests/test_probe_reserve.py's `test_a_429_holds_its_seat_until_its_retry_after_and_no_endpoint_is_asked_before`:
  with `RUDNIK_NO_CLAUDE_USAGE` unset, a Claude seat whose `/v1/messages` answers 429 with `Retry-After: 1800` and a
  Kimi seat whose usages answer 429 with an HTTP-date Retry-After two hours on, one tick pauses claude in state
  `throttled` until now+1800 and kimi until now+2h, both with why "its endpoint answered 429 until its Retry-After";
  codex is not held and Claude's usage endpoint is never asked. A tick past a reading's life, before either end, asks
  neither seat. Past claude's end, a 429 with no Retry-After is as before: claude is asked again, its usage endpoint
  once, and it is paused with why `UNREAD` for `quota.READING_LIFETIME`. It fails on main.
- [x] tests/test_probe.py, tests/test_probe_reserve.py, tests/test_probe_claude.py and tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: an endpoint's HTTP 429 and its `Retry-After` header, delay seconds or an HTTP date, from the test kit's fake
  endpoints (`box.endpoints`, `answers` and `headers`).

## Files
- rudnik/probe.py
- rudnik/ticks/probe.py
- tests/test_probe_reserve.py
- tests/grants/348-a-429-holds-its-seat-until-its-retry-after.txt

## Depends on
- 347-a-codex-seat-is-held-until-it-is-read

## Out of scope
- Model calls. A CLI's call does not hand the HTTP header to Rudnik: the call reads only the CLI's words, where
  rudnik/quota.py `RETRY_AFTER` already takes `retry-after: <seconds>` (`reset_in`) for a throttled pause, else
  `PAUSE_FOR["throttled"]`, one minute. An HTTP date in those words is not read; whether any CLI prints one was not
  measured.
- A 429 with no Retry-After: the existing behaviour stands (above), with no new default.
- Codex's app-server, which is not HTTP and has no Retry-After.
- Other statuses with a Retry-After (503).

## Exactly
```diff
diff --git i/rudnik/probe.py w/rudnik/probe.py
index 626627f..06d43a4 100644
--- i/rudnik/probe.py
+++ w/rudnik/probe.py
@@ -3,21 +3,24 @@
 No subscription login is lifted out of a CLI's store. A Claude seat is read with its own setup-token, the one the CLI
 runs on: its windows from the rate-limit headers of a 1-token message (spec 344), else from the usage endpoint Claude
 Code itself reads (spec 318), so a spent week pauses it.
-A reading is None for unknown, never for out: no reader, a reader that fails, an answer off its shape.
+A reading is None for unknown, never for out: no reader, a reader that fails, an answer off its shape. An HTTP 429
+that names its Retry-After is Throttled instead, so no endpoint of the seat is asked again before it (spec 348).
 """
 
 import http.client
 import json
 import math
 import os
+import time
 import urllib.error
 import urllib.request
 from collections.abc import Callable
 from datetime import UTC, datetime
+from email.utils import parsedate_to_datetime
 from typing import TypedDict
 from urllib.parse import urlsplit
 
-from rudnik import appserver, conf, role, seats
+from rudnik import appserver, conf, quota, role, seats
 
 # One row a vendor: its reader and, for an HTTP reader, the default URL `[seats.<name>] probe_url` replaces.
 CLAUDE = {"reader": "claude-usage", "url": "https://api.anthropic.com/api/oauth/usage"}
@@ -40,6 +43,7 @@ CLAUDE_HEADERS = {"anthropic-beta": "oauth-2025-04-20", "User-Agent": "claude-co
 CLAUDE_PROBE_MODEL = "claude-haiku-4-5"
 UNIFIED = "anthropic-ratelimit-unified-"
 PERCENT = 100.0
+TOO_MANY = 429
 
 Window = tuple[float, float | None]
 
@@ -48,6 +52,14 @@ class _OffShape(ValueError):
     """An answer, or a part of it, that is not the vendor's documented shape: the whole reading is unknown."""
 
 
+class Throttled(Exception):
+    """A 429 whose Retry-After ends at `until`, an epoch (spec 348)."""
+
+    def __init__(self, until: float) -> None:
+        super().__init__(until)
+        self.until = until
+
+
 class Reading(TypedDict):
     """A share of the window left (0..1) or None, its reset epoch, `window` or `money`, and the balance."""
 
@@ -58,13 +70,16 @@ class Reading(TypedDict):
 
 
 def left(seat: str) -> Reading | None:
-    """{"left", "resets", "unit", "money"} of seat as its vendor tells it now; None for unknown."""
+    """{"left", "resets", "unit", "money"} of seat as its vendor tells it now; None for unknown, a throttled seat's too."""
     row = role.seats_here().get(seat)
-    return reading(seat, row) if row is not None else None
+    try:
+        return reading(seat, row) if row is not None else None
+    except Throttled:
+        return None
 
 
 def reading(seat: str, row: conf.Table) -> Reading | None:
-    """left() for a seat whose row (role.seats_here()) the caller holds."""
+    """left() for a seat whose row (role.seats_here()) the caller holds; Throttled raises through (spec 348)."""
     reader = reader_of(seat, row)
     if reader is None:
         return None
@@ -293,7 +308,7 @@ def _ask(
     url: str, key: str, extra: dict[str, str], data: bytes | None = None
 ) -> tuple[http.client.HTTPMessage, bytes] | None:
     """The headers and body of a GET (a POST of data) of url with key as bearer token; None for no key, a bad URL or a
-    failure."""
+    failure; Throttled for a 429 with a Retry-After."""
     if not key:
         return None
     try:
@@ -308,5 +323,26 @@ def _ask(
         request = urllib.request.Request(url, data=data, headers=headers)
         with urllib.request.urlopen(request, timeout=HTTP_SECONDS) as response:
             return response.headers, response.read(MAX_ANSWER_BYTES + 1)
+    except urllib.error.HTTPError as err:
+        until = _retry_after(err.headers and err.headers.get("Retry-After"))
+        if err.code == TOO_MANY and until is not None:
+            raise Throttled(until) from err
+        return None
     except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
         return None
+
+
+def _retry_after(said: object) -> float | None:
+    """A Retry-After's end as an epoch, given as delay seconds or an HTTP date; None for neither, or for an end not after
+    now or past quota.LONGEST_RESET from it."""
+    if not isinstance(said, str):
+        return None
+    now = time.time()
+    try:
+        if said.strip().isdecimal():
+            until = now + int(said)
+        else:
+            until = parsedate_to_datetime(said).timestamp()
+    except (TypeError, ValueError, IndexError, OverflowError):
+        return None
+    return until if 0 < until - now <= quota.LONGEST_RESET else None
diff --git i/rudnik/ticks/probe.py w/rudnik/ticks/probe.py
index 9283347..21396ec 100644
--- i/rudnik/ticks/probe.py
+++ w/rudnik/ticks/probe.py
@@ -7,6 +7,8 @@ the reading, so a reset already past, or one that comes sooner, never leaves the
 A window under the reserve pauses its seat the same way, one with no reset while its reading would live, and a Claude
 seat the probe cannot read is paused while a reading would live: spent, it would run on extra usage, which is paid
 (spec 319). So is a Codex seat whose app-server gives no reading, for a spent plan runs on bought credits (spec 347).
+A seat whose endpoint answers 429 with a Retry-After is paused until then, and a seat out until it is read at least
+while a reading would live (spec 348).
 """
 
 import os
@@ -17,6 +19,7 @@ from rudnik import probe, quota, role, route
 SPENT = "the probe read its window as spent"
 LOW = "the probe read its window as under its reserve"
 UNREAD = "the probe could not read it"
+THROTTLED = "its endpoint answered 429 until its Retry-After"
 # The readers whose seat is out until it is read (specs 319, 347). The kit's own walks, which set probe.NO_CLAUDE_USAGE,
 # run a `codex` with no app-server, so there an unread Codex seat is not held.
 READ_FIRST = ("claude-usage", "codex-app-server")
@@ -30,11 +33,17 @@ def tick(_project: str) -> None:
     for seat, row in role.seats_here().items():
         if row.get("state") != "ready" or seat in held or seat in fresh:
             continue
-        got = probe.reading(seat, row)
+        try:
+            got = probe.reading(seat, row)
+        except probe.Throttled as said:
+            read = time.time()
+            least = read + quota.READING_LIFETIME if _first(seat, row) else read
+            quota.pause(
+                seat, "throttled", THROTTLED, read, until=max(said.until, least)
+            )
+            continue
         if got is None:
-            reader = (probe.reader_of(seat, row) or {}).get("reader")
-            walk = reader == READ_FIRST[1] and os.environ.get(probe.NO_CLAUDE_USAGE)
-            if reader in READ_FIRST and not walk:
+            if _first(seat, row):
                 read = time.time()
                 until = read + quota.READING_LIFETIME
                 quota.pause(seat, "quota", UNREAD, read, until=until)
@@ -48,3 +57,10 @@ def tick(_project: str) -> None:
             read = time.time()  # after the note: the pause outlives the reading, however long the probe took
             until = max(resets or 0.0, read + quota.READING_LIFETIME)
             quota.pause(seat, "quota", SPENT if left <= 0 else LOW, read, until=until)
+
+
+def _first(seat: str, row: dict[str, object]) -> bool:
+    """The seat is out until it is read."""
+    reader = (probe.reader_of(seat, row) or {}).get("reader")
+    walk = reader == READ_FIRST[1] and os.environ.get(probe.NO_CLAUDE_USAGE)
+    return reader in READ_FIRST and not walk
diff --git i/tests/grants/348-a-429-holds-its-seat-until-its-retry-after.txt w/tests/grants/348-a-429-holds-its-seat-until-its-retry-after.txt
new file mode 100644
index 0000000..adf30ba
--- /dev/null
+++ w/tests/grants/348-a-429-holds-its-seat-until-its-retry-after.txt
@@ -0,0 +1 @@
+rudnik +52 a 429 with a Retry-After holds its seat until then and neither endpoint is asked before
diff --git i/tests/test_probe_reserve.py w/tests/test_probe_reserve.py
index caad8ef..68ca07b 100644
--- i/tests/test_probe_reserve.py
+++ w/tests/test_probe_reserve.py
@@ -2,11 +2,12 @@
 
 The kit's home, the fake `codex`, the fake `claude` and the local endpoint are tests/test_probe.py's `Box`; the walk
 unsets `RUDNIK_NO_CLAUDE_USAGE`, which the kit's home sets, and points Claude's reader at an endpoint that answers no
-reading, then a spent week with no reset."""
+reading, then a spent week with no reset. A 429 is answered with a Retry-After in seconds or as an HTTP date (spec 348)."""
 
 import json
 import sys
 import time
+from email.utils import formatdate
 from pathlib import Path
 
 import pytest
@@ -108,3 +109,72 @@ def test_an_unread_claude_seat_is_out_and_the_owners_seat_is_tried_last(
         assert later < spent[0] <= later + quota.READING_LIFETIME, spent
     finally:
         web.close()
+
+
+def test_a_429_holds_its_seat_until_its_retry_after_and_no_endpoint_is_asked_before(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    box = Box(
+        tmp_path,
+        monkeypatch,
+        keys={"CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN, "KIMI_API_KEY": KIMI_KEY},
+    )
+    monkeypatch.delenv("RUDNIK_NO_CLAUDE_USAGE")
+    throttled = "its endpoint answered 429 until its Retry-After"
+    web = box.endpoints
+    try:
+        box.config(
+            f"[seats.claude]\nprobe_url = {json.dumps(web.url('/usage'))}\n\n"
+            f"[seats.kimi]\nprobe_url = {json.dumps(web.url(KIMI_PATH))}\n"
+        )
+        now = int(time.time())
+        clock = [float(now)]
+        monkeypatch.setattr(time, "time", lambda: clock[0])
+        box.codex(limits=_codex_limits(10, 10, (now + HOUR, now + 3 * DAY)))
+        limited = b'{"type": "error", "error": {"type": "rate_limit_error"}}'
+        # Claude's message answers 429 for half an hour, in seconds; Kimi's usages for two hours, as an HTTP date.
+        web.answers["/v1/messages"] = (429, limited)
+        web.headers["/v1/messages"] = {"Retry-After": "1800"}
+        web.answers["/usage"] = (
+            200,
+            json.dumps({"seven_day": {"utilization": 10, "resets_at": None}}).encode(),
+        )
+        web.answers[KIMI_PATH] = (429, limited)
+        web.headers[KIMI_PATH] = {
+            "Retry-After": formatdate(now + 2 * HOUR, usegmt=True)
+        }
+
+        probe_tick.tick("demo")
+        _all_exited(box.servers())
+        held = quota.pauses(clock[0])
+        assert held.get("claude") == (now + 1800, "throttled", throttled), held
+        assert held.get("kimi") == (
+            now + 2 * HOUR,
+            "throttled",
+            throttled,
+        ), held
+        assert "codex" not in held, held
+        assert web.seen("/usage") == [], "the usage endpoint was asked after a 429"
+        asked = (len(web.seen("/v1/messages")), len(web.seen(KIMI_PATH)))
+        assert asked == (1, 1), asked
+
+        # Past a reading's life, before either Retry-After, a tick asks neither seat's endpoint.
+        clock[0] = now + quota.READING_LIFETIME + 60
+        probe_tick.tick("demo")
+        _all_exited(box.servers())
+        assert (len(web.seen("/v1/messages")), len(web.seen(KIMI_PATH))) == asked
+        assert web.seen("/usage") == []
+
+        # Past it, a 429 with no Retry-After is unread as before: Claude is out while a reading would live.
+        web.headers["/v1/messages"] = {}
+        web.answers["/usage"] = (429, limited)
+        clock[0] = now + 1800 + 1
+        probe_tick.tick("demo")
+        _all_exited(box.servers())
+        assert len(web.seen("/v1/messages")) == 2, "Claude was not asked again"
+        assert len(web.seen("/usage")) == 1, "the usage endpoint was not asked"
+        unread = quota.pauses(clock[0]).get("claude")
+        assert unread is not None and unread[2] == probe_tick.UNREAD, unread
+        assert unread[0] == clock[0] + quota.READING_LIFETIME, unread
+    finally:
+        web.close()
```
