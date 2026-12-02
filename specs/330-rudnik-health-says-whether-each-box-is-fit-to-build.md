# 330 — rudnik health says whether each box is fit to build

## What
The board (plugins/board, specs 100, 101, 263) carries each box's card on the project's remote: its kit, its seats and
their pauses, its last `rudnik doctor` verdict (`_doctor`), its features' steps and stop codes, and its `at`, from which
`_box` judges it silent (`SILENT_AFTER_SECONDS`). But no verb says, for the whole fleet at once, which box is fit: the
owner reads `rudnik board --json`, or runs `rudnik doctor` box by box, which checks only the box it runs on. The
predecessor kit had one verb for that, a PASS or FAIL per box. And no card says when its box last landed a spec, so a
box that runs but lands nothing cannot be told from one that lands.

After this spec:
- The card gains `landed`: the new `_landed(name)` is the newest `landed` record of the project's ledger on this box
  (`feature.records`), as `{"spec": <spec>, "at": <epoch seconds>}`, or None before its first. A spec id and a number,
  so the card keeps spec 100's rule.
- `_box` shows the keys of the new `BOX_KEYS`: the old seven plus the card's `at` and `landed`, so
  `rudnik board --json` carries them per box.
- New plugins/board/rudnik_board/health.py, `rudnik health` (plugins/board/pyproject.toml's `rudnik.verbs` gains
  `health = "rudnik_board.health"`). It reads `snapshot({})`, the same read as `rudnik board --json`, and keeps for each
  `<box>-<id>` its newest card over every project, its newest `landed` over every project's cards (a newer card of a
  project it never landed in does not hide a landing elsewhere), and each project's stopped features. It prints
  `fleet health: <n> boxes`, then `  FAIL  <project> unread: its cards could not be fetched` for each project the
  snapshot marks `stale` (its boxes go unseen, so the run cannot pass), then one line per box, sorted by name:
  `  PASS|FAIL  <box>-<id>  loop alive|silent (card <s>s old)  kit <v>  landed <spec> <m>m ago|landed none  seats <name> <paused kind or state>, ...|seats none  doctor ok|doctor <miss>|doctor never ran`,
  then `  stopped <project>/<spec> <code>` for each stopped feature. A box FAILs when it is silent, its doctor verdict
  names a miss, a feature of it stopped, or none of its seats is `ready` and unpaused. The last line is
  `PASS: every box is fit to build` (exit 0), or, when a box FAILs or a project is unread,
  `FAIL: a box above is silent, unfit, stopped or has no seat, or a project is unread` (exit 1).
  No card at all prints `fleet health: no box has a card yet` and exits 1. Any argument is refused. It runs nothing on
  any box: doctor's own checks stay `rudnik doctor`'s, and health reads only their verdict on the card.
- The board's size bound in `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` grows by 15 for
  `__init__.py` on top of spec 322's 13 (main's `__init__.py` and page.html hold 682 lines, the bound; the change makes
  them 691 of 697), and holds health.py to 95 lines (it is 90).

Nothing under rudnik/ changes, so no grant file.

The change is exactly the diff below (tried on rudnik-core 1d156e86; tests/test_board_health.py fails at the base with
`KeyError: 'landed'` on the card and passes with the change; tests/test_board.py, test_board_tools.py,
test_update_board.py and test_module_budget.py pass; ruff check and format clean; `tools/privacy.py` clean).

## Acceptance
- [x] tests/test_board_health.py's new `test_health_says_per_box_its_loop_kit_landing_seats_doctor_and_stops` passes.
  In a kit home of its own with the board plug-in installed (tests/kit.py's `plugin`), after a `landed` ledger record
  the board's tick pushes a card whose `landed` names that spec and now. With four more boxes' cards written on the
  remotes (a fit box that landed two hours ago in demo and whose newer card in a second project `other` names no
  landing, a box silent 600 s, a box whose doctor missed `podman`, a box with a feature stopped `blocked`),
  `rudnik health` exits 1 and prints `fleet health: 5 boxes`; the fit box's line is
  `PASS ... loop alive ... kit 0.2.6  landed <spec> 120m ago  seats claude ready  doctor ok`; the silent, unfit and
  stopped boxes are FAIL with `loop silent (card 6..`, `doctor podman` and `stopped demo/<spec> blocked`; this box is
  FAIL with `landed <spec> 0m ago  seats none  doctor never ran`; the last line starts `FAIL: `. Then, with `other`'s
  remote gone and demo holding only the fit box's card, `rudnik health` still exits 1: `fleet health: 1 boxes`, the line
  `  FAIL  other unread: its cards could not be fetched`, the fit box PASS with `landed <spec> 120m ago`, and a last line
  starting `FAIL: `. It fails at the base.
- [x] tests/test_board.py, test_board_tools.py, test_update_board.py and test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the cards under `refs/rudnik/card/` on each project's remote, each project's `stale` mark in `snapshot`, and this
  box's ledger's `landed` records.

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/health.py
- plugins/board/pyproject.toml
- tests/test_board.py
- tests/test_board_health.py

## Depends on
- 322-the-board-serves-a-service-worker-and-keeps-a-phones-push-subscription
- 323-rudnik-answer-answers-the-planners-question-from-the-command-line

## Out of scope
- Running any check on another box (the predecessor ssh'd a probe script to each): the cards are the fleet's only
  channel, and doctor stays per box.
- A kit behind the others as a FAIL: spec 290's `behind` already names it on the board and in doctor.
- Showing health on the board's page, and an alert on a FAIL (the alerts plug-in already sends stops and silences).
- A README row: the board's row names its verbs by `rudnik board`; `rudnik help` lists `health`.

## Exactly
```diff
diff --git a/plugins/board/pyproject.toml b/plugins/board/pyproject.toml
index e53f30b..4463f2f 100644
--- a/plugins/board/pyproject.toml
+++ b/plugins/board/pyproject.toml
@@ -14,6 +14,7 @@ board = "rudnik_board"
 show = "rudnik_board.show"
 logs = "rudnik_board.logs"
 answer = "rudnik_board.asks"
+health = "rudnik_board.health"
 
 [build-system]
 requires = ["hatchling>=1.27"]
diff --git a/plugins/board/rudnik_board/__init__.py b/plugins/board/rudnik_board/__init__.py
index be755dc..84ddbe4 100644
--- a/plugins/board/rudnik_board/__init__.py
+++ b/plugins/board/rudnik_board/__init__.py
@@ -22,6 +22,7 @@ import secrets
 import subprocess
 import time
 from collections.abc import Callable
+from datetime import datetime
 from http.server import BaseHTTPRequestHandler, HTTPServer
 from importlib.resources import files
 from itertools import pairwise
@@ -48,6 +49,7 @@ ID_FILE = "card-id"
 TOKEN_FILE = "token"
 CARD_EVERY_SECONDS = 60
 MACHINE_FIELDS = ("os", "cores", "ram_gb", "wsl")
+BOX_KEYS = ("box", "id", "at", "kit", "machine", "seats", "doctor", "paused", "landed")
 GPU_WORDS = ("none", "render")
 PORT = 8787
 LOOPBACK = "127.0.0.1"
@@ -111,6 +113,7 @@ def tick(name: str) -> None:
     # Until when this box takes nothing new (spec 260), else None.
     card["paused"] = take.paused()
     card["tools"] = tools.here()  # the CLIs' versions (spec 290)
+    card["landed"] = _landed(name)
     sha = _git(
         name,
         *("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost"),
@@ -172,6 +175,15 @@ def _doctor() -> conf.Table | None:
     return {"miss": miss, "at": at} if ok else None
 
 
+def _landed(name: str) -> conf.Table | None:
+    """This box's newest landing of the project, its spec and when, from its ledger; None before its first (spec 330)."""
+    lands = [each for each in feature.records(name) if each["kind"] == "landed"]
+    if not lands:
+        return None
+    at = datetime.fromisoformat(str(lands[-1]["at"])).timestamp()
+    return {"spec": lands[-1]["spec"], "at": int(at)}
+
+
 def _seconds(at: object) -> int | None:
     return int(at) if isinstance(at, (int, float)) else None
 
@@ -301,10 +313,7 @@ def entry(name: str) -> conf.Table:
 
 def _box(card: conf.Table, now: float, withdrawn: set[str]) -> conf.Table:
     """A card as a box: a withdrawn spec is not the owner's to follow, so its feature is no row here either."""
-    shown: conf.Table = {
-        key: card.get(key)
-        for key in ("box", "id", "kit", "machine", "seats", "doctor", "paused")
-    }
+    shown: conf.Table = {key: card.get(key) for key in BOX_KEYS}
     held = _tables(card.get("features"))
     shown["features"] = [each for each in held if each.get("spec") not in withdrawn]
     shown["tools"] = tools.shown(card.get("tools"))
diff --git a/plugins/board/rudnik_board/health.py b/plugins/board/rudnik_board/health.py
new file mode 100644
index 0000000..66737be
--- /dev/null
+++ b/plugins/board/rudnik_board/health.py
@@ -0,0 +1,90 @@
+"""Say whether every box of the fleet is fit to build, from the cards: `rudnik health`.
+
+Spec 330: one line per box (`<box>-<id>`, its newest card over every project): PASS or FAIL, whether its loop still
+pushes its card, its kit, its newest landing over every project, each seat's state, its doctor verdict (spec 263) and
+each stopped feature. A box FAILs when it is silent, its doctor missed, a feature of it stopped or no seat of it is ready
+and unpaused. A project whose cards cannot be read is named unread and fails the run, for its boxes go unseen. Exit 1
+when any box FAILs. It reads what `rudnik board --json` reads, and runs nothing on any box.
+"""
+
+import time
+
+from rudnik import cli, conf
+
+from . import _seconds, _tables, snapshot  # pyright: ignore[reportPrivateUsage]
+
+
+def main(args: list[str]) -> int:
+    """Print one PASS or FAIL line per box of every project's cards; exit 1 when any box fails or a project is unread."""
+    if args:
+        raise cli.Refused("usage: rudnik health")
+    boxes: dict[str, conf.Table] = {}
+    lands: dict[str, conf.Table] = {}
+    stops: dict[str, list[str]] = {}
+    entries = _tables(snapshot({}).get("projects"))
+    unread = [str(each.get("project")) for each in entries if each.get("stale")]
+    for entry in entries:
+        for box in _tables(entry.get("boxes")):
+            name = f"{box.get('box')}-{box.get('id')}"
+            for held in _tables(box.get("features")):
+                if held.get("stopped") is not None:
+                    said = f"{entry.get('project')}/{held.get('spec')} {held.get('stopped')}"
+                    stops.setdefault(name, []).append(said)
+            landed = box.get("landed")
+            if conf.is_table(landed) and _at(landed) >= _at(lands.get(name, {})):
+                lands[name] = landed
+            if _at(box) >= _at(boxes.get(name, {})):
+                boxes[name] = box
+    if not boxes:
+        print("fleet health: no box has a card yet")
+        return 1
+    now, failed = int(time.time()), bool(unread)
+    print(f"fleet health: {len(boxes)} boxes")
+    for project in unread:
+        print(f"  FAIL  {project} unread: its cards could not be fetched")
+    for name, box in sorted(boxes.items()):
+        bad, said = _box(box, lands.get(name), stops.get(name, []), now)
+        failed |= bad
+        print(f"  {'FAIL' if bad else 'PASS'}  {name}  " + "  ".join(said))
+    print(
+        "FAIL: a box above is silent, unfit, stopped or has no seat, or a project is unread"
+        if failed
+        else "PASS: every box is fit to build"
+    )
+    return 1 if failed else 0
+
+
+def _at(table: conf.Table) -> int:
+    return _seconds(table.get("at")) or 0
+
+
+def _box(
+    box: conf.Table, land: conf.Table | None, stopped: list[str], now: int
+) -> tuple[bool, list[str]]:
+    """Whether the box fails, and its parts: loop, kit, landing, seats, doctor and its stops."""
+    said = [
+        f"loop {'silent' if box.get('silent') else 'alive'} (card {now - _at(box)}s old)",
+        f"kit {box.get('kit')}",
+    ]
+    when = _seconds(land.get("at")) if land else None
+    said.append(
+        "landed none"
+        if land is None or when is None
+        else f"landed {land.get('spec')} {(now - when) // 60}m ago"
+    )
+    seats = _tables(box.get("seats"))
+    ready = [
+        seat
+        for seat in seats
+        if seat.get("state") == "ready" and seat.get("paused") is None
+    ]
+    shown = [
+        f"{seat.get('name')} {seat.get('paused') or seat.get('state')}"
+        for seat in seats
+    ]
+    said.append(f"seats {', '.join(shown) or 'none'}")
+    doctor = box.get("doctor")
+    miss = doctor.get("miss") if conf.is_table(doctor) else None
+    said.append("doctor never ran" if doctor is None else f"doctor {miss or 'ok'}")
+    said += [f"stopped {each}" for each in stopped]
+    return bool(box.get("silent") or miss or stopped or not ready), said
diff --git a/tests/test_board.py b/tests/test_board.py
index f6d3ac0..e146187 100644
--- a/tests/test_board.py
+++ b/tests/test_board.py
@@ -628,7 +628,8 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     # 10 more for a feature's page from its ledger (spec 282), and by 10 more for the tools a box runs (spec 290), and by
     # 20 more for the looks judge's shots, whose module shots.py holds 45 lines at most (spec 292), and by 10 more for
     # the names config.toml lets the board answer to (spec 313), and by 13 more for the service worker and a phone's
-    # push subscription, whose module push.py holds 45 lines at most (spec 322).
+    # push subscription, whose module push.py holds 45 lines at most (spec 322), and by 15 more for a box's newest
+    # landing on its card, which `rudnik health`'s module health.py reads in 95 lines at most (spec 330).
     board_pkg = ROOT / "plugins" / "board" / "rudnik_board"
     for module, most in (
         ("show.py", 69),
@@ -636,6 +637,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         ("looks.py", 90),
         ("shots.py", 45),
         ("push.py", 45),
+        ("health.py", 95),
     ):
         size = (board_pkg / module).read_bytes().count(b"\n")
         assert size <= most, (module, size)
@@ -651,10 +653,8 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         (board_pkg / each).read_bytes().count(b"\n")
         for each in ("__init__.py", "page.html")
     ]
-    assert (
-        sum(sizes)
-        <= 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20 + 10 + 10 + 10 + 20 + 10 + 13
-    ), sizes
+    most = 319 + 69 + 12 + 55 + 70 + 20 + 20 + 20 + 4 + 20 + 10 + 10 + 10 + 20 + 10
+    assert sum(sizes) <= most + 13 + 15, sizes
 
     # The page: `rudnik board --port N` in a thread, on the loopback address. GET / is the HTML page; GET /board.json the
     # snapshot with an ETag, and 304 when asked again with it; any other method is 405.
diff --git a/tests/test_board_health.py b/tests/test_board_health.py
new file mode 100644
index 0000000..b50d1fd
--- /dev/null
+++ b/tests/test_board_health.py
@@ -0,0 +1,134 @@
+"""One verb says whether every box of the fleet is fit to build (spec 330): `rudnik health`, read from the cards.
+
+The board plug-in is installed as `uv tool install --with` would (tests/kit.py's `plugin`), in a kit home of the walk's own
+(tests/kit.py's `home`) whose PATH holds the host's git alone, so this box finds no seat. Project demo is a clone of a temp
+remote; this box's card is its board tick's, the other boxes' are written on that remote as the tick writes them. Project
+other is a second clone, whose remote is gone at the end, so its cards cannot be read."""
+
+import json
+import os
+import shutil
+import subprocess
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
+import kit  # pyright: ignore[reportImplicitRelativeImport]
+
+from rudnik import cli, conf, feature, loop
+
+PROJECT = "demo"
+OTHER = "other"
+CARDS = "refs/rudnik/card/"
+EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
+HERE_BOX = "mbox"
+LANDED = "005-a-spec-this-box-landed"
+STOPPED = "007-a-spec-that-stopped"
+
+
+def test_health_says_per_box_its_loop_kit_landing_seats_doctor_and_stops(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
+) -> None:
+    tmp = tmp_path.resolve()
+    env = kit.home(tmp)
+    tools = tmp / "tools"
+    tools.mkdir()
+    real_git = shutil.which("git")
+    assert real_git is not None
+    (tools / "git").symlink_to(real_git)
+    env["PATH"] = str(tools)
+    for name, value in env.items():
+        monkeypatch.setenv(name, value)
+    for name in [
+        n for n in os.environ if n.startswith(("XDG_", "RUDNIK_")) and n not in env
+    ]:
+        monkeypatch.delenv(name)
+    monkeypatch.setattr(loop, "BOX", HERE_BOX)
+    site = tmp / "site"
+    site.mkdir()
+    board = __import__(kit.plugin("board", site, monkeypatch))
+    remote = kit.remote(tmp, {"specs/ORDER.md": "next 1\n"})
+    _ = kit.clone(remote, conf.state_dir() / PROJECT / "main", env)
+    remote_other = kit.remote(tmp, {"specs/ORDER.md": "next 1\n"})
+    _ = kit.clone(remote_other, conf.state_dir() / OTHER / "main", env)
+
+    def bare(*args: str, at: Path = remote) -> str:
+        return subprocess.run(
+            ["git", "--git-dir", str(at), *args],
+            capture_output=True,
+            text=True,
+            env=env,
+            check=True,
+        ).stdout.strip()
+
+    def card(name: str, ago: int, at: Path = remote, **fields: object) -> None:
+        """Another box's card on the remote, as the board's tick writes it."""
+        made, _, made_id = name.rpartition("-")
+        body: dict[str, object] = {"box": made, "id": made_id, "kit": "0.2.6"}
+        body |= {"at": int(time.time()) - ago, "machine": {}, "features": []}
+        body |= {"seats": [{"name": "claude", "state": "ready", "paused": None}]}
+        body |= {"doctor": {"miss": None, "at": int(time.time())}} | fields
+        sha = bare("commit-tree", EMPTY_TREE, "-m", json.dumps(body), at=at)
+        _ = bare("update-ref", f"{CARDS}{name}", sha, at=at)
+
+    # This box landed a spec: its card carries the newest landing, its spec and when.
+    fields = {"commit": "c0ffee", "claim": "c1a1m0a7", "rounds": 1, "authors": []}
+    feature.log(PROJECT, LANDED, "landed", **fields, reviewer="r", waited=0)
+    board.tick(PROJECT)
+    mine = json.loads(bare("log", "-1", "--format=%B", f"{CARDS}{board.card_name()}"))
+    assert mine["landed"]["spec"] == LANDED, mine
+    assert abs(mine["landed"]["at"] - time.time()) < 60, mine
+
+    # A fit box, a silent one, an unfit one and one whose feature stopped. The fit box's newest card is project other's,
+    # which names no landing: its line still names its landing in demo.
+    card("aa-11111111", 0, at=remote_other)
+    card("aa-11111111", 30, landed={"spec": LANDED, "at": int(time.time()) - 7200})
+    card("bb-22222222", 600)
+    card("cc-33333333", 0, doctor={"miss": "podman", "at": int(time.time())})
+    card("dd-44444444", 0, features=[{"spec": STOPPED, "stopped": "blocked"}])
+    _ = capsys.readouterr()
+    assert cli.main(["health"]) == 1
+    lines = capsys.readouterr().out.splitlines()
+    assert lines[0] == "fleet health: 5 boxes", lines
+    by_box = {line.split()[1]: line for line in lines[1:-1]}
+    tail = "kit 0.2.6  landed none  seats claude ready  doctor ok"
+    assert by_box["aa-11111111"].startswith("  PASS  aa-11111111  loop alive (card "), (
+        lines
+    )
+    assert by_box["aa-11111111"].endswith(
+        f"kit 0.2.6  landed {LANDED} 120m ago  seats claude ready  doctor ok"
+    ), lines
+    assert by_box["bb-22222222"].startswith(
+        "  FAIL  bb-22222222  loop silent (card 6"
+    ), lines
+    assert by_box["bb-22222222"].endswith(tail), lines
+    assert by_box["cc-33333333"].startswith("  FAIL"), lines
+    assert by_box["cc-33333333"].endswith("doctor podman"), lines
+    assert by_box["dd-44444444"].startswith("  FAIL"), lines
+    assert by_box["dd-44444444"].endswith(
+        f"{tail}  stopped {PROJECT}/{STOPPED} blocked"
+    ), lines
+    # This box: alive, its landing on its card, no seat found and doctor never run here, so it fails.
+    here = by_box[board.card_name()]
+    assert here.startswith(f"  FAIL  {board.card_name()}  loop alive"), lines
+    assert f"  landed {LANDED} 0m ago  seats none  doctor never ran" in here, lines
+    assert lines[-1].startswith("FAIL: "), lines
+
+    # Project other's remote is gone and demo keeps only the fit box's card: every box read is fit, yet health fails,
+    # for other's boxes go unseen.
+    shutil.rmtree(remote_other)
+    for name in ("bb-22222222", "cc-33333333", "dd-44444444", board.card_name()):
+        _ = bare("update-ref", "-d", f"{CARDS}{name}")
+    assert cli.main(["health"]) == 1
+    lines = capsys.readouterr().out.splitlines()
+    assert lines[0] == "fleet health: 1 boxes", lines
+    assert f"  FAIL  {OTHER} unread: its cards could not be fetched" in lines, lines
+    assert lines[2].startswith("  PASS  aa-11111111  loop alive"), lines
+    assert f"landed {LANDED} 120m ago" in lines[2], lines
+    assert lines[-1].startswith("FAIL: "), lines
```
