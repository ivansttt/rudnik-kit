# 322 — the board serves a service worker and keeps a phone's push subscription

## What
The board (plugins/board) is a web app a phone keeps on its home screen (spec 257: `MANIFEST`, `APP`), and since spec
313 the phone reaches it through `tailscale serve` under a name in `[board] names`. But the page has no service worker
and the board takes no push subscription, so the only alert a phone gets is the alerts plug-in's ntfy message
(`rudnik_alerts.post`), whose tap opens a browser, not the board. Web push to the board's own web app needs three parts:
a service worker that shows a push, a subscription the browser hands the box, and a sender that signs (VAPID, RFC 8292)
and encrypts (RFC 8291) each push. This spec is the first two; the sender is the follow-up spec (Out of scope).

After this spec:
- plugins/board/rudnik_board/sw.js is the service worker: a `push` event shows a notification from the push's JSON
  object `{title, body, url}`, a field that is not a non-empty string taking its default (title "rudnik", body "", url
  `/`); a push that is not a JSON object (no data, not JSON, or JSON such as `null`, `3`, `"hi"`, `[1]`) shows its text,
  or "" with no data, under the title "rudnik". A `notificationclick` focuses an open board window and navigates it to
  `url`, or opens one (also when that navigation fails); a `url` of another origin, or one `new URL` cannot parse
  against the board's origin, goes to the board's `/`. So no push and no tap ends in a thrown error with nothing shown
  or opened. It takes over at once (`skipWaiting`, `clients.claim`). It caches nothing.
- `_Board.__init__` reads it once into `board.worker`, as it reads page.html. `do_GET` answers `WORKER = "/sw.js"` with
  200, `text/javascript`, after the Host check as every path is.
- page.html registers it: `navigator.serviceWorker.register("/sw.js")` when the browser has `serviceWorker`.
- `do_POST` takes `SUBSCRIBE = "/push/subscribe"` beside the `ACTIONS` paths, after the Host and token checks as
  they are. Its JSON body (`_sent()`) goes through the new `push.subscription`: an object whose `endpoint` is printable
  ASCII matching `https://<host>[:port]/...` (`push.ENDPOINT`) and whose `keys` is an object with `p256dh` and `auth`,
  each non-empty printable ASCII, becomes `{"endpoint": ..., "keys": {"p256dh": ..., "auth": ...}}` (other fields
  dropped); anything else is 400 `the body is a push subscription`. A subscription goes to `push.keep` through
  `_done`: 200 `subscribed`.
- New module plugins/board/rudnik_board/push.py: `subscription(sent)`, `kept()` (the list in `<state>/board/push.json`,
  `[]` when there is none) and `keep(sub)`, which under `conf.locked` writes, with `conf.write_atomic` (0600: an
  endpoint lets anyone holding it push to that phone), the kept list without any entry of the same endpoint, then
  `sub`. So a browser that subscribes again with new keys replaces its entry.
- `_handler`'s docstring names both paths. The board's size bound in
  `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` grows by 13 lines for it, and push.py
  holds 45 lines at most.

The Host allow-list needs nothing more: since spec 313 `_local()` already admits the `[board] names` a phone uses, and
/sw.js and /push/subscribe go through it as every path does. A service worker needs a secure origin, which `tailscale
serve`'s https gives (127.0.0.1 counts as secure too).

The plug-in lives under plugins/, which tests/test_module_budget.py does not count: no grant.

The change is exactly the diff below (tried on rudnik-core 030dfa5c; the new test fails at the base at its first
assertion, the page holding no `serviceWorker.register("/sw.js")`, and passes with the change; tests/test_board.py passes;
ruff check and format clean; `tools/privacy.py` clean on the files the diff touches and this spec).

## Acceptance
- [x] tests/test_board.py's new `test_the_board_serves_its_service_worker_and_keeps_a_phones_push_subscription` passes.
  With `rudnik board --port N` serving one home: GET / holds `serviceWorker.register("/sw.js")`; GET /sw.js is 200,
  `text/javascript`, and holds `addEventListener("push"`, `showNotification` and `addEventListener("notificationclick"`.
  POST /push/subscribe with no token is 403 and with the token and an `http://` endpoint, a `keys` without `auth`, or a
  body with no endpoint is 400, and none of these makes `<state>/board/push.json`. Three tokened subscriptions, endpoint
  one, endpoint two, then endpoint one with new keys, are each 200 `subscribed`, and push.json then holds exactly
  `[two, one-with-new-keys]`, mode 0600. It fails at the base.
- [x] `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` passes with the board's bound grown by
  13 and push.py at 45 lines at most.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: GET /sw.js and POST /push/subscribe from the board's own page in a browser on the owner's phone or laptop,
  through 127.0.0.1 or a `[board] names` host; the body is what `PushSubscription.toJSON()` gives (`endpoint`,
  `expirationTime`, `keys.p256dh`, `keys.auth`), at most `BODY_MOST_BYTES`.

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- plugins/board/rudnik_board/push.py
- plugins/board/rudnik_board/sw.js
- tests/test_board.py

## Depends on
-

## Out of scope
- Sending a push (the follow-up spec): a VAPID key pair made once in the state folder (0600), GET /push/key serving
  its public key, the page's "alerts on this phone" button calling `pushManager.subscribe` with it and POSTing the result
  here, and a web push transport in the alerts plug-in beside `post`: each queued message as `{title, body, url}`, RFC
  8291 aes128gcm encrypted to every kept subscription with a VAPID (ES256) header, a 404 or 410 dropping that
  subscription from push.json. That needs P-256 ECDH, ECDSA and AES-128-GCM, which the standard library lacks: the
  follow-up decides between a `cryptography` dependency on rudnik-alerts and another route.
- An offline cache in the service worker, per-phone kinds and quiet hours (the older kit's `prefs`), and a test push.
- Any change to the Host allow-list (spec 313) or to the ntfy alerts.

## Exactly
```diff
diff --git i/plugins/board/rudnik_board/__init__.py w/plugins/board/rudnik_board/__init__.py
index 3196585b..be755dc3 100644
--- i/plugins/board/rudnik_board/__init__.py
+++ w/plugins/board/rudnik_board/__init__.py
@@ -34,7 +34,7 @@ from rudnik.ticks.beat import SILENT_AFTER_SECONDS
 from rudnik.verbs import doctor, hold, note, reject, retry, stop, withdraw
 from rudnik.verbs.version import declared_version
 
-from . import tools
+from . import push, tools
 from .account import card_of as _card
 from .account import code, share
 from .account import tables as _tables
@@ -84,6 +84,10 @@ APP: dict[str, object] = {
 }
 APP.update({"background_color": "#fafafa", "theme_color": "#1565c0"})
 APP.update({"icons": [{"src": ICON, "sizes": "any", "type": "image/svg+xml"}]})
+WORKER, SUBSCRIBE = (
+    "/sw.js",
+    "/push/subscribe",
+)  # the service worker, a phone's push subscription (spec 322)
 
 
 def tick(name: str) -> None:
@@ -420,6 +424,7 @@ class _Board:
         self.token: bytes = made.encode("ascii")
         page = files(__package__).joinpath("page.html").read_bytes()
         self.page: bytes = page.replace(b"RUDNIK_TOKEN", self.token)
+        self.worker: bytes = files(__package__).joinpath("sw.js").read_bytes()
         self.last: dict[str, conf.Table] = {}
         self.body: bytes = b""
         self.etag: str = ""
@@ -444,10 +449,11 @@ def _said(value: object) -> TypeGuard[str]:
 
 
 def _handler(board: _Board) -> type[BaseHTTPRequestHandler]:
-    """GET / is the page, GET /manifest.webmanifest its web app (spec 257), GET /feature/<project>/<spec> a feature's
-    records (spec 282), GET /board.json the snapshot (304 when its ETag is asked again), any other path 404; POST /retry,
-    /stop, /note, /withdraw and /reject with the token run the verb (specs 228, 256), /answer the answer (spec 240),
-    /look a look (spec 269); else 405. A Host not local: 403."""
+    """GET / is the page, GET /manifest.webmanifest its web app (spec 257), GET /sw.js its service worker (spec 322),
+    GET /feature/<project>/<spec> a feature's records (spec 282), GET /board.json the snapshot (304 when its ETag is
+    asked again), any other path 404; POST /retry, /stop, /note, /withdraw and /reject with the token run the verb
+    (specs 228, 256), /answer the answer (spec 240), /look a look (spec 269), /push/subscribe keeps a phone's push
+    subscription (spec 322); else 405. A Host not local: 403."""
 
     class Page(BaseHTTPRequestHandler):
         timeout = 5  # seconds: a body shorter than its length cannot hold the one-request server
@@ -466,6 +472,8 @@ def _handler(board: _Board) -> type[BaseHTTPRequestHandler]:
                 return self._send(
                     200, json.dumps(APP).encode("utf-8"), "application/manifest+json"
                 )
+            if self.path == WORKER:
+                return self._send(200, board.worker, "text/javascript")
             if self.path.startswith(SHOT):
                 parts = [unquote(p) for p in self.path.removeprefix(SHOT).split("/")]
                 found = shot(*parts) if len(parts) == SHOT_PARTS else None
@@ -479,7 +487,7 @@ def _handler(board: _Board) -> type[BaseHTTPRequestHandler]:
             return self._send(200, board.body, "application/json")
 
         def do_POST(self) -> None:
-            if self._local() and self.path not in (*ACTIONS, ANSWER, LOOK):
+            if self._local() and self.path not in (*ACTIONS, ANSWER, LOOK, SUBSCRIBE):
                 return self._send(405, b"method not allowed\n")
             sent = self.headers.get("X-Rudnik-Token", "").encode("utf-8")
             if not (self._local() and secrets.compare_digest(sent, board.token)):
@@ -488,6 +496,10 @@ def _handler(board: _Board) -> type[BaseHTTPRequestHandler]:
                 return self._answer()
             if self.path == LOOK:
                 return self._look()
+            if self.path == SUBSCRIBE:
+                if (sub := push.subscription(self._sent())) is None:
+                    return self._send(400, b"the body is a push subscription\n")
+                return self._done(lambda: push.keep(sub), "subscribed")
             if (args := self._args()) is None:
                 return self._send(
                     400, b'the body is {"spec": "<project>/<spec>", "words": "..."}\n'
diff --git i/plugins/board/rudnik_board/page.html w/plugins/board/rudnik_board/page.html
index aceafc5f..af41c922 100644
--- i/plugins/board/rudnik_board/page.html
+++ w/plugins/board/rudnik_board/page.html
@@ -99,4 +99,5 @@ async function refresh() {
 }
 refresh();
 setInterval(refresh, 5000);
+if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");  // spec 322
 </script></body></html>
diff --git i/plugins/board/rudnik_board/push.py w/plugins/board/rudnik_board/push.py
new file mode 100644
index 00000000..5aae669a
--- /dev/null
+++ w/plugins/board/rudnik_board/push.py
@@ -0,0 +1,44 @@
+"""The phone's push subscriptions (spec 322): what a browser's `PushManager.subscribe` gives, kept on the box, one per
+endpoint, in the state folder's board/push.json (0600: an endpoint is a capability to push to that phone)."""
+
+import json
+import re
+
+from rudnik import conf
+
+FILE = "push.json"
+KEYS = ("p256dh", "auth")
+ENDPOINT = re.compile(r"https://[A-Za-z0-9.-]+(:[0-9]{1,5})?/[!-~]*")
+Subscription = dict[str, object]
+
+
+def subscription(sent: dict[str, object]) -> Subscription | None:
+    """sent as a subscription to keep: an https endpoint and the keys p256dh and auth, printable ASCII; else None."""
+    endpoint, keys = sent.get("endpoint"), sent.get("keys")
+    held = {key: keys.get(key) for key in KEYS} if conf.is_table(keys) else {}
+    words = [endpoint, *held.values()]
+    if len(words) != 1 + len(KEYS) or not all(
+        isinstance(w, str) and w and w.isascii() and w.isprintable() for w in words
+    ):
+        return None
+    return (
+        {"endpoint": endpoint, "keys": held}
+        if ENDPOINT.fullmatch(str(endpoint))
+        else None
+    )
+
+
+def kept() -> list[Subscription]:
+    path = conf.state_dir() / "board" / FILE
+    held: object = json.loads(path.read_bytes()) if path.is_file() else []
+    listed: list[object] = held if isinstance(held, list) else []  # pyright: ignore[reportUnknownVariableType]
+    return [each for each in listed if conf.is_table(each)]
+
+
+def keep(sub: Subscription) -> None:
+    """sub kept in place of any kept one with its endpoint."""
+    path = conf.state_dir() / "board" / FILE
+    path.parent.mkdir(mode=conf.PRIVATE_DIR_MODE, parents=True, exist_ok=True)
+    with conf.locked(path):
+        others = [each for each in kept() if each.get("endpoint") != sub["endpoint"]]
+        conf.write_atomic(path, json.dumps([*others, sub]) + "\n")
diff --git i/plugins/board/rudnik_board/sw.js w/plugins/board/rudnik_board/sw.js
new file mode 100644
index 00000000..897e6609
--- /dev/null
+++ w/plugins/board/rudnik_board/sw.js
@@ -0,0 +1,24 @@
+// The board's service worker (spec 322): a push is a notification, and a tap on it opens the board at its url.
+const said = (v, or) => (typeof v === "string" && v ? v : or);  // a field that is no non-empty string takes its default
+self.addEventListener("push", (e) => {
+  let d = null;
+  try { d = e.data ? e.data.json() : null; } catch { d = null; }
+  if (!d || typeof d !== "object" || Array.isArray(d)) d = { body: e.data ? e.data.text() : "" };
+  const url = said(d.url, "/");
+  const shown = { body: said(d.body, ""), tag: url, data: { url } };
+  e.waitUntil(self.registration.showNotification(said(d.title, "rudnik"), shown));
+});
+self.addEventListener("notificationclick", (e) => {
+  e.notification.close();
+  const home = self.location.origin + "/";
+  let at = null;
+  try { at = new URL(said(e.notification.data?.url, "/"), home); } catch { at = null; }
+  const url = at && at.origin === self.location.origin ? at.href : home;
+  e.waitUntil(clients.matchAll({ type: "window", includeUncontrolled: true }).then((ws) => {
+    const w = ws.find((c) => c.url.startsWith(home));
+    const open = () => clients.openWindow(url);
+    return w ? w.navigate(url).then((c) => (c || w).focus()).catch(open) : open();
+  }));
+});
+self.addEventListener("install", () => self.skipWaiting());
+self.addEventListener("activate", (e) => e.waitUntil(clients.claim()));
diff --git i/tests/test_board.py w/tests/test_board.py
index c1df5c38..f6d3ac00 100644
--- i/tests/test_board.py
+++ w/tests/test_board.py
@@ -627,13 +627,15 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     # looks.py holds 90 lines at most (spec 269), and by 10 more for a project's hold and its lifting (spec 278), and by
     # 10 more for a feature's page from its ledger (spec 282), and by 10 more for the tools a box runs (spec 290), and by
     # 20 more for the looks judge's shots, whose module shots.py holds 45 lines at most (spec 292), and by 10 more for
-    # the names config.toml lets the board answer to (spec 313).
+    # the names config.toml lets the board answer to (spec 313), and by 13 more for the service worker and a phone's
+    # push subscription, whose module push.py holds 45 lines at most (spec 322).
     board_pkg = ROOT / "plugins" / "board" / "rudnik_board"
     for module, most in (
         ("show.py", 69),
         ("logs.py", 69),
         ("looks.py", 90),
         ("shots.py", 45),
+        ("push.py", 45),
     ):
         size = (board_pkg / module).read_bytes().count(b"\n")
         assert size <= most, (module, size)
@@ -651,7 +653,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     ]
     assert (
         sum(sizes)
-        <= 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20 + 10 + 10 + 10 + 20 + 10
+        <= 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20 + 10 + 10 + 10 + 20 + 10 + 13
     ), sizes
 
     # The page: `rudnik board --port N` in a thread, on the loopback address. GET / is the HTML page; GET /board.json the
@@ -1180,6 +1182,67 @@ def test_the_board_answers_a_name_config_toml_lists_and_no_other(
     assert head == "hold release now", head
 
 
+def test_the_board_serves_its_service_worker_and_keeps_a_phones_push_subscription(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    # Spec 322: the page registers /sw.js, which shows a push as a notification; a tokened POST /push/subscribe keeps
+    # the browser's subscription in the state folder's board/push.json, one per endpoint, and refuses what is not one.
+    tmp = tmp_path.resolve()
+    site = tmp / "site"
+    site.mkdir()
+    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
+    remote = kit.remote(
+        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
+    )
+    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
+    port = _free_port()
+    phone = {
+        "endpoint": "https://push.example/send/one",
+        "keys": {"p256dh": "BPk", "auth": "au"},
+    }
+    other = {
+        "endpoint": "https://push.example/send/two",
+        "keys": {"p256dh": "BQk", "auth": "av"},
+    }
+    renewed = phone | {"keys": {"p256dh": "BRk", "auth": "aw"}}
+    with home.use():
+        server = threading.Thread(
+            target=cli.main, args=(["board", "--port", str(port)],), daemon=True
+        )
+        server.start()
+        _serving(port, server)
+        token = (home.state() / "board" / "token").read_text(encoding="utf-8").strip()
+        code, _, page = _ask(port, "GET", "/")
+        assert code == 200 and b'serviceWorker.register("/sw.js")' in page, code
+        code, headers, worker = _ask(port, "GET", "/sw.js")
+        assert code == 200, (code, worker)
+        assert headers.get("content-type") == "text/javascript", headers
+        assert b'addEventListener("push"' in worker and b"showNotification" in worker
+        assert b'addEventListener("notificationclick"' in worker, worker
+        sent = {"Content-Type": "application/json", "X-Rudnik-Token": token}
+        kept = home.state() / "board" / "push.json"
+        code, _, said = _ask(
+            port, "POST", "/push/subscribe", body=json.dumps(phone).encode()
+        )
+        assert code == 403 and not kept.exists(), (code, said)
+        for bad in (
+            phone | {"endpoint": "http://push.example/send/one"},
+            phone | {"keys": {"p256dh": "BPk"}},
+            {"spec": home.name},
+        ):
+            code, _, said = _ask(
+                port, "POST", "/push/subscribe", sent, json.dumps(bad).encode()
+            )
+            assert code == 400 and not kept.exists(), (bad, code, said)
+        for each in (phone, other, renewed):
+            code, _, said = _ask(
+                port, "POST", "/push/subscribe", sent, json.dumps(each).encode()
+            )
+            assert (code, said) == (200, b"subscribed\n"), (code, said)
+    assert json.loads(kept.read_bytes()) == [other, renewed]
+    assert kept.stat().st_mode & 0o777 == 0o600, oct(kept.stat().st_mode)
+
+
 def test_a_box_never_takes_back_its_own_pause_from_its_own_card(
     tmp_path: Path, monkeypatch: pytest.MonkeyPatch
 ) -> None:
```
