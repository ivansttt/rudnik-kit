# 321 — a full box still takes one fault spec

## What
A box takes a ready spec only while a slot is free (rudnik/take.py `_take`: `free_slots(name) <= 0` returns). A fault
spec of the kit (`<n>-fault-<slug>`, the shape spec 320 cuts) mends what stops other features, yet on a fleet whose
boxes are all full it waits behind every feature they build, so the fault keeps stopping features while its fix is not
started.

After this spec, `take.FAULT` (`\d+-fault-` at the start of a name) marks a fault spec, and a box exactly full that holds
no fault spec takes one:
- `_take` reads `full = free == 0`. A box over its slots (`free < 0`, as when `[limits] slots` is lowered under what it
  holds) takes nothing, as before. A full box whose features (`feature.features(name)`) include one whose name matches
  `FAULT` takes nothing, as before; a full box holding none goes on, and the loop asks `_first_ready` once
  (`max(free, 1)`).
- `_first_ready` gains `full: bool = False`: when full, any line whose name does not match `FAULT` is passed over before
  `_free` is read, so the first ready fault spec free to take is the one taken. With a slot free nothing changes: ready
  specs are taken in order, fault specs among them.

So a box holds at most one spec over its slots by this spec's take, and only a fault spec: it takes the fault spec only
when its features fill its slots exactly, and a box already over its slots takes nothing. The claim, the hold and start
plug-ins, the pause and the project's hold work as for any take (`held`, `_take_one`).

The change adds 8 lines under rudnik/, granted by `tests/grants/321-a-full-box-still-takes-one-fault-spec.txt`.

The change is exactly the diff below (tried on rudnik-core 030dfa5c, whose rudnik/take.py main still has as is, with
`full = free <= 0` and `if (full and fixing) or ...`; the two lines now read `free == 0` and `free < 0 or`, the same line
count; tests/test_fault_take.py fails at the base with
`assert ['001-a-first-feature'] == ['001-a-first-feature', '003-fault-building-the-sandbox-left-files']` and passes with
the change; tests/test_loop.py, tests/test_tree_take_refusals.py, tests/test_module_budget.py, tests/test_privacy*.py and tests/test_spec*.py pass with it (44 passed); ruff check and format clean; `tools/privacy.py` clean on the four files).

## Acceptance
- [x] tests/test_fault_take.py's new `test_a_full_box_takes_one_fault_spec_and_no_other_spec` passes. On
  tests/test_loop.py's `_Box` with `[limits] slots = 1` and the order `001-a-first-feature`, `002-a-second-feature`,
  `003-fault-building-the-sandbox-left-files`, `004-fault-gated-no-runner`, all ready, three calls of `take._take` in
  this process: the first takes 001 alone; the second, the box full, takes 003 (its line reads `<box> building`) and
  leaves 002 ready; the third, full and holding 003, takes nothing, 002 and 004 still ready. It fails at the base.
- [x] tests/test_loop.py, tests/test_tree_take_refusals.py and tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the order file's lines and spec names on origin/main, this box's features and `[limits] slots`.

## Files
- rudnik/take.py
- tests/test_fault_take.py
- tests/grants/321-a-full-box-still-takes-one-fault-spec.txt

## Depends on
-

## Out of scope
- Cutting fault specs: spec 320 (this spec reads only the name shape, so it needs no code of 320's and lands on its own).
- Taking a fault spec before other ready specs when a slot is free, a box over its slots taking one, and a box paused or
  held taking one.

## Exactly
```diff
diff --git i/rudnik/take.py w/rudnik/take.py
index c16b97e1..6409fb56 100644
--- i/rudnik/take.py
+++ w/rudnik/take.py
@@ -1,6 +1,7 @@
 """Taking a ready spec while a slot is free (spec 026), out of loop.py (spec 127); box is loop.BOX as the tick reads it."""
 
 import functools
+import re
 import subprocess
 import sys
 import time
@@ -14,6 +15,7 @@ DEFAULT_SLOTS = 1
 PAUSE = "pause"  # <state>/pause: until when this box takes nothing new (spec 259)
 PAUSE_MAX = 7 * 24 * 60  # the longest pause in minutes, a week (spec 259)
 Reader = Callable[[str], str | None]
+FAULT = re.compile(r"\d+-fault-")  # a fault spec of the kit (spec 320)
 
 
 def free_slots(name: str) -> int:
@@ -31,15 +33,18 @@ def two_families() -> bool:
 
 
 def _take(name: str, current: order.Order, box: str) -> None:
-    """While a slot is free and a builder could start, take the first ready spec that waits for nothing."""
+    """While a slot is free and a builder could start, take the first ready spec that waits for nothing; a full box
+    holding no fault spec takes one fault spec (spec 321)."""
     free = free_slots(name)
-    if free <= 0 or not two_families():
+    full = free == 0
+    fixing = any(FAULT.match(f.spec) for f in feature.features(name))
+    if free < 0 or (full and fixing) or not two_families():
         return
     repo = project.main(name)
     passed: set[str] = set()
-    for _ in range(free):
+    for _ in range(max(free, 1)):
         read = functools.cache(functools.partial(project.show, name))
-        found = _first_ready(name, current, read, passed)
+        found = _first_ready(name, current, read, passed, full)
         if found is None:
             return
         _take_one(name, *found, box)
@@ -51,12 +56,15 @@ class _Pass(Exception):
 
 
 def _first_ready(
-    name: str, lines: order.Order, read: Reader, passed: set[str]
+    name: str, lines: order.Order, read: Reader, passed: set[str], full: bool = False
 ) -> tuple[str, str] | None:
-    """The first ready spec free to take on lines that no plug-in holds, with the commit its branch starts at;
-    a spec passed over joins passed and is not asked about again this tick."""
+    """The first ready spec free to take on lines that no plug-in holds, a fault spec alone when full, with the commit
+    its branch starts at; a spec passed over joins passed and is not asked about again this tick."""
     for each, w in lines.specs().items():
-        if w[:2] not in order.READY or each in passed or not _free(each, lines, read):
+        fits = not full or FAULT.match(each) is not None
+        if w[:2] not in order.READY or each in passed or not fits:
+            continue
+        if not _free(each, lines, read):
             continue
         try:
             if held(name, each) is None:
diff --git i/tests/grants/321-a-full-box-still-takes-one-fault-spec.txt w/tests/grants/321-a-full-box-still-takes-one-fault-spec.txt
new file mode 100644
index 00000000..c041f9b9
--- /dev/null
+++ w/tests/grants/321-a-full-box-still-takes-one-fault-spec.txt
@@ -0,0 +1 @@
+rudnik +8 a full box still takes one fault spec
diff --git i/tests/test_fault_take.py w/tests/test_fault_take.py
new file mode 100644
index 00000000..6e8409f2
--- /dev/null
+++ w/tests/test_fault_take.py
@@ -0,0 +1,54 @@
+"""A full box still takes one fault spec (spec 321).
+
+The box is tests/test_loop.py's `_Box` with one slot; each take is the loop's own, `take._take`, in this process."""
+
+import sys
+import tomllib
+from pathlib import Path
+
+import pytest
+
+HERE = Path(__file__).resolve().parent
+if str(HERE) not in sys.path:
+    sys.path.insert(0, str(HERE))
+
+from test_loop import BOX, JUSTFILE, _Box  # pyright: ignore[reportImplicitRelativeImport, reportPrivateUsage]
+
+from rudnik import conf, order, project, take
+
+FIRST, SECOND = "001-a-first-feature", "002-a-second-feature"
+FAULT, AGAIN = "003-fault-building-the-sandbox-left-files", "004-fault-gated-no-runner"
+SPECS = (FIRST, SECOND, FAULT, AGAIN)
+
+
+def test_a_full_box_takes_one_fault_spec_and_no_other_spec(
+    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
+) -> None:
+    files = {
+        "justfile": JUSTFILE,
+        ".rudnik.toml": 'check = "true"\n',
+        order.ORDER: "next 5\n" + "".join(f"{s} ready\n" for s in SPECS),
+        **{f"specs/{s}.md": f"# {s}\n\n## Files\n- {s[:3]}.txt\n" for s in SPECS},
+    }
+    box = _Box(tmp_path, files, capsys, monkeypatch)
+    mine = tomllib.loads(conf.mine_path().read_text(encoding="utf-8"))
+    mine["limits"] = {"slots": 1}
+    conf.write_atomic(conf.mine_path(), conf.dump(mine))
+
+    def tick() -> None:
+        take._take(box.name, order.read(project.main(box.name)), BOX)  # pyright: ignore[reportPrivateUsage]
+
+    # The one slot is free: the first ready spec is taken, as before.
+    tick()
+    assert box.held() == [FIRST], box.held()
+
+    # The box is full: it passes over the second feature and takes the first fault spec.
+    tick()
+    assert box.held() == [FIRST, FAULT], box.held()
+    assert (box.line(FAULT) or [])[:2] == [BOX, "building"], box.line(FAULT)
+    assert box.line(SECOND) == ["ready"], box.line(SECOND)
+
+    # Full and holding a fault spec: it takes nothing more, neither the next fault spec nor the second feature.
+    tick()
+    assert box.held() == [FIRST, FAULT], box.held()
+    assert box.line(AGAIN) == ["ready"] and box.line(SECOND) == ["ready"]
```
