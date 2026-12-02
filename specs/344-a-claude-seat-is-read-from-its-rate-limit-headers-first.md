# 344 — a Claude seat is read from its rate-limit headers first

## What
A Claude seat's reading (rudnik/probe.py, spec 318) is one GET of the usage endpoint
(`CLAUDE["url"]`, https://api.anthropic.com/api/oauth/usage) with the seat's setup-token, parsed by `_claude`. On a box
with a setup-token that endpoint answers HTTP 429 `rate_limit_error` ("Rate limited. Please try again later.") on every
probe, so `_fetch` gives None and the reading is unknown. Spec 319 (rudnik/ticks/probe.py `READ_FIRST`, `UNREAD`) then
pauses the seat as unread for `quota.READING_LIFETIME`, tick after tick: routing has no Claude reviewer and doctor's
`families` check is red, while the seat itself answers calls.

The same token reads its windows another way, measured on that box: a POST to https://api.anthropic.com/v1/messages with
`Authorization: Bearer <token>`, `anthropic-beta: oauth-2025-04-20`, `anthropic-version: 2023-06-01`, `content-type:
application/json`, `User-Agent: claude-code` and the body `{"model": "claude-haiku-4-5", "max_tokens": 1, "messages":
[{"role": "user", "content": "ok"}]}` answered 200 with the headers `anthropic-ratelimit-unified-status: allowed`,
`anthropic-ratelimit-unified-7d-utilization: 0.07`, `anthropic-ratelimit-unified-7d-reset: 1796731200` (epoch seconds),
`anthropic-ratelimit-unified-7d-status: allowed`, `anthropic-ratelimit-unified-representative-claim: seven_day` and
`anthropic-ratelimit-unified-overage-status: rejected`. That answer had no 5h headers; an answer may also carry
`anthropic-ratelimit-unified-5h-utilization` and `-5h-reset`. A utilization is a share of 1 (one past 1 is read as a
percent).

After this spec the claude-usage reader first sends that 1-token message (`_message`, model `CLAUDE_PROBE_MODEL =
"claude-haiku-4-5"`) to `/v1/messages` on the host of the seat's URL (`[seats.<name>] probe_url` or `CLAUDE["url"]`:
`"/".join(url.split("/", 3)[:3]) + "/v1/messages"`), and `_claude_headers` reads the 7d and, when given, the 5h window
from its unified headers into one reading with the existing `_least` (the least left wins). A window is read only with
its reset: rudnik/ticks/probe.py keeps (`quota.note`) only a reading with a reset, so one with none would leave the seat
unread and send another message every tick. Only when that gives no reading (no answer, no window with both its
utilization and its reset, a header off its shape) is the usage endpoint asked, as before. The GET and the
POST share one opener, `_ask` (headers and body), which `_fetch` now calls. Spec 319's pause of a seat that is still
unread is unchanged, and `RUDNIK_NO_CLAUDE_USAGE` still keeps the kit's own walks from showing a token to either
endpoint (`reader_of` gives no reader).

The change adds 54 lines under rudnik/, granted by
`tests/grants/344-a-claude-seat-is-read-from-its-rate-limit-headers-first.txt`.

The change is exactly the diff below (tried on rudnik-core 38543566, and with the no-reset step on d3f3d151: tests/test_probe_claude.py's
`test_a_claude_seat_is_read_with_its_own_token_and_a_spent_week_pauses_it` fails at the base with `AssertionError: None`
(`assert (None is not None)`) and passes with the change; tests/test_probe.py, test_probe_claude.py,
test_probe_reserve.py, test_module_budget.py, test_route*.py, test_role.py, test_doctor.py, test_spec*.py,
test_privacy*.py and the other tests that import the probe or routing pass; ruff check and format clean).

## Acceptance
- [x] tests/test_probe_claude.py's `test_a_claude_seat_is_read_with_its_own_token_and_a_spent_week_pauses_it`, grown at
  its end: the local endpoint's `/v1/messages` answers 200 with 7d utilization 0.07 and 5h utilization 0.9 headers;
  `probe.left("claude")` is 0.1 left with the 5h reset, the usage endpoint is not asked again, and the message was a POST
  with the seat's token as bearer, `anthropic-version: 2023-06-01` and `max_tokens` 1. With the usage endpoint answering
  429 `rate_limit_error` and only the 7d headers, `probe.left("claude")` is 0.93 left with the 7d reset. With a 7d
  utilization and no reset header, `probe.left("claude")` is None and the usage endpoint is asked once more. It fails at
  the base.
- [x] tests/test_probe.py, tests/test_probe_reserve.py and tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the messages endpoint's unified rate-limit headers and the usage endpoint's answers, from tests/test_probe.py's
  `Endpoints` (a local HTTP server; its new `headers` sets a path's answer headers), reached through `[seats.claude]
  probe_url`.

## Files
- rudnik/probe.py
- tests/test_probe.py
- tests/test_probe_claude.py
- tests/grants/344-a-claude-seat-is-read-from-its-rate-limit-headers-first.txt

## Depends on

## Out of scope
- Holding a 429 per its Retry-After (800 s when it names none) so neither endpoint is asked again before then: the
  probe tick reads a seat only when its reading is older than ten minutes, and a seat read from its headers no longer
  asks the usage endpoint.
- A usage-endpoint reading with no reset (spec 318's `_claude`), which the tick also does not keep.
- Reading the unified headers of an error answer (a spent seat's messages call may answer 429 with them): not measured.
  A spent seat whose headers give nothing falls back to the usage endpoint and, unread, is paused by spec 319.
- The other unified headers (`status`, `representative-claim`, `overage-status`, per-window `status`).
- A `[seats.<name>]` row of its own for the messages URL, and picking the probe's model from the vendor table.
- The cost of the probe's 1-token message, once a reading's lifetime per Claude seat.

## Exactly
```diff
diff --git i/rudnik/probe.py w/rudnik/probe.py
index b483d93..626627f 100644
--- i/rudnik/probe.py
+++ w/rudnik/probe.py
@@ -1,7 +1,8 @@
 """What a seat has left, where the vendor says so: its own CLI or a documented API with the user's key (spec 032).
 
 No subscription login is lifted out of a CLI's store. A Claude seat is read with its own setup-token, the one the CLI
-runs on, at the usage endpoint Claude Code itself reads: its weekly window, so a spent week pauses it (spec 318).
+runs on: its windows from the rate-limit headers of a 1-token message (spec 344), else from the usage endpoint Claude
+Code itself reads (spec 318), so a spent week pauses it.
 A reading is None for unknown, never for out: no reader, a reader that fails, an answer off its shape.
 """
 
@@ -36,6 +37,8 @@ MAX_ANSWER_BYTES = 1024 * 1024
 URL_SCHEMES = ("http", "https")
 NO_CLAUDE_USAGE = "RUDNIK_NO_CLAUDE_USAGE"
 CLAUDE_HEADERS = {"anthropic-beta": "oauth-2025-04-20", "User-Agent": "claude-code"}
+CLAUDE_PROBE_MODEL = "claude-haiku-4-5"
+UNIFIED = "anthropic-ratelimit-unified-"
 PERCENT = 100.0
 
 Window = tuple[float, float | None]
@@ -75,8 +78,12 @@ def reading(seat: str, row: conf.Table) -> Reading | None:
             _codex,
             appserver.ask("account/rateLimits/read", timeout=APP_SERVER_SECONDS),
         )
-    headers = CLAUDE_HEADERS if kind == "claude-usage" else {}
-    answer = _fetch(str(row.get("probe_url") or reader["url"]), _key(row), headers)
+    url, headers = str(row.get("probe_url") or reader["url"]), {}
+    if kind == "claude-usage":
+        headers = CLAUDE_HEADERS
+        if (got := _shaped(_claude_headers, _message(url, _key(row)))) is not None:
+            return got
+    answer = _fetch(url, _key(row), headers)
     if answer is None:
         return None
     parse = {"claude-usage": _claude, "kimi-usages": _kimi}.get(kind, _deepseek)
@@ -178,6 +185,45 @@ def _claude(answer: object) -> Reading | None:
     return _least([(1 - _number(week.get("percent")) / PERCENT, resets)])
 
 
+def _message(url: str, key: str) -> object:
+    """The headers of a 1-token message to the messages endpoint on url's host; None for no answer."""
+    body = {
+        "model": CLAUDE_PROBE_MODEL,
+        "max_tokens": 1,
+        "messages": [{"role": "user", "content": "ok"}],
+    }
+    extra = {
+        **CLAUDE_HEADERS,
+        "anthropic-version": "2023-06-01",
+        "content-type": "application/json",
+    }
+    got = _ask(
+        "/".join(url.split("/", 3)[:3]) + "/v1/messages",
+        key,
+        extra,
+        json.dumps(body).encode(),
+    )
+    return None if got is None else got[0]
+
+
+def _claude_headers(answer: object) -> Reading | None:
+    """Claude's unified rate-limit headers (spec 344): the 7d and, when given, the 5h utilization (a share of 1, a percent
+    past 1) with its reset epoch; a window with no reset is not read, so None when neither has both."""
+    if not isinstance(answer, http.client.HTTPMessage):
+        return None
+    windows: list[Window] = []
+    for name in ("5h", "7d"):
+        used, said = (
+            answer.get(f"{UNIFIED}{name}-utilization"),
+            answer.get(f"{UNIFIED}{name}-reset"),
+        )
+        if used is not None and said is not None:
+            share = _number(used)
+            share /= PERCENT if share > 1 else 1
+            windows.append((1 - share, _when(said)))
+    return _least(windows)
+
+
 def _when(said: object) -> float:
     """A reset as epoch seconds, given as a number, a numeric string or an ISO time."""
     try:
@@ -234,6 +280,20 @@ def _key(row: conf.Table) -> str:
 
 def _fetch(url: str, key: str, extra: dict[str, str]) -> object:
     """The JSON answer of a GET of url with key as bearer token; None for no key, a bad URL, a failure or no JSON."""
+    got = _ask(url, key, extra)
+    if got is None or len(body := got[1]) > MAX_ANSWER_BYTES:
+        return None
+    try:
+        return json.loads(body)
+    except (ValueError, RecursionError):
+        return None
+
+
+def _ask(
+    url: str, key: str, extra: dict[str, str], data: bytes | None = None
+) -> tuple[http.client.HTTPMessage, bytes] | None:
+    """The headers and body of a GET (a POST of data) of url with key as bearer token; None for no key, a bad URL or a
+    failure."""
     if not key:
         return None
     try:
@@ -245,14 +305,8 @@ def _fetch(url: str, key: str, extra: dict[str, str]) -> object:
             "Accept": "application/json",
             **extra,
         }
-        request = urllib.request.Request(url, headers=headers)
+        request = urllib.request.Request(url, data=data, headers=headers)
         with urllib.request.urlopen(request, timeout=HTTP_SECONDS) as response:
-            body: bytes = response.read(MAX_ANSWER_BYTES + 1)
+            return response.headers, response.read(MAX_ANSWER_BYTES + 1)
     except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
         return None
-    if len(body) > MAX_ANSWER_BYTES:
-        return None
-    try:
-        return json.loads(body)
-    except (ValueError, RecursionError):
-        return None
diff --git i/tests/grants/344-a-claude-seat-is-read-from-its-rate-limit-headers-first.txt w/tests/grants/344-a-claude-seat-is-read-from-its-rate-limit-headers-first.txt
new file mode 100644
index 0000000..e195b6a
--- /dev/null
+++ w/tests/grants/344-a-claude-seat-is-read-from-its-rate-limit-headers-first.txt
@@ -0,0 +1 @@
+rudnik +54 a Claude seat is read from a 1-token message's rate-limit headers first
diff --git i/tests/test_probe.py w/tests/test_probe.py
index cbc92fc..7363284 100644
--- i/tests/test_probe.py
+++ w/tests/test_probe.py
@@ -176,6 +176,7 @@ class Endpoints:
 
     def __init__(self) -> None:
         self.answers: dict[str, tuple[int, bytes]] = {}
+        self.headers: dict[str, dict[str, str]] = {}  # a path's own answer headers
         self.heard: list[dict[str, object]] = []
         outer = self
 
@@ -200,6 +201,8 @@ class Endpoints:
                 self.send_response(status)
                 self.send_header("Content-Type", "application/json")
                 self.send_header("Content-Length", str(len(answer)))
+                for name, value in outer.headers.get(where, {}).items():
+                    self.send_header(name, value)
                 self.end_headers()
                 _ = self.wfile.write(answer)
 
diff --git i/tests/test_probe_claude.py w/tests/test_probe_claude.py
index daae446..a054b65 100644
--- i/tests/test_probe_claude.py
+++ w/tests/test_probe_claude.py
@@ -100,6 +100,46 @@ def test_a_claude_seat_is_read_with_its_own_token_and_a_spent_week_pauses_it(
         # An answer off its shape is unknown.
         web.answers["/a"] = (200, b'{"limits": [{"kind": "weekly_all"}]}')
         assert probe.left("claude") is None
+
+        # Spec 344: the windows come first from a 1-token message's rate-limit headers, on probe_url's host. Its 5h,
+        # 90 % used, is the least left, and the usage endpoint is not asked.
+        unified = "anthropic-ratelimit-unified-"
+        web.answers["/v1/messages"] = (200, b'{"type": "message"}')
+        web.headers["/v1/messages"] = {
+            f"{unified}7d-utilization": "0.07",
+            f"{unified}7d-reset": str(week),
+            f"{unified}5h-utilization": "0.9",
+            f"{unified}5h-reset": str(now + 3600),
+        }
+        usage_asks = len(web.seen("/a"))
+        got = probe.left("claude")
+        assert got is not None and got["left"] == pytest.approx(0.1), got
+        assert got["resets"] == now + 3600 and got["unit"] == "window", got
+        assert len(web.seen("/a")) == usage_asks, "the usage endpoint was asked too"
+        message = web.seen("/v1/messages")[-1]
+        sent = message["headers"]
+        assert isinstance(sent, dict) and message["method"] == "POST", message
+        assert sent.get("authorization") == f"Bearer {CLAUDE_TOKEN}", sent
+        assert sent.get("anthropic-version") == "2023-06-01", sent
+        assert json.loads(str(message["body"]))["max_tokens"] == 1, message
+        # The usage endpoint rate-limited, as on a box with a setup-token: the week alone, from the headers, is read.
+        web.answers["/a"] = (
+            429,
+            b'{"type": "error", "error": {"type": "rate_limit_error"}}',
+        )
+        web.headers["/v1/messages"] = {
+            f"{unified}7d-utilization": "0.07",
+            f"{unified}7d-reset": str(week),
+        }
+        got = probe.left("claude")
+        assert got is not None and got["left"] == pytest.approx(0.93), got
+        assert got["resets"] == week, got
+        # A window with no reset is no reading, for the probe tick keeps only a window with its reset and would send
+        # a message every tick: the usage endpoint is asked, and its 429 leaves the seat unread.
+        web.headers["/v1/messages"] = {f"{unified}7d-utilization": "0.07"}
+        usage_asks = len(web.seen("/a"))
+        assert probe.left("claude") is None
+        assert len(web.seen("/a")) == usage_asks + 1, "the usage endpoint was not asked"
     finally:
         web.close()
     assert all(CLAUDE_STORE not in json.dumps(request) for request in web.heard), (
```
