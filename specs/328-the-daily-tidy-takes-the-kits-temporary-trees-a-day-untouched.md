# 328 — the daily tidy takes the kit's temporary trees a day untouched

## What
A run the loop's process does not finish (a kill, a reboot, a crash) leaves its temporary trees behind, and nothing ever
takes them: gate.py `_judge`'s `gate-*` scratch and review.py's `review-*` scratch clone in a feature's folder, a review
call's throwaway home and a home creds.py `_set_aside` renamed `stuck-*`, plan.py `_ask`'s scratch under
`<state>/<project>/plan/`, and every release tree the update plug-in made under `<state>/update/v<release>/` long after
the box left that release.

After this spec, the daily tidy (`rudnik/ticks/tidy.py` `tick`, spec 192) calls the new `_temps(name, now)` after
`_links(now)` (spec 317) and before its stamp. `_temps` removes, with gate.py's `_remove` (which first makes writable a
folder the check left read-only, and follows no link), each found entry whose own lstat is a folder (not a link, not a
file) with an mtime more than `DAY` old. What it finds:
- the new `_kits(<state>/update)`: each `v<major>.<minor>.<patch>` entry below the running kit's version
  (`rudnik.verbs.version.declared_version()`), except the release `log.jsonl`'s last `switched` entry came `from` (the
  one `rudnik update --back` puts back). The running release's tree, a tree above it, and every file of `update/` (one
  named as a release too) stay; a running version that is no release reads no tree as old. A `log.jsonl` that is there
  but cannot be read (an `OSError`) gives no tree: the release to put back is not known. No process runs from these
  trees (a switch installs the release into the kit's venv), and the update plug-in writes them in the loop's own tick.
  The git worktree entry of a removed tree is pruned by the update plug-in's next `git worktree prune`.
- the new `_idle(name, listing)`, with `children.ps_listing()`: for each feature of the project
  (`feature.features(name)`) whose step child does not run (`children._live(f, f.status.get("child"), listing)` is
  None), the new `LEFT` globs in its folder: `gate-*`, `review-*`, `homes/review-*`, `homes/stuck-*`. A feature whose
  status cannot be read (gone in between, not JSON, not an object) counts as running. And `<state>/<project>/plan/*`
  only when no feature's step child of the project runs and no process `ps` lists, not a zombie, has a command line
  ending ` plan <project>` (the cut `ticks/plan.py` starts, or one run by hand): both a step (its build's mend) and a
  cut ask the plan role there. When `ps` gives no listing (`children.Cannot`), no feature's or plan's tree is taken.

So a gate, review or plan ask that runs past a day, however long `limits.gate.minutes` is, keeps its tree: its tree is
taken only once the step child or cut that may use it is gone, and a step or cut started after the listing makes a new
tree, which is younger than a day. A builder's kept home `build-<seat>`, a feature's own `repo`, `tree`, `work`, `homes`
and `deps` are not matched. An entry gone in between, or one that cannot be removed (an `OSError`: files a container's
mapped user owns), stays as it is; the tick goes on. The tick's docstring names spec 328.

Temporary folders made by `tempfile.TemporaryDirectory()` with no prefix of the kit's (land.py, order.py, image.py,
demo.py, the lock plug-in's freeze) have names no other program's differ from, and are not touched. The night
plug-in's `revert-*` clone and the analysers plug-in's `.rudnik-*` and `rudnik-analysers-*` trees, whose makers this
spec does not tell running from ended, are the split-off spec's.

The change adds 81 lines under rudnik/, granted by
`tests/grants/328-the-daily-tidy-takes-the-kits-temporary-trees-a-day-untouched.txt`.

The change is exactly the diff below (tried on rudnik-core 0fd966d0, spec 317 landed; tests/test_tidy_temps.py fails at
the base and passes with the change; tests/test_tidy_links.py, tests/test_loop.py and tests/test_module_budget.py pass;
ruff check and format clean; `tools/privacy.py` clean on the three files).

## Acceptance
- [x] tests/test_tidy_temps.py's new `test_the_daily_tidy_takes_the_kits_temporary_trees_a_day_untouched` passes. With
  the running version 0.3.0 and `<state>/update/log.jsonl` holding a switch from 0.2.0 to v0.3.0, it makes features
  `one` (no child) and `two` (its child this test's own process, by its pid and `ps` start time); each tree with a file
  in a `tree` folder and its mtime two days back: in `one` `gate-x1` (its `tree` read-only), `review-x2`, the homes
  `review-seat-…`, `stuck-build-seat-…` and `build-seat`, and `work`; in `two` `gate-x3`; `plan/tmpx4`;
  `update/v0.1.0`, `v0.2.0`, `v0.3.0`, `v0.4.0` and a file `update/v0.0.9`; and made today `one`'s `gate-x7` and
  `plan/tmpx8`. After `tidy.tick("demo")` exactly `build-seat`, `work`, `v0.2.0`, `v0.3.0`, `v0.4.0`, the file
  `v0.0.9`, `two`'s `gate-x3`, `plan/tmpx4`, `gate-x7` and `plan/tmpx8` are left; with `two`'s child gone and the
  stamp removed, a second tick takes `gate-x3` and `plan/tmpx4` too. It fails at the base.
- [x] tests/test_tidy_links.py, tests/test_loop.py and tests/test_module_budget.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: folders made at the paths the kit's parts use, under `conf.state_dir()` from tests/test_steps.py's `_home`,
  `version.declared_version` set to 0.3.0, and the real `ps` listing.

## Files
- rudnik/ticks/tidy.py
- tests/test_tidy_temps.py
- tests/grants/328-the-daily-tidy-takes-the-kits-temporary-trees-a-day-untouched.txt

## Depends on
- 317-the-daily-tidy-takes-the-mount-links-whose-folders-are-gone

## Out of scope
- Reporting what the tidy cannot remove, or finds again day after day (spec 329).
- The night plug-in's and the analysers plug-in's temporary trees (the split-off spec).
- A tree the update plug-in proved above the running release and then rejected; temporary folders with no name of the
  kit's; the tidy's own ledger rewrite left by a kill.
- A stale tree whose own mtime moved within the day (its folder's entries changed) waits for a later day.

## Exactly
```diff
diff --git i/rudnik/ticks/tidy.py w/rudnik/ticks/tidy.py
index 2df9f29..8229ff8 100644
--- i/rudnik/ticks/tidy.py
+++ w/rudnik/ticks/tidy.py
@@ -2,18 +2,37 @@ import calendar
 import json
 import os
 import re
+import stat
 import tempfile
 import time
 from contextlib import suppress
+from pathlib import Path
 
-from rudnik import cli, conf, feature, mounts, sandbox, stops, sweep, take
+from rudnik import (
+    children,
+    cli,
+    conf,
+    feature,
+    gate,
+    mounts,
+    sandbox,
+    stops,
+    sweep,
+    take,
+)
+from rudnik.verbs import version
 
 DAY, LOG_DAYS, LEDGER_DAYS, LOG_MAX_BYTES = 86400, 14, 90, 50 * 1024 * 1024
 OURS = re.compile(r"(?:localhost/)?(rudnik:[0-9a-f]+)", re.ASCII)
+RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)", re.ASCII)
+# What a killed step leaves in its feature's folder (spec 328): gate.py's and review.py's scratch clones, a review call's
+# throwaway home and a home creds.py set aside.
+LEFT = ("gate-*", "review-*", "homes/review-*", "homes/stuck-*")
 
 
 def tick(name: str) -> None:
-    """Once a day, old logs, ledger rows, unrecorded images and dead mount links go (specs 192, 317); then stamp."""
+    """Once a day, old logs, ledger rows, unrecorded images, dead mount links and stale temporary trees go (specs 192,
+    317, 328); then stamp."""
     state, now = conf.state_dir() / name, time.time()
     stamp, ledger = state / "tidy", state / feature.LEDGER
     if now - _at(stamp.read_bytes() if stamp.is_file() else b"", 0) < DAY:
@@ -32,6 +51,7 @@ def tick(name: str) -> None:
             os.replace(handle.name, ledger)
     _images(name)
     _links(now)
+    _temps(name, now)
     moment = time.strftime(stops.ISO_Z, time.gmtime(now))
     _ = stamp.write_text(json.dumps({"at": moment}), encoding="utf-8")
 
@@ -73,3 +93,64 @@ def _links(now: float) -> None:
             with suppress(FileNotFoundError):  # gone in between
                 if not link.exists() and now - link.lstat().st_mtime > DAY:
                     link.unlink()
+
+
+def _temps(name: str, now: float) -> None:
+    """Spec 328: a temporary folder of the kit's a day untouched goes, none a running child may use; one that cannot be
+    removed stays."""
+    found = _kits(conf.state_dir() / "update")
+    # No listing: no child is told from an ended one, so no feature's or plan's tree goes.
+    with suppress(children.Cannot):
+        found += _idle(name, children.ps_listing())
+    for path in found:
+        # Gone in between, or files a container's mapped user owns: it stays.
+        with suppress(OSError):
+            if stat.S_ISDIR((at := path.lstat()).st_mode) and now - at.st_mtime > DAY:
+                gate._remove(path)  # pyright: ignore[reportPrivateUsage]
+
+
+def _idle(name: str, listing: children.Listing) -> list[Path]:
+    """The LEFT trees of each feature of the project whose step child does not run, and plan.py's scratch under
+    <state>/<project>/plan when no step child and no cut of the project runs: either may ask the plan role."""
+    found: list[Path] = []
+    quiet = not any(
+        command.endswith(f" plan {name}") and not state.startswith(children.ZOMBIE)
+        for state, _, command in listing.values()
+    )
+    for f in feature.features(name):
+        try:
+            live = children._live(f, f.status.get("child"), listing) is not None  # pyright: ignore[reportPrivateUsage]
+        except (OSError, ValueError, TypeError):  # gone or unread: it may still run
+            live = True
+        quiet = quiet and not live
+        found += [] if live else [path for glob in LEFT for path in f.folder.glob(glob)]
+    return [*found, *(conf.state_dir() / name / "plan").glob("*")] if quiet else found
+
+
+def _kits(update: Path) -> list[Path]:
+    """The update plug-in's <state>/update/v<release> entries below the running kit's, but the one it last switched
+    from; none while its log cannot be read."""
+    running, previous = RELEASE.fullmatch(f"v{version.declared_version()}"), ""
+    try:
+        lines = (update / "log.jsonl").read_bytes().splitlines()
+    except FileNotFoundError:
+        lines = []
+    except OSError:
+        return []  # unread, the release `rudnik update --back` puts back is not known
+    for line in lines:
+        with suppress(ValueError, RecursionError):
+            if (
+                conf.is_table(row := json.loads(line))
+                and row.get("result") == "switched"
+            ):
+                previous = f"v{row.get('from')}"
+    if running is None:
+        return []
+    top = tuple(map(int, running.groups()))
+    return [
+        path
+        for path in update.glob("v*")
+        if (found := RELEASE.fullmatch(path.name))
+        and tuple(map(int, found.groups())) < top
+        and path.name != previous
+    ]
diff --git i/tests/grants/328-the-daily-tidy-takes-the-kits-temporary-trees-a-day-untouched.txt w/tests/grants/328-the-daily-tidy-takes-the-kits-temporary-trees-a-day-untouched.txt
new file mode 100644
index 0000000..2db7856
--- /dev/null
+++ w/tests/grants/328-the-daily-tidy-takes-the-kits-temporary-trees-a-day-untouched.txt
@@ -0,0 +1 @@
+rudnik +81 the daily tidy takes the kit's temporary trees a day untouched, none a running child may use
diff --git i/tests/test_tidy_temps.py w/tests/test_tidy_temps.py
new file mode 100644
index 0000000..0da442b
--- /dev/null
+++ w/tests/test_tidy_temps.py
@@ -0,0 +1,89 @@
+"""The daily tidy takes the kit's temporary trees a day untouched, none a running child may use (spec 328).
+
+The kit's home is tests/test_steps.py's `_home`. Each tree is made where the part that makes it puts it; a feature's
+step child that runs is this test's own process, by `ps`; the tidy is the loop's `tidy.tick`."""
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
+from rudnik import children, conf, feature
+from rudnik.ticks import tidy
+from rudnik.verbs import version
+
+
+def test_the_daily_tidy_takes_the_kits_temporary_trees_a_day_untouched(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    _ = _home(tmp_path, monkeypatch)
+    monkeypatch.setattr(version, "declared_version", lambda: "0.3.0")
+    state, one, two = (
+        conf.state_dir(),
+        feature.Feature("demo", "one"),
+        feature.Feature("demo", "two"),
+    )
+    started = children.ps_listing()[os.getpid()][1]
+    for f, child in (
+        (one, {}),
+        (two, {"child": {"pid": os.getpid(), "lstart": started}}),
+    ):
+        f.work.mkdir(parents=True)
+        status = {"step": "building", **child}
+        conf.write_atomic(f.work / feature.STATUS, json.dumps(status))
+    update = state / "update"
+    update.mkdir(parents=True)
+    switched = {"from": "0.2.0", "to": "v0.3.0", "result": "switched"}
+    _ = (update / "log.jsonl").write_text(json.dumps(switched) + "\n", encoding="utf-8")
+    old = {
+        "gate": one.folder / "gate-x1",
+        "review": one.folder / "review-x2",
+        "review home": one.homes / "review-seat-0a1b2c3d",
+        "stuck home": one.homes / "stuck-build-seat-0a1b2c3d",
+        "v0.1.0": update / "v0.1.0",
+        "builder's home": one.homes / "build-seat",
+        "work": one.work,
+        "running gate": two.folder / "gate-x3",
+        "plan": state / "demo" / "plan" / "tmpx4",
+        "v0.2.0": update / "v0.2.0",
+        "v0.3.0": update / "v0.3.0",
+        "v0.4.0": update / "v0.4.0",
+    }
+    fresh = {
+        "fresh gate": one.folder / "gate-x7",
+        "fresh plan": state / "demo" / "plan" / "tmpx8",
+    }
+    for folder in [*old.values(), *fresh.values()]:
+        (folder / "tree").mkdir(parents=True, exist_ok=True)
+        _ = (folder / "tree" / "file").write_text("x", encoding="utf-8")
+    (old["gate"] / "tree").chmod(0o500)  # a folder the check made read-only
+    old["file v0.0.9"] = update / "v0.0.9"  # a file of update/, named as a release
+    _ = old["file v0.0.9"].write_text("x", encoding="utf-8")
+    two_days = time.time() - 2 * tidy.DAY
+    for folder in old.values():
+        os.utime(folder, (two_days, two_days))
+
+    tidy.tick("demo")
+
+    # Every kind of temporary tree two days old goes; the builder's kept home, the feature's own folders, the running
+    # release's tree, the one it switched from, one above it and a file stay, as does any tree made today. A feature
+    # whose step child runs keeps its trees, and the project's plan scratch stays while any of its step children runs.
+    left = {what for what, folder in {**old, **fresh}.items() if folder.exists()}
+    kept = {"builder's home", "work", "v0.2.0", "v0.3.0", "v0.4.0", "file v0.0.9"}
+    assert left == kept | {"running gate", "plan", "fresh gate", "fresh plan"}, left
+
+    # Once that child has ended, the next day's tidy takes its feature's old trees and the plan's.
+    conf.write_atomic(two.work / feature.STATUS, json.dumps({"step": "building"}))
+    (state / "demo" / "tidy").unlink()
+    tidy.tick("demo")
+    left = {what for what, folder in {**old, **fresh}.items() if folder.exists()}
+    assert left == kept | {"fresh gate", "fresh plan"}, left
```
