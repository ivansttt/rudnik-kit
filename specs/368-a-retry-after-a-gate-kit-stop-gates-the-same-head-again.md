# 368 — A retry after a gate's kit stop gates the same head again

## What
`rudnik retry` (and a retry given on another box, `stops.given`) lifts a stop through `stops.lift`, which always sets the
step to `building`. A stop at `gated` whose code says nothing of the branch then costs a build round for nothing: on the
three-VM rehearsal fleet (2 Dec 2026) widget's 002 was stopped at the gate with code `kit` (its check killed twice in a row
by signal 9, a fault forced for the walk); `rudnik retry` sent it to a build round on the unchanged, review-clean head, and
its builder stopped BLOCKED, "nothing left to fix", `.rudnik/in.bundle` already pointing at the head. Zero redo: the head
should go back to the gate.

After this spec `lift` keeps the step at `gated` when the stop was made at `gated` with a code in the new
`stops.REGATE` = (`kit`, `no-review`, `no-verdict`, `waited`, `moved`): a killed check, a judge that failed or gave no verdict,
a wait past its clock, main moving. Any other stop (`by-hand`, `rounds`, `no-commit`, a verdict that asked for changes, a
stop at another step) lifts to `building` as before. The note is still the last ruling, the turns are kept and a child still
goes to `ending`. `gate._killed_twice` compares the last gated record's verdict with `killed`; after a kit stop that verdict
is `kit`, so the re-gate gets one fresh chance before a second pair of kills stops it again.

A lift is idempotent: a lift at `gated` that finds no `stopped` at all leaves the step at `gated`. `stops.given` lifts on
every tick its line still reads `retry` (the order change that sets the line to `building` can fail or race after the lift
was written), so a replayed lift finds the first lift's work, no `stopped` and the step at `gated`; it must not then send
the head to a build round. A malformed `stopped` (a value that is not a table) at `gated` still lifts to `building`.

The order line is unchanged: `resume` sets it to `building`, its one held-but-running state; the status step is the box's own.

rudnik/ grows by 6 lines (stops.py +9 -3); tests/test_module_budget.py passes on main 338f18d4 with no grant.

The change is exactly the diff below (tried on rudnik-core main 338f18d4, where rudnik/stops.py and tests/test_gate.py are
as at b33e5251: tests/test_gate.py's `test_the_gate_judges_the_branch_merged_with_main_as_it_is_now` fails at the base with
`assert ('building', None) == ('gated', None)` and passes with the change; the prior form of this spec's diff, which read a
missing `stopped` as a code outside REGATE, fails its replayed lift; tests/test_gate.py, tests/test_stop*.py,
tests/test_module_budget.py, tests/test_privacy*.py and tests/test_spec*.py pass, 54 tests; ruff check and format clean).
It touches no file spec 367 touches.

## Acceptance
- [x] tests/test_gate.py's `test_the_gate_judges_the_branch_merged_with_main_as_it_is_now`: after the gate's kit stop (two
  kills in a row), `stops.lift` called twice (a replayed retry) leaves the feature at step `gated` with no `stopped`; the
  same stop made `by-hand` lifts to `building` with no `stopped`. It fails at the base.
- [x] tests/test_gate.py, tests/test_stop*.py, tests/test_module_budget.py, tests/test_privacy*.py and
  tests/test_spec*.py pass; `ruff check` and `ruff format --check` are clean.

## Inputs
- what: a feature stopped at the gate with a code that says nothing of its branch, then retried, once or replayed
- from: the feature's status (`step`, `stopped.code`), written by `stops.stop` through loop.STOPPING and loop.FAILURES

## Files
- rudnik/stops.py
- tests/test_gate.py

## Depends on

## Out of scope
- Stops by hand, of rounds or no-commit, or a verdict asking for changes: they lift to `building` as before.
- The turns a lift keeps: a capped `no-review` re-gated stops again at its next failure, as a by-hand retry at building does.
- An order line state for gated: the line's `building` already means held and running.
- A retry given on another box for a feature at `gated` that this box never saw stopped: it stays at `gated`, as a replay does;
  its note is still the last ruling.

## Exactly
Against main 338f18d4.
```diff
diff --git a/rudnik/stops.py b/rudnik/stops.py
index b3e6777..28d7848 100644
--- a/rudnik/stops.py
+++ b/rudnik/stops.py
@@ -19,6 +19,9 @@ FIRST_BACKOFF_SECONDS = 30.0
 LAST_BACKOFF_SECONDS = 600.0
 # A capped turn of these goes to the planner once first, as a builder's BLOCKED does (spec 229), when a seat can plan.
 MENDS = ("rounds", "no-commit")
+# A stop at gated of these says nothing of the branch (a kill, a judge that failed or gave no verdict, a wait past its
+# clock, main moving): a retry gates the same head again rather than asking a build round for a commit (spec 368).
+REGATE = ("kit", "no-review", "no-verdict", "waited", "moved")
 ISO_Z = "%Y-%m-%dT%H:%M:%SZ"
 # strptime takes unpadded fields too; the producers write only this shape.
 ISO_Z_SHAPE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", re.ASCII)
@@ -245,11 +248,14 @@ def rule(status: Status, note: str) -> None:
 
 
 def lift(f: Feature, note: str) -> None:
-    """Lift f's stop in one hold: the note its last ruling, at building with its turns kept, a child to `ending`."""
+    """Lift f's stop in one hold: the note its last ruling, at building with its turns kept (at gated, a REGATE stop or
+    none, as a lift replayed finds, stays there), a child to `ending`."""
     with f.hold() as status:
         rule(status, note)
-        _ = status.pop("stopped", None)
-        status["step"] = "building"
+        stopped = status.pop("stopped", None)
+        code = stopped.get("code") if conf.is_table(stopped) else stopped
+        if status.get("step") != "gated" or code not in (None, *REGATE):
+            status["step"] = "building"
         child = status.pop("child", None)
         if child is not None:
             status["ending"] = child
diff --git a/tests/test_gate.py b/tests/test_gate.py
index abde4e6..3a08d6f 100644
--- a/tests/test_gate.py
+++ b/tests/test_gate.py
@@ -21,7 +21,7 @@ for path in (HERE, ROOT):
 
 import kit
 
-from rudnik import cli, conf, feature, loop, project, sandbox
+from rudnik import cli, conf, feature, loop, project, sandbox, stops
 
 # Imported at the top, so the gate's load records name rudnik/gate.py.
 try:
@@ -297,7 +297,20 @@ def test_the_gate_judges_the_branch_merged_with_main_as_it_is_now(
     assert record["verdict"] == "kit", record
     stopped = settled(line).get("stopped")
     assert conf.is_table(stopped) and stopped.get("code") == "kit", stopped
+    # Spec 368: a retry lifts that stop back to gated, so the unchanged head is gated again with no build round, and a
+    # lift replayed (a retry given on another box, read again) leaves it there; a stop that says something of the
+    # branch, as one by hand, lifts to building as before.
+    stops.lift(f, "")
+    stops.lift(f, "")
+    assert (f.status.get("step"), f.status.get("stopped")) == ("gated", None), f.status
     with f.hold() as status:
+        status["stopped"] = {**stopped, "code": "by-hand"}
+    stops.lift(f, "")
+    assert (f.status.get("step"), f.status.get("stopped")) == ("building", None), (
+        f.status
+    )
+    with f.hold() as status:
+        status["step"] = "gated"
         for key in ("gated", "stopped", "wait"):
             _ = status.pop(key, None)
 
```
