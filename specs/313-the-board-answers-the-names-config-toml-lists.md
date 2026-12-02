# The board answers the names config.toml lists

## What
The board (plugins/board, specs 101 and 228) listens on 127.0.0.1. `_handler`'s `_local()` answers only a request whose
`Host` is `127.0.0.1` or `localhost`, and refuses any other with 403. That check stops a web page on another name from
reaching the board through the owner's browser (DNS rebinding). It also refuses `tailscale serve`, which hands the
board the request with the box's tailnet name (`<box>.<tailnet>.ts.net`) as its `Host`. So the owner's phone can
reach the page only through an SSH tunnel, and the owner asks for the board on a phone (1 Dec 2026).

After this spec, config.toml's `[board] names`, a list of strings, names more hosts the board answers as it answers
127.0.0.1. `_names()` reads them once, through `conf.load()`, when `_Board` is made, and `_Board.names` is
`(LOOPBACK, "localhost", *_names())`. `_local()` compares the `Host` without its port against `board.names`. A
listed name gets the page and, with the token, the actions. Any other name is refused as today. With no `[board]`
table, or with a `names` that is not a list, nothing changes, and an item that is not a string is skipped. The server
still binds 127.0.0.1 only.

The module docstring and the README's Plug-ins row for the board say so. The board's size bound in
`test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` grows by 10 lines for it.

The test's listed name is `box.tail.test`, a reserved `.test` name: tools/privacy.py's tailnet rule refuses any
literal name ending in `.ts.net` after a letter, digit or hyphen, so no file this spec touches, and not this spec,
writes one (the README writes `<box>.<tailnet>.ts.net`, which the rule lets through). The board does not care what
the name ends in.

The change is exactly the diff below (tried on rudnik-core main 64806768 with the tailnet-shaped name the test used
then; tests/test_board.py, test_readme.py and test_creds.py pass, ruff check and format clean; the name is now
`box.tail.test`, the only change).

## Acceptance
- [x] tests/test_board.py's new `test_the_board_answers_a_name_config_toml_lists_and_no_other` passes. With
  `[board] names = ["box.tail.test"]` in config.toml, `GET /` with `Host: box.tail.test` is 200 and carries the
  token. `GET /` and a tokened `POST /hold` with `Host: board.example:<port>` are 403. The same `POST /hold` with
  `Host: box.tail.test` is 200, and main's ORDER starts `hold release now`. It fails at the base.
- [x] `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` passes, and its `board.example`
  POST is still 403 with no `[board]` table.
- [x] tests/test_privacy.py::test_this_repository_passes_its_own_check passes: no line this change adds holds a
  literal tailnet name.
- [x] `just check` is green.

## Inputs
- what: the `Host` header of each request, and config.toml's `[board] names`.

## Files
plugins/board/rudnik_board/__init__.py
tests/test_board.py
README.md

## Depends on
-

## Out of scope
- Binding any address but 127.0.0.1. `tailscale serve`, or any proxy of the owner's, brings the request in.
- Installing or setting up Tailscale. The owner runs `tailscale serve --bg 8787` on the box.
- Changing tools/privacy.py or its tailnet rule.

## Exactly
```diff
diff --git i/README.md w/README.md
index b03a967b..a1ab4288 100644
--- i/README.md
+++ w/README.md
@@ -114,7 +114,7 @@ Each folder in `plugins/` is a package that adds verbs, ticks or judges; the kit
 |---|---|---|
 | `plugins/alerts` | One phone message for each stop or planner question only the owner can settle. | `[alerts] url`: `url = "https://ntfy.sh/<topic>"` under `[alerts]` in `config.toml`; `[alerts] token`: `token = "<name>"`, a `keys.env` line sent as a Bearer token. `RUDNIK_NO_ALERTS` mutes it; `rudnik alerts --test` sends one message. |
 | `plugins/analysers` | Static analysers read the branch before the review, and only a finding the branch added blocks. Error Prone, SpotBugs and Roslyn's analysers build the branch, so they run only in the gate's sandbox, with no network; a box without one, a failed build or one past the gate's minutes skips them with a note. | `[analysers.<tool>]` tables in `config.toml`, laid over the shipped tools.toml. For those three the project's `from` names an image with its JDK and Maven or Gradle, or its .NET SDK, and its `setup` fills `$RUDNIK_DEPS/m2` or `$RUDNIK_DEPS/gradle`, or restores its NuGet packages into `$RUDNIK_DEPS`. |
-| `plugins/board`, `plugins/looks` | Each box keeps a card on the project's remote, and `rudnik board` shows the plan, every box and every seat. A spec's `**you:**` box that names a page (`/thing at 375px`) gets that page's shots taken in the gate's sandbox by the project's own browser and kept for the owner. | looks: `[looks] command`: `command = "just shots"` under `[looks]` in `.rudnik.toml`, writing PNG files into `.rudnik-looks/`. `rudnik board --port 8787` listens on 127.0.0.1 only: reach it with `ssh -L 8787:127.0.0.1:8787 <box>`. `[seats.<name>] account`: `account = "<label>"` under `[seats.<name>]` in `config.toml` marks seats that share one account. |
+| `plugins/board`, `plugins/looks` | Each box keeps a card on the project's remote, and `rudnik board` shows the plan, every box and every seat. A spec's `**you:**` box that names a page (`/thing at 375px`) gets that page's shots taken in the gate's sandbox by the project's own browser and kept for the owner. | looks: `[looks] command`: `command = "just shots"` under `[looks]` in `.rudnik.toml`, writing PNG files into `.rudnik-looks/`. `rudnik board --port 8787` listens on 127.0.0.1 only: reach it with `ssh -L 8787:127.0.0.1:8787 <box>`, or from your phone with `tailscale serve --bg 8787` on the box and `[board] names`: a list of names such as `<box>.<tailnet>.ts.net` under `[board]` in `config.toml`, the names the page answers to besides 127.0.0.1 and localhost. `[seats.<name>] account`: `account = "<label>"` under `[seats.<name>]` in `config.toml` marks seats that share one account. |
 | `plugins/gpu`, `plugins/bench` | A spec whose `## Needs` names a GPU or WSL is taken only by a box that has it; a GPU is an NVIDIA one with a CDI spec or WSL's `/dev/dxg`, never a render node alone. One whose `## Needs` has `- bench:<name>` gets that bench measured on main and on the branch in the gate's sandbox: slower past the threshold blocks, else a note names both medians. | gpu: none; bench: `[bench] command`: `command = "just bench"` and `[bench] threshold`: `threshold = 5` (percent), under `[bench]` in `.rudnik.toml`. |
 | `plugins/lock` | A spec's tests written first by a session of their own, proved red by code and locked on the remote before a build; it steps aside for a project whose check does not run a test file `RUDNIK_ONLY` names alone, and `rudnik lock` says so. | none |
 | `plugins/night` | One box runs the whole check on main once a day and keeps the verdict on the remote. | `[night] at`: `at = "03:00"` (box time) and `[night] blame`: `blame = 8`, under `[night]` in the project's `.rudnik.toml`. |
diff --git i/plugins/board/rudnik_board/__init__.py w/plugins/board/rudnik_board/__init__.py
index 6b657aa6..3196585b 100644
--- i/plugins/board/rudnik_board/__init__.py
+++ w/plugins/board/rudnik_board/__init__.py
@@ -7,7 +7,8 @@ its features' step. Never a reason, a path or a tool's words: the codes are the
 The board (spec 101): `rudnik board` serves one page on the box, each project's plan, every spec's state, every box and
 every seat, read from origin/main and the cards; `rudnik board --json` prints that snapshot once. It holds no truth of its
 own: it listens on 127.0.0.1 only, and its actions need the box's token, which only the page served from the box
-carries (spec 228). Reach it through an SSH tunnel or a private network of your own.
+carries (spec 228). It answers a request named for 127.0.0.1, localhost or a name under `[board] names` in config.toml
+(spec 313), so `tailscale serve` on the box brings it to the owner's phone; reach it otherwise through an SSH tunnel.
 
 Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/board`.
 """
@@ -399,6 +400,17 @@ def _line(line: str, specs: dict[str, list[str]], under: str = "") -> conf.Table
     return shown | {"asks": _asks(line, under)}
 
 
+def _names() -> list[str]:
+    """The names config.toml's `[board] names` lets the board answer to besides the loopback ones (spec 313)."""
+    found = conf.load().get("board")
+    names = found.get("names") if conf.is_table(found) else None
+    return (
+        [each for each in names if isinstance(each, str)]
+        if isinstance(names, list)
+        else []
+    )
+
+
 class _Board:
     """The snapshot as served, read again at most every READ_EVERY_SECONDS: the server answers one request at a time, so
     pages that ask together share one read."""
@@ -412,6 +424,7 @@ class _Board:
         self.body: bytes = b""
         self.etag: str = ""
         self.read_at: float = -math.inf
+        self.names: tuple[str, ...] = (LOOPBACK, "localhost", *_names())
 
     def read(self) -> None:
         if time.monotonic() - self.read_at < READ_EVERY_SECONDS:
@@ -494,7 +507,7 @@ def _handler(board: _Board) -> type[BaseHTTPRequestHandler]:
             return self._send(200, f"{said}\n".encode())
 
         def _local(self) -> bool:
-            return self.headers.get("Host", "").split(":")[0] in (LOOPBACK, "localhost")
+            return self.headers.get("Host", "").split(":")[0] in board.names
 
         def _answer(self) -> None:
             sent = self._sent()
diff --git i/tests/test_board.py w/tests/test_board.py
index 7bc5e495..7391dac5 100644
--- i/tests/test_board.py
+++ w/tests/test_board.py
@@ -626,7 +626,8 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     # and by 4 more for a paused box on its card (spec 260), and by 20 more for the owner's looks, whose own module
     # looks.py holds 90 lines at most (spec 269), and by 10 more for a project's hold and its lifting (spec 278), and by
     # 10 more for a feature's page from its ledger (spec 282), and by 10 more for the tools a box runs (spec 290), and by
-    # 20 more for the looks judge's shots, whose module shots.py holds 45 lines at most (spec 292).
+    # 20 more for the looks judge's shots, whose module shots.py holds 45 lines at most (spec 292), and by 10 more for
+    # the names config.toml lets the board answer to (spec 313).
     board_pkg = ROOT / "plugins" / "board" / "rudnik_board"
     for module, most in (
         ("show.py", 69),
@@ -650,7 +651,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     ]
     assert (
         sum(sizes)
-        <= 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20 + 10 + 10 + 10 + 20
+        <= 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20 + 10 + 10 + 10 + 20 + 10
     ), sizes
 
     # The page: `rudnik board --port N` in a thread, on the loopback address. GET / is the HTML page; GET /board.json the
@@ -1139,6 +1140,45 @@ def test_the_page_holds_a_project_with_a_why_no_white_space_makes_printable(
     assert head == "hold release now", head
 
 
+def test_the_board_answers_a_name_config_toml_lists_and_no_other(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    # Spec 313: `tailscale serve` hands the board a request named for the box's tailnet name. A name under `[board] names`
+    # in config.toml is answered as 127.0.0.1 is, page and token actions alike; any other name is still refused. The
+    # listed name is a reserved .test one: the privacy check refuses a literal tailnet name in the repository.
+    tmp = tmp_path.resolve()
+    site = tmp / "site"
+    site.mkdir()
+    assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
+    remote = kit.remote(
+        tmp, {"justfile": "check:\n    true\n", ".rudnik.toml": 'check = "true"\n'}
+    )
+    home = _Home(tmp, "a", remote, {"os": "Arch Linux"}, monkeypatch)
+    port = _free_port()
+    with home.use():
+        mine = conf.mine_path()
+        kept = mine.read_text(encoding="utf-8")
+        conf.write_atomic(mine, f'{kept}\n[board]\nnames = ["box.tail.test"]\n')
+        server = threading.Thread(
+            target=cli.main, args=(["board", "--port", str(port)],), daemon=True
+        )
+        server.start()
+        _serving(port, server)
+        token = (home.state() / "board" / "token").read_text(encoding="utf-8").strip()
+        listed, other = {"Host": "box.tail.test"}, {"Host": f"board.example:{port}"}
+        code, _, page = _ask(port, "GET", "/", listed)
+        assert code == 200 and token.encode() in page, (code, page[:200])
+        code, _, said = _ask(port, "GET", "/", other)
+        assert code == 403, (code, said)
+        sent = {"Content-Type": "application/json", "X-Rudnik-Token": token}
+        wanted = json.dumps({"spec": home.name, "words": "release now"}).encode("utf-8")
+        code, _, said = _ask(port, "POST", "/hold", sent | other, wanted)
+        assert code == 403, (code, said)
+        code, _, said = _ask(port, "POST", "/hold", sent | listed, wanted)
+    assert code == 200, (code, said)
+    head = _git(remote, "show", f"main:{order.ORDER}").splitlines()[0]
+    assert head == "hold release now", head
+
+
 def test_a_box_never_takes_back_its_own_pause_from_its_own_card(
     tmp_path: Path, monkeypatch: pytest.MonkeyPatch
 ) -> None:
```
