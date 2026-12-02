# 318 — a Claude seat's usage is read like the others

## What
rudnik/probe.py's `READERS` (spec 032) reads Codex, Kimi and DeepSeek. A Claude seat has no row, so `probe.reading`
gives None and the probe tick (rudnik/ticks/probe.py, specs 032 and 312) neither notes nor pauses it. A Claude seat
whose week is spent is still tried, and with extra usage on, that runs on paid usage. The owner's rule is "seats: never
paid credits" (1 Dec 2026). That rule reverses the v1 decision of spec 032 that the kit shows no subscription login to
any endpoint. Nothing is lifted out of the CLI's store even now. The kit already holds each Claude seat's setup-token
(login kind `token`, `CLAUDE_CODE_OAUTH_TOKEN`, or `CLAUDE_CODE_OAUTH_TOKEN_<SEAT>` for a seat `rudnik seat add`
made, spec 106), and Claude Code runs on that token.

After this spec, `READERS` has a row `"claude": CLAUDE`, where `CLAUDE = {"reader": "claude-usage", "url":
"https://api.anthropic.com/api/oauth/usage"}`. It is the usage endpoint Claude Code itself reads, and the older kit's
fleet-limits reads it too. `_fetch` takes extra headers. For this reader they are `CLAUDE_HEADERS`
(`anthropic-beta: oauth-2025-04-20`, `User-Agent: claude-code`), sent beside the bearer token. `_key` takes a `token`
login as well as a `key` login. The new `_claude` reads the week. It takes the `limits` entry whose `kind` is
`weekly_all` (`percent`, `resets_at`); without one it takes the older `seven_day` (`utilization`, `resets_at`). A
reset is an ISO time or epoch seconds (new `_when`). A per-model week beside it (`weekly_fable`) is not the week. The
reading is one window, `left = 1 - percent/100`, built through `_least`. An answer off this shape is None, as for the
other readers.

The new `reader_of(seat, row)` is the reader lookup `reading` used inline, and `left` no longer turns a seat away for
having no row of its own in `READERS`, so `probe.left("claude-2")` reads as the tick does. It also gives a seat with `seat_of` its
vendor's row when that row is an HTTP reader, so `claude-2` is read with its own token at the same endpoint. Codex's
app-server reads one login, so a `seat_of = "codex"` seat stays unknown. A week read as spent then pauses the seat
until its reset, through spec 312's path unchanged.

No walk may show a token to the real endpoint, and many walks have a Claude seat with a token, some in a `rudnik run`
child process. `reader_of` therefore gives None for the Claude row while `RUDNIK_NO_CLAUDE_USAGE`
(`probe.NO_CLAUDE_USAGE`) is set. tests/conftest.py sets it at import and tests/kit.py's `home()` puts it in the
environment it builds, as both already do for `RUDNIK_NO_ALERTS` (spec 113). The new walk unsets it and points
`[seats.<name>] probe_url` at the local endpoint of tests/test_probe.py's `Box`.

The change is exactly the diff below. It was tried on rudnik-core 4d88df5a.
- tests/test_probe_claude.py fails at the base, with the probe.py change reverted: `AssertionError: a Claude seat's
  usage gave no reading`. It passes with the change.
- tests/test_probe.py, test_seats_add.py, test_no_alerts_env.py, test_loop.py, test_route*.py, test_quota*.py,
  test_module_budget.py, test_privacy*.py and test_spec*.py pass.
- ruff check and format are clean, and `tools/privacy.py` is clean on the files the diff touches.

The diff adds 42 counted rudnik lines, which `tests/grants/318-a-claude-seats-usage-is-read-like-the-others.txt`
grants.

## Acceptance
- [x] tests/test_probe_claude.py's new `test_a_claude_seat_is_read_with_its_own_token_and_a_spent_week_pauses_it`
  passes.
  - Setup: `claude` and a second seat `claude-2` are both ready. `claude-2` is configured as `rudnik seat add claude
    claude-2` writes it: `seat_of = "claude"`, a `key` login `CLAUDE_CODE_OAUTH_TOKEN_CLAUDE_2`.
  - `probe.left("claude")` of a `limits` answer, `weekly_all` 70 % with an ISO reset, beside a `weekly_fable` of 99 %,
    reads left 0.3, that reset and unit `window`. The endpoint saw one GET with the seat's own token as bearer and
    `anthropic-beta: oauth-2025-04-20`, and the `claude` CLI was not run.
  - After one `probe_tick.tick`, `claude` is noted at 0.3 and not paused. `claude-2`, whose older `seven_day` answer
    says utilization 100 with its reset in epoch seconds, was asked with its own token. It is paused until that
    reset, and `route.choices("build", ...)` leaves it out. `probe.left("claude-2")`, by its own name, reads left 0
    and that reset.
  - An answer off its shape (`weekly_all` with no `percent`) reads None.
  - No request holds the CLI's own login store.
  - It fails at the base.
- [x] tests/test_probe.py (its "Claude has no reader" check unchanged, under `RUDNIK_NO_CLAUDE_USAGE`),
  test_seats_add.py, test_no_alerts_env.py, test_loop.py and test_module_budget.py with this spec's grant pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the usage endpoint's two answer shapes. The current one is `{"limits": [{"kind": "weekly_all", "percent": n,
  "resets_at": ISO}, ...]}`. The older one is `{"seven_day": {"utilization": n, "resets_at": ...}}`. Both are as
  the older kit's fleet-limits reads them, served by the local endpoint of tests/test_probe.py.

## Files
- rudnik/probe.py
- tests/conftest.py
- tests/kit.py
- tests/test_probe_claude.py
- tests/grants/318-a-claude-seats-usage-is-read-like-the-others.txt

## Depends on
-

## Out of scope
- The five-hour window and the per-model weeks. Only the week is judged, as the older kit does.
- Reading usage from a model call's `anthropic-ratelimit-unified-*` headers (the older kit's first way). It costs a call.
- Honouring a 429's `Retry-After` from the endpoint. A refused read is None (unknown), as for the other readers.
- Telling whether extra usage is on.
- Leaving out a Claude seat that cannot be read, or one under its reserve. That is spec 319.
- docs/design/product.md still says Claude seats read unknown in v1. Updating it is left to a docs change.

## Exactly
```diff
diff --git i/rudnik/probe.py w/rudnik/probe.py
index bbda7f6..b483d93 100644
--- i/rudnik/probe.py
+++ w/rudnik/probe.py
@@ -1,12 +1,14 @@
 """What a seat has left, where the vendor says so: its own CLI or a documented API with the user's key (spec 032).
 
-No subscription login is lifted out of a CLI's store, so a seat with no row in READERS (Claude) reads unknown.
+No subscription login is lifted out of a CLI's store. A Claude seat is read with its own setup-token, the one the CLI
+runs on, at the usage endpoint Claude Code itself reads: its weekly window, so a spent week pauses it (spec 318).
 A reading is None for unknown, never for out: no reader, a reader that fails, an answer off its shape.
 """
 
 import http.client
 import json
 import math
+import os
 import urllib.error
 import urllib.request
 from collections.abc import Callable
@@ -17,7 +19,9 @@ from urllib.parse import urlsplit
 from rudnik import appserver, conf, role, seats
 
 # One row a vendor: its reader and, for an HTTP reader, the default URL `[seats.<name>] probe_url` replaces.
+CLAUDE = {"reader": "claude-usage", "url": "https://api.anthropic.com/api/oauth/usage"}
 READERS: dict[str, dict[str, str]] = {
+    "claude": CLAUDE,
     "codex": {"reader": "codex-app-server"},
     "kimi": {"reader": "kimi-usages", "url": "https://api.kimi.com/coding/v1/usages"},
     "deepseek": {
@@ -30,6 +34,8 @@ APP_SERVER_SECONDS = 2.0
 HTTP_SECONDS = 10.0
 MAX_ANSWER_BYTES = 1024 * 1024
 URL_SCHEMES = ("http", "https")
+NO_CLAUDE_USAGE = "RUDNIK_NO_CLAUDE_USAGE"
+CLAUDE_HEADERS = {"anthropic-beta": "oauth-2025-04-20", "User-Agent": "claude-code"}
 PERCENT = 100.0
 
 Window = tuple[float, float | None]
@@ -50,15 +56,13 @@ class Reading(TypedDict):
 
 def left(seat: str) -> Reading | None:
     """{"left", "resets", "unit", "money"} of seat as its vendor tells it now; None for unknown."""
-    if seat not in READERS:
-        return None
     row = role.seats_here().get(seat)
     return reading(seat, row) if row is not None else None
 
 
 def reading(seat: str, row: conf.Table) -> Reading | None:
     """left() for a seat whose row (role.seats_here()) the caller holds."""
-    reader = READERS.get(seat)
+    reader = reader_of(seat, row)
     if reader is None:
         return None
     # A metered key with no yes, or a seat config.toml switches off, is shown to nothing, its own endpoint included.
@@ -71,10 +75,21 @@ def reading(seat: str, row: conf.Table) -> Reading | None:
             _codex,
             appserver.ask("account/rateLimits/read", timeout=APP_SERVER_SECONDS),
         )
-    answer = _fetch(str(row.get("probe_url") or reader["url"]), _key(row))
+    headers = CLAUDE_HEADERS if kind == "claude-usage" else {}
+    answer = _fetch(str(row.get("probe_url") or reader["url"]), _key(row), headers)
     if answer is None:
         return None
-    return _shaped(_kimi if kind == "kimi-usages" else _deepseek, answer)
+    parse = {"claude-usage": _claude, "kimi-usages": _kimi}.get(kind, _deepseek)
+    return _shaped(parse, answer)
+
+
+def reader_of(seat: str, row: conf.Table) -> dict[str, str] | None:
+    """seat's row of READERS; a seat `rudnik seat add` made (`seat_of`) has its vendor's HTTP reader, with its own key
+    (spec 318)."""
+    vendor = READERS.get(str(row.get("seat_of")), {})
+    found = READERS.get(seat) or (vendor if "url" in vendor else None)
+    # The kit's own walks set NO_CLAUDE_USAGE, so none shows a token to Claude's endpoint.
+    return None if found is CLAUDE and os.environ.get(NO_CLAUDE_USAGE) else found
 
 
 def _shaped(
@@ -148,6 +163,29 @@ def _epoch(said: object) -> float:
         raise _OffShape from err
 
 
+def _claude(answer: object) -> Reading | None:
+    """Claude's usage (spec 318): `limits`' `weekly_all` (`percent`, `resets_at`), else the older `seven_day`
+    (`utilization`); a reset is an ISO time or epoch seconds."""
+    answer = _table(answer)
+    limits = answer.get("limits")
+    items: list[object] = limits if isinstance(limits, list) else []
+    week = next((t for t in map(_table, items) if t.get("kind") == "weekly_all"), None)
+    if week is None:
+        old = _table(answer.get("seven_day"))
+        week = {"percent": old.get("utilization"), "resets_at": old.get("resets_at")}
+    said = week.get("resets_at")
+    resets = None if said is None else _when(said)
+    return _least([(1 - _number(week.get("percent")) / PERCENT, resets)])
+
+
+def _when(said: object) -> float:
+    """A reset as epoch seconds, given as a number, a numeric string or an ISO time."""
+    try:
+        return _number(said)
+    except _OffShape:
+        return _epoch(said)
+
+
 def _kimi_window(detail: object) -> Window:
     detail = _table(detail)
     limit, remaining = _number(detail.get("limit")), _number(detail.get("remaining"))
@@ -186,15 +224,15 @@ def _deepseek(answer: object) -> Reading | None:
 
 
 def _key(row: conf.Table) -> str:
-    """The seat's API key, from the environment or keys.env; "" when its login is no key."""
+    """The seat's API key or token, from the environment or keys.env; "" when its login is neither."""
     login = row.get("login")
-    if not conf.is_table(login) or login.get("kind") != "key":
+    if not conf.is_table(login) or login.get("kind") not in ("key", "token"):
         return ""
     name = login.get("name")
     return seats.secret(name) if isinstance(name, str) else ""
 
 
-def _fetch(url: str, key: str) -> object:
+def _fetch(url: str, key: str, extra: dict[str, str]) -> object:
     """The JSON answer of a GET of url with key as bearer token; None for no key, a bad URL, a failure or no JSON."""
     if not key:
         return None
@@ -202,7 +240,11 @@ def _fetch(url: str, key: str) -> object:
         # urlsplit and Request raise ValueError on a malformed probe_url; a scheme past http(s) is never opened.
         if urlsplit(url).scheme not in URL_SCHEMES:
             return None
-        headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
+        headers = {
+            "Authorization": f"Bearer {key}",
+            "Accept": "application/json",
+            **extra,
+        }
         request = urllib.request.Request(url, headers=headers)
         with urllib.request.urlopen(request, timeout=HTTP_SECONDS) as response:
             body: bytes = response.read(MAX_ANSWER_BYTES + 1)
diff --git i/tests/conftest.py w/tests/conftest.py
index b39d603..16bbace 100644
--- i/tests/conftest.py
+++ w/tests/conftest.py
@@ -9,6 +9,8 @@ from pathlib import Path
 import pytest
 
 os.environ["RUDNIK_NO_ALERTS"] = "1"
+# Spec 318: no walk shows a token to Claude's usage endpoint.
+os.environ["RUDNIK_NO_CLAUDE_USAGE"] = "1"
 # Spec 202: a plug-in installed in this interpreter's site folders never answers a walk; a walk's own site folder does.
 os.environ["RUDNIK_PLUGINS_SKIP"] = os.pathsep.join(
     dict.fromkeys(
diff --git i/tests/grants/318-a-claude-seats-usage-is-read-like-the-others.txt w/tests/grants/318-a-claude-seats-usage-is-read-like-the-others.txt
new file mode 100644
index 0000000..88acd86
--- /dev/null
+++ w/tests/grants/318-a-claude-seats-usage-is-read-like-the-others.txt
@@ -0,0 +1 @@
+rudnik +42 a Claude seat's usage is read like the others
diff --git i/tests/kit.py w/tests/kit.py
index 055eb97..adaeff2 100644
--- i/tests/kit.py
+++ w/tests/kit.py
@@ -60,6 +60,7 @@ def home(tmp: Path) -> dict[str, str]:
         RUDNIK_CONFIG=str(tmp / "config"),
         RUDNIK_STATE=str(tmp / "state"),
         RUDNIK_NO_ALERTS="1",
+        RUDNIK_NO_CLAUDE_USAGE="1",
         PATH=os.pathsep.join(filter(None, [str(bin_dir), os.environ.get("PATH")])),
         GIT_CONFIG_GLOBAL="/dev/null",
         GIT_CONFIG_NOSYSTEM="1",
diff --git i/tests/test_probe_claude.py w/tests/test_probe_claude.py
new file mode 100644
index 0000000..fa6d132
--- /dev/null
+++ w/tests/test_probe_claude.py
@@ -0,0 +1,107 @@
+"""A Claude seat's usage is read like the others' (spec 318).
+
+The kit's home, the fake `claude` and the local endpoint are tests/test_probe.py's `Box`; the kit's home sets
+`RUDNIK_NO_CLAUDE_USAGE` for every walk, so this walk unsets it and points each seat's `probe_url` at the local
+endpoint. The answers are the usage endpoint's two shapes: `limits` with a `weekly_all` week, and the older
+`seven_day` with its `utilization`."""
+
+import json
+import sys
+import time
+from pathlib import Path
+
+import pytest
+
+HERE = Path(__file__).resolve().parent
+if str(HERE) not in sys.path:
+    sys.path.insert(0, str(HERE))
+
+from test_probe import (  # pyright: ignore[reportImplicitRelativeImport]
+    CLAUDE_STORE,
+    CLAUDE_TOKEN,
+    DAY,
+    Box,
+    _iso,
+)
+
+from rudnik import probe, quota, role, route
+from rudnik.ticks import probe as probe_tick
+
+SECOND_TOKEN = "sekrit-claude-second-token"
+
+
+def test_a_claude_seat_is_read_with_its_own_token_and_a_spent_week_pauses_it(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    box = Box(
+        tmp_path,
+        monkeypatch,
+        keys={
+            "CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN,
+            "CLAUDE_CODE_OAUTH_TOKEN_CLAUDE_2": SECOND_TOKEN,
+        },
+    )
+    monkeypatch.delenv("RUDNIK_NO_CLAUDE_USAGE")
+    web = box.endpoints
+    try:
+        # A second seat of the vendor, as `rudnik seat add claude claude-2` writes it.
+        box.config(
+            f"[seats.claude]\nprobe_url = {json.dumps(web.url('/a'))}\n\n"
+            f"[seats.claude-2]\nprobe_url = {json.dumps(web.url('/b'))}\n\n"
+            '[vendors.claude-2]\nfamily = "anthropic"\nwrites = true\nseat_of = "claude"\n'
+            'command = ["claude", "-p", "--model", "{model}"]\n'
+            'env = { CLAUDE_CODE_OAUTH_TOKEN = "{key}" }\n\n'
+            '[vendors.claude-2.login]\nkind = "key"\nname = "CLAUDE_CODE_OAUTH_TOKEN_CLAUDE_2"\n'
+            'make = "claude setup-token"\n'
+        )
+        now = int(time.time())
+        week = now + 3 * DAY
+        # The seat's week 70 % used (a per-model week beside it is not the week); the second seat's week spent, its
+        # reset in epoch seconds.
+        a = {"limits": [{"kind": "weekly_all", "percent": 70, "resets_at": _iso(week)}]}
+        a["limits"].append({"kind": "weekly_fable", "percent": 99})
+        b = {"seven_day": {"utilization": 100.0, "resets_at": str(week + DAY)}}
+        web.answers["/a"] = (200, json.dumps(a).encode())
+        web.answers["/b"] = (200, json.dumps(b).encode())
+        ready = {
+            n for n, row in role.seats_here().items() if row.get("state") == "ready"
+        }
+        assert {"claude", "claude-2"} <= ready, ready
+
+        got = probe.left("claude")
+        assert got is not None, "a Claude seat's usage gave no reading"
+        assert got["left"] == pytest.approx(0.3) and got["resets"] == week, got
+        assert got["unit"] == "window", got
+        (asked,) = web.seen("/a")
+        headers = asked["headers"]
+        assert isinstance(headers, dict) and asked["method"] == "GET", asked
+        assert headers.get("authorization") == f"Bearer {CLAUDE_TOKEN}", headers
+        assert headers.get("anthropic-beta") == "oauth-2025-04-20", headers
+        assert box.calls("claude") == [], "the claude CLI was run for a reading"
+
+        # One tick keeps the first seat's week and pauses the second, spent, until its week resets.
+        probe_tick.tick("demo")
+        stamp = time.time()
+        assert quota.readings(stamp)["claude"].left == pytest.approx(0.3)
+        held = quota.paused(stamp)
+        assert held.get("claude-2", (0.0,))[0] == week + DAY, held
+        assert "claude" not in held, held
+        (second,) = web.seen("/b")
+        assert second["headers"].get("authorization") == f"Bearer {SECOND_TOKEN}"  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
+        # The second seat reads by its own name as well, not only through the tick.
+        alone = probe.left("claude-2")
+        assert alone is not None and alone["left"] == pytest.approx(0.0), alone
+        assert alone["resets"] == week + DAY, alone
+        picked = route.choices(
+            "build", role.seats_here(), route.load_ranks(), paused=held
+        )
+        assert "claude-2" not in [choice.seat for choice in picked], picked
+
+        # An answer off its shape is unknown.
+        web.answers["/a"] = (200, b'{"limits": [{"kind": "weekly_all"}]}')
+        assert probe.left("claude") is None
+    finally:
+        web.close()
+    assert all(CLAUDE_STORE not in json.dumps(request) for request in web.heard), (
+        "the CLI's own login store was sent"
+    )
```
