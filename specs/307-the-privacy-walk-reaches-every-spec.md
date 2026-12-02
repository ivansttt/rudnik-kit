# The privacy walk reaches every spec, so a change to specs/ runs it in its gate

## What
A spec file under `specs/` can name a private word and still land: two did (spec 298's mend, then spec 301's diff), and main
stayed red until spec 305 reworded them. The gate that judges this repository's branches runs a unit when its load record (the
`fleet/records` branch, `records/tests__test_privacy_specs.py.json`) names a changed path or a folder over it, and a record names
the files the unit's process opened and the files its children were given as arguments. `tests/test_privacy_specs.py` gives
`tools/privacy.py` the spec files `git ls-files` lists at that run, so its record names those files one by one and never the
folder: a spec added after the record was made reaches no unit. A record made by a run that only collects the walk names
`tests/test_privacy_specs.py` alone (it imports no file of the tree), and from 20 Nov until 27 Nov 05:50 the stored record was
exactly that: no change to `specs/` reached the walk. With a record of either kind, a branch that changes only spec files is
"documents alone" and runs no test.

After this change, `tests/test_privacy_specs.py` opens the `specs` folder when it is collected (4 lines at module level, after
`PRIVATE`), so every record of the walk, a collect-only one too, names `specs`, and a change to any file under `specs/`, one
newer than the record too, runs the walk in its gate. No code changes and no new mechanism: this is the way other walks make
their records name what they test (`tests/test_push_here.py` and `tests/test_machine_verb.py` open their sources at
collection). A new walk, tests/test_privacy_specs_folder.py's `test_collecting_the_privacy_walk_opens_the_specs_folder`, runs
tests/test_privacy_specs.py's module code in a child under an audit hook (the records are made from the same `open` event) and
asserts the `specs` folder is among the paths it opened. The walk is a file of its own, so the lock holds it alone and the
build's change is the 4 lines in tests/test_privacy_specs.py (spec 306, which put both in one file, stopped on that: its lock
froze the file the build had to change).

Apply exactly this diff (paths from the repository root, against main 6318ec78; it carries no index lines, so apply it by content):
```diff
diff --git a/tests/test_privacy_specs.py b/tests/test_privacy_specs.py
--- a/tests/test_privacy_specs.py
+++ b/tests/test_privacy_specs.py
@@ -14,6 +14,10 @@ TOOL = ROOT / "tools" / "privacy.py"
 # The five entries of the spec's grep, each a pattern that never matches its own text.
 PRIVATE = ("okn[o]-", "[Š]ef", "buldoze[r]", "fleet.s sea[t]", "private flee[t]")
 
+# The folder the walk reads, opened at collection: the gate's load record of a unit names what its process opened, and one
+# naming specs/ reaches every spec under it, a spec written after the record too, so a change to specs/ alone runs this walk.
+os.close(os.open(ROOT / "specs", os.O_RDONLY | os.O_DIRECTORY))
+
 
 def test_the_specs_name_no_box_of_ours(tmp_path: Path) -> None:
     listed = tmp_path / "private-words"
diff --git a/tests/test_privacy_specs_folder.py b/tests/test_privacy_specs_folder.py
new file mode 100644
--- /dev/null
+++ b/tests/test_privacy_specs_folder.py
@@ -0,0 +1,31 @@
+"""Spec 307: collecting the privacy walk opens the specs folder, so the gate's load record of tests/test_privacy_specs.py names
+specs/ and a change to any spec, one newer than the record too, runs that walk in its gate."""
+
+import subprocess
+import sys
+from pathlib import Path
+
+ROOT = Path(__file__).resolve().parent.parent
+WALK = ROOT / "tests" / "test_privacy_specs.py"
+
+# A child that runs a file's module code, as a collection does, and prints every path it opened (the audit event the
+# gate's load records are made from).
+OPENED = (
+    "import os, runpy, sys\n"
+    "seen = []\n"
+    "sys.addaudithook(lambda event, args: seen.append(args[0]) if event == 'open' else None)\n"
+    "runpy.run_path(sys.argv[1])\n"
+    "print(*(os.fsdecode(p) for p in seen if isinstance(p, (str, bytes, os.PathLike))), sep='\\n')\n"
+)
+
+
+def test_collecting_the_privacy_walk_opens_the_specs_folder() -> None:
+    done = subprocess.run(
+        [sys.executable, "-c", OPENED, str(WALK)],
+        capture_output=True,
+        text=True,
+        check=False,
+        timeout=50,
+    )
+    assert done.returncode == 0, done.stderr
+    assert str(ROOT / "specs") in done.stdout.splitlines(), done.stdout
```

## Acceptance
- [x] `uv run pytest tests/test_privacy_specs_folder.py tests/test_privacy_specs.py` passes (2 passed).
      `test_collecting_the_privacy_walk_opens_the_specs_folder` fails with main's tests/test_privacy_specs.py, which opens no
      folder at collection (the new file alone over main 6318ec78: 1 failed).
- [x] The build changes only tests/test_privacy_specs.py and tests/test_privacy_specs_folder.py, 35 lines added and none
      removed: `git diff --stat 6318ec78 -- . ':(exclude)specs'` names those two files alone with `35 insertions(+)` (4 and 31).
      (Measure against the commit 6318ec78, not `origin/main`: in a sandbox that ref can be stale, and the commits after
      6318ec78 change only files under `specs/`.)
- [x] `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff 0.16.10, and `python3 tools/privacy.py`
      passes. (Trial in localhost/agent-base:pinned with `--network none` on main 6318ec78 with this diff: the whole suite
      494 passed. The same image ran the walk under the gate's own load hook: with main's file a run's record named 304 spec
      files and not `specs`, and a collect-only record named the test file alone, so the gate's `reach` of a new spec file was
      empty; with this diff both records named `specs`, and that `reach` was `tests/test_privacy_specs.py`.)

## Inputs
- what: the folder the privacy walk reads
- from: the tree (`tests/test_privacy_specs.py` `ROOT`, `specs`)

## Files
- tests/test_privacy_specs.py
- tests/test_privacy_specs_folder.py

## Depends on
-

## Size: ~35 lines
Tests +35 (the folder's open, 4, and the new walk file, 31). No code.

## Out of scope
- rudnik's own gate reach (`plugins/workers/rudnik_workers/reach.py` `units`, spec 283) already sends a changed spec file to
  the privacy walk: the walk's string `specs/*.md` names the folder. It needs no change.
- A spec file committed straight to main, with no branch and no gate (a spec writer's push, a planner's mend): the night's
  whole check on main still finds it.
- Other walks that read files through a child: each makes its own record name what it reads.
