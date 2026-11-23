# The board shows the shots beside a **you:** box

## What
Spec 269 lists each open `**you:**` box of a landed spec on the board page under "Yours to judge", with yes and no. Spec
291 has the looks judge take the shots such a box names and keep them in `<state>/<project>/looks/<spec>/.rudnik-looks/`
on the box that built the spec. Nothing shows them: the owner answers a question of looks without the look. After this spec
the board shows them beside the box:

- A new module plugins/board/rudnik_board/shots.py (45 lines): `shots(name, each)` names the PNG files directly in that
  folder that are regular files and no link, sorted; `shot(name, each, file)` gives one's bytes when the project is on this
  box (`project.projects()`) and the file is one `shots` names, else None. A project or spec name that is empty, `.`, `..`
  or holds `/` or NUL names no folder. The files were written by the branch's own run (spec 291), so a link it left, a
  text file, or a name that leaves the folder is never read.
- `entry` gives each look row a `shots` list when this box kept any (`{"spec", "box", "shots"}`); a row with none stays
  `{"spec", "box"}` as spec 269 made it. A board on another box has none to show: the shots stay where they were taken.
- GET `/shot/<project>/<spec>/<file>` (each part URL-unquoted) is 200 `image/png` with the bytes when `shot` gives them,
  else 404 as any unknown path.
- page.html: `lookRow` adds, after its yes and no, a 160 px wide thumbnail for each shot, a link to the shot itself.
- tests/test_board.py's bound on the board's module and page grows by 20 for this, shots.py's own bound is 45.

The change, exactly as trial-built on this spec's dependency (`uv run just check`: 485 passed):

```diff
diff --git a/plugins/board/rudnik_board/__init__.py b/plugins/board/rudnik_board/__init__.py
index f149e7af..e0b0453a 100644
--- a/plugins/board/rudnik_board/__init__.py
+++ b/plugins/board/rudnik_board/__init__.py
@@ -26,6 +26,7 @@ from importlib.resources import files
 from itertools import pairwise
 from pathlib import Path
 from typing import TypeGuard
+from urllib.parse import unquote
 
 from rudnik import cli, conf, feature, loop, order, plan, project, quota, role, take
 from rudnik.ticks.beat import SILENT_AFTER_SECONDS
@@ -38,6 +39,7 @@ from .account import code, share
 from .account import tables as _tables
 from .looks import judge, looks
 from .records import PREFIX, page
+from .shots import shot, shots
 
 CARDS = "refs/rudnik/card/"
 EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
@@ -68,6 +70,8 @@ ANSWER = "/answer"  # the planner's question answered from the page (spec 240)
 LOOK = "/look"  # a landed spec's **you:** box judged from the page (spec 269)
 LOOK_BODY = b"the body is project, spec, box, yes (true or false) and words\n"
 HINT = " Change the line above"  # where plan._comment's hint starts after the question (spec 240)
+# A kept shot of a **you:** box, /shot/<project>/<spec>/<file> (spec 292).
+SHOT = "/shot/"
 MANIFEST = "/manifest.webmanifest"  # the page as a web app a phone keeps on its home screen (spec 257)
 ICON = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 8 8'%3E%3Crect width='8' height='8' fill='%231565c0'/%3E%3C/svg%3E"
 APP: dict[str, object] = {
@@ -282,7 +286,11 @@ def entry(name: str) -> conf.Table:
     the_plan = [_line(row, specs, under) for row, under in boxed]
     head: conf.Table = {"project": name, "stale": False, "plan": the_plan}
     head["hold"] = lines.holding()
-    return head | {"specs": rows, "boxes": boxes, "looks": looks(name, specs)}
+    shown = [
+        row | ({"shots": kept} if (kept := shots(name, row["spec"])) else {})
+        for row in looks(name, specs)
+    ]
+    return head | {"specs": rows, "boxes": boxes, "looks": shown}
 
 
 def _box(card: conf.Table, now: float, withdrawn: set[str]) -> conf.Table:
@@ -444,6 +452,11 @@ def _handler(board: _Board) -> type[BaseHTTPRequestHandler]:
                 return self._send(
                     200, json.dumps(APP).encode("utf-8"), "application/manifest+json"
                 )
+            if self.path.startswith(SHOT):
+                parts = [unquote(p) for p in self.path.removeprefix(SHOT).split("/")]
+                found = shot(*parts) if len(parts) == 3 else None
+                if found is not None:
+                    return self._send(200, found, "image/png")
             if self.path != "/board.json":
                 return self._send(404, b"not found\n")
             board.read()
diff --git a/plugins/board/rudnik_board/page.html b/plugins/board/rudnik_board/page.html
index 64b2599d..d5f4d092 100644
--- a/plugins/board/rudnik_board/page.html
+++ b/plugins/board/rudnik_board/page.html
@@ -73,7 +73,11 @@ function box(b, states) {
 // The owner's looks (spec 269): a landed spec's **you:** box, yes with a word, or no with the words its next build reads.
 const judge = (name, look, yes) => Object.assign(el("button", yes ? "yes" : "no"), { onclick: () => (words => words !== null
   && post("/look", { project: name, spec: look.spec, box: look.box, yes, words }))(prompt(yes ? "A word (may be empty)" : "What is wrong?")) });
-const lookRow = (name, look) => el("li", look.spec + ": " + look.box, "", [" ", judge(name, look, true), judge(name, look, false)]);
+// The shots the looks judge kept on this box for that spec (spec 292), each a thumbnail that opens the shot.
+const shotPath = (name, look, file) => "/shot/" + [name, look.spec, file].map(encodeURIComponent).join("/");
+const shot = (name, look, file) => Object.assign(el("a", "", "", [Object.assign(el("img"), { src: shotPath(name, look, file), alt: file, width: 160 })]), { href: shotPath(name, look, file) });
+const lookRow = (name, look) => el("li", look.spec + ": " + look.box, "", [" ", judge(name, look, true), judge(name, look, false),
+  ...(look.shots || []).map(file => shot(name, look, file))]);
 function project(p) {
   const states = Object.fromEntries(p.specs.map(row => [row.spec, row.state]));
   return el("section", "", p.stale ? "stale" : "", [el("h2", p.project, "", holding(p)), el("h3", "Plan"), list(p.plan, line => planLine(p.project, line)),
diff --git a/plugins/board/rudnik_board/shots.py b/plugins/board/rudnik_board/shots.py
new file mode 100644
index 00000000..cc676090
--- /dev/null
+++ b/plugins/board/rudnik_board/shots.py
@@ -0,0 +1,45 @@
+"""The shots the looks judge kept on this box (spec 292): beside a landed spec's **you:** boxes on the board, and served.
+
+The looks plug-in keeps a spec's shots in `<state>/<project>/looks/<spec>/.rudnik-looks/` on the box that built it; a board
+on another box has none to show. The files were written by the branch's own run, so only a regular PNG file directly in
+that folder is ever named or served, never a link and never a name that leaves it.
+"""
+
+from pathlib import Path
+
+from rudnik import conf, project
+
+SHOTS = ".rudnik-looks"
+
+
+def shots(name: str, each: str) -> list[str]:
+    """The kept PNG shots of the spec on this box, by file name; none when this box kept none."""
+    folder = _folder(name, each)
+    if folder is None or folder.is_symlink() or not folder.is_dir():
+        return []
+    return sorted(
+        p.name
+        for p in folder.iterdir()
+        if p.suffix == ".png" and p.is_file() and not p.is_symlink()
+    )
+
+
+def shot(name: str, each: str, file: str) -> bytes | None:
+    """One kept shot's bytes, or None unless the project is on this box and the file is one of `shots`."""
+    folder = _folder(name, each)
+    if (
+        folder is None
+        or name not in project.projects()
+        or file not in shots(name, each)
+    ):
+        return None
+    return (folder / file).read_bytes()
+
+
+def _folder(name: str, each: str) -> Path | None:
+    """The spec's shots folder; None when a name could leave the state folder."""
+    if any(
+        part in ("", ".", "..") or "/" in part or "\0" in part for part in (name, each)
+    ):
+        return None
+    return conf.state_dir() / name / "looks" / each / SHOTS
diff --git a/tests/test_board.py b/tests/test_board.py
index cc5119f0..205f6b01 100644
--- a/tests/test_board.py
+++ b/tests/test_board.py
@@ -625,9 +625,15 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     # the web app manifest and the phone's layout (spec 257), and by 20 more for a box's last doctor verdict (spec 263),
     # and by 4 more for a paused box on its card (spec 260), and by 20 more for the owner's looks, whose own module
     # looks.py holds 90 lines at most (spec 269), and by 10 more for a project's hold and its lifting (spec 278), and by
-    # 10 more for a feature's page from its ledger (spec 282), and by 10 more for the tools a box runs (spec 290).
+    # 10 more for a feature's page from its ledger (spec 282), and by 10 more for the tools a box runs (spec 290), and by
+    # 20 more for the looks judge's shots, whose module shots.py holds 45 lines at most (spec 292).
     board_pkg = ROOT / "plugins" / "board" / "rudnik_board"
-    for module, most in (("show.py", 69), ("logs.py", 69), ("looks.py", 90)):
+    for module, most in (
+        ("show.py", 69),
+        ("logs.py", 69),
+        ("looks.py", 90),
+        ("shots.py", 45),
+    ):
         size = (board_pkg / module).read_bytes().count(b"\n")
         assert size <= most, (module, size)
     # Spec 263's lines under rudnik/ are granted by a file of its own (spec 262): one line, 10 at most.
@@ -643,7 +649,8 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         for each in ("__init__.py", "page.html")
     ]
     assert (
-        sum(sizes) <= 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20 + 10 + 10 + 10
+        sum(sizes)
+        <= 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20 + 10 + 10 + 10 + 20
     ), sizes
 
     # The page: `rudnik board --port N` in a thread, on the loopback address. GET / is the HTML page; GET /board.json the
@@ -914,6 +921,13 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
             return {f"specs/{LOOKED}.md": LOOKED_TEXT, order.ORDER: lines}
 
         assert order.commit(asker, looked, f"{LOOKED}: a landed spec with two looks")
+        # Spec 292: shots the looks judge kept on this box for it, as an untrusted run left them: a PNG, a link out, a text.
+        with a.use():
+            kept = conf.state_dir() / a.name / "looks" / LOOKED / ".rudnik-looks"
+        kept.mkdir(parents=True)
+        _ = (kept / "thing-375.png").write_bytes(b"\x89PNG a shot")
+        _ = (kept / "notes.txt").write_text("not a shot\n", encoding="utf-8")
+        (kept / "leak.png").symlink_to(remote / "HEAD")
         # The reject, no words: the landed line is ready again, its row not started and offering withdraw.
         code, said = act("reject", token, name=f"{a.name}/{LANDED}")
         assert code == 200, (code, said)
@@ -932,10 +946,29 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
             served = _table(json.loads(body))  # pyright: ignore[reportAny]
             return _tables(served.get("projects"))[0].get("looks")
 
+        shots = {"shots": ["thing-375.png"]}
         assert looks_now() == [
-            {"spec": LOOKED, "box": LOOK_ONE},
-            {"spec": LOOKED, "box": LOOK_TWO},
+            {"spec": LOOKED, "box": LOOK_ONE} | shots,
+            {"spec": LOOKED, "box": LOOK_TWO} | shots,
         ], looks_now()
+        # The shot is served as a PNG; the link, the text, a name that leaves the folder and a project not here are not.
+        code, headers, body = _ask(
+            port, "GET", f"/shot/{a.name}/{LOOKED}/thing-375.png"
+        )
+        assert (code, headers.get("content-type"), body) == (
+            200,
+            "image/png",
+            b"\x89PNG a shot",
+        )
+        for path in (
+            f"/shot/{a.name}/{LOOKED}/leak.png",
+            f"/shot/{a.name}/{LOOKED}/notes.txt",
+            f"/shot/{a.name}/{LOOKED}/..%2F..%2F..%2Fthing-375.png",
+            f"/shot/{a.name}/..%2F{LOOKED}/thing-375.png",
+            f"/shot/no-such-project/{LOOKED}/thing-375.png",
+        ):
+            code, _, body = _ask(port, "GET", path)
+            assert code == 404, (path, code, body)
 
         def look(key: str | None, **changed: object) -> tuple[int, bytes]:
             """POST /look for LOOKED's first box as the page sends it, key its X-Rudnik-Token; changed replaces a field of
@@ -980,7 +1013,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         assert (
             f"- [x] {LOOK_ONE}\n  yes: reads well\n- [ ] **you:** the board" in judged
         ), judged
-        assert looks_now() == [{"spec": LOOKED, "box": LOOK_TWO}], looks_now()
+        assert looks_now() == [{"spec": LOOKED, "box": LOOK_TWO} | shots], looks_now()
         code, said = look(token)
         assert code == 409, (code, said)
         # The no: `rudnik reject` with the words and the box in its note; the line is ready, and nothing is left to judge.
@@ -1036,6 +1069,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
             part in body
             for part in (
                 b'"/answer"',
+                b'"/shot/"',
                 b"asks: line.asks",
                 b"prompt(line.asks)",
                 b"row.acts",
```

## Acceptance
- [x] Test first: tests/test_board.py `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` goes on as
  in the diff above: a kept shot `thing-375.png`, a link `leak.png` out of the folder and a `notes.txt` beside it; both look
  rows carry `"shots": ["thing-375.png"]`; GET of the shot is 200 `image/png` with its bytes; the link, the text, two
  `..%2F` names and a project not on the box are 404; the page holds `"/shot/"`. On main it fails at the first `looks_now()`
  (no `shots` on the rows).
- [x] The same walk's spec 269 asserts pass with the rows' `shots` (yes ticks the first box; no sends the spec back).
- [x] `pytest tests/test_board.py tests/test_looks.py -x` passes and `uv run just check` is green.

## Inputs
- what: the PNG files the looks judge kept on this box for a landed spec; a GET path from the page on the loopback address
- from: `<state>/<project>/looks/<spec>/.rudnik-looks/` (spec 291); the board page

## Files
- plugins/board/rudnik_board/shots.py
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/page.html
- tests/test_board.py

## Depends on
291-a-you-box-about-a-page-gets-its-shots-taken

## Size
A new module of 45 lines, +14 in the board's module, +4 in page.html, +35 in the walk; nothing under rudnik/ or tools/.

## Out of scope
- Shots on another box's board: they stay on the box that built the spec; carrying them on the remote is its own spec.
- Showing shots beside a spec still building, or comparing two builds' shots.
