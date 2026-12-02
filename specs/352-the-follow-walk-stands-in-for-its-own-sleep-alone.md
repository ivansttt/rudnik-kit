# 352 — the follow walk stands in for its own sleep alone

## What
tests/test_board.py's `test_logs_follow_keeps_a_character_split_across_reads_whole` failed now and then in a full
`just check` (a gate's red list, a full run beside other work, a capped container's gate) and passed every time on its
own. Run on its own it does not fail (0 in 50, and 0 in 50 for tests/test_board_logs.py's walk, the other board logs
walk); in six full runs of the suite under `-n 8` it did not fail either. The cause is read from the walk: it stands in
for the follow's pause (plugins/board/rudnik_board/logs.py `_tail`'s `time.sleep(FOLLOW_EVERY_SECONDS)`) with
`monkeypatch.setattr(time, "sleep", appended)`, which replaces `time.sleep` for every thread of the xdist worker. A thread
an earlier walk left running in that worker (a tick blocked on a lock it later gets, whose git call's
`subprocess` wait with a timeout polls with `time.sleep`) that sleeps while the follow runs takes the stand-in: its first sleep writes the child's bytes, its next raises the
owner's `KeyboardInterrupt` in that thread, not the follow's. Pytest stops the run on that interrupt, or the follow, its
bytes taken but not yet written when it reads, is interrupted at its first pause with the character cut.

With a thread beside the walk that sleeps in a loop (2000 `time.sleep(0)`, `KeyboardInterrupt` suppressed), the walk as
it is on main stopped the run with `KeyboardInterrupt` at the stand-in in 3 of 150 runs; with this spec's stand-in, 0 of
150.

After this spec the walk stands in for the follow's pause alone: it replaces logs.py's module `time` with
`types.SimpleNamespace(sleep=appended)` (`monkeypatch.setattr(logs, "time", ...)`, logs being
`importlib.import_module("rudnik_board.logs")`, the module the plug-in's `logs` verb runs; logs.py uses `time` for that
sleep alone), so `time.sleep` stays real for every other thread. What the walk asserts is unchanged: the character split
across reads prints whole, `before\nsplit € after\n`, and `rudnik logs -f` exits 0 on the owner's interrupt. It grows: a
thread started beside the follow sleeps three times for real meanwhile and ends by itself. No code changes; logs.py is
unchanged (tests/test_board.py's budget holds it at 80 lines).

With main's stand-in the grown walk cannot pass: `appended` returns without raising exactly once in the whole run (the
one call that writes `rest`), and every later call raises `KeyboardInterrupt`, so the thread, which needs three sleeps
that return, records `[0]` when its first sleep is that one call and `[]` when the follow's (or none) is; which one is
the threads' order, not the walk's, and either way the record is short of `[0, 1, 2]`.

The change is exactly the diff below (tried on rudnik-core 3c11e697: the grown walk with main's stand-in,
`monkeypatch.setattr(time, "sleep", appended)`, fails 30 of 30 runs with `AssertionError: a thread beside the follow lost
its sleep to the walk's stand-in` / `assert [0] == [0, 1, 2]`; with the change it passes 50 of 50 runs on its own;
tests/test_board.py, tests/test_board_logs.py, tests/test_module_budget.py, tests/test_privacy*.py and tests/test_spec*.py
pass; ruff check and format clean).

## Acceptance
- [x] tests/test_board.py's `test_logs_follow_keeps_a_character_split_across_reads_whole`, grown: it stands in for
  rudnik_board.logs's `time` with a namespace whose `sleep` is the walk's `appended`, never for `time.sleep` itself; a
  thread started beside the follow calls `time.sleep(0.01)` three times and records each, and after the follow returns
  0 and the thread is joined the record is `[0, 1, 2]`; the output is still `before\nsplit € after\n`. With main's
  stand-in (`monkeypatch.setattr(time, "sleep", appended)`) it fails every run: the stand-in returns once in the run and
  raises the owner's interrupt after, so the thread's record is `[0]` or `[]` (which, by the threads' order), never
  `[0, 1, 2]`, or the follow fails before it; the walk does not force that order. On main the walk passes about 49 runs in 50
  (it fails only when the thread's sleep falls inside the follow), so no test can be red on main every run: the grown walk is
  in the diff below and no other test is locked.
- [x] tests/test_board.py, tests/test_board_logs.py, tests/test_module_budget.py, tests/test_privacy*.py and
  tests/test_spec*.py pass.
- [x] `ruff check` and `ruff format --check` are clean.
- [ ] `just check` is green.

## Inputs
- what: the walk's own step log bytes (`before\nsplit \xe2`, then `\x82\xac after\n`), as before.

## Files
- tests/test_board.py

## Depends on
-

## Out of scope
- Other walks that replace `time.sleep` for the whole process: none in tests/test_board*.py; others are their own specs.
- Threads an earlier walk leaves running: they stay, and no longer touch this walk.
- tests/test_board_logs.py's walk: it replaces no sleep and did not fail in 50 runs; unchanged.
- Ordering the beside-thread against the follow (an event, a barrier): the walk needs only that main's stand-in never
  yields `[0, 1, 2]`, which holds in every order.

## Exactly
```diff
diff --git i/tests/test_board.py w/tests/test_board.py
index a72d560f..646d949d 100644
--- i/tests/test_board.py
+++ w/tests/test_board.py
@@ -12,6 +12,7 @@ and the page, served on a free port in a thread, read them with the two cards.""
 import contextlib
 import hashlib
 import http.client
+import importlib
 import json
 import os
 import re
@@ -20,6 +21,7 @@ import subprocess
 import sys
 import threading
 import time
+import types
 from collections.abc import Callable, Iterator
 from importlib.metadata import entry_points
 from pathlib import Path
@@ -1289,7 +1291,9 @@ def test_logs_follow_keeps_a_character_split_across_reads_whole(
     tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
 ) -> None:
     # `rudnik logs -f` on the box that holds the feature: its step log ends mid-character, the child appends the rest
-    # between two reads, and the character prints whole, not as replacement marks (spec 165).
+    # between two reads, and the character prints whole, not as replacement marks (spec 165). The walk stands in for the
+    # follow's own pause alone: a thread an earlier walk left in this worker, sleeping meanwhile, sleeps for real, and
+    # neither takes the child's bytes nor the owner's interrupt from the follow (spec 352).
     tmp = tmp_path.resolve()
     site = tmp / "site"
     site.mkdir()
@@ -1310,8 +1314,23 @@ def test_logs_follow_keeps_a_character_split_across_reads_whole(
         sha = project.git(home.name, "rev-parse", "origin/main").stdout.strip()
         step_log = feature.start(home.name, BUILDING, sha, B_CLAIM).work / loop.STEP_LOG
         _ = step_log.write_bytes(b"before\nsplit \xe2")
-        monkeypatch.setattr(time, "sleep", appended)
+        # The follow's own `time`, its sleep the stand-in; time.sleep itself is every thread's (spec 352).
+        logs = importlib.import_module("rudnik_board.logs")
+        monkeypatch.setattr(logs, "time", types.SimpleNamespace(sleep=appended))
+        slept: list[int] = []
+
+        def sleeps() -> None:
+            for n in range(3):
+                time.sleep(0.01)
+                slept.append(n)
+
+        left = threading.Thread(target=sleeps, daemon=True)
+        left.start()
         _ = capsys.readouterr()
         assert cli.main(["logs", "-f", BUILDING]) == 0
+        left.join(5)
+    assert slept == [0, 1, 2], (
+        "a thread beside the follow lost its sleep to the walk's stand-in"
+    )
     shown_out = capsys.readouterr()
     assert shown_out.out == "before\nsplit € after\n", shown_out
```
