# each alert also reaches the phone by Web Push: the sending

## What
Spec 322 serves the board's service worker and keeps each phone's push subscription in the state folder's
`board/push.json` (plugins/board/rudnik_board/push.py `keep`), but nothing sends a push, and the page never subscribes:
page.html only registers `/sw.js`, with no `pushManager.subscribe` and no VAPID key to give it. Alerts reach the phone
by ntfy alone (plugins/alerts `post`).

After this spec:
- the new plugins/board/rudnik_board/webpush.py sends standard Web Push: `send(title, body)` posts the JSON
  `{"title", "body"}` that sw.js already shows to each subscription `push.kept()` returns, encrypted by `encrypt` as one
  RFC 8291 aes128gcm record (an ephemeral P-256 key, ECDH with the phone's `p256dh`, HKDF with its `auth`), with the
  headers `TTL`, `Urgency: high`, `Content-Encoding: aes128gcm` and `Authorization: vapid t=<ES256 JWT>, k=<public key>`
  (RFC 8292; `aud` the endpoint's origin, `exp` 12 hours on, `sub` the project's repository URL). The JSON is cut by
  `_payload` (the body first, then the title) until it fits the one 4096-byte record (`RECORD_SIZE`) it is sent as, the
  body a push service must take (RFC 8030): an old queued message with a 5000-character body still goes, shortened, and
  the record never outgrows the size it declares. A subscription its push service answers 404 or 410
  is dropped from `board/push.json` only as it was sent: the drop compares the whole kept
  entry, so one `push.keep` renewed with new keys at that endpoint meanwhile (spec 322) stays. Any other answer outside
  2xx, or any fault (a bad key, a refused connection, no answer in 10 s), is one line
  `rudnik: push to <host>: <status, or the fault's type name>` on stderr. The 10 s bounds one message's pushes to every
  phone together, not one read and not one phone: `_posts` runs each subscription's exchange in a daemon thread of its
  own, all at once, joins them against one deadline of `TIMEOUT_SECONDS` less a 1 s grace, then sets a cancel flag and
  shuts every open socket down, and waits out the grace. So a message held by trickling or silent services costs the
  alerts tick (which holds `state.json`'s lock, as for ntfy) at most 10 s on top of ntfy's own 10 s, however many phones
  are kept. As in ntfy's `_exchange`, each worker connects first and sends only if the flag is unset, and closes its
  connection in a `finally`: one still resolving the endpoint's name at the deadline sends nothing once it resolves. The
  endpoint itself is never printed: it is a capability, so a fault is named by its exception's type alone, never its text (http.client's `BadStatusLine` quotes
  the answer's line, which may quote the endpoint).
- `send` never raises: a fault reading `board/push.json`, making the key or dropping the gone ones (its lock, its reread,
  its write) is one line `rudnik: push: <type name>` on stderr, so the message ntfy took leaves the alerts queue as
  today and is never sent twice.
- the VAPID key pair is made by the kit on first need, not by install.sh: `vapid()` writes a P-256 key as PKCS8 PEM to
  the state folder's `board/vapid.pem` (0600, under its lock) when absent and reads it after; it is never printed.
  `send` with no subscription makes no key.
- the board serves the public key: `_Board` puts `public_key()` (the uncompressed point, base64url) into page.html's new
  `<meta name="rudnik-vapid">`, and the page gets a **phone alerts** button (where `PushManager` exists) that asks leave
  to notify, subscribes with `applicationServerKey` set to that key and POSTs the subscription to `/push/subscribe` with
  the token, as spec 322's handler expects.
- plugins/alerts `post` hands each message a server took (2xx) at priority `high` to `rudnik_board.webpush.send` too, so
  each queued stop or question that needs the owner, each loud fleet alarm and `rudnik alerts --test` reach the phone
  both ways, once per message ntfy took. A `low` one (a stop of the machine, spec 166; a fleet alarm already sent or of
  the kit, spec 169) goes by ntfy alone, which shows it without a sound: sw.js has no silent notification, so it is
  never pushed. With no board plug-in installed (an ImportError) ntfy alone goes, as today. ntfy itself is unchanged.
- crypto is `cryptography` (AES-GCM, ECDH, ECDSA, HKDF), never hand-rolled: plugins/board/pyproject.toml declares
  `cryptography>=42`, so `uv tool install --with plugins/board` (the README's line and install.sh's `--join`) installs it;
  the core keeps `dependencies = []`. Spec 365 already put `cryptography>=42` in pyproject.toml's dev group and
  `cryptography` in `.rudnik.toml`'s `setup`, so the gate (which reads `setup` from origin/main, rudnik/project.py
  `settings`) installs it before this spec's tests import it.
- README.md's alerts row says where the keys live, that a low message goes by ntfy alone and that ntfy still works alongside.

## Acceptance
- [x] tests/test_alerts_webpush.py's `test_an_alert_reaches_each_kept_phone_by_web_push_and_a_gone_one_is_dropped`:
  with plugins/alerts and plugins/board installed as tests/kit.py's `plugin` does, two subscriptions kept by
  `push.keep`, each with a real P-256 key pair and a 16-byte auth secret made as a browser makes them, and pointing at a
  local HTTP push service stand-in that answers 201 for one and 410 for the other; the board's page carries a 65-byte
  VAPID key in `rudnik-vapid` and the word `applicationServerKey`, and `board/vapid.pem` is 0600. A stop logged in the
  ledger and ticked reaches the ntfy stand-in as before and both push endpoints once; the `Authorization` header's
  `k` equals the page's key, its JWT's ES256 signature verifies with that key, `aud` is the stand-in's origin and `exp`
  lies in the next day; the body, decrypted with the phone's private key and auth secret, is the alert with its title;
  the 410 subscription is gone from `board/push.json` and stderr has no `rudnik: push` line. It fails at the base (the
  page carries no VAPID key: IndexError).
- [x] tests/test_alerts_stop.py's bound on plugins/alerts/rudnik_alerts/__init__.py grows by 6 lines (182) and
  tests/test_board.py's board bound by 8 (its sum's `most + 13 + 15` becomes `most + 13 + 15 + 8`), with webpush.py held
  to 200 lines.
- [x] tests/test_alerts_stop.py, tests/test_board*.py, tests/test_update_board.py, tests/test_no_alerts_env.py,
  tests/test_plugins.py, tests/test_readme.py, tests/test_module_budget.py, tests/test_privacy*.py and tests/test_spec*.py
  pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: a kept push subscription and a stop record, from the test's own browser-like key pair and the ledger.

## Files
- plugins/board/rudnik_board/webpush.py
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- plugins/board/pyproject.toml
- plugins/alerts/rudnik_alerts/__init__.py
- README.md
- tests/test_alerts_webpush.py
- tests/test_alerts_stop.py
- tests/test_board.py

## Depends on
- 365-the-kits-gate-and-dev-group-install-cryptography

## Out of scope
- A push for a message ntfy refused or for a box with no `[alerts] url`: the push rides on the ntfy send that was taken,
  so a retried message never pushes twice; Web Push without ntfy is a spec of its own.
- Unsubscribing from the page, and a page that shows whether this phone is subscribed.
- Rotating the VAPID key: removing `board/vapid.pem` makes a new one, and every phone must subscribe again.
- A `sub` contact the owner sets; the repository URL stands for it.
- A worker thread the deadline gave up on ends when its socket is shut down; one still resolving the endpoint's name
  ends when the resolver gives up, after `send` has returned, and sends nothing.
- A silent Web Push for a `low` message: sw.js and its notification options are unchanged.
- A service that answered its status line before the deadline and trickles its headers counts as that status.

## Exactly
```diff
diff --git a/README.md b/README.md
index 2f5f181..31969bb 100644
--- a/README.md
+++ b/README.md
@@ -112,7 +112,7 @@ A token or key goes in the environment or in `~/.config/rudnik/keys.env` (`NAME=
 Each folder in `plugins/` is a package that adds verbs, ticks or judges; the kit runs without any of them, and `just plugins-md` prints how one hooks in.
 | Plug-in | What it adds | Its settings |
 |---|---|---|
-| `plugins/alerts` | One phone message for each stop or planner question only the owner can settle. | `[alerts] url`: `url = "https://ntfy.sh/<topic>"` under `[alerts]` in `config.toml`; `[alerts] token`: `token = "<name>"`, a `keys.env` line sent as a Bearer token. `RUDNIK_NO_ALERTS` mutes it; `rudnik alerts --test` sends one message. |
+| `plugins/alerts` | One phone message for each stop or planner question only the owner can settle. | `[alerts] url`: `url = "https://ntfy.sh/<topic>"` under `[alerts]` in `config.toml`; `[alerts] token`: `token = "<name>"`, a `keys.env` line sent as a Bearer token. `RUDNIK_NO_ALERTS` mutes it; `rudnik alerts --test` sends one message. Each high-priority message ntfy takes also goes by Web Push to every phone that tapped **phone alerts** on the board (a low one, such as a stop of the machine, by ntfy alone); ntfy still works alongside, and the VAPID key pair is made on first need in the state folder's `board/vapid.pem` (0600). |
 | `plugins/analysers` | Static analysers read the branch before the review, and only a finding the branch added blocks. Error Prone, SpotBugs and Roslyn's analysers build the branch, so they run only in the gate's sandbox, with no network; a box without one, a failed build or one past the gate's minutes skips them with a note. | `[analysers.<tool>]` tables in `config.toml`, laid over the shipped tools.toml. For those three the project's `from` names an image with its JDK and Maven or Gradle, or its .NET SDK, and its `setup` fills `$RUDNIK_DEPS/m2` or `$RUDNIK_DEPS/gradle`, or restores its NuGet packages into `$RUDNIK_DEPS`. |
 | `plugins/board`, `plugins/looks` | Each box keeps a card on the project's remote, and `rudnik board` shows the plan, every box and every seat. A spec's `**you:**` box that names a page (`/thing at 375px`) gets that page's shots taken in the gate's sandbox by the project's own browser and kept for the owner. | looks: `[looks] command`: `command = "just shots"` under `[looks]` in `.rudnik.toml`, writing PNG files into `.rudnik-looks/`. `rudnik board --port 8787` listens on 127.0.0.1 only: reach it with `ssh -L 8787:127.0.0.1:8787 <box>`, or from your phone with `tailscale serve --bg 8787` on the box and `[board] names`: a list of names such as `<box>.<tailnet>.ts.net` under `[board]` in `config.toml`, the names the page answers to besides 127.0.0.1 and localhost. `[seats.<name>] account`: `account = "<label>"` under `[seats.<name>]` in `config.toml` marks seats that share one account. |
 | `plugins/gpu`, `plugins/bench` | A spec whose `## Needs` names a GPU or WSL is taken only by a box that has it; a GPU is an NVIDIA one with a CDI spec or WSL's `/dev/dxg`, never a render node alone. One whose `## Needs` has `- bench:<name>` gets that bench measured on main and on the branch in the gate's sandbox: slower past the threshold blocks, else a note names both medians. | gpu: none; bench: `[bench] command`: `command = "just bench"` and `[bench] threshold`: `threshold = 5` (percent), under `[bench]` in `.rudnik.toml`. |
diff --git a/plugins/alerts/rudnik_alerts/__init__.py b/plugins/alerts/rudnik_alerts/__init__.py
index 94db996..0dfb5ed 100644
--- a/plugins/alerts/rudnik_alerts/__init__.py
+++ b/plugins/alerts/rudnik_alerts/__init__.py
@@ -6,6 +6,7 @@ A record becomes a message once, and a message a server answered 2xx is never se
 import base64
 import contextlib
 import http.client
+import importlib
 import json
 import os
 import socket
@@ -81,7 +82,8 @@ def unset() -> str | None:
 
 
 def post(title: str, body: str, priority: str = "high") -> bool:
-    """POST one message to the [alerts] url; True when a server answered 2xx. Nothing is sent while RUDNIK_NO_ALERTS is set."""
+    """POST one message to the [alerts] url; True when a server answered 2xx. Nothing is sent while RUDNIK_NO_ALERTS is set.
+    A high one taken goes by Web Push too, to each phone the board keeps (spec 364); a low one rings no phone."""
     url, token = _config()
     if os.environ.get(OFF) is not None or not url:
         return False
@@ -97,7 +99,11 @@ def post(title: str, body: str, priority: str = "high") -> bool:
         if not value or _header(value) != value:
             raise ValueError(f"[alerts] token {token} is unset or not plain ASCII")
         headers["Authorization"] = f"Bearer {value}"
-    return _exchange(parts, body.encode("utf-8"), headers)
+    taken = _exchange(parts, body.encode("utf-8"), headers)
+    if taken and priority == "high":
+        with contextlib.suppress(ImportError):
+            importlib.import_module("rudnik_board.webpush").send(title, body)
+    return taken
 
 
 def _exchange(url: SplitResult, body: bytes, headers: dict[str, str]) -> bool:
diff --git a/plugins/board/pyproject.toml b/plugins/board/pyproject.toml
index 4463f2f..bf382cd 100644
--- a/plugins/board/pyproject.toml
+++ b/plugins/board/pyproject.toml
@@ -4,7 +4,7 @@ version = "0.1.0"
 description = "Rudnik's board: each box keeps a card on the project's remote, and `rudnik board` shows the plan, every box and every seat."
 license = "MIT"
 requires-python = ">=3.11"
-dependencies = ["rudnik"]
+dependencies = ["rudnik", "cryptography>=42"]
 
 [project.entry-points."rudnik.ticks"]
 board = "rudnik_board"
diff --git a/plugins/board/rudnik_board/__init__.py b/plugins/board/rudnik_board/__init__.py
index 68dac63..7c427ae 100644
--- a/plugins/board/rudnik_board/__init__.py
+++ b/plugins/board/rudnik_board/__init__.py
@@ -35,7 +35,7 @@ from rudnik.ticks.beat import SILENT_AFTER_SECONDS
 from rudnik.verbs import doctor, hold, note, reject, retry, stop, withdraw
 from rudnik.verbs.version import declared_version
 
-from . import push, ship, tools
+from . import push, ship, tools, webpush
 from .account import card_of as _card
 from .account import code, share
 from .account import tables as _tables
@@ -434,6 +434,7 @@ class _Board:
         made = _made_once(conf.state_dir() / "board" / TOKEN_FILE, 16)
         self.token: bytes = made.encode("ascii")
         page = files(__package__).joinpath("page.html").read_bytes()
+        page = page.replace(b"RUDNIK_VAPID", webpush.public_key().encode("ascii"))
         self.page: bytes = page.replace(b"RUDNIK_TOKEN", self.token)
         self.worker: bytes = files(__package__).joinpath("sw.js").read_bytes()
         self.last: dict[str, conf.Table] = {}
diff --git a/plugins/board/rudnik_board/page.html b/plugins/board/rudnik_board/page.html
index af41c92..ef532ac 100644
--- a/plugins/board/rudnik_board/page.html
+++ b/plugins/board/rudnik_board/page.html
@@ -1,6 +1,7 @@
 <!doctype html>
 <html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
 <title>rudnik board</title><meta name="rudnik-token" content="RUDNIK_TOKEN">
+<meta name="rudnik-vapid" content="RUDNIK_VAPID">
 <link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#1565c0">
 <style>
   :root { --done: #2e7d32; --not-started: #78909c; --needs-you: #c62828; --waiting: #ef8f00; --working: #1565c0; --held: #6a1b9a; }
@@ -100,4 +101,9 @@ async function refresh() {
 refresh();
 setInterval(refresh, 5000);
 if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");  // spec 322
+// A tap on "phone alerts" subscribes this phone with the board's VAPID key and keeps it on the box (spec 364).
+const vapid = Uint8Array.from(atob(document.querySelector('meta[name="rudnik-vapid"]').content.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
+const subscribe = async () => (await Notification.requestPermission()) === "granted" ? post("/push/subscribe",
+  (await (await navigator.serviceWorker.ready).pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: vapid })).toJSON()) : alert("notifications are not allowed");
+if ("serviceWorker" in navigator && "PushManager" in window) document.body.prepend(Object.assign(el("button", "phone alerts"), { onclick: () => subscribe().catch(alert) }));
 </script></body></html>
diff --git a/plugins/board/rudnik_board/webpush.py b/plugins/board/rudnik_board/webpush.py
new file mode 100644
index 0000000..52cebf2
--- /dev/null
+++ b/plugins/board/rudnik_board/webpush.py
@@ -0,0 +1,196 @@
+"""Web Push sending (spec 364): each alert to every kept subscription, encrypted as RFC 8291's aes128gcm and signed by
+RFC 8292's VAPID ES256 JWT with the box's key pair, made on first need in the state folder's board/vapid.pem (0600)."""
+
+import base64
+import contextlib
+import http.client
+import json
+import os
+import socket
+import struct
+import sys
+import threading
+import time
+from urllib.parse import SplitResult, urlsplit, urlunsplit
+
+from cryptography.hazmat.primitives import hashes, serialization
+from cryptography.hazmat.primitives.asymmetric import ec
+from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
+from cryptography.hazmat.primitives.ciphers.aead import AESGCM
+from cryptography.hazmat.primitives.kdf.hkdf import HKDF
+
+from rudnik import conf
+
+from . import push
+
+KEY_FILE = "vapid.pem"
+TIMEOUT_SECONDS = 10
+CLOSE_GRACE_SECONDS = 1
+TTL_SECONDS = 86400
+# One record holds the body a push service must take (RFC 8030); its JSON fits it less the salt, the sizes, the key,
+# the delimiter and AES-GCM's tag.
+RECORD_SIZE = 4096
+PLAIN_MOST = RECORD_SIZE - 86 - 17
+JWT_SECONDS = 12 * 3600
+SUBJECT = "https://github.com/ivansttt/rudnik-kit"  # RFC 8292's contact; Apple refuses a JWT without one
+GONE = (404, 410)  # the subscription is no more: dropped from push.json
+CONNECTIONS = {"http": http.client.HTTPConnection, "https": http.client.HTTPSConnection}
+Job = tuple[http.client.HTTPConnection, str, bytes, dict[str, str]]
+Key = ec.EllipticCurvePrivateKey
+
+
+def _b64(data: bytes) -> str:
+    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")
+
+
+def _unb64(text: str) -> bytes:
+    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
+
+
+def _raw(key: ec.EllipticCurvePublicKey) -> bytes:
+    return key.public_bytes(
+        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
+    )
+
+
+def vapid() -> ec.EllipticCurvePrivateKey:
+    """The box's VAPID P-256 key, made once and kept."""
+    path = conf.state_dir() / "board" / KEY_FILE
+    path.parent.mkdir(mode=conf.PRIVATE_DIR_MODE, parents=True, exist_ok=True)
+    with conf.locked(path):
+        if not path.is_file():
+            made = ec.generate_private_key(ec.SECP256R1()).private_bytes(
+                serialization.Encoding.PEM,
+                serialization.PrivateFormat.PKCS8,
+                serialization.NoEncryption(),
+            )
+            conf.write_atomic(path, made.decode("ascii"))
+        key = serialization.load_pem_private_key(path.read_bytes(), None)
+    assert isinstance(key, ec.EllipticCurvePrivateKey)
+    return key
+
+
+def public_key() -> str:
+    """The VAPID public key as a browser's applicationServerKey: the uncompressed point, base64url."""
+    return _b64(_raw(vapid().public_key()))
+
+
+def _jwt(key: ec.EllipticCurvePrivateKey, audience: str) -> str:
+    head = _b64(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
+    claims = {"aud": audience, "exp": int(time.time()) + JWT_SECONDS, "sub": SUBJECT}
+    signed = f"{head}.{_b64(json.dumps(claims).encode())}"
+    r, s = decode_dss_signature(key.sign(signed.encode(), ec.ECDSA(hashes.SHA256())))
+    return f"{signed}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"
+
+
+def _payload(title: str, body: str) -> bytes:
+    """The JSON sw.js shows, the body cut (then the title) until it fits one record: a longer one a push service refuses."""
+    payload = json.dumps({"title": title, "body": body}).encode()
+    while (over := len(payload) - PLAIN_MOST) > 0:
+        cut = min(over, len(body))
+        body, title = body[: len(body) - cut], title[: max(0, len(title) - over + cut)]
+        payload = json.dumps({"title": title, "body": body}).encode()
+    return payload
+
+
+def encrypt(payload: bytes, p256dh: str, auth: str) -> bytes:
+    """payload as one aes128gcm record for the subscription's keys (RFC 8291 section 3.4)."""
+    theirs = _unb64(p256dh)
+    mine = ec.generate_private_key(ec.SECP256R1())
+    ours = _raw(mine.public_key())
+    shared = mine.exchange(
+        ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs)
+    )
+    info = b"WebPush: info\0" + theirs + ours
+    ikm = HKDF(hashes.SHA256(), 32, _unb64(auth), info).derive(shared)
+    salt = os.urandom(16)
+    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\0").derive(ikm)
+    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\0").derive(ikm)
+    sealed = AESGCM(cek).encrypt(nonce, payload + b"\2", None)
+    return salt + struct.pack("!IB", RECORD_SIZE, len(ours)) + ours + sealed
+
+
+def _job(url: SplitResult, sub: push.Subscription, key: Key, payload: bytes) -> Job:
+    keys = sub.get("keys")
+    held = keys if conf.is_table(keys) else {}
+    sealed = encrypt(payload, str(held.get("p256dh")), str(held.get("auth")))
+    signed = _jwt(key, f"{url.scheme}://{url.netloc}")
+    headers = {"TTL": str(TTL_SECONDS), "Urgency": "high"}
+    headers["Content-Encoding"] = "aes128gcm"
+    headers["Content-Type"] = "application/octet-stream"
+    headers["Authorization"] = f"vapid t={signed}, k={_b64(_raw(key.public_key()))}"
+    connection = CONNECTIONS[url.scheme](url.netloc, timeout=TIMEOUT_SECONDS)
+    target = urlunsplit(("", "", url.path or "/", url.query, ""))
+    return connection, target, sealed, headers
+
+
+def _posts(jobs: list[Job | str]) -> list[int | str]:
+    """Each push service's status, or the name of what went wrong, all at once in TIMEOUT_SECONDS in all, however many
+    phones: a socket's timeout bounds one read, not a service that trickles its answer, so the sockets are shut under the
+    workers. A fault is named by its type alone: its text may quote the endpoint, a capability."""
+    cancelled = threading.Event()
+    said = [[job] if isinstance(job, str) else [] for job in jobs]
+
+    def run(job: Job, out: list[int | str]) -> None:
+        connection, target, sealed, headers = job
+        try:
+            connection.connect()
+            # A worker still resolving the host at the deadline then sends nothing.
+            if not cancelled.is_set():
+                connection.request("POST", target, sealed, headers)
+                out.append(connection.getresponse().status)
+        except Exception as err:  # noqa: BLE001 - the caller's stderr line
+            out.append(type(err).__name__)
+        finally:
+            connection.close()
+
+    runs = [(job, out) for job, out in zip(jobs, said) if not out]
+    workers = [threading.Thread(target=run, args=each, daemon=True) for each in runs]
+    for worker in workers:
+        worker.start()
+    deadline = time.monotonic() + TIMEOUT_SECONDS - CLOSE_GRACE_SECONDS
+    for worker in workers:
+        worker.join(max(0.0, deadline - time.monotonic()))
+    cancelled.set()
+    for job in jobs:
+        if not isinstance(job, str) and (sock := job[0].sock) is not None:
+            with contextlib.suppress(OSError):  # the worker closed it meanwhile
+                sock.shutdown(socket.SHUT_RDWR)
+    for worker in workers:
+        worker.join(max(0.0, deadline + CLOSE_GRACE_SECONDS - time.monotonic()))
+    return [out[0] if out else "timed out" for out in said]
+
+
+def send(title: str, body: str) -> None:
+    """The message to each kept subscription; never raises, so the tick that sent it by ntfy goes on."""
+    try:
+        _send(title, body)
+    except Exception as err:  # noqa: BLE001 - named by its type alone, never the tick's trouble
+        print(f"rudnik: push: {type(err).__name__}", file=sys.stderr)
+
+
+def _send(title: str, body: str) -> None:
+    subs = push.kept()
+    if not subs:
+        return
+    key, payload = vapid(), _payload(title, body)
+    hosts: list[str | None] = []
+    jobs: list[Job | str] = []
+    for sub in subs:
+        hosts.append("?")
+        try:
+            url = urlsplit(str(sub.get("endpoint")))
+            hosts[-1] = url.hostname
+            jobs.append(_job(url, sub, key, payload))
+        except Exception as err:  # noqa: BLE001 - one phone's trouble is its own line; the tick goes on
+            jobs.append(type(err).__name__)
+    said = _posts(jobs)
+    for host, status in zip(hosts, said):
+        if not isinstance(status, int) or not (200 <= status < 300 or status in GONE):
+            print(f"rudnik: push to {host}: {status}", file=sys.stderr)
+    gone = [sub for sub, status in zip(subs, said) if status in GONE]
+    if gone:  # the push service says these are no more; one push.keep renewed meanwhile differs, and stays
+        path = conf.state_dir() / "board" / push.FILE
+        with conf.locked(path):
+            left = [each for each in push.kept() if each not in gone]
+            conf.write_atomic(path, json.dumps(left) + "\n")
diff --git a/tests/test_alerts_stop.py b/tests/test_alerts_stop.py
index 37048ae..f3aabbc 100644
--- a/tests/test_alerts_stop.py
+++ b/tests/test_alerts_stop.py
@@ -356,10 +356,11 @@ def test_a_stop_reaches_the_phone_once_and_a_wait_never(
         assert "rudnik: a test message" in (test.title, test.body), test
         assert test.headers.get("priority") == "high", test
 
-        # Bounded growth: the plug-in grows by at most 15 lines over main's 155 (spec 189) and 6 for unset() (spec 219);
+        # Bounded growth: the plug-in grows by at most 15 lines over main's 155 (spec 189), 6 for unset() (spec 219) and 6
+        # for Web Push (spec 364);
         # rudnik/ only by the grants of its module budget.
         plugin = HERE.parent / "plugins" / "alerts" / "rudnik_alerts" / "__init__.py"
-        assert len(plugin.read_text(encoding="utf-8").splitlines()) <= 176, plugin
+        assert len(plugin.read_text(encoding="utf-8").splitlines()) <= 182, plugin
 
         # The fleet (spec 169): the board installed beside alerts, a project with a remote. A first tick pushes this home's
         # card (alerts ticks before the board) and, alone and live, sends nothing.
diff --git a/tests/test_alerts_webpush.py b/tests/test_alerts_webpush.py
new file mode 100644
index 0000000..06bc587
--- /dev/null
+++ b/tests/test_alerts_webpush.py
@@ -0,0 +1,180 @@
+"""Each alert also goes as a Web Push (spec 364): plugins/alerts and plugins/board installed as `uv tool install --with`
+would, the alerts tick sending a stop to a local ntfy stand-in and to a local push service stand-in that checks the VAPID
+JWT with the key the board's page serves and decrypts the aes128gcm body with the phone's own keys, as a browser would."""
+
+import base64
+import importlib
+import json
+import os
+import struct
+import sys
+import threading
+import time
+from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
+from pathlib import Path
+
+import pytest
+from cryptography.hazmat.primitives import hashes, serialization
+from cryptography.hazmat.primitives.asymmetric import ec
+from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
+from cryptography.hazmat.primitives.ciphers.aead import AESGCM
+from cryptography.hazmat.primitives.kdf.hkdf import HKDF
+
+HERE = Path(__file__).resolve().parent
+if str(HERE) not in sys.path:
+    sys.path.insert(0, str(HERE))
+
+import kit
+
+from rudnik import conf, feature
+
+
+def _b64(data: bytes) -> str:
+    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")
+
+
+def _unb64(text: str) -> bytes:
+    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
+
+
+def _raw(key: ec.EllipticCurvePrivateKey) -> bytes:
+    return key.public_key().public_bytes(
+        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
+    )
+
+
+def test_an_alert_reaches_each_kept_phone_by_web_push_and_a_gone_one_is_dropped(
+    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
+) -> None:
+    for name, value in kit.home(tmp_path).items():
+        monkeypatch.setenv(name, value)
+    monkeypatch.delenv("RUDNIK_NO_ALERTS")
+    for name in (
+        "http_proxy",
+        "https_proxy",
+        "all_proxy",
+        "HTTP_PROXY",
+        "HTTPS_PROXY",
+        "ALL_PROXY",
+    ):
+        monkeypatch.delenv(name, raising=False)
+    monkeypatch.setenv("NO_PROXY", "*")
+    site = tmp_path / "site"
+    site.mkdir()
+    alerts = importlib.import_module(kit.plugin("alerts", site, monkeypatch))
+    board = importlib.import_module(kit.plugin("board", site, monkeypatch))
+    push = importlib.import_module("rudnik_board.push")
+    monkeypatch.setattr(
+        alerts.fleet, "cards", lambda name: ([], "")
+    )  # no fleet: the queue alone
+
+    got: dict[str, list[tuple[dict[str, str], bytes]]] = {}
+    answers = {"/topic": 200, "/phone": 201, "/gone": 410}
+
+    class Handler(BaseHTTPRequestHandler):
+        def do_POST(self) -> None:
+            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
+            got.setdefault(self.path, []).append(
+                ({k.lower(): v for k, v in self.headers.items()}, body)
+            )
+            self.send_response(answers[self.path])
+            self.send_header("Content-Length", "0")
+            self.end_headers()
+
+        def log_message(self, *_: object) -> None:
+            pass
+
+    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
+    origin = f"http://127.0.0.1:{server.server_address[1]}"
+    threading.Thread(target=server.serve_forever, daemon=True).start()
+    try:
+        conf.config_dir()
+        project = "kit-pushed"
+        (conf.state_dir() / project).mkdir()
+        conf.mine_path().write_text(
+            conf.dump({"alerts": {"url": origin + "/topic"}}), encoding="utf-8"
+        )
+        # Two phones subscribed as a browser does: a P-256 key pair and a 16-byte auth secret each.
+        phones = {
+            path: (ec.generate_private_key(ec.SECP256R1()), os.urandom(16))
+            for path in ("/phone", "/gone")
+        }
+        for path, (key, auth) in phones.items():
+            push.keep(
+                {
+                    "endpoint": origin + path,
+                    "keys": {"p256dh": _b64(_raw(key)), "auth": _b64(auth)},
+                }
+            )
+
+        # The board's page carries the public key a browser subscribes with; it is made once, kept 0600.
+        page = board._Board().page.decode("utf-8")
+        served = page.split('name="rudnik-vapid" content="')[1].split('"')[0]
+        assert "applicationServerKey" in page and len(_unb64(served)) == 65, served
+        pem = conf.state_dir() / "board" / "vapid.pem"
+        assert pem.stat().st_mode & 0o777 == 0o600
+
+        alerts.tick(project)  # a first tick starts at the ledger's end
+        feature.log(project, "7-a-pushed-spec", "stop", code="blocked", why="", round=1)
+        alerts.tick(project)
+        title = f"{project}: 7-a-pushed-spec stopped (blocked)"
+        assert [headers["title"] for headers, _ in got["/topic"]] == [
+            title
+        ]  # ntfy as before
+
+        # The push service checks the VAPID JWT against the served key and the phone decrypts the alert.
+        assert len(got["/phone"]) == len(got["/gone"]) == 1, got
+        headers, sealed = got["/phone"][0]
+        assert headers["content-encoding"] == "aes128gcm" and int(headers["ttl"]) > 0, (
+            headers
+        )
+        scheme, _, params = headers["authorization"].partition(" ")
+        fields = dict(part.strip().split("=", 1) for part in params.split(","))
+        assert scheme == "vapid" and fields["k"] == served, headers
+        head, claims, signature = fields["t"].split(".")
+        server_key = ec.EllipticCurvePublicKey.from_encoded_point(
+            ec.SECP256R1(), _unb64(served)
+        )
+        r, s = (
+            int.from_bytes(_unb64(signature)[:32], "big"),
+            int.from_bytes(_unb64(signature)[32:], "big"),
+        )
+        server_key.verify(
+            encode_dss_signature(r, s),
+            f"{head}.{claims}".encode(),
+            ec.ECDSA(hashes.SHA256()),
+        )
+        said = json.loads(_unb64(claims))
+        assert json.loads(_unb64(head))["alg"] == "ES256" and said["aud"] == origin, (
+            said
+        )
+        assert time.time() < said["exp"] <= time.time() + 86400 and said[
+            "sub"
+        ].startswith(("mailto:", "https:")), said
+
+        key, auth = phones["/phone"]
+        salt, size, length = sealed[:16], *struct.unpack("!IB", sealed[16:21])
+        theirs, cipher = sealed[21 : 21 + length], sealed[21 + length :]
+        assert size >= len(cipher) and length == 65, (size, length)
+        shared = key.exchange(
+            ec.ECDH(),
+            ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs),
+        )
+        ikm = HKDF(
+            hashes.SHA256(), 32, auth, b"WebPush: info\0" + _raw(key) + theirs
+        ).derive(shared)
+        cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\0").derive(
+            ikm
+        )
+        nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\0").derive(
+            ikm
+        )
+        plain = AESGCM(cek).decrypt(nonce, cipher, None)
+        assert plain.endswith(b"\2") and json.loads(plain[:-1])["title"] == title, plain
+
+        # The push service said 410 for the other phone: it is dropped; nothing failed the tick.
+        assert [each["endpoint"] for each in push.kept()] == [origin + "/phone"]
+        assert "rudnik: push" not in capsys.readouterr().err
+    finally:
+        server.shutdown()
+        server.server_close()
diff --git a/tests/test_board.py b/tests/test_board.py
index 646d949..9e01b9a 100644
--- a/tests/test_board.py
+++ b/tests/test_board.py
@@ -632,7 +632,8 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     # the names config.toml lets the board answer to (spec 313), and by 13 more for the service worker and a phone's
     # push subscription, whose module push.py holds 45 lines at most (spec 322), and by 15 more for a box's newest
     # landing on its card, which `rudnik health`'s module health.py reads in 95 lines at most (spec 330). logs.py grows
-    # to 80 lines for the lines its holder ships, and ship.py, which ships them, holds 80 at most (spec 332).
+    # to 80 lines for the lines its holder ships, and ship.py, which ships them, holds 80 at most (spec 332). By 8 more
+    # for the page's VAPID key and its phone alerts button, whose Web Push module webpush.py holds 200 at most (spec 364).
     board_pkg = ROOT / "plugins" / "board" / "rudnik_board"
     for module, most in (
         ("show.py", 69),
@@ -642,6 +643,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         ("push.py", 45),
         ("health.py", 95),
         ("ship.py", 80),
+        ("webpush.py", 200),
     ):
         size = (board_pkg / module).read_bytes().count(b"\n")
         assert size <= most, (module, size)
@@ -658,7 +660,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         for each in ("__init__.py", "page.html")
     ]
     most = 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20 + 10 + 10 + 10 + 20 + 10
-    assert sum(sizes) <= most + 13 + 15, sizes
+    assert sum(sizes) <= most + 13 + 15 + 8, sizes
 
     # The page: `rudnik board --port N` in a thread, on the loopback address. GET / is the HTML page; GET /board.json the
     # snapshot with an ETag, and 304 when asked again with it; any other method is 405.
```
