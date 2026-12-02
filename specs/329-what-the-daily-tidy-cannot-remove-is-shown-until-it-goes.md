# 329 — what the daily tidy cannot remove is shown until it goes

## What
The daily tidy (`rudnik/ticks/tidy.py`, specs 192, 317, 328) leaves a temporary tree it cannot remove as it is and says
nothing: a home a container's mapped user filled, a scratch folder in a folder that is not writable. The tree is there
again the next day and every day after, and nobody is told. Fault specs (the kit writing a spec for a fault it meets)
do not exist yet, so this spec reports such leftovers the way the kit reports a stop: a line on the loop's journal
(`take.say`, as `_images` reports a failed `rmi`) and a line in `rudnik status`.

Spec 328's finding stays as it is on main: `_kits` and `_idle` (no tree of a feature whose step child runs or whose
status cannot be read, no feature's or plan's tree when `ps` gives no listing), and only an entry whose own lstat is a
folder is removed (a file of `update/` named as a release stays).

After this spec, `_temps(name, now, was)` returns the found folders it could not remove (an `OSError` other than
`FileNotFoundError` from `gate._remove`), and removes a found folder the last tidy could not remove (its path a key of
`was`) whatever its age (a failed removal that emptied it made it young). `tick` reads `was = left(name)` and writes
into its stamp `{"at": <moment>, "left": {<path>: <since>}}`: each path `_temps` returned, and each path of `was` that
is still there (`os.path.lexists`) though this tidy did not try it (its feature's child runs, its status is unread, `ps`
gave no listing), so a deferred leftover keeps its line. `since` is the moment of the first tidy that could not remove
that path (kept from `was`) or this tidy's moment. It says each on stderr as
`rudnik: <project>: tidy: cannot remove <path>, left since <since>`. A tree that is gone leaves the stamp's `left`. The
new public `tidy.left(name)` reads `<state>/<name>/tidy`'s `left` (`{}` for a missing or unreadable stamp, a stamp that
is no JSON object, or a `left` that is none; an entry whose since is no string is dropped).

`rudnik status` (`rudnik/verbs/status.py` `main`), after its paused line, prints for each `<state>/*/tidy` stamp in name
order and each entry of its `left`:
`tidy: cannot remove <path> since <since>; remove it by hand, with podman unshare rm -rf when a container's user owns what is in it`
(the new constant `BY_HAND`). Status still reads files only.

The change adds 28 lines under rudnik/, granted by
`tests/grants/329-what-the-daily-tidy-cannot-remove-is-shown-until-it-goes.txt`.

The change is exactly the diff below (tried on rudnik-core 6b619170, spec 328 landed; `git apply --check` clean;
tests/test_tidy_left.py fails at the base and passes with the change; tests/test_tidy_temps.py, tests/test_tidy_links.py,
tests/test_status.py, tests/test_loop.py and tests/test_module_budget.py pass; ruff check and format clean;
`tools/privacy.py` clean on the four files).

## Acceptance
- [x] tests/test_tidy_left.py's new `test_what_the_daily_tidy_cannot_remove_is_said_and_shown_until_it_goes` passes. A
  feature `one` with a `work/status.json` and no step child has a `gate-x1` scratch, with a file in it and its mtime two
  days back, in its feature folder made read-only. After `tidy.tick("demo")` the scratch is still there,
  `tidy.left("demo")` names it with a since, stderr holds `tidy: cannot remove <path>, left since <since>`, and
  `rudnik status` (`cli.main(["status"])`, exit 0) prints `tidy: cannot remove <path> since <since>; <BY_HAND>`. With
  the stamp set a day and more back, the next tick still names it with the same since. With the folder writable again
  and the stamp a day back, the next tick removes it, `tidy.left("demo")` is `{}`, and neither the tick's stderr nor
  status holds `tidy:`. It fails at the base.
- [x] tests/test_tidy_temps.py, tests/test_tidy_links.py, tests/test_status.py, tests/test_loop.py and
  tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: a feature's `gate-x1` scratch at the path gate.py `_judge` uses, its feature found by `feature.features`
  (a `work/status.json` with no child), under `conf.state_dir()` from tests/test_steps.py's `_home`.

## Files
- rudnik/ticks/tidy.py
- rudnik/verbs/status.py
- tests/test_tidy_left.py
- tests/grants/329-what-the-daily-tidy-cannot-remove-is-shown-until-it-goes.txt

## Depends on
- 328-the-daily-tidy-takes-the-kits-temporary-trees-a-day-untouched

## Out of scope
- A fault spec for a leftover (the fault-spec machinery is its own spec); an alert to the phone (alerts sound on ledger
  stops and on board cards, and a tidy leftover is neither); a doctor MISS (a MISS rejects every release the update
  plug-in proves and stops `./install.sh --join`, so a leftover must not be one).
- A remover that keeps failing while the tidy cleans up after it each day (a kind of tree removed day after day): the
  tidy removes it and says nothing; counting such days is for the fault-spec work.
- Logs, ledger rows, images and mount links the tidy cannot remove; the night plug-in's and the analysers plug-in's
  trees (spec 328's split-off spec).

## Exactly
```diff
diff --git i/rudnik/ticks/tidy.py w/rudnik/ticks/tidy.py
index 8229ff8..7e9260c 100644
--- i/rudnik/ticks/tidy.py
+++ w/rudnik/ticks/tidy.py
@@ -32,7 +32,7 @@ LEFT = ("gate-*", "review-*", "homes/review-*", "homes/stuck-*")
 
 def tick(name: str) -> None:
     """Once a day, old logs, ledger rows, unrecorded images, dead mount links and stale temporary trees go (specs 192,
-    317, 328); then stamp."""
+    317, 328); then stamp, naming what could not go (spec 329)."""
     state, now = conf.state_dir() / name, time.time()
     stamp, ledger = state / "tidy", state / feature.LEDGER
     if now - _at(stamp.read_bytes() if stamp.is_file() else b"", 0) < DAY:
@@ -51,9 +51,24 @@ def tick(name: str) -> None:
             os.replace(handle.name, ledger)
     _images(name)
     _links(now)
-    _temps(name, now)
-    moment = time.strftime(stops.ISO_Z, time.gmtime(now))
-    _ = stamp.write_text(json.dumps({"at": moment}), encoding="utf-8")
+    moment, was = time.strftime(stops.ISO_Z, time.gmtime(now)), left(name)
+    stuck = {str(p): was.get(str(p), moment) for p in _temps(name, now, was)}
+    # One named before and not tried today (its child runs, no listing) stays named while it is there.
+    stuck |= {p: s for p, s in was.items() if os.path.lexists(p)}
+    for path, since in stuck.items():
+        take.say(name, f"tidy: cannot remove {path}, left since {since}")
+    _ = stamp.write_text(json.dumps({"at": moment, "left": stuck}), encoding="utf-8")
+
+
+def left(name: str) -> dict[str, str]:
+    """Spec 329: what the last tidy of name could not remove, each with the moment a tidy first could not."""
+    try:
+        row = json.loads((conf.state_dir() / name / "tidy").read_bytes())
+    except (OSError, ValueError, RecursionError):
+        return {}
+    found = row.get("left") if conf.is_table(row) else None
+    pairs = found.items() if conf.is_table(found) else []
+    return {str(k): v for k, v in pairs if isinstance(v, str)}
 
 
 def _at(line: bytes, otherwise: float) -> float:
@@ -95,18 +110,26 @@ def _links(now: float) -> None:
                     link.unlink()
 
 
-def _temps(name: str, now: float) -> None:
+def _temps(name: str, now: float, was: dict[str, str]) -> list[Path]:
     """Spec 328: a temporary folder of the kit's a day untouched goes, none a running child may use; one that cannot be
-    removed stays."""
+    removed stays and is returned, and is tried again the next day whatever its age (spec 329)."""
     found = _kits(conf.state_dir() / "update")
     # No listing: no child is told from an ended one, so no feature's or plan's tree goes.
     with suppress(children.Cannot):
         found += _idle(name, children.ps_listing())
+    stuck: list[Path] = []
     for path in found:
-        # Gone in between, or files a container's mapped user owns: it stays.
-        with suppress(OSError):
-            if stat.S_ISDIR((at := path.lstat()).st_mode) and now - at.st_mtime > DAY:
+        try:
+            at = path.lstat()
+            if stat.S_ISDIR(at.st_mode) and (
+                str(path) in was or now - at.st_mtime > DAY
+            ):
                 gate._remove(path)  # pyright: ignore[reportPrivateUsage]
+        except FileNotFoundError:  # gone in between
+            continue
+        except OSError:  # files a container's mapped user owns: it stays, named
+            stuck.append(path)
+    return stuck
 
 
 def _idle(name: str, listing: children.Listing) -> list[Path]:
diff --git i/rudnik/verbs/status.py w/rudnik/verbs/status.py
index 7475680..1494903 100644
--- i/rudnik/verbs/status.py
+++ w/rudnik/verbs/status.py
@@ -20,12 +20,14 @@ from rudnik import (
     spec,
     take,
 )
+from rudnik.ticks import tidy
 from rudnik.verbs.seats import login_ends
 
 SHOWN = 3  # ready specs and landed specs shown, each
 DAY_SECONDS = 24 * 60 * 60
 STEP_ROLES = {"building": "build", "gated": "review"}
 COUNTED = ("landed", "building", "ready", "stopped")
+BY_HAND = "remove it by hand, with podman unshare rm -rf when a container's user owns what is in it"
 # Spec 230: a project whose add did not finish has a clone but no order on main; the url may hold a password.
 UNSET = "not set up: origin/main has no specs/ORDER.md; rudnik add <its git url> --yes pushes it, or says what main needs first"
 
@@ -80,6 +82,9 @@ def main(args: list[str]) -> int:
         print(
             f"paused: this box takes nothing new until {_when(until, False)}; rudnik pause --off"
         )
+    for stamp in sorted(conf.state_dir().glob("*/tidy")):  # spec 329
+        for path, since in tidy.left(stamp.parent.name).items():
+            print(f"tidy: cannot remove {path} since {since}; {BY_HAND}")
     orders = {
         name: order.read(project.main(name)).specs()
         for name in every
diff --git i/tests/grants/329-what-the-daily-tidy-cannot-remove-is-shown-until-it-goes.txt w/tests/grants/329-what-the-daily-tidy-cannot-remove-is-shown-until-it-goes.txt
new file mode 100644
index 0000000..14ff12e
--- /dev/null
+++ w/tests/grants/329-what-the-daily-tidy-cannot-remove-is-shown-until-it-goes.txt
@@ -0,0 +1 @@
+rudnik +28 what the daily tidy cannot remove is said and shown by rudnik status
diff --git i/tests/test_tidy_left.py w/tests/test_tidy_left.py
new file mode 100644
index 0000000..7c6dcc3
--- /dev/null
+++ w/tests/test_tidy_left.py
@@ -0,0 +1,74 @@
+"""What the daily tidy cannot remove is said each day and shown by `rudnik status` until it goes (spec 329).
+
+The kit's home is tests/test_steps.py's `_home`; the tidy is the loop's `tidy.tick` and the status the `rudnik status`
+verb. A gate's scratch folder whose feature folder the test makes read-only is one the tidy cannot remove."""
+
+import json
+import os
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
+from test_steps import _home  # pyright: ignore[reportImplicitRelativeImport]
+
+from rudnik import cli, conf, feature, stops
+from rudnik.ticks import tidy
+from rudnik.verbs import status
+
+
+def _day_on(stamp: Path) -> None:
+    """The tidy's stamp as a day and more ago, what it names left as it is."""
+    row = json.loads(stamp.read_text(encoding="utf-8"))
+    row["at"] = time.strftime(stops.ISO_Z, time.gmtime(time.time() - tidy.DAY - 60))
+    _ = stamp.write_text(json.dumps(row), encoding="utf-8")
+
+
+def test_what_the_daily_tidy_cannot_remove_is_said_and_shown_until_it_goes(
+    tmp_path: Path,
+    monkeypatch: pytest.MonkeyPatch,
+    capsys: pytest.CaptureFixture[str],
+) -> None:
+    _ = _home(tmp_path, monkeypatch)
+    f = feature.Feature("demo", "one")
+    f.work.mkdir(parents=True)  # a feature with no step child
+    conf.write_atomic(f.work / feature.STATUS, json.dumps({"step": "building"}))
+    scratch = f.folder / "gate-x1"
+    (scratch / "tree").mkdir(parents=True)
+    _ = (scratch / "tree" / "file").write_text("x", encoding="utf-8")
+    two_days = time.time() - 2 * tidy.DAY
+    os.utime(scratch, (two_days, two_days))
+    f.folder.chmod(0o500)
+    stamp = conf.state_dir() / "demo" / "tidy"
+
+    tidy.tick("demo")
+
+    since = tidy.left("demo").get(str(scratch))
+    assert since is not None and scratch.exists(), tidy.left("demo")
+    said = capsys.readouterr().err
+    assert f"tidy: cannot remove {scratch}, left since {since}" in said, said
+    assert cli.main(["status"]) == 0
+    shown = capsys.readouterr().out
+    assert f"tidy: cannot remove {scratch} since {since}; {status.BY_HAND}" in shown, (
+        shown
+    )
+
+    # The next day it is tried again, though its emptying made it young, and is still named since the first day.
+    _day_on(stamp)
+    tidy.tick("demo")
+    assert tidy.left("demo") == {str(scratch): since}, tidy.left("demo")
+    _ = capsys.readouterr()
+
+    # Once it can go, it goes, and neither the tidy nor the status names it any more.
+    f.folder.chmod(0o700)
+    _day_on(stamp)
+    tidy.tick("demo")
+    assert not scratch.exists() and tidy.left("demo") == {}, tidy.left("demo")
+    assert "tidy:" not in capsys.readouterr().err
+    assert cli.main(["status"]) == 0
+    assert "tidy:" not in capsys.readouterr().out
```
