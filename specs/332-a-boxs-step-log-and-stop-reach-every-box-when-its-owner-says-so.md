# 332 — a box's step log and stop reach every box when its owner says so

## What
`rudnik logs <spec>` (plugins/board/rudnik_board/logs.py, spec 165) prints a feature's step log only on the box that
holds it; anywhere else it prints `this box holds no <project>/<spec>; held on <box>` and exits 1, so the owner must
reach that box to read why its feature stopped. The board's card carries only the stop's code (spec 100's rule). The
predecessor kit shipped each box's logs to one place every box could read; rudnik-core's boxes share only the
project's remote, so that is where the lines go, and only when the owner says so: a log line can carry anything, and
the remote may be public (spec 165, docs/plugins.md.d/04-what-may-leave-the-box.md).

After this spec:
- New plugins/board/rudnik_board/ship.py. `ship(name, card)`: when config.toml's `[board]` table has `logs = true`,
  it pushes `refs/rudnik/log/<box>-<id>` (force, like the card): a parentless commit whose tree holds one file per
  feature of the project on this box, named for its spec: the step log's (`loop.STEP_LOG`) last 40 lines, a newline
  added when its last line has none, then `stopped <code>: <why>` on a line of its own when the feature stopped. Unset or anything but `true`, it does nothing and nothing leaves
  the box. `shipped(name, box, spec)`: fetches `refs/rudnik/log/*` (pruned, under the main clone's lock) and returns
  the file for spec from the newest ref of a home of box, or None; a fetch that fails (the remote out of reach)
  returns None, so `rudnik logs` falls back as before rather than refusing.
- The board's `tick` calls `ship.ship(name, card_name())` right after it pushes the card, so the log goes out on the
  card's cadence.
- `rudnik logs <spec>` on a box that holds no such feature, when the order names a holder that shipped the spec, prints
  `<project>/<spec> on <box>, its last lines as it shipped them:` and the shipped file, and exits 0. With nothing
  shipped it prints and exits as before.
- The board's size bound in `test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats` lets logs.py grow
  to 80 lines and holds ship.py to 80; push.py's 45 (spec 322) and health.py's 95 (spec 330) stay as main has them.

Nothing under rudnik/ changes, so no grant file.

The change is exactly the diff below (tried on rudnik-core main 97545c1b; tests/test_board_logs.py fails there with
`assert [] == ['mbox']`, no log ref pushed, and passes with the change; with the cut-short line's newline taken out it
fails too; tests/test_board.py, test_board_health.py, test_board_tools.py, test_update_board.py and test_module_budget.py
pass; ruff check and format clean on the changed files; `tools/privacy.py` clean).

## Acceptance
- [x] tests/test_board_logs.py's new
  `test_logs_on_another_box_prints_the_holders_shipped_lines_and_stop_once_its_owner_says_so` passes. Two kit homes
  (tests/kit.py's `home`) with the board plug-in installed (tests/kit.py's `plugin`) share one temp remote whose order
  says box `mbox` holds a stopped spec. On mbox the feature has a 45-line step log whose last line has no newline, and
  stopped `blocked`. With
  `[board] logs` unset, mbox's tick pushes no `refs/rudnik/log/` ref, and `rudnik logs <spec>` on box `abox` exits 1
  printing exactly `this box holds no demo/<spec>; held on mbox`. After `[board]` / `logs = true` in mbox's config.toml
  and a tick, the remote has one log ref, of mbox, and `rudnik logs <spec>` on abox exits 0 printing the header, the
  log's last 40 lines and `stopped blocked: <why>`. It fails at the base.
- [x] tests/test_board.py, test_board_health.py, test_board_tools.py, test_update_board.py and test_module_budget.py
  pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: each feature's `work/step.log` and its status's `stopped` on the holder; `[board] logs` in its config.toml.

## Files
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/logs.py
- plugins/board/rudnik_board/ship.py
- tests/test_board.py
- tests/test_board_logs.py

## Depends on
- 330-rudnik-health-says-whether-each-box-is-fit-to-build

## Out of scope
- `-f` on another box: it would follow a ref that moves once a minute; it stays the holder's.
- Shipping by default, or a filter of what a log line may say: the owner turns it on for a private remote.
- Showing shipped lines on the board's page, or in `rudnik health`.
- Dropping a log ref when its box is gone: the board's cards are kept the same way.

## Exactly
```diff
diff --git i/plugins/board/rudnik_board/__init__.py w/plugins/board/rudnik_board/__init__.py
index 84ddbe4e..68dac63f 100644
--- i/plugins/board/rudnik_board/__init__.py
+++ w/plugins/board/rudnik_board/__init__.py
@@ -35,7 +35,7 @@ from rudnik.ticks.beat import SILENT_AFTER_SECONDS
 from rudnik.verbs import doctor, hold, note, reject, retry, stop, withdraw
 from rudnik.verbs.version import declared_version
 
-from . import push, tools
+from . import push, ship, tools
 from .account import card_of as _card
 from .account import code, share
 from .account import tables as _tables
@@ -121,6 +121,8 @@ def tick(name: str) -> None:
     )
     _ = _git(name, "push", "-q", "--force", "origin", f"{sha}:{CARDS}{card_name()}")
     share(name, CARDS, card, now)
+    # The step logs and stops follow the card, when `[board] logs` is true (spec 332).
+    ship.ship(name, card_name())
 
 
 def unset() -> str | None:
diff --git i/plugins/board/rudnik_board/logs.py w/plugins/board/rudnik_board/logs.py
index 1a2b16e9..cee65712 100644
--- i/plugins/board/rudnik_board/logs.py
+++ w/plugins/board/rudnik_board/logs.py
@@ -1,6 +1,7 @@
 """Print the last lines of a feature's step log on the box that holds it: `rudnik logs [<project>/]<spec> [-f]`.
 
-Spec 165: the log never leaves its box; a box that holds no such feature names the holder from the order. -f follows.
+Spec 165: a box that holds no such feature names the holder from the order. -f follows. Spec 332: a holder whose
+`[board] logs` is true ships its last lines and stop, and a box that holds no such feature prints those.
 """
 
 import codecs
@@ -13,6 +14,8 @@ from pathlib import Path
 from rudnik import cli, loop, order, project
 from rudnik.feature import Feature
 
+from . import ship
+
 TAIL_LINES = 40
 FOLLOW_EVERY_SECONDS = 0.5
 
@@ -25,8 +28,14 @@ def main(args: list[str]) -> int:
     name, spec, words = _which(names[0])
     work = Feature(name, spec).work
     if not work.exists():
-        holder = f"; held on {words[0]}" if len(words) >= order.HELD_WORDS else ""
-        print(f"this box holds no {name}/{spec}{holder}")
+        box = words[0] if len(words) >= order.HELD_WORDS else None
+        if box is not None and (said := ship.shipped(name, box, spec)) is not None:
+            print(
+                f"{name}/{spec} on {box}, its last lines as it shipped them:\n{said}",
+                end="",
+            )
+            return 0
+        print(f"this box holds no {name}/{spec}" + (f"; held on {box}" if box else ""))
         return 1
     log = work / loop.STEP_LOG
     if not log.exists():
diff --git i/plugins/board/rudnik_board/ship.py w/plugins/board/rudnik_board/ship.py
new file mode 100644
index 00000000..8389220f
--- /dev/null
+++ w/plugins/board/rudnik_board/ship.py
@@ -0,0 +1,77 @@
+"""A box's step logs and stops reach every box of the project, when its owner says so (spec 332).
+
+With `logs = true` under `[board]` in config.toml, each card the board's tick pushes is followed by
+`refs/rudnik/log/<box>-<id>`: a parentless commit whose tree holds a file per feature of the project on this box, named
+for its spec: its step log's last 40 lines, then `stopped <code>: <why>` when it stopped. Unset, nothing leaves the box
+(spec 165): a log line can carry anything, so only the owner of a private remote turns it on. `rudnik logs` on a box
+that holds no such feature prints its holder's file.
+"""
+
+import subprocess
+from collections import deque
+
+from rudnik import cli, conf, feature, loop, project
+
+LOGS = "refs/rudnik/log/"
+TAIL_LINES = 40
+
+
+def ship(name: str, card: str) -> None:
+    """Push this box's file for each feature of the project to `LOGS<card>`, when `[board] logs` is true."""
+    found = conf.load().get("board")
+    if not (conf.is_table(found) and found.get("logs") is True):
+        return
+    rows: list[str] = []
+    for held in feature.features(name):
+        log, text = held.work / loop.STEP_LOG, ""
+        if log.is_file():
+            with log.open("rb") as lines:
+                text = b"".join(deque(lines, maxlen=TAIL_LINES)).decode(
+                    "utf-8", "replace"
+                )
+        if text and not text.endswith("\n"):
+            text += "\n"  # a last line cut short still ends before the stop
+        stopped = held.status.get("stopped")
+        if conf.is_table(stopped):
+            text += f"stopped {stopped.get('code')}: {stopped.get('why')}\n"
+        blob = _git(name, "hash-object", "-w", "--stdin", given=text)
+        rows.append(f"100644 blob {blob}\t{held.spec}\n")
+    tree = _git(name, "mktree", given="".join(rows))
+    sha = _git(name, "commit-tree", tree, "-m", "log", given="")
+    _ = _git(name, "push", "-q", "--force", "origin", f"{sha}:{LOGS}{card}")
+
+
+def shipped(name: str, box: str, spec: str) -> str | None:
+    """The newest file for spec a home of box shipped, fetched now; None when none did or the remote is out of reach."""
+    with conf.locked(project.main(name)):
+        fetched = project.git(
+            name, "fetch", "-q", "--prune", "origin", f"+{LOGS}*:{LOGS}*"
+        )
+    if fetched.returncode != 0:
+        return None
+    listed = _git(
+        name, "for-each-ref", "--sort=-committerdate", "--format=%(refname)", LOGS
+    )
+    for ref in listed.splitlines():
+        if ref.removeprefix(LOGS).rpartition("-")[0] == box:
+            done = project.git(name, "show", f"{ref}:{spec}")
+            if done.returncode == 0:
+                return done.stdout
+    return None
+
+
+def _git(name: str, *args: str, given: str | None = None) -> str:
+    identity = ("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost")
+    run = ["git", "-C", str(project.main(name)), *identity, *args]
+    done = subprocess.run(
+        run,
+        input=given,
+        env=project.env(name),
+        capture_output=True,
+        text=True,
+        check=False,
+        timeout=project.GIT_TIMEOUT_SECONDS,
+    )
+    if done.returncode != 0:
+        raise cli.Refused(f"board: no log for {name}: {done.stderr.strip()}")
+    return done.stdout.strip()
diff --git i/tests/test_board.py w/tests/test_board.py
index e146187b..a72d560f 100644
--- i/tests/test_board.py
+++ w/tests/test_board.py
@@ -629,15 +629,17 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     # 20 more for the looks judge's shots, whose module shots.py holds 45 lines at most (spec 292), and by 10 more for
     # the names config.toml lets the board answer to (spec 313), and by 13 more for the service worker and a phone's
     # push subscription, whose module push.py holds 45 lines at most (spec 322), and by 15 more for a box's newest
-    # landing on its card, which `rudnik health`'s module health.py reads in 95 lines at most (spec 330).
+    # landing on its card, which `rudnik health`'s module health.py reads in 95 lines at most (spec 330). logs.py grows
+    # to 80 lines for the lines its holder ships, and ship.py, which ships them, holds 80 at most (spec 332).
     board_pkg = ROOT / "plugins" / "board" / "rudnik_board"
     for module, most in (
         ("show.py", 69),
-        ("logs.py", 69),
+        ("logs.py", 80),
         ("looks.py", 90),
         ("shots.py", 45),
         ("push.py", 45),
         ("health.py", 95),
+        ("ship.py", 80),
     ):
         size = (board_pkg / module).read_bytes().count(b"\n")
         assert size <= most, (module, size)
diff --git i/tests/test_board_logs.py w/tests/test_board_logs.py
new file mode 100644
index 00000000..e02e3f4c
--- /dev/null
+++ w/tests/test_board_logs.py
@@ -0,0 +1,137 @@
+"""A box's step log and stop reach the other boxes of the project when its owner says so (spec 332).
+
+Two kit homes of the walk's own (tests/kit.py's `home`), each with the board plug-in installed as `uv tool install --with`
+would (tests/kit.py's `plugin`) and a PATH of the host's git alone, share one temp remote: home b, box `mbox`, holds a
+stopped feature with a step log; home a, box `abox`, holds none. b's card goes out with the board's tick."""
+
+import contextlib
+import os
+import shutil
+import subprocess
+import sys
+import time
+from collections.abc import Iterator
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
+LOGS = "refs/rudnik/log/"
+STOPPED = "007-a-spec-that-stopped"
+CLAIM = "c1a1m0a7"
+STOP_WHY = "kit-stop-words: tests/test_x.py cannot pass"
+
+
+def test_logs_on_another_box_prints_the_holders_shipped_lines_and_stop_once_its_owner_says_so(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
+) -> None:
+    tmp = tmp_path.resolve()
+    remote = kit.remote(
+        tmp, {"specs/ORDER.md": f"next 8\n{STOPPED} mbox stopped {CLAIM}\n"}
+    )
+    real_git = shutil.which("git")
+    assert real_git is not None
+    homes: dict[str, dict[str, str]] = {}
+    for box in ("abox", "mbox"):
+        env = kit.home(tmp / box)
+        tools = tmp / box / "tools"
+        tools.mkdir()
+        (tools / "git").symlink_to(real_git)
+        homes[box] = env | {"PATH": str(tools)}
+    site = tmp / "site"
+    site.mkdir()
+    board = __import__(kit.plugin("board", site, monkeypatch))
+
+    @contextlib.contextmanager
+    def on(box: str) -> Iterator[None]:
+        with monkeypatch.context() as patch:
+            for name in [
+                n for n in os.environ if n.startswith(("XDG_", "RUDNIK_", "GIT_"))
+            ]:
+                patch.delenv(name)
+            for name, value in homes[box].items():
+                patch.setenv(name, value)
+            patch.setattr(loop, "BOX", box)
+            yield
+
+    def refs() -> list[str]:
+        listed = subprocess.run(
+            [
+                "git",
+                "--git-dir",
+                str(remote),
+                "for-each-ref",
+                "--format=%(refname)",
+                LOGS,
+            ],
+            capture_output=True,
+            text=True,
+            check=True,
+        )
+        return listed.stdout.split()
+
+    def tick() -> None:
+        """The board's tick a minute after the last."""
+        for stamp in (conf.state_dir() / "board").glob("*.stamp"):
+            os.utime(stamp, (time.time() - 90, time.time() - 90))
+        board.tick(PROJECT)
+
+    for box, env in homes.items():
+        with on(box):
+            _ = kit.clone(remote, conf.state_dir() / PROJECT / "main", env)
+    with on("mbox"):
+        sha = subprocess.run(
+            [
+                "git",
+                "-C",
+                str(conf.state_dir() / PROJECT / "main"),
+                "rev-parse",
+                "HEAD",
+            ],
+            capture_output=True,
+            text=True,
+            check=True,
+        ).stdout.strip()
+        held = feature.start(PROJECT, STOPPED, sha, CLAIM)
+        # The step log's last line is cut short, with no newline: its stop still prints on a line of its own.
+        lines = [f"kit-step-line {n}" for n in range(1, 46)]
+        _ = (held.work / loop.STEP_LOG).write_text("\n".join(lines), encoding="utf-8")
+        with held.hold() as status:
+            status["stopped"] = {
+                "code": "blocked",
+                "why": STOP_WHY,
+                "round": 1,
+                "claim": CLAIM,
+                "at": time.time(),
+            }
+        # Unset, nothing leaves the box: the card goes out, no log does, and a names the holder as before.
+        tick()
+    assert refs() == [], refs()
+    with on("abox"):
+        assert cli.main(["logs", STOPPED]) == 1
+    said = capsys.readouterr().out
+    assert said == f"this box holds no {PROJECT}/{STOPPED}; held on mbox\n", said
+
+    # The owner says so on the holder: its next card is followed by its log, and a prints its last 40 lines and its stop.
+    with on("mbox"):
+        conf.mine_path().parent.mkdir(parents=True, exist_ok=True)
+        _ = conf.mine_path().write_text("[board]\nlogs = true\n", encoding="utf-8")
+        tick()
+    assert [ref.removeprefix(LOGS).rpartition("-")[0] for ref in refs()] == ["mbox"], (
+        refs()
+    )
+    with on("abox"):
+        assert cli.main(["logs", STOPPED]) == 0
+    printed = capsys.readouterr().out.splitlines()
+    assert (
+        printed[0] == f"{PROJECT}/{STOPPED} on mbox, its last lines as it shipped them:"
+    ), printed
+    assert printed[1:] == [*lines[5:], f"stopped blocked: {STOP_WHY}"], printed
```
