# Two steps of one project never fail on git's lock of origin/main

## What
The children of one project share one clone. `project.fetch` holds the clone's lock because two git processes moving a ref at
once can fail, but `order.commit` fetches `main`, pushes (a successful push moves `refs/remotes/origin/main` too) and runs
`update-ref` without it, and so does the push in `rudnik push`. When a sibling's `order.commit` moves `origin/main` during a
`project.fetch`, that fetch fails with `cannot lock ref 'refs/remotes/origin/main': is at X but expected Y`. The step dies with
no answer and the feature is charged a turn it never had: a builder is stopped as `no-commit` after two model calls instead of
three. It shows on a loaded machine, as a rare failure of `test_a_stop_names_its_cause`.

With this change those fetches, pushes and ref writes take the same lock, `conf.locked(<the clone>)`, one at a time. `make` runs
outside the lock. A stalled push holds it for at most `GIT_TIMEOUT_SECONDS` (120 s), and the kernel frees it if the process dies.

Apply exactly this diff (paths from the repository root):
```
--- rudnik/order.py
+++ rudnik/order.py
@@ -8,7 +8,7 @@ import tempfile
 from collections.abc import Callable, Mapping
 from pathlib import Path
 
-from rudnik import cli
+from rudnik import cli, conf
 
 ORDER = "specs/ORDER.md"
 ATTEMPTS = 5
@@ -293,19 +293,20 @@ def commit(
     remote = dict(os.environ if remote_env is None else remote_env)
     env = _identity(repo, remote)
     for _ in range(ATTEMPTS):
-        _git(repo, "fetch", "-q", "origin", "main", env=remote)
+        with conf.locked(repo):  # the clone's lock, as project.fetch takes it
+            _git(repo, "fetch", "-q", "origin", "main", env=remote)
         base = _git(repo, "rev-parse", "origin/main")
         files = make(_reader(repo, base))
         if files is None:
             return None
         tree = _tree(repo, base, files)
         sha = _git(repo, "commit-tree", tree, "-p", base, "-m", message, env=env)
-        pushed = _run(
-            repo, "push", "--porcelain", "origin", f"{sha}:refs/heads/main", env=remote
-        )
-        if pushed.returncode == 0:
-            _git(repo, "update-ref", "refs/remotes/origin/main", sha)
-            return sha
+        to = f"{sha}:refs/heads/main"
+        with conf.locked(repo):  # a push moves origin/main in the clone too
+            pushed = _run(repo, "push", "--porcelain", "origin", to, env=remote)
+            if pushed.returncode == 0:
+                _git(repo, "update-ref", "refs/remotes/origin/main", sha)
+                return sha
         said = _decode(pushed.stdout)
         if not any(word in said for word in MOVED):
             words = (_decode(pushed.stderr) or said).strip()
--- rudnik/verbs/push.py
+++ rudnik/verbs/push.py
@@ -84,11 +84,12 @@ def _land(name: str, here: Path, folder: Path) -> int:
             sys.stderr.write(f"rudnik: {name}: the gate on {sha[:12]}: {line}\n")
             raise cli.Refused(f"{name}: not green on {sha[:12]}; nothing pushed")
         to = f"{landing}:refs/heads/main"
-        pushed = project.git(name, "push", "--porcelain", "origin", to)
-        if pushed.returncode == 0:
-            _ = _out(name, "update-ref", "refs/remotes/origin/main", landing)
-            print(f"{name}: main is now at {landing}")
-            return 0
+        with conf.locked(project.main(name)):  # a push moves origin/main too
+            pushed = project.git(name, "push", "--porcelain", "origin", to)
+            if pushed.returncode == 0:
+                _ = _out(name, "update-ref", "refs/remotes/origin/main", landing)
+                print(f"{name}: main is now at {landing}")
+                return 0
         if not any(word in pushed.stdout for word in order.MOVED):
             raise cli.Refused(f"git push: {cli.one_line(pushed.stderr.strip())}")
         project.fetch(name)
```

The walk, added at the end of `test_two_boxes_take_one_spec_and_the_remote_lets_one_win`:
```
--- tests/test_order.py
+++ tests/test_order.py
@@ -5,6 +5,7 @@ import os
 import re
 import subprocess
 import sys
+import threading
 from pathlib import Path
 
 import pytest
@@ -155,6 +156,36 @@ def test_two_boxes_take_one_spec_and_the_remote_lets_one_win(
     )
     assert missing.returncode != 0
 
+    # A sibling's fetch or push in b holds b's lock (project.fetch): a commit's fetch waits for it, and so does its
+    # push, which moves b's origin/main too, so no git in b fails on a ref lock. Nothing reaches the remote meanwhile.
+    conf = importlib.import_module("rudnik.conf")
+    before = _remote(env, origin)[0]
+    made, held = threading.Event(), threading.Event()
+    pushed: list = []
+
+    def make_then_wait(read: object) -> dict[str, str]:
+        made.set()
+        assert held.wait(60)
+        return {"notes/later.txt": "later\n"}
+
+    later = threading.Thread(
+        target=lambda: pushed.append(order.commit(b, make_then_wait, "b writes later"))
+    )
+    with conf.locked(b):
+        later.start()
+        later.join(2)
+        assert later.is_alive() and not made.is_set()
+    assert made.wait(60)
+    with conf.locked(b):
+        held.set()
+        later.join(2)
+        assert later.is_alive() and pushed == [], pushed
+        assert _remote(env, origin)[0] == before
+    later.join()
+    head = _remote(env, origin)[0]
+    assert pushed == [head], (pushed, head)
+    assert _git(env, "-C", str(b), "rev-parse", "origin/main") == head
+
 
 def test_a_change_without_the_lines_claim_is_refused(
     tmp_path: Path, monkeypatch: pytest.MonkeyPatch
```

A new file `tests/grants/294-the-order-waits-for-the-clones-lock.txt`, one line:
`rudnik +2 the order's fetch and push wait for the clone's lock`. tests/test_module_budget.py does not change.

## Acceptance
- [x] `uv run pytest tests/test_order.py::test_two_boxes_take_one_spec_and_the_remote_lets_one_win` passes, and fails at its `later.is_alive() and not made.is_set()` assert on the base's rudnik/order.py
- [x] with only the `with conf.locked(repo):` around the push in rudnik/order.py removed, the same test fails at `later.is_alive() and pushed == []`
- [x] `uv run just check` passes

## Inputs
- what: the project clone under the state folder, its `origin` remote
- from: `rudnik add`
- samples: the walk's own remote and clones (tests/kit.py)

## Files
rudnik/order.py
rudnik/verbs/push.py
tests/test_order.py
tests/grants/294-the-order-waits-for-the-clones-lock.txt

## Depends on
-

## Size
rudnik/ +2 lines (order.py +1, verbs/push.py +1). The diff only grows because a lock is added where none was; nothing goes dead.

## Out of scope
- A step that dies of a git fault is still charged as a failed turn: this spec removes this cause, not that rule.
- Fetches of other refs into the clone (`rudnik.ticks.beat`) do not move `origin/main` and stay as they are.
