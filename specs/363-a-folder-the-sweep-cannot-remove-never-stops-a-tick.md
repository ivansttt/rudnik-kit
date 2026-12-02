# 363 — a folder the sweep cannot remove never stops a tick

## What
Each tick of a project begins with a sweep (rudnik/loop.py `_move`): every entry under the project's `features/` with
no `work/status.json` is removed with `shutil.rmtree`, outside any `try`. When that raises, `_move` ends there: no
feature moves and nothing is taken, and rudnik/verbs/run.py prints the error once a tick, every tick, for good. A folder
lands in that state when a removal is cut short: the builder's home or a deps folder holds a read-only folder (a Go
module cache, mode 0555), `Feature.remove` took `work/status.json` and stopped on the cache. The status probe itself
raises too: on Python 3.11 to 3.13 `Path.is_file()` raises `PermissionError` when the entry or its `work/` cannot be
searched, both in the sweep and in `feature.features()`, which the sweep's tick and the `beat` and `tidy` ticks call.
The project is then stuck until someone fixes the folder by hand, while the other projects of the box go on.

After this spec the sweep probes and removes each entry inside one `try`, removing with `feature.remove_folder`
(spec 362: read-only folders made writable first). An `OSError` from one entry, from the probe or the removal, is said,
`rudnik: <project>: <entry> cannot be swept and stays: <error>`, once a tick, and the sweep and the tick go on: the
other entries are swept, features move and a ready spec is taken. An entry that is a file, not a folder, is one such
entry: it is said and stays. An entry whose probe raises is never removed (its status may be there, unread).
`feature.features()` probes through `_holds_status`, which counts an entry that cannot be searched as holding no
status, so it is no feature and no tick raises on it. `import shutil` leaves loop.py, which no longer uses it.

The change adds 10 lines under rudnik/, granted by `tests/grants/363-a-folder-the-sweep-cannot-remove-never-stops-a-tick.txt`.

The change is exactly the diff below (tried on rudnik-core bf3e5ded, spec 362 landed, Python 3.13:
tests/test_loop.py's `test_a_ready_spec_is_taken_built_gated_reviewed_and_landed_with_nobody_watching` fails at the
base with `AssertionError: rudnik: <project>: tick beat: [Errno 13] Permission denied: '.../features/002-shut/work/status.json'`,
the same from `tick tidy`, and `rudnik: <project>: [Errno 13] Permission denied: '.../features/001-left-without-a-status/homes/build/go/pkg/mod'`,
and passes with the change; the suites below and the whole suite (541 tests) pass; ruff check and format clean).

## Acceptance
- [x] tests/test_loop.py's `test_a_ready_spec_is_taken_built_gated_reviewed_and_landed_with_nobody_watching`, grown
  before its first tick: `features/001-left-without-a-status/` holds no status and holds
  `homes/build/go/pkg/mod/go.mod` with `mod` and `pkg` mode 0555, `features/not-a-folder` is a file, and
  `features/002-shut/` holds `work/` and is mode 0. After the first tick the stray folder is gone, its output holds
  "not-a-folder cannot be swept and stays: " and "002-shut cannot be swept and stays: ", no other tick raises, and the
  walk then takes, builds, gates, reviews and lands its spec as before. It fails at the base.
- [x] tests/test_loop.py, tests/test_loop_in_process.py, tests/test_unfinished_stops.py, tests/test_module_budget.py,
  tests/test_privacy*.py and tests/test_spec*.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: entries under a project's `features/` with no readable `work/status.json`, from tests/test_loop.py's walk.

## Files
- rudnik/loop.py
- rudnik/feature.py
- tests/test_loop.py
- tests/grants/363-a-folder-the-sweep-cannot-remove-never-stops-a-tick.txt

## Depends on
- 362-a-push-refuses-an-open-rebase-and-a-landing-removes-a-read-only-cache

## Out of scope
- Removing or reading an entry that cannot be made searchable or writable (another user's files, a mount, mode 0): it
  is said each tick and stays; the owner fixes it.
- `Feature.remove` and its read-only walk: spec 362.
- A landing step that dies after its push for any other reason: the `FINISHING_STARTS` count is unchanged.

## Exactly
```diff
diff --git a/rudnik/feature.py b/rudnik/feature.py
--- a/rudnik/feature.py
+++ b/rudnik/feature.py
@@ -175,10 +175,18 @@ def features(project_name: str) -> list[Feature]:
     return [
         Feature(project_name, folder.name)
         for folder in sorted(root.iterdir())
-        if NAME.fullmatch(folder.name) and (folder / "work" / STATUS).is_file()
+        if NAME.fullmatch(folder.name) and _holds_status(folder)
     ]
 
 
+def _holds_status(folder: Path) -> bool:
+    """folder/work/status.json is a file; an entry that cannot be searched holds none (spec 363)."""
+    try:
+        return (folder / "work" / STATUS).is_file()
+    except OSError:
+        return False
+
+
 def handed(f: Feature, name: str, cap: int) -> bytes | None:
     """A regular file of tree/.rudnik/ of at most cap bytes, never through a link; else None."""
     if name in NOT_ENTRIES or "/" in name or "\0" in name:
diff --git a/rudnik/loop.py b/rudnik/loop.py
--- a/rudnik/loop.py
+++ b/rudnik/loop.py
@@ -7,7 +7,6 @@ never signalled.
 
 import importlib
 import pkgutil
-import shutil
 import subprocess
 
 from rudnik import cli, conf, feature, land, order, project, stops, take, ticks
@@ -96,8 +95,11 @@ def _move(name: str) -> None:
     current = order.read(repo)
     root = conf.state_dir() / name / "features"
     for folder in sorted(root.iterdir()) if root.is_dir() else []:
-        if not (folder / "work" / feature.STATUS).is_file():
-            shutil.rmtree(folder)
+        try:  # an entry that cannot be searched or removed is said each tick and stays; the tick goes on (spec 363)
+            if not (folder / "work" / feature.STATUS).is_file():
+                feature.remove_folder(folder)
+        except OSError as err:
+            say(name, f"{folder.name} cannot be swept and stays: {err}")
     try:
         listing = ps_listing()
     except Cannot as err:
diff --git a/tests/grants/363-a-folder-the-sweep-cannot-remove-never-stops-a-tick.txt b/tests/grants/363-a-folder-the-sweep-cannot-remove-never-stops-a-tick.txt
new file mode 100644
--- /dev/null
+++ b/tests/grants/363-a-folder-the-sweep-cannot-remove-never-stops-a-tick.txt
@@ -0,0 +1 @@
+rudnik +10 a folder the sweep cannot search or remove never stops a tick
diff --git a/tests/test_loop.py b/tests/test_loop.py
--- a/tests/test_loop.py
+++ b/tests/test_loop.py
@@ -505,7 +505,7 @@ def test_a_ready_spec_is_taken_built_gated_reviewed_and_landed_with_nobody_watch
                 spec
             ).exists()
 
-        def step() -> None:
+        def step() -> str:
             nonlocal claim
             said = box.tick()
             raised = [line for line in said.splitlines() if RAISES in line]
@@ -515,6 +515,29 @@ def test_a_ready_spec_is_taken_built_gated_reviewed_and_landed_with_nobody_watch
                 lines.append(words)
             if words and words[1:2] == ["building"]:
                 claim = words[2]
+            return said
+
+        # Left with no status (a removal cut short): a folder holding a read-only module cache is swept; a file that
+        # is no folder and a folder no one may search are said and kept; none stops the tick (spec 363).
+        stray = box.folder("001-left-without-a-status")
+        cache = stray / "homes" / "build" / "go" / "pkg" / "mod"
+        cache.mkdir(parents=True)
+        _ = (cache / "go.mod").write_text("module example.com/m\n", "utf-8")
+        for folder in (cache, cache.parent):
+            folder.chmod(0o555)
+        odd = stray.with_name("not-a-folder")
+        _ = odd.write_text("", "utf-8")
+        shut = stray.with_name("002-shut")
+        (shut / "work").mkdir(parents=True)
+        shut.chmod(0)
+        said = step()
+        shut.chmod(0o700)
+        assert not stray.exists(), said
+        for entry in (odd, shut):
+            assert f"{entry.name} cannot be swept and stays: " in said, said
+        odd.unlink()
+        (shut / "work").rmdir()
+        shut.rmdir()
 
         assert _until(done, step), (lines, box.records(spec, "call"))
 
```
