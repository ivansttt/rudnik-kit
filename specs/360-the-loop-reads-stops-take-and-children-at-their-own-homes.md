# 360 — the loop reads stops, take and children at their own homes

## What
Spec 128 moved how a feature waits and stops out of rudnik/loop.py into rudnik/stops.py, and later specs moved taking
into rudnik/take.py and the step children into rudnik/children.py. Each move left loop.py re-exporting what moved:
three `from ... import` blocks (loop.py:13-23, 26-44 and 46-47 on main after 363) hand on `Cannot`, `Listing`, `ZOMBIE`,
`ps_listing`, `end`, `BOX`, `ISO_Z`, `ISO_Z_SHAPE`, `STOPS`, `WAITS`, `wait`, `stop`, `lift`, `end_ending`,
`ONE_FAMILY`, `free_slots` and `two_families` "read as loop.<name> too", and the modules reach into one another's
private names: loop.py imports `children._adopt`, `_gating`, `_live` and `_started` and `stops._end_wait`, `_moment`,
`_stop_finishing`, `_unfinished` and `_wait_over`, and calls `take._take`. basedpyright counts eleven
reportPrivateUsage in loop.py once the ignore comments are taken off (365 in the repository, 81 of them under
rudnik/, plugins/ and tools/). loop.py is at 398 of its 400 lines.

After this spec there is no re-export block: every importer (rudnik/, plugins/, tests/, docs/plugins.md.d/) names the
module a name lives in, and loop.py imports the modules and reads `children.X`, `stops.X` and `take.X`. The names
other modules use lose their underscore: `children.adopt`, `gating`, `live`; `stops.end_wait`, `moment`,
`stop_finishing`, `unfinished`, `wait_over`; `take.take`. `STOPS` and `WAITS` are read from rudnik/ledger.py, where
they are defined. The child list `children._started` stays private to rudnik/children.py: the `Popen` of
`rudnik step <project> <spec>` moves out of loop.py's `_start` into the new `children.spawn`, and the reaping line
loop.py's tick and `children._kill_tree` both held becomes `children.reap`. loop.py goes from 398 to 372 lines.
Measured the same way, reportPrivateUsage falls to 349 (70 under rudnik/, plugins/ and tools/); the one left in
loop.py is `land._found_again`, which is rudnik/land.py's to change. Net lines under rudnik/ and tools/: +131 -134,
-3 (`git diff --stat`: 46 files changed, 248 insertions(+), 243 deletions(-)); no grant.

No behaviour changes. One effect on tests only: `BOX` exists once, in rudnik/stops.py, so a test that sets it with
`monkeypatch.setattr(stops, "BOX", ...)` now changes the box name in stops' own records too, where setting `loop.BOX`
changed only the loop's copy. The kit never assigns `BOX` after import, so a box's runs are unchanged.

The tests that pin the re-export move with it, by intent, not as a weakening. tests/test_module_budget.py:215-216
(`test_the_core_imports_one_way_and_the_ledger_owns_its_codes`) asserts `loop.STOPS is ledger.STOPS is stops.STOPS`
and the same for WAITS: its contract is that rudnik/ledger.py owns the codes and every reader holds that one object.
After this spec `loop.STOPS` is no name at all, so the assertion becomes `stops.STOPS is ledger.STOPS` with the code
read from `ledger.STOPS` (and WAITS likewise), as the diff below writes it; the same holds for
tests/test_land_edges.py:344-345, tests/test_ledger_contract.py:153 and the table tests/test_split_plugins_md.py
pins. The identity the ledger's contract needs is still asserted, for every module that still reads the codes; only
the dropped alias goes.

The suites that hold the behaviour, the test files that name loop, stops, take or children, plus the ones this diff
edits: tests/test_alerts_stop.py, test_analysers, test_beat, test_board_health, test_board_logs, test_board,
test_board_tools, test_conf, test_creds, test_doctor, test_fault_specs, test_fault_take, test_feature_edges,
test_feature, test_gate, test_gpu, test_hand, test_hold, test_image, test_install, test_kit_edges, test_known,
test_land_edges, test_land, test_ledger_contract, test_lock_freeze, test_lock, test_loop_in_process, test_loop,
test_metered, test_module_budget, test_order_bytes, test_order, test_plan_tick, test_plugins, test_privacy_notes,
test_privacy, test_readme, test_readme_report, test_real_recipes, test_red_judge, test_rehearse, test_remove,
test_report, test_route_why_paused, test_sandbox_edges, test_sandbox_sweep_empty, test_sandbox_sweep_unjudged,
test_seats_add, test_service_mac, test_service, test_settings, test_spec, test_split_plugins_md, test_split,
test_status, test_stop_by_hand, test_stops, test_tidy_left, test_tidy_links, test_tidy_plugin_temps, test_tidy_temps,
test_tree, test_tree_take_refusals, test_unfinished_stops, test_update_back, test_update_board,
test_update_byhand_back, test_update_putback, test_update_release, test_update_switch, test_update_trial,
test_update_watch, test_waits, test_workers_parts and test_workers_spread. They give the same results before and
after the diff below, which is tried on rudnik-core 246ea878 with the diffs of 358, 362 and 363 applied.

## Acceptance
- [x] rudnik/loop.py: the three re-export blocks (loop.py:13-23, 26-44, 46-47 on main after 363) are deleted; loop.py imports
  `children`, `stops` and `take` as modules (and `say` from rudnik/take.py) and has no `# noqa: F401` and no
  `reportPrivateUsage` ignore but the one on `land._found_again` (loop.py:176).
- [x] rudnik/children.py: `_adopt` (children.py:29), `_live` (:75) and `_gating` (:99) are renamed `adopt`, `live`,
  `gating`; the new `spawn(f, log)` holds the `Popen` deleted from loop.py's `_start` (loop.py:364-372) and returns
  the pid; the new `reap()` holds the line deleted from loop.py:85 and children.py:142 (`_kill_tree` calls it).
- [x] rudnik/stops.py: `_moment` (stops.py:66), `_wait_over` (:114), `_end_wait` (:121), `_stop_finishing` (:138)
  and `_unfinished` (:297) are renamed `moment`, `wait_over`, `end_wait`, `stop_finishing`, `unfinished`; its
  docstring drops "loop.<name> still reaches each".
- [x] rudnik/take.py: `_take` (take.py:32) is renamed `take`.
- [x] The readers of the deleted re-exports move to the home module in rudnik/ticks/, rudnik/verbs/, plugins/,
  tests/ and docs/plugins.md.d/03-what-happened.md: `loop.BOX` to `stops.BOX`; `loop.Cannot`, `Listing`,
  `ps_listing`, `ZOMBIE`, `end` to `children`; `loop.end_ending`, `stop`, `lift`, `wait`, `ISO_Z`, `ISO_Z_SHAPE` to
  `stops`; `loop.STOPS`, `loop.WAITS`, `stops.STOPS`, `stops.WAITS` to `ledger`; `loop.ONE_FAMILY`, `free_slots`,
  `two_families` to `take`; and their stale `reportPrivateUsage` ignores go.
- [x] tests/test_module_budget.py:215-216 assert `stops.STOPS is ledger.STOPS and "blocked" in ledger.STOPS` and
  `stops.WAITS is ledger.WAITS and "paused" in ledger.WAITS`, and tests/test_land_edges.py:344-345 assert
  `"cannot-land" in ledger.STOPS` and `stops.STOPS is ledger.STOPS`, as the diff below writes them: the ledger still
  owns the codes and stops reads that one object; `loop.STOPS` and `loop.WAITS` are gone with the re-export.
- [x] The suites named in ## What give the same results before and after; `ruff check` and `ruff format --check` are
  clean on the files in ## Files.
- [x] `just check` is green.

## Inputs
- what: the code under rudnik/ as it is; no input changes.

## Files
- docs/plugins.md.d/03-what-happened.md
- plugins/board/rudnik_board/__init__.py
- plugins/board/rudnik_board/tools.py
- plugins/lock/rudnik_lock/__init__.py
- plugins/night/rudnik_night/__init__.py
- plugins/settings/rudnik_settings/__init__.py
- plugins/workers/rudnik_workers/__init__.py
- plugins/workers/rudnik_workers/parts.py
- rudnik/children.py
- rudnik/loop.py
- rudnik/stops.py
- rudnik/take.py
- rudnik/ticks/beat.py
- rudnik/ticks/plan.py
- rudnik/ticks/tidy.py
- rudnik/verbs/hold.py
- rudnik/verbs/reject.py
- rudnik/verbs/report.py
- rudnik/verbs/retry.py
- rudnik/verbs/status.py
- rudnik/verbs/stop.py
- rudnik/verbs/withdraw.py
- tests/real/test_real.py
- tests/test_alerts_stop.py
- tests/test_beat.py
- tests/test_board.py
- tests/test_board_health.py
- tests/test_board_logs.py
- tests/test_board_tools.py
- tests/test_creds.py
- tests/test_fault_specs.py
- tests/test_fault_take.py
- tests/test_hand.py
- tests/test_land_edges.py
- tests/test_ledger_contract.py
- tests/test_module_budget.py
- tests/test_report.py
- tests/test_split_plugins_md.py
- tests/test_status.py
- tests/test_stop_by_hand.py
- tests/test_stops.py
- tests/test_unfinished_stops.py
- tests/test_update_trial.py
- tests/test_waits.py
- tests/test_workers_parts.py
- tests/test_workers_spread.py

## Depends on
- 358-the-limits-are-read-in-one-place
- 363-a-folder-the-sweep-cannot-remove-never-stops-a-tick
- 355-one-git-runner

## Out of scope
- `land._found_again`, read by loop.py: rudnik/land.py is another spec's.
- The tests' own reach into private helpers of other test files and of rudnik modules outside loop, stops, take and
  children (279 of the 349 reportPrivateUsage are in tests/).
- rudnik/sandbox.py and rudnik/mounts.py: spec 361.

## Exactly
```diff
diff --git a/docs/plugins.md.d/03-what-happened.md b/docs/plugins.md.d/03-what-happened.md
index d021ce75..61b89461 100644
--- a/docs/plugins.md.d/03-what-happened.md
+++ b/docs/plugins.md.d/03-what-happened.md
@@ -12,8 +12,8 @@
   | `call` | `role`, `seat`, `model`, `family`, `state` (the call's end state), `seconds` |
   | `gate` | `verdict` (first word of the gate's line, e.g. `green`), `seconds` |
   | `review` | `verdict`, `blocking`, `model`, `family` |
-  | `wait` | `code` (in `loop.WAITS`), `why`, `until` (epoch seconds, or null) |
-  | `stop` | `code` (in `loop.STOPS`), `why`, `round` |
+  | `wait` | `code` (in `ledger.WAITS`), `why`, `until` (epoch seconds, or null) |
+  | `stop` | `code` (in `ledger.STOPS`), `why`, `round` |
   | `landed` | `commit`, `claim`, `rounds`, `authors`, `reviewer`, `waited` |
   | `cut` | `specs`, `question` |
 
diff --git a/plugins/board/rudnik_board/__init__.py b/plugins/board/rudnik_board/__init__.py
index 68dac63f..af5596d7 100644
--- a/plugins/board/rudnik_board/__init__.py
+++ b/plugins/board/rudnik_board/__init__.py
@@ -30,7 +30,7 @@ from pathlib import Path
 from typing import TypeGuard
 from urllib.parse import unquote
 
-from rudnik import cli, conf, feature, loop, order, plan, project, quota, role, take
+from rudnik import cli, conf, feature, order, plan, project, quota, role, stops, take
 from rudnik.ticks.beat import SILENT_AFTER_SECONDS
 from rudnik.verbs import doctor, hold, note, reject, retry, stop, withdraw
 from rudnik.verbs.version import declared_version
@@ -103,7 +103,7 @@ def tick(name: str) -> None:
             return
         conf.write_atomic(stamp, "")
     card: conf.Table = {
-        "box": loop.BOX,
+        "box": stops.BOX,
         "id": made,
         "at": int(now),
         "kit": declared_version(),
@@ -132,7 +132,7 @@ def unset() -> str | None:
 
 def card_name() -> str:
     """This home's card, `<box>-<id>`: the ref name its tick pushes to."""
-    return f"{loop.BOX}-{_made_once(conf.state_dir() / 'board' / ID_FILE, 4)}"
+    return f"{stops.BOX}-{_made_once(conf.state_dir() / 'board' / ID_FILE, 4)}"
 
 
 def _made_once(path: Path, size: int) -> str:
diff --git a/plugins/board/rudnik_board/tools.py b/plugins/board/rudnik_board/tools.py
index 4a6b053c..9c6820d6 100644
--- a/plugins/board/rudnik_board/tools.py
+++ b/plugins/board/rudnik_board/tools.py
@@ -12,7 +12,7 @@ import shutil
 import time
 from contextlib import suppress
 
-from rudnik import conf, detect, loop
+from rudnik import conf, detect, stops
 
 from .account import tables
 
@@ -121,7 +121,7 @@ def level(tool: str, version: str) -> str:
 def unset(entries: list[conf.Table]) -> str | None:
     """Doctor's line (spec 219's hook): each tool this box runs older than another live box of any project's entry and
     the command that levels it; None when this box is level."""
-    top, mine = newest(_boxes(entries), loop.BOX), here()
+    top, mine = newest(_boxes(entries), stops.BOX), here()
     lines = [
         f"{tool} {have} here, {top[tool][0]} on {top[tool][1]}: {level(tool, top[tool][0])}"
         for tool, have in mine.items()
diff --git a/plugins/lock/rudnik_lock/__init__.py b/plugins/lock/rudnik_lock/__init__.py
index 1e3346e6..70c27172 100644
--- a/plugins/lock/rudnik_lock/__init__.py
+++ b/plugins/lock/rudnik_lock/__init__.py
@@ -15,7 +15,7 @@ from collections.abc import Iterator
 from datetime import UTC, datetime
 from pathlib import Path, PurePosixPath
 
-from rudnik import build, cli, conf, creds, gate, loop, order, project, role, spec
+from rudnik import build, cli, conf, creds, gate, order, project, role, spec, stops
 from rudnik.verbs import retry
 
 NOT_LOCKED = "its tests are not locked yet"
@@ -278,7 +278,7 @@ def _claim(name: str, each: str, clone: Path) -> str | None:
     """The claim this box pushed for the spec; None when another box's claim is under an hour old."""
     empty = _run(name, clone, "hash-object", "-w", "-t", "tree", "--stdin", stdin="")
     started = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
-    said = json.dumps({"box": loop.BOX, "started": started})
+    said = json.dumps({"box": stops.BOX, "started": started})
     claim, ref = _run(name, clone, "commit-tree", empty, "-m", said), f"{LOCKING}{each}"
     if _push(name, clone, f"--force-with-lease={ref}:", f"{claim}:{ref}"):
         return claim
diff --git a/plugins/night/rudnik_night/__init__.py b/plugins/night/rudnik_night/__init__.py
index 5d4bc2f3..406c7ca6 100644
--- a/plugins/night/rudnik_night/__init__.py
+++ b/plugins/night/rudnik_night/__init__.py
@@ -11,7 +11,7 @@ import tempfile
 import time
 from pathlib import Path
 
-from rudnik import cli, conf, gate, loop, order, project
+from rudnik import cli, conf, gate, order, project, stops
 
 NIGHT = "refs/rudnik/night/"
 GREEN = NIGHT + "green"
@@ -55,7 +55,11 @@ def tick(name: str) -> None:
     main = _git(name, "rev-parse", "origin/main")
     if not _due(records, day, main, started):
         return
-    record: dict[str, object] = {"box": loop.BOX, "main": main, "started": int(started)}
+    record: dict[str, object] = {
+        "box": stops.BOX,
+        "main": main,
+        "started": int(started),
+    }
     taken = _record_commit(name, record)
     old = records.get(day, ("", {}))[0]
     if not _push(name, [(NIGHT + day, old, taken)]):
diff --git a/plugins/settings/rudnik_settings/__init__.py b/plugins/settings/rudnik_settings/__init__.py
index 0333cda4..9c9d5bd0 100644
--- a/plugins/settings/rudnik_settings/__init__.py
+++ b/plugins/settings/rudnik_settings/__init__.py
@@ -14,7 +14,7 @@ import subprocess
 import time
 from pathlib import Path
 
-from rudnik import conf, loop
+from rudnik import conf, stops
 
 EVERY_SECONDS = 600
 GIT_SECONDS = 120
@@ -122,7 +122,7 @@ def _commit(home: Path) -> str:
             _ = _out(home, "reset", "-q")
             return f"settings: {where} holds a line that looks like a token; nothing committed or pushed"
     if staged:
-        _ = _out(home, *IDENTITY, "commit", "-q", "-m", f"{loop.BOX} {time.strftime('%Y-%m-%d %H:%M', time.gmtime())}")  # fmt: skip
+        _ = _out(home, *IDENTITY, "commit", "-q", "-m", f"{stops.BOX} {time.strftime('%Y-%m-%d %H:%M', time.gmtime())}")  # fmt: skip
     return ""
 
 
diff --git a/plugins/workers/rudnik_workers/__init__.py b/plugins/workers/rudnik_workers/__init__.py
index e6eff0af..2b287bb8 100644
--- a/plugins/workers/rudnik_workers/__init__.py
+++ b/plugins/workers/rudnik_workers/__init__.py
@@ -7,7 +7,7 @@ import time
 from pathlib import Path
 from subprocess import DEVNULL, STDOUT
 
-from rudnik import cli, conf, feature, gate, loop, project
+from rudnik import children, cli, conf, feature, gate, project, stops
 
 from . import seat as seat  # the `seat` verb (spec 106)
 
@@ -17,7 +17,7 @@ NAME = re.compile(r"\w[\w.-]*")
 IDENTITY = ("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost")
 MAIN_LOG = ("log", "-g", "--format=%H", "refs/remotes/origin/main")  # every move of it
 PAUSES_SECONDS = (1, 2, 4, 0)  # after the push and each of its three retries
-NO_PROCESS = (loop.ZOMBIE, "", "")
+NO_PROCESS = (children.ZOMBIE, "", "")
 _children_to_reap: list[subprocess.Popen[bytes]] = []
 
 
@@ -46,7 +46,9 @@ def _said(name: str, ref: str) -> dict[str, object]:
 
 def _post(name: str, ref: str, said: dict[str, object]) -> bool:
     tree = _git(name, "hash-object", "-w", "-t", "tree", "/dev/null")
-    commit = _git(name, "commit-tree", tree, "-m", json.dumps({"box": loop.BOX} | said))
+    commit = _git(
+        name, "commit-tree", tree, "-m", json.dumps({"box": stops.BOX} | said)
+    )
     lease = f"--force-with-lease={ref}:"  # only where the remote has no such ref
     pushed = project.git(name, "push", "-q", "origin", f"{commit}:{ref}", lease)
     return pushed.returncode == 0
@@ -57,11 +59,11 @@ def _idle() -> bool:
     names = project.projects()
     if any("child" in f.status for name in names for f in feature.features(name)):
         return False
-    listing = loop.ps_listing()
+    listing = children.ps_listing()
     for record in conf.state_dir().glob("*/workers/child"):
         pid, _, lstart = record.read_text(encoding="utf-8").partition(" ")
         state, started, _ = listing.get(int(pid) if pid.isdigit() else 0, NO_PROCESS)
-        if not state.startswith(loop.ZOMBIE) and started == lstart:
+        if not state.startswith(children.ZOMBIE) and started == lstart:
             return False
         record.unlink(missing_ok=True)
     return True
@@ -91,7 +93,7 @@ def _take(name: str) -> None:
             argv, stdin=DEVNULL, stdout=log, stderr=STDOUT, start_new_session=True
         )
     _children_to_reap.append(child)
-    started = loop.ps_listing().get(child.pid, NO_PROCESS)[1]
+    started = children.ps_listing().get(child.pid, NO_PROCESS)[1]
     conf.write_atomic(folder / "child", f"{child.pid} {started}")
 
 
diff --git a/plugins/workers/rudnik_workers/parts.py b/plugins/workers/rudnik_workers/parts.py
index 808173f6..a5c6ef4d 100644
--- a/plugins/workers/rudnik_workers/parts.py
+++ b/plugins/workers/rudnik_workers/parts.py
@@ -4,7 +4,7 @@ import json
 import time
 import uuid
 
-from rudnik import loop
+from rudnik import stops
 
 from . import DONE, PART, ROOT, TAKEN, _git, _remote, _said
 
@@ -31,7 +31,7 @@ def post(
     for n, units in enumerate(units_by_part, start=1):
         x = f"{claim}-{n}"
         said = {
-            "asker": loop.BOX,
+            "asker": stops.BOX,
             "units": units,
             "base": base,
             "at": int(time.time()),
diff --git a/rudnik/children.py b/rudnik/children.py
index 9d06724b..3351d0c9 100644
--- a/rudnik/children.py
+++ b/rudnik/children.py
@@ -5,6 +5,7 @@ import os
 import signal
 import subprocess
 import time
+from pathlib import Path
 
 from rudnik import cli, conf, creds, feature, project, sandbox
 from rudnik.feature import Feature
@@ -26,7 +27,7 @@ class Cannot(Exception):
     """`ps` gave no listing, or a child's tree was still there after its kill."""
 
 
-def _adopt(f: Feature, child: object, pid: int, listing: Listing) -> None:
+def adopt(f: Feature, child: object, pid: int, listing: Listing) -> None:
     """Add pid's start time to f's child record, when it has none yet, while f stands unstopped and its child record
     is still the one for pid: a late adoption never brings a child back after a stop."""
     if not conf.is_table(child) or "lstart" in child or pid not in listing:
@@ -72,7 +73,7 @@ def _ps(columns: str) -> str:
     return done.stdout
 
 
-def _live(f: Feature, child: object, listing: Listing) -> int | None:
+def live(f: Feature, child: object, listing: Listing) -> int | None:
     """The pid of f's child while it lives: the recorded pid, listed as no zombie with the recorded start time;
     for a child started with no pid recorded yet, the live process running `step <project> <spec>`; for one with a pid
     and no start time yet, that pid while it runs `step <project> <spec>`: only one runs per spec on a box."""
@@ -96,23 +97,43 @@ def _live(f: Feature, child: object, listing: Listing) -> int | None:
     return pid if named and not state.startswith(ZOMBIE) else None
 
 
-def _gating(listing: Listing) -> bool:
+def gating(listing: Listing) -> bool:
     """Whether any feature of any project on this box has a gated child running."""
     for name in project.projects():
         for f in feature.features(name):
             with contextlib.suppress(FileNotFoundError):
                 status = f.status
-                if status.get("step") == "gated" and _live(
+                if status.get("step") == "gated" and live(
                     f, status.get("child"), listing
                 ):
                     return True
     return False
 
 
+def spawn(f: Feature, log: Path) -> int:
+    """Start `rudnik step <project> <spec>` for f in its own session, its output appended to log; its pid."""
+    with log.open("ab") as out:
+        child = subprocess.Popen(
+            ["rudnik", "step", f.project, f.spec],
+            cwd=f.folder,
+            stdin=subprocess.DEVNULL,
+            stdout=out,
+            stderr=subprocess.STDOUT,
+            start_new_session=True,
+        )
+    _started.append(child)
+    return child.pid
+
+
+def reap() -> None:
+    """Reap every child this process started that has exited."""
+    _started[:] = [child for child in _started if child.poll() is None]
+
+
 def end(f: Feature, child: object) -> None:
     """End f's child of the record child: freeze its tree group by group, kill every group, wait for them; then sweep
     the containers, then the logins its calls left in f's homes."""
-    pid = _live(f, child, ps_listing())
+    pid = live(f, child, ps_listing())
     if pid is not None:
         _kill_tree(pid)
     _ = sandbox.sweep()
@@ -139,7 +160,7 @@ def _kill_tree(pid: int) -> None:
                 f"the tree of child {pid} is still there {END_SECONDS:g} s after KILL"
             )
         time.sleep(END_POLL_SECONDS)
-    _started[:] = [child for child in _started if child.poll() is None]
+    reap()
 
 
 def _rows() -> list[tuple[int, int, int, str]]:
diff --git a/rudnik/loop.py b/rudnik/loop.py
index 7202bd12..79a3fc8e 100644
--- a/rudnik/loop.py
+++ b/rudnik/loop.py
@@ -7,44 +7,21 @@ never signalled.
 
 import importlib
 import pkgutil
-import subprocess
 
-from rudnik import cli, conf, feature, land, order, project, stops, take, ticks
-from rudnik.children import (  # Cannot, Listing, ZOMBIE, ps_listing and end are read as loop.<name> too
-    ZOMBIE,  # noqa: F401
-    Cannot,
-    Listing,
-    _adopt,  # pyright: ignore[reportPrivateUsage]
-    _gating,  # pyright: ignore[reportPrivateUsage]
-    _live,  # pyright: ignore[reportPrivateUsage]
-    _started,  # pyright: ignore[reportPrivateUsage]
-    end,
-    ps_listing,
+from rudnik import (
+    children,
+    cli,
+    conf,
+    feature,
+    land,
+    order,
+    project,
+    stops,
+    take,
+    ticks,
 )
 from rudnik.feature import Feature, Status
-
-# BOX, WAITS, STOPS, ISO_Z, ISO_Z_SHAPE, wait, stop, lift and end_ending are read as loop.<name> too.
-from rudnik.stops import (  # noqa: F401
-    BOX,
-    ISO_Z,
-    ISO_Z_SHAPE,
-    STOPS,
-    WAITS,
-    Seen,
-    _end_wait,  # pyright: ignore[reportPrivateUsage]
-    _moment,  # pyright: ignore[reportPrivateUsage]
-    _stop_finishing,  # pyright: ignore[reportPrivateUsage]
-    _unfinished,  # pyright: ignore[reportPrivateUsage]
-    _wait_over,  # pyright: ignore[reportPrivateUsage]
-    end_ending,
-    given,
-    lift,
-    stop,
-    wait,
-)
-
-# ONE_FAMILY, free_slots and two_families are read as loop.<name> too.
-from rudnik.take import ONE_FAMILY, free_slots, say, two_families  # noqa: F401
+from rudnik.take import say
 
 RESULT = "step.result"
 STEP_LOG = "step.log"
@@ -82,7 +59,7 @@ PIDLESS_STARTS = 2
 
 def tick(project_name: str) -> None:
     """One tick of a project: its features one step each, then the takes, then every module of rudnik.ticks."""
-    _started[:] = [child for child in _started if child.poll() is None]
+    children.reap()
     try:
         _move(project_name)
     finally:
@@ -101,22 +78,22 @@ def _move(name: str) -> None:
             except OSError as err:
                 say(name, f"{folder.name} holds no status and stays: {err}")
     try:
-        listing = ps_listing()
-    except Cannot as err:
+        listing = children.ps_listing()
+    except children.Cannot as err:
         say(name, f"no feature is touched: {err}")
         listing = None
     seen = _seen(name)
-    gating = listing is not None and _gating(listing)
+    gating = listing is not None and children.gating(listing)
     for f in feature.features(name) if listing is not None else []:
         try:
             gating = _one(f, current, listing or {}, seen, gating)
-        except (Cannot, OSError, cli.Refused) as err:
+        except (children.Cannot, OSError, cli.Refused) as err:
             if f.folder.exists():
                 say(name, f"{f.spec}: {err}")
-    take._take(name, current, BOX)  # pyright: ignore[reportPrivateUsage]
+    take.take(name, current, stops.BOX)
 
 
-def _seen(name: str) -> Seen | None:
+def _seen(name: str) -> stops.Seen | None:
     """What the ledger holds, by kind, spec, claim and stop; None when it cannot be read.
 
     Unread, it is not said: a take or a stop record it may owe waits for a tick that reads it, and a tick that owes
@@ -134,8 +111,8 @@ def _seen(name: str) -> Seen | None:
 def _one(
     f: Feature,
     current: order.Order,
-    listing: Listing,
-    seen: Seen | None,
+    listing: children.Listing,
+    seen: stops.Seen | None,
     gating: bool,
 ) -> bool:
     """Move f one step; whether a gated child runs on this box now."""
@@ -149,24 +126,24 @@ def _one(
         f.log("take", claim=claim)
     if "ending" in status:
         # Before a stop is published, and before any start: a child a stop took is ended first.
-        end_ending(f)
+        stops.end_ending(f)
     stopped = status.get("stopped")
-    if given(f, current.specs()[f.spec], stopped):
+    if stops.given(f, current.specs()[f.spec], stopped):
         return gating
     if stopped is not None:
-        _unfinished(f, held, stopped, seen)
-        if held[:2] == (BOX, "stopped"):
+        stops.unfinished(f, held, stopped, seen)
+        if held[:2] == (stops.BOX, "stopped"):
             _landed_after_stop(f, status.get("head"), held[2])
         return gating
-    live = _live(f, status.get("child"), listing)
+    live = children.live(f, status.get("child"), listing)
     if live is not None:
-        _adopt(f, status.get("child"), live, listing)
+        children.adopt(f, status.get("child"), live, listing)
         return gating
     if "child" in status:
         ended = _ended(f, status, gating)
         if ended is not None:
             return ended
-    if not _wait_over(f):
+    if not stops.wait_over(f):
         return gating
     return _start(f, str(f.status.get("step")), gating)
 
@@ -179,14 +156,14 @@ def _landed_after_stop(f: Feature, head: object, claim: str) -> None:
 
     def landed_line(line: order.Order) -> None:
         # Only this box's stopped line under claim, as main holds it now: another box's line or a retry is Lost.
-        if line.held(f.spec) != (BOX, "stopped", claim):
-            raise order.Lost(f"{f.spec} is not stopped on {BOX} under {claim}")
+        if line.held(f.spec) != (stops.BOX, "stopped", claim):
+            raise order.Lost(f"{f.spec} is not stopped on {stops.BOX} under {claim}")
         line.land(f.spec, sha, claim, "stopped")
 
     _ = order.change(
         project.main(f.project),
         landed_line,
-        f"{f.spec} landed {sha}, found on main after its stop on {BOX}",
+        f"{f.spec} landed {sha}, found on main after its stop on {stops.BOX}",
     )
 
 
@@ -200,11 +177,11 @@ def _ended(f: Feature, status: Status, gating: bool) -> bool | None:
         return _start(f, step, gating, starts + 1)
     if said is None and starts:
         # A step that keeps dying before its pid is known stops (spec 60-026), under its step's failure code.
-        stop(f, FAILURES[step][_known(f, step, "")], DIED)
+        stops.stop(f, FAILURES[step][_known(f, step, "")], DIED)
         return gating
     answer = said or ""
     if answer.split(maxsplit=1)[:1] == ["lost"]:
-        end(f, status.get("child"))
+        children.end(f, status.get("child"))
         f.remove()
         return gating
     settle(f, answer)
@@ -219,10 +196,10 @@ def settle(f: Feature, answer: str) -> None:
     word, why = [*said.split(maxsplit=1), ""][:2]
     if word == "wait":
         until, code, reason = [*why.split(maxsplit=2), "", ""][:3]
-        wait(f, code, reason, _moment(until))
+        stops.wait(f, code, reason, stops.moment(until))
         return
     if word in STOPPING:
-        stop(f, STOPPING[word], why)
+        stops.stop(f, STOPPING[word], why)
         return
     _go_on(f, status, _known(f, step, word), said)
 
@@ -259,7 +236,7 @@ def _go_on(f: Feature, status: Status, word: str, said: str) -> None:
     with f.hold() as moved:
         _ = moved.pop("child", None)
         _ = moved.pop("backoff", None)
-        _end_wait(moved)
+        stops.end_wait(moved)
         counts = None if failing else moved.pop("failures", None)  # `moved` stays (185)
         if conf.is_table(counts) and "moved" in counts:
             moved["failures"] = {"moved": counts["moved"]}
@@ -272,17 +249,21 @@ def _go_on(f: Feature, status: Status, word: str, said: str) -> None:
 
 
 def _not_mine(
-    f: Feature, status: Status, line: list[str] | None, listing: Listing, gating: bool
+    f: Feature,
+    status: Status,
+    line: list[str] | None,
+    listing: children.Listing,
+    gating: bool,
 ) -> None:
     """A feature whose line lost its claim ends, unless it is a landing whose push went: that one
     is finished. A withdrawn line (spec 238) ends it always."""
     if "ending" in status:
-        end_ending(f)
+        stops.end_ending(f)
     head = status.get("head")
     if line == ["withdrawn"] or not (
         isinstance(head, str) and _on_main(f.project, head)
     ):
-        end(f, status.get("child"))
+        children.end(f, status.get("child"))
         f.remove()
         return
     stopped = status.get("stopped")
@@ -296,12 +277,14 @@ def _not_mine(
             _ = cleared.pop("stopped", None)
             _ = cleared.pop("finishing", None)
         status = f.status
-    if status.get("stopped") is not None or _live(f, status.get("child"), listing):
+    if status.get("stopped") is not None or children.live(
+        f, status.get("child"), listing
+    ):
         return
     count = status.get("finishing", 0)
     count = count if isinstance(count, int) else 0
     if count >= FINISHING_STARTS:
-        _stop_finishing(f, count)
+        stops.stop_finishing(f, count)
         return
     with f.hold() as held:
         held["finishing"] = count + 1
@@ -355,25 +338,16 @@ def _start(f: Feature, step: str, gating: bool, starts: int = 1) -> bool:
         held["child"] = {"starting": starts}
         _ = held.pop("waiting", None)
         # The wait ends when its step really starts, so a start the gate refused is still waited.
-        _end_wait(held)
+        stops.end_wait(held)
     with f.hold() as held:
         # A stop between the two holds took the record: nothing is spawned.
         if _stopping(held):
             return gating
-        with (f.work / STEP_LOG).open("ab") as log:
-            child = subprocess.Popen(
-                ["rudnik", "step", f.project, f.spec],
-                cwd=f.folder,
-                stdin=subprocess.DEVNULL,
-                stdout=log,
-                stderr=subprocess.STDOUT,
-                start_new_session=True,
-            )
-        _started.append(child)
-        record = {"pid": child.pid, "starting": starts}
+        pid = children.spawn(f, f.work / STEP_LOG)
+        record = {"pid": pid, "starting": starts}
         held["child"] = record
     # A ps that fails here signals nothing: the record names the child by its pid and its command line.
-    _adopt(f, record, child.pid, ps_listing())
+    children.adopt(f, record, pid, children.ps_listing())
     return gating or step == "gated"
 
 
diff --git a/rudnik/stops.py b/rudnik/stops.py
index 1711cc93..b3e67772 100644
--- a/rudnik/stops.py
+++ b/rudnik/stops.py
@@ -1,4 +1,4 @@
-"""How a feature waits and stops (specs 027, 62, 63, 65), out of loop.py (spec 128); loop.<name> still reaches each."""
+"""How a feature waits and stops (specs 027, 62, 63, 65), out of loop.py (spec 128)."""
 
 import re
 import shutil
@@ -36,7 +36,7 @@ def wait(f: Feature, code: str, why: str, until: float | None = None) -> None:
         new = status.get("wait_code") != code
         held = status.get("wait")
         if conf.is_table(held) and held.get("code") != code:
-            _end_wait(status)
+            end_wait(status)
             held = None
         since = held.get("since") if conf.is_table(held) else None
         if until is None:
@@ -63,7 +63,7 @@ def _backoff(last: object) -> float:
     return min(2 * last, LAST_BACKOFF_SECONDS)
 
 
-def _moment(until: str) -> float | None:
+def moment(until: str) -> float | None:
     """`until` as Unix seconds, from whole seconds or UTC ISO Z; None for `-` and for anything else."""
     if until.isascii() and until.isdigit():
         return float(until)
@@ -111,14 +111,14 @@ def _planned() -> bool:
     return bool(route.choices("plan", seats, ranks))
 
 
-def _wait_over(f: Feature) -> bool:
+def wait_over(f: Feature) -> bool:
     """Whether f may start its step: no wait, or one whose time has come. It is counted when the step starts."""
     held = f.status.get("wait")
     until = held.get("until") if conf.is_table(held) else None
     return not (isinstance(until, (int, float)) and until > time.time())
 
 
-def _end_wait(status: Status) -> None:
+def end_wait(status: Status) -> None:
     """Add the seconds since the wait began to `waited[<code>]`: the wait is over."""
     held = status.pop("wait", None)
     if not conf.is_table(held):
@@ -135,7 +135,7 @@ def _end_wait(status: Status) -> None:
     status["waited"] = sums
 
 
-def _stop_finishing(f: Feature, count: int) -> None:
+def stop_finishing(f: Feature, count: int) -> None:
     """A landing on main left with no record: step 1 of a stop alone, with no claim and the order untouched (spec 62).
     Its record is tried once; a ledger that will not take it is one line, and no record is owed."""
     with f.hold() as status:
@@ -208,7 +208,7 @@ def stop(f: Feature, code: str, why: str) -> None:
                 "at": time.time(),
             }
         status["stopped"] = stopped
-        _end_wait(status)
+        end_wait(status)
         _ = status.pop("backoff", None)
         _ = status.pop("mend", None)  # a stop overtook it: no second ask
         child = status.pop("child", None)
@@ -280,7 +280,7 @@ def given(f: Feature, words: list[str], stopped: object) -> bool:
         return True
     if state == "noted":
         # A note to a feature that builds (spec 245): a ruling its builder reads at its next round; no child is ended,
-        # and a stop made here before it came stands (the line reads building again, so _unfinished pushes the stop).
+        # and a stop made here before it came stands (the line reads building again, so unfinished pushes the stop).
         with f.hold() as status:
             rule(status, said)
         noted = f"{f.spec} noted on {BOX}"
@@ -294,7 +294,7 @@ def given(f: Feature, words: list[str], stopped: object) -> bool:
     return state == "retry"
 
 
-def _unfinished(
+def unfinished(
     f: Feature, held: tuple[str, str, str], stopped: object, seen: Seen | None
 ) -> None:
     """Steps 2 and 3 of a stop that stands under the line's claim, each only while owed (spec 62); no child starts."""
diff --git a/rudnik/take.py b/rudnik/take.py
index ae822e1d..00e068fd 100644
--- a/rudnik/take.py
+++ b/rudnik/take.py
@@ -1,4 +1,4 @@
-"""Taking a ready spec while a slot is free (spec 026), out of loop.py (spec 127); box is loop.BOX as the tick reads it."""
+"""Taking a ready spec while a slot is free (spec 026), out of loop.py (spec 127); box is stops.BOX as the tick reads it."""
 
 import functools
 import re
@@ -29,7 +29,7 @@ def two_families() -> bool:
     return why is None or why[0] != ONE_FAMILY
 
 
-def _take(name: str, current: order.Order, box: str) -> None:
+def take(name: str, current: order.Order, box: str) -> None:
     """While a slot is free and a builder could start, take the first ready spec that waits for nothing; a full box
     holding no fault spec takes one fault spec (spec 321)."""
     free = free_slots(name)
diff --git a/rudnik/ticks/beat.py b/rudnik/ticks/beat.py
index cb9f6894..d3e12137 100644
--- a/rudnik/ticks/beat.py
+++ b/rudnik/ticks/beat.py
@@ -11,7 +11,7 @@ import sys
 import time
 from pathlib import Path
 
-from rudnik import cli, conf, feature, loop, order, project
+from rudnik import cli, conf, feature, order, project, stops
 
 BEATS = "refs/rudnik/beat/"
 ID_FILE = "beat-id"
@@ -94,14 +94,16 @@ def _beat_if_due(name: str, claims: set[str], last_path: Path) -> None:
         return
     made = _home_id()
     message = json.dumps(
-        {"box": loop.BOX, "id": made, "at": int(now), "claims": sorted(claims)}
+        {"box": stops.BOX, "id": made, "at": int(now), "claims": sorted(claims)}
     )
     sha = _git(
         name,
         *("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost"),
         *("commit-tree", "origin/main^{tree}", "-m", message),
     )
-    _ = _git(name, "push", "-q", "--force", "origin", f"{sha}:{BEATS}{loop.BOX}-{made}")
+    _ = _git(
+        name, "push", "-q", "--force", "origin", f"{sha}:{BEATS}{stops.BOX}-{made}"
+    )
     conf.write_atomic(last_path, message + "\n")
 
 
@@ -185,7 +187,7 @@ def _free(name: str, claims: set[str]) -> None:
         freed.clear()
         freed.update(lines.free(claims, counted=True))
 
-    if not order.change(project.main(name), apply, f"{loop.BOX} frees silent claims"):
+    if not order.change(project.main(name), apply, f"{stops.BOX} frees silent claims"):
         return
     for spec, words in freed.items():
         feature.log(name, spec, "freed", holder=words[0], claim=words[2])
diff --git a/rudnik/ticks/plan.py b/rudnik/ticks/plan.py
index e7615f61..31954010 100644
--- a/rudnik/ticks/plan.py
+++ b/rudnik/ticks/plan.py
@@ -9,7 +9,7 @@ import json
 import subprocess
 from pathlib import Path
 
-from rudnik import conf, loop, order, plan, project, split
+from rudnik import children, conf, order, plan, project, split, take
 
 RECORD = "cut"
 CUT_LOG = "cut.log"
@@ -38,14 +38,14 @@ def _cut(name: str, text: str) -> None:
     """Start `rudnik plan <project>` when the plan has a line to cut, a slot is free, two families are here and no
     cut of the project runs: the record read, the plan read again, the start and the record written under one lock."""
     due = plan.first_line(text) is not None or split.due(name) is not None
-    if not due or loop.free_slots(name) <= 0:
+    if not due or take.free_slots(name) <= 0:
         return
-    if not loop.two_families():
+    if not take.two_families():
         return
     record = conf.state_dir() / name / RECORD
     record.parent.mkdir(parents=True, exist_ok=True)
     with conf.locked(record):
-        listing = loop.ps_listing()
+        listing = children.ps_listing()
         # read again after the listing: a cut that ended since `tick` read the plan left its mark in origin/main
         fresh = project.show(name, plan.PLAN)
         line = None if fresh is None else plan.first_line(fresh)
@@ -53,7 +53,7 @@ def _cut(name: str, text: str) -> None:
             _start(name, record)
 
 
-def _runs(name: str, record: Path, listing: loop.Listing) -> bool:
+def _runs(name: str, record: Path, listing: children.Listing) -> bool:
     """Whether the project's cut runs, by its record: a cut that ended loses its record, nothing signalled; a start
     whose pid was never written and that still runs gains its pid and start time."""
     try:
@@ -62,8 +62,8 @@ def _runs(name: str, record: Path, listing: loop.Listing) -> bool:
         return False
     pid, lstart = _named(text)
     if pid is not None:
-        state, started, _ = listing.get(pid, (loop.ZOMBIE, "", ""))
-        if not state.startswith(loop.ZOMBIE) and started.split() == lstart.split():
+        state, started, _ = listing.get(pid, (children.ZOMBIE, "", ""))
+        if not state.startswith(children.ZOMBIE) and started.split() == lstart.split():
             return True
         record.unlink()
         return False
@@ -71,7 +71,7 @@ def _runs(name: str, record: Path, listing: loop.Listing) -> bool:
     found = (
         each
         for each, (state, _, command) in listing.items()
-        if command.endswith(tail) and not state.startswith(loop.ZOMBIE)
+        if command.endswith(tail) and not state.startswith(children.ZOMBIE)
     )
     cut = next(found, None)
     if cut is None:
@@ -109,14 +109,14 @@ def _start(name: str, record: Path) -> None:
         )
     _started.append(child)
     try:
-        listing = loop.ps_listing()
-    except loop.Cannot:
+        listing = children.ps_listing()
+    except children.Cannot:
         # The record stays `starting`: the next tick finds the child by its command line.
         return
     _write(record, child.pid, listing)
 
 
-def _write(record: Path, pid: int, listing: loop.Listing) -> None:
+def _write(record: Path, pid: int, listing: children.Listing) -> None:
     started = listing.get(pid, ("", "", ""))[1]
     conf.write_atomic(record, json.dumps({"pid": pid, "lstart": started}))
 
diff --git a/rudnik/ticks/tidy.py b/rudnik/ticks/tidy.py
index 5713fea6..8ae2ea73 100644
--- a/rudnik/ticks/tidy.py
+++ b/rudnik/ticks/tidy.py
@@ -153,7 +153,7 @@ def _idle(name: str, listing: children.Listing) -> list[Path]:
 
 def _runs(f: feature.Feature, listing: children.Listing) -> bool:
     try:
-        return children._live(f, f.status.get("child"), listing) is not None  # pyright: ignore[reportPrivateUsage]
+        return children.live(f, f.status.get("child"), listing) is not None
     except (OSError, ValueError, TypeError):  # gone or unread: it may still run
         return True
 
diff --git a/rudnik/verbs/hold.py b/rudnik/verbs/hold.py
index 86dacec4..b739d515 100644
--- a/rudnik/verbs/hold.py
+++ b/rudnik/verbs/hold.py
@@ -1,6 +1,6 @@
 """Hold a project on every box: `hold <project> [why...]`; `hold <project> --off` lifts it. Features it holds go on."""
 
-from rudnik import cli, loop, order, project
+from rudnik import cli, order, project, stops
 
 
 def main(args: list[str]) -> int:
@@ -10,8 +10,8 @@ def main(args: list[str]) -> int:
     why = None if off else " ".join(args[1:])
     if why is not None and not why.isprintable():
         raise cli.Refused("hold takes its why on one line of printable text")
-    said = f"{name} held on {loop.BOX}" + (f": {why}" if why else "")
-    said = f"{name} hold lifted on {loop.BOX}" if off else said
+    said = f"{name} held on {stops.BOX}" + (f": {why}" if why else "")
+    said = f"{name} hold lifted on {stops.BOX}" if off else said
     _ = order.change(project.main(name), lambda lines: lines.hold(why), said)
     print(said)
     return 0
diff --git a/rudnik/verbs/reject.py b/rudnik/verbs/reject.py
index 7f153f26..98bc3917 100644
--- a/rudnik/verbs/reject.py
+++ b/rudnik/verbs/reject.py
@@ -2,7 +2,7 @@
 
 from collections.abc import Callable
 
-from rudnik import cli, loop, order, project
+from rudnik import cli, order, project, stops
 from rudnik.verbs.retry import named
 
 
@@ -28,7 +28,7 @@ def main(args: list[str]) -> int:
             files[path] = f"{text.rstrip()}\n\n## Sent back by hand\n\n{note}\n"
         return files
 
-    said = f"{spec} sent back on {loop.BOX}" + (f": {note}" if note else "")
+    said = f"{spec} sent back on {stops.BOX}" + (f": {note}" if note else "")
     try:
         _ = order.commit(project.main(name), make, said)
     except order.Lost:
diff --git a/rudnik/verbs/report.py b/rudnik/verbs/report.py
index 5c3c5f79..16116531 100644
--- a/rudnik/verbs/report.py
+++ b/rudnik/verbs/report.py
@@ -10,7 +10,7 @@ from datetime import UTC, datetime
 from decimal import Decimal
 from pathlib import Path
 
-from rudnik import cli, conf, feature, ledger, loop, project, vendors
+from rudnik import cli, conf, feature, ledger, project, stops, vendors
 from rudnik.verbs import doctor
 from rudnik.verbs.version import declared_version
 
@@ -109,9 +109,9 @@ ALLOWED = (
     *LIMITS,
     *CHECKS,
     *RESULTS,
-    *loop.WAITS,
+    *ledger.WAITS,
     *ledger.PAST_WAITS,
-    *loop.STOPS,
+    *ledger.STOPS,
     "cli",
     "key",
     "ready",
@@ -158,8 +158,8 @@ KINDS: dict[str, Callable[[object], str | None]] = {
     "login": _among("cli", "key"),
     "state": _among("ready", "needs"),
     "limit": _among(*LIMITS),
-    "wait": _among(*loop.WAITS, *ledger.PAST_WAITS),
-    "stop": _among(*loop.STOPS),
+    "wait": _among(*ledger.WAITS, *ledger.PAST_WAITS),
+    "stop": _among(*ledger.STOPS),
     "check": _among(*CHECKS),
     "result": _among(*RESULTS),
 }
@@ -249,10 +249,10 @@ def _limits() -> list[str]:
 
 
 def _moment(at: object) -> datetime | None:
-    if not isinstance(at, str) or loop.ISO_Z_SHAPE.fullmatch(at) is None:
+    if not isinstance(at, str) or stops.ISO_Z_SHAPE.fullmatch(at) is None:
         return None
     try:
-        return datetime.strptime(at, loop.ISO_Z).replace(tzinfo=UTC)
+        return datetime.strptime(at, stops.ISO_Z).replace(tzinfo=UTC)
     except ValueError:
         return None
 
diff --git a/rudnik/verbs/retry.py b/rudnik/verbs/retry.py
index 0e2dbd4d..862945a1 100644
--- a/rudnik/verbs/retry.py
+++ b/rudnik/verbs/retry.py
@@ -2,7 +2,7 @@
 
 from collections.abc import Callable
 
-from rudnik import cli, feature, loop, order, project, stops
+from rudnik import cli, feature, order, project, stops
 from rudnik.feature import Feature, Status
 
 FINISHING = "finishing"
@@ -34,7 +34,7 @@ def main(args: list[str]) -> int:
             f"{spec} is not stopped: it is {status.get('step')} here, its line reads {_line(name, spec)}"
         )
     if not order.change(
-        project.main(name), stops.resume(spec, claim), f"{spec} retried on {loop.BOX}"
+        project.main(name), stops.resume(spec, claim), f"{spec} retried on {stops.BOX}"
     ):
         raise cli.Refused(
             f"{spec} no longer carries claim {claim}: its line reads {_line(name, spec)}"
@@ -71,7 +71,7 @@ def travel(
             raise order.Lost(f"{spec} is no longer {' '.join(held)}")
         hand(lines, held[2])
 
-    if not order.change(project.main(name), apply, f"{spec}: a hand from {loop.BOX}"):
+    if not order.change(project.main(name), apply, f"{spec}: a hand from {stops.BOX}"):
         raise cli.Refused(
             f"{spec} is no longer {' '.join(held)}: its line reads {_line(name, spec)}"
         )
diff --git a/rudnik/verbs/status.py b/rudnik/verbs/status.py
index 1494903e..9247e95b 100644
--- a/rudnik/verbs/status.py
+++ b/rudnik/verbs/status.py
@@ -10,7 +10,6 @@ from rudnik import (
     cli,
     conf,
     feature,
-    loop,
     order,
     project,
     quota,
@@ -18,6 +17,7 @@ from rudnik import (
     route,
     seats,
     spec,
+    stops,
     take,
 )
 from rudnik.ticks import tidy
@@ -126,7 +126,7 @@ def _route(board: Seats, job: str, authors: list[str]) -> str:
 def _held(board: Seats, authors: list[str]) -> str:
     """The first line when nothing can land; "" when something can."""
     whys = [board.why_none("build", []), board.why_none("review", authors)]
-    if any(why and why[0] == loop.ONE_FAMILY for why in whys):
+    if any(why and why[0] == take.ONE_FAMILY for why in whys):
         add = route.second(board.here, board.ranks) or "add a seat of another family"
         return f"held: nothing is built and nothing lands without a second model family; {add}"
     first = next((why for why in whys if why), None)
@@ -192,7 +192,7 @@ def _stop(words: list[str], status: feature.Status | None) -> str:
 
 def _building(words: list[str], status: feature.Status | None, board: Seats) -> str:
     box = words[0]
-    if box != loop.BOX:
+    if box != stops.BOX:
         return f"building on {box}"
     if status is None:
         return "building"
diff --git a/rudnik/verbs/stop.py b/rudnik/verbs/stop.py
index 048b2e12..8f6b3583 100644
--- a/rudnik/verbs/stop.py
+++ b/rudnik/verbs/stop.py
@@ -2,7 +2,7 @@
 
 Spec 65."""
 
-from rudnik import cli, feature, loop, order, project
+from rudnik import children, cli, feature, order, project, stops
 from rudnik.feature import Feature
 from rudnik.verbs.retry import named, travel
 
@@ -28,12 +28,12 @@ def main(args: list[str]) -> int:
         )
         return 0
     try:
-        loop.stop(f, "by-hand", why)
+        stops.stop(f, "by-hand", why)
     finally:
         # The stop is written first, so no tick starts a successor to the child ended here.
         try:
-            loop.end_ending(f)
-        except loop.Cannot as err:
+            stops.end_ending(f)
+        except children.Cannot as err:
             raise cli.Refused(
                 f"{spec} is stopped, but its child was not ended: {err}"
             ) from err
diff --git a/rudnik/verbs/withdraw.py b/rudnik/verbs/withdraw.py
index 16eff9e6..e858523f 100644
--- a/rudnik/verbs/withdraw.py
+++ b/rudnik/verbs/withdraw.py
@@ -1,6 +1,6 @@
 """Drop a spec for good: `withdraw <spec> [why...]` sets its order line to withdrawn when it reads ready or stopped."""
 
-from rudnik import cli, loop, order, project
+from rudnik import cli, order, project, stops
 from rudnik.verbs.retry import named
 
 
@@ -9,7 +9,7 @@ def main(args: list[str]) -> int:
         raise cli.Refused("withdraw takes a spec and, when you like, why")
     why = " ".join(args[1:])
     name, spec = named(args[0])
-    message = f"{spec} withdrawn on {loop.BOX}" + (f": {why}" if why else "")
+    message = f"{spec} withdrawn on {stops.BOX}" + (f": {why}" if why else "")
     if not order.change(
         project.main(name), lambda lines: lines.withdraw(spec), message
     ):
diff --git a/tests/real/test_real.py b/tests/real/test_real.py
index 5366d3ce..3c38e2a4 100644
--- a/tests/real/test_real.py
+++ b/tests/real/test_real.py
@@ -27,11 +27,11 @@ import kit  # pyright: ignore[reportImplicitRelativeImport]
 from rudnik import (
     build,
     call,
+    children,
     conf,
     creds,
     feature,
     gate,
-    loop,
     order,
     project,
     sandbox,
@@ -308,7 +308,7 @@ def test_the_demo_lands_in_the_default_image_and_no_container_outlives_its_call(
         assert len(_lines(tree / "alive")) == len(alive)
         assert _logins_in(homes) == []
 
-        # A builder that never answers, its child started by a tick, ended by loop.end: nothing of it goes on.
+        # A builder that never answers, its child started by a tick, ended by children.end: nothing of it goes on.
         named: list[str] = []
 
         def stall(read: Callable[[str], str | None]) -> dict[str, str]:
@@ -334,7 +334,7 @@ def test_the_demo_lands_in_the_default_image_and_no_container_outlives_its_call(
                 and box.running_on(f.tree)
             ):
                 break
-        loop.end(f, f.status.get("child"))
+        children.end(f, f.status.get("child"))
         assert box.containers() == []
         count = len(_lines(f.tree / "alive"))
         time.sleep(3)
diff --git a/tests/test_alerts_stop.py b/tests/test_alerts_stop.py
index 37048ae8..0b4a0ab1 100644
--- a/tests/test_alerts_stop.py
+++ b/tests/test_alerts_stop.py
@@ -23,7 +23,7 @@ if str(HERE) not in sys.path:
 
 import kit
 
-from rudnik import cli, conf, feature, loop, ticks
+from rudnik import cli, conf, feature, loop, stops, ticks
 from rudnik.verbs.version import declared_version
 
 OFF = "RUDNIK_NO_ALERTS"
@@ -399,7 +399,7 @@ def test_a_stop_reaches_the_phone_once_and_a_wait_never(
             return [(r.title, r.headers.get("priority")) for r in got]
 
         # Both sort after this home's `<box>-<id>`: a card ten minutes old, and a live one on a kit behind this home's.
-        mute, old = f"{loop.BOX}-mute", f"{loop.BOX}-old"
+        mute, old = f"{stops.BOX}-mute", f"{stops.BOX}-old"
         push(mute, "22222222", 600)
         push(old, "33333333", 0, BEHIND)
         assert said(tick(fleet)) == [(f"{fleet}: {mute} is silent", "high")]
@@ -421,8 +421,8 @@ def test_a_stop_reaches_the_phone_once_and_a_wait_never(
         assert said(tick(fleet)) == [(f"{fleet}: {old} is silent", "high")]
 
         # A live card that sorts before this home's sends from now on: a new silent card sends nothing from here.
-        push(loop.BOX, "00000000", 0)
-        push(f"{loop.BOX}-gone", "44444444", 600)
+        push(stops.BOX, "00000000", 0)
+        push(f"{stops.BOX}-gone", "44444444", 600)
         assert tick(fleet) == []
         assert tick(fleet) == []
 
diff --git a/tests/test_beat.py b/tests/test_beat.py
index cf233ef6..934bbfdb 100644
--- a/tests/test_beat.py
+++ b/tests/test_beat.py
@@ -43,7 +43,7 @@ from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
 )
 from test_steps import VENDOR_PREFIXES  # pyright: ignore[reportImplicitRelativeImport]
 
-from rudnik import conf, feature, loop, order
+from rudnik import conf, feature, loop, order, stops
 from rudnik.ticks import beat
 
 FIRST = "001-the-first-feature"
@@ -511,7 +511,7 @@ def test_a_tick_that_overlaps_the_first_after_sleep_frees_no_unnamed_claim(
                 tick_bs[0].join(timeout=8)
 
         with b.use():
-            monkeypatch.setattr(loop, "BOX", b.box)
+            monkeypatch.setattr(stops, "BOX", b.box)
             monkeypatch.setattr(conf, "write_atomic", writing)
             monkeypatch.setattr(conf, "locked", pausing)
             beat.tick(b.name)
@@ -572,7 +572,7 @@ def test_a_tick_of_another_process_in_that_gap_frees_no_unnamed_claim(
                 said.append(b.tick())
 
         with b.use():
-            monkeypatch.setattr(loop, "BOX", b.box)
+            monkeypatch.setattr(stops, "BOX", b.box)
             monkeypatch.setattr(conf, "locked", pausing)
             beat.tick(b.name)
             monkeypatch.setattr(conf, "locked", locked)
diff --git a/tests/test_board.py b/tests/test_board.py
index a72d560f..cf9f5412 100644
--- a/tests/test_board.py
+++ b/tests/test_board.py
@@ -34,7 +34,7 @@ for path in (HERE, ROOT):
 
 import kit  # pyright: ignore[reportImplicitRelativeImport]
 
-from rudnik import cli, conf, feature, loop, order, plan, project, quota
+from rudnik import cli, conf, feature, loop, order, plan, project, quota, stops
 from rudnik.verbs import doctor
 from rudnik.verbs.version import declared_version
 
@@ -189,9 +189,9 @@ def _card_of(home: _Home, cards: dict[str, str]) -> tuple[str, str]:
         if path.is_file() and path.stat().st_size < 4096
     ]
     mine = [
-        (ref, ref.removeprefix(f"{CARDS}{loop.BOX}-"))
+        (ref, ref.removeprefix(f"{CARDS}{stops.BOX}-"))
         for ref in cards
-        if any(ref.removeprefix(f"{CARDS}{loop.BOX}-") in text for text in texts)
+        if any(ref.removeprefix(f"{CARDS}{stops.BOX}-") in text for text in texts)
     ]
     assert len(mine) == 1, (sorted(cards), texts)
     ref, made = mine[0]
@@ -280,8 +280,8 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
             order.ORDER: (
                 "next 12\n"
                 f"{LANDED} landed {'5a' * 20}\n"
-                f"{BUILDING} {loop.BOX} building {B_CLAIM}\n"
-                f"{SPEC} {loop.BOX} stopped {CLAIM} {STOP_WHY}\n"
+                f"{BUILDING} {stops.BOX} building {B_CLAIM}\n"
+                f"{SPEC} {stops.BOX} stopped {CLAIM} {STOP_WHY}\n"
                 f"{WITHDRAWN} withdrawn\n"
                 f"{HELD_READY} ready\n"
                 f"{HELD_FREED} ready freed 1\n"
@@ -293,7 +293,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         "os": "Arch Linux",
         "version": "rolling",
         "wsl": False,
-        "box": loop.BOX,
+        "box": stops.BOX,
         "cores": 16,
         "ram_gb": 64,
         "disk_free_gb": 200,
@@ -392,7 +392,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         (a_card, a_id, "nvidia", a_machine),
         (b_card, b_id, "render", b_machine),
     ):
-        assert card.get("box") == loop.BOX and card.get("id") == made, card
+        assert card.get("box") == stops.BOX and card.get("id") == made, card
         assert card.get("kit") == declared_version(), card
         at = card.get("at")
         assert isinstance(at, int) and started - 5 <= at <= time.time() + 5, card
@@ -440,7 +440,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
 
     # The features: a's one, its step, round and codes, and the claim of its newest take, the one its order line carries.
     line = order.Order(_git(remote, "show", f"main:{order.ORDER}")).specs()[SPEC]
-    assert line[:3] == [loop.BOX, "stopped", CLAIM], line
+    assert line[:3] == [stops.BOX, "stopped", CLAIM], line
     a_features = _tables(a_card.get("features"))
     assert len(a_features) == 1, a_card
     entry = a_features[0]
@@ -527,7 +527,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         building.get("box"),
         building.get("step"),
         building.get("round"),
-    ) == ("working", loop.BOX, B_STEP, B_ROUND), building
+    ) == ("working", stops.BOX, B_STEP, B_ROUND), building
     assert rows[SPEC].get("state") == "needs you", rows[SPEC]
     # The ready lines (spec 196): both held ones, bare and freed, are "held" with the plug-in's reason and no box; the
     # unheld one is still "not started". Every row carries `held`, None but on a held line.
@@ -551,7 +551,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     by_os = {str(_table(each.get("machine")).get("os")): each for each in boxes}
     assert sorted(by_os) == ["Arch Linux", "Fedora Linux"], boxes
     for each in boxes:
-        assert each.get("box") == loop.BOX and each.get("silent") is False, each
+        assert each.get("box") == stops.BOX and each.get("silent") is False, each
         assert each.get("kit") == declared_version(), each
     assert seat(by_os["Arch Linux"]).get("paused") == "quota", by_os["Arch Linux"]
     assert seat(by_os["Fedora Linux"]).get("paused") is None, by_os["Fedora Linux"]
@@ -580,12 +580,12 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     text = shown_out.out
     assert text.startswith(f"{b.name}/{SPEC}  needs you"), shown_out
     for words in (
-        f"on {loop.BOX}",
+        f"on {stops.BOX}",
         f"step building round {ROUND}",
         "stopped blocked",
         "card ",
         "s old",
-        f"log: on {loop.BOX}, rudnik logs {b.name}/{SPEC}",
+        f"log: on {stops.BOX}, rudnik logs {b.name}/{SPEC}",
     ):
         assert words in text, (words, shown_out)
     for words in (STOP_WHY, "kit-stop-words"):
@@ -617,7 +617,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
     shown_out = capsys.readouterr()
     said = shown_out.out + shown_out.err
     assert f"this box holds no {a.name}/{BUILDING}" in said, shown_out
-    assert f"held on {loop.BOX}" in said, shown_out
+    assert f"held on {stops.BOX}" in said, shown_out
 
     # Bounded growth: the two verbs stay small; the board's module and its page together grow by 12 lines at most (spec 196),
     # and by 55 more for the board's retry and stop and the token they carry (spec 228), by 70 more for the answer to
@@ -766,12 +766,12 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         assert code == 403, (code, said)
         code, said = act("retry", token, name="")
         assert code == 400, (code, said)
-        assert line_now()[:3] == [loop.BOX, "stopped", CLAIM], line_now()
+        assert line_now()[:3] == [stops.BOX, "stopped", CLAIM], line_now()
         # The retry with the token: the same lift `rudnik retry` makes, the line building again under its claim, and the
         # next /board.json read afresh, the row working and offering stop.
         code, said = act("retry", token)
         assert code == 200, (code, said)
-        assert line_now()[:3] == [loop.BOX, "building", CLAIM], line_now()
+        assert line_now()[:3] == [stops.BOX, "building", CLAIM], line_now()
         lifted = feature.Feature(a.name, SPEC).status
         assert "stopped" not in lifted and lifted.get("step") == "building", lifted
         row = spec_row()
@@ -781,7 +781,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         assert code == 409 and b"is not stopped" in said, (code, said)
         code, said = act("stop", token)
         assert code == 200, (code, said)
-        assert line_now()[:3] == [loop.BOX, "stopped", CLAIM], line_now()
+        assert line_now()[:3] == [stops.BOX, "stopped", CLAIM], line_now()
 
         # The planner's question (spec 240): another clone commits a line with the question plan.py writes under it, two
         # spaces trailing the box line.
@@ -901,7 +901,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         )
         assert code == 200, (code, said)
         assert line_of(BUILDING) == [
-            loop.BOX,
+            stops.BOX,
             "noted",
             B_CLAIM,
             "keep",
@@ -916,7 +916,7 @@ def test_every_box_keeps_a_card_and_the_board_shows_the_plan_boxes_and_seats(
         assert code == 200, (code, said)
         assert line_of(FREE_READY) == ["withdrawn"], line_of(FREE_READY)
         subject = _git(remote, "log", "-1", "--format=%s", "main")
-        assert subject == f"{FREE_READY} withdrawn on {loop.BOX}: not wanted", subject
+        assert subject == f"{FREE_READY} withdrawn on {stops.BOX}: not wanted", subject
         assert FREE_READY not in rows_now(), rows_now()
         # A landed spec with two open **you:** boxes, the second over two lines, comes from another clone (spec 269).
 
@@ -1294,9 +1294,9 @@ def test_logs_follow_keeps_a_character_split_across_reads_whole(
     site = tmp / "site"
     site.mkdir()
     assert kit.plugin("board", site, monkeypatch) == "rudnik_board"
-    the_order = f"next 9\n{BUILDING} {loop.BOX} building {B_CLAIM}\n"
+    the_order = f"next 9\n{BUILDING} {stops.BOX} building {B_CLAIM}\n"
     remote = kit.remote(tmp, {"justfile": "check:\n    true\n", order.ORDER: the_order})
-    home = _Home(tmp, "a", remote, {"os": "Arch Linux", "box": loop.BOX}, monkeypatch)
+    home = _Home(tmp, "a", remote, {"os": "Arch Linux", "box": stops.BOX}, monkeypatch)
     rest = [b"\x82\xac after\n"]
 
     def appended(_: float) -> None:
diff --git a/tests/test_board_health.py b/tests/test_board_health.py
index b50d1fda..e3e9759a 100644
--- a/tests/test_board_health.py
+++ b/tests/test_board_health.py
@@ -21,7 +21,7 @@ if str(HERE) not in sys.path:
 
 import kit  # pyright: ignore[reportImplicitRelativeImport]
 
-from rudnik import cli, conf, feature, loop
+from rudnik import cli, conf, feature, stops
 
 PROJECT = "demo"
 OTHER = "other"
@@ -49,7 +49,7 @@ def test_health_says_per_box_its_loop_kit_landing_seats_doctor_and_stops(
         n for n in os.environ if n.startswith(("XDG_", "RUDNIK_")) and n not in env
     ]:
         monkeypatch.delenv(name)
-    monkeypatch.setattr(loop, "BOX", HERE_BOX)
+    monkeypatch.setattr(stops, "BOX", HERE_BOX)
     site = tmp / "site"
     site.mkdir()
     board = __import__(kit.plugin("board", site, monkeypatch))
diff --git a/tests/test_board_logs.py b/tests/test_board_logs.py
index e02e3f4c..d5b63591 100644
--- a/tests/test_board_logs.py
+++ b/tests/test_board_logs.py
@@ -21,7 +21,7 @@ if str(HERE) not in sys.path:
 
 import kit  # pyright: ignore[reportImplicitRelativeImport]
 
-from rudnik import cli, conf, feature, loop
+from rudnik import cli, conf, feature, loop, stops
 
 PROJECT = "demo"
 LOGS = "refs/rudnik/log/"
@@ -59,7 +59,7 @@ def test_logs_on_another_box_prints_the_holders_shipped_lines_and_stop_once_its_
                 patch.delenv(name)
             for name, value in homes[box].items():
                 patch.setenv(name, value)
-            patch.setattr(loop, "BOX", box)
+            patch.setattr(stops, "BOX", box)
             yield
 
     def refs() -> list[str]:
diff --git a/tests/test_board_tools.py b/tests/test_board_tools.py
index 6d8643be..1edc49c6 100644
--- a/tests/test_board_tools.py
+++ b/tests/test_board_tools.py
@@ -23,7 +23,7 @@ if str(HERE) not in sys.path:
 
 import kit  # pyright: ignore[reportImplicitRelativeImport]
 
-from rudnik import cli, conf, detect, loop
+from rudnik import cli, conf, detect, stops
 from rudnik.verbs import doctor
 
 PROJECT = "demo"
@@ -53,7 +53,7 @@ def test_the_tools_a_box_runs_are_kept_level_and_never_upgraded_by_themselves(
         n for n in os.environ if n.startswith(("XDG_", "RUDNIK_")) and n not in env
     ]:
         monkeypatch.delenv(name)
-    monkeypatch.setattr(loop, "BOX", HERE_BOX)
+    monkeypatch.setattr(stops, "BOX", HERE_BOX)
     runs = tmp / "runs"
 
     def say(tool: str, line: str) -> None:
@@ -192,7 +192,7 @@ def test_a_box_is_behind_a_box_of_any_project_and_never_its_own_card(
         n for n in os.environ if n.startswith(("XDG_", "RUDNIK_")) and n not in env
     ]:
         monkeypatch.delenv(name)
-    monkeypatch.setattr(loop, "BOX", HERE_BOX)
+    monkeypatch.setattr(stops, "BOX", HERE_BOX)
     site = tmp / "site"
     site.mkdir()
     board = __import__(kit.plugin("board", site, monkeypatch))
diff --git a/tests/test_creds.py b/tests/test_creds.py
index 48ef87ce..270306ee 100644
--- a/tests/test_creds.py
+++ b/tests/test_creds.py
@@ -31,7 +31,7 @@ for path in (ROOT, HERE):
 import kit
 from test_sandbox import PROXY_PORT, REGISTRIES, Runtime, _egress, _proxies
 
-from rudnik import call, cli, conf, feature, loop, sandbox, seats, vendors
+from rudnik import call, children, cli, conf, feature, sandbox, seats, vendors
 
 # Imported at the top, so the gate's load records name rudnik/creds.py.
 try:
@@ -375,7 +375,7 @@ def test_each_call_gets_one_seats_login_in_a_home_that_keeps_none(
     assert _logins(homes) == []
     assert host_login.read_bytes() == host_bytes, "the host's own login was changed"
 
-    # A builder killed by loop.end inside its box: end removes the login it left, and nothing else of its homes.
+    # A builder killed by children.end inside its box: end removes the login it left, and nothing else of its homes.
     f = feature.Feature("rudnik", "079-killed")
     f.homes.mkdir(parents=True)
     script = tmp_path / "killed.py"
@@ -410,7 +410,7 @@ def test_each_call_gets_one_seats_login_in_a_home_that_keeps_none(
         _ = (left_stuck / ".codex" / "sessions" / "old.jsonl").write_bytes(b"old\n")
         left_held = _tree(left_stuck)
 
-        loop.end(f, {"pid": child.pid})
+        children.end(f, {"pid": child.pid})
     finally:
         if child.poll() is None:
             child.kill()
diff --git a/tests/test_fault_specs.py b/tests/test_fault_specs.py
index 40b47430..152d3ca2 100644
--- a/tests/test_fault_specs.py
+++ b/tests/test_fault_specs.py
@@ -70,13 +70,13 @@ def test_a_kit_stop_becomes_one_ready_fault_spec_and_its_shape_again_adds_none(
     assert (box.line(second) or [])[1:2] == ["stopped"], box.line(second)
     assert faults() == {}
 
-    # The next tick finishes the stop as the loop does, by `stops._unfinished`: its record is written, and its fault is
+    # The next tick finishes the stop as the loop does, by `stops.unfinished`: its record is written, and its fault is
     # one ready spec on main, its Fault: line the stop's signature.
     project.fetch(box.name)
     held = order.read(project.main(box.name)).held(second)
     assert held is not None, second
     f = Feature(box.name, second)
-    stops._unfinished(f, held, f.status.get("stopped"), set())  # pyright: ignore[reportPrivateUsage]
+    stops.unfinished(f, held, f.status.get("stopped"), set())
     cut = "004-fault-building-the-sandbox-left-files-in-deps-npm-cache"
     assert faults() == {cut: ["ready"]}, faults()
     project.fetch(box.name)
diff --git a/tests/test_fault_take.py b/tests/test_fault_take.py
index 77deee78..6e9dd05e 100644
--- a/tests/test_fault_take.py
+++ b/tests/test_fault_take.py
@@ -1,6 +1,6 @@
 """A full box still takes one fault spec (spec 321).
 
-The box is tests/test_loop.py's `_Box` with one slot; each take is the loop's own, `take._take`, in this process."""
+The box is tests/test_loop.py's `_Box` with one slot; each take is the loop's own, `take.take`, in this process."""
 
 import sys
 import tomllib
@@ -40,7 +40,7 @@ def test_a_full_box_takes_one_fault_spec_and_no_other_spec(
     conf.write_atomic(conf.mine_path(), conf.dump(mine))
 
     def tick() -> None:
-        take._take(box.name, order.read(project.main(box.name)), BOX)  # pyright: ignore[reportPrivateUsage]
+        take.take(box.name, order.read(project.main(box.name)), BOX)
 
     # The one slot is free: the first ready spec is taken, as before.
     tick()
diff --git a/tests/test_hand.py b/tests/test_hand.py
index a1c29afe..b250ba2a 100644
--- a/tests/test_hand.py
+++ b/tests/test_hand.py
@@ -40,7 +40,7 @@ from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
     _Walk,  # pyright: ignore[reportPrivateUsage]
 )
 
-from rudnik import cli, loop, order
+from rudnik import cli, loop, order, stops
 from rudnik.feature import Feature, Status
 
 NOTE = "use the old parser"
@@ -141,7 +141,7 @@ def _authors(status: Status) -> list[str]:
 
 
 def _stopped_unpushed(f: Feature, why: str) -> None:
-    """The stop written into f's status in one hold, as `loop.stop` writes it, and nothing pushed: a stop whose push
+    """The stop written into f's status in one hold, as `stops.stop` writes it, and nothing pushed: a stop whose push
     failed."""
     with f.hold() as status:
         status["stopped"] = {
@@ -357,7 +357,7 @@ def test_a_retry_of_what_this_box_does_not_hold_is_refused_or_released(
 
         # Another box takes the line of a feature stopped here under a new claim, and stops a spec this box never
         # held; no tick runs after.
-        _ = loop.stop(box.feature(lost), "blocked", "kit stops it here")
+        _ = stops.stop(box.feature(lost), "blocked", "kit stops it here")
         assert (box.line(lost) or [])[:3] == [BOX, "stopped", claims[lost]]
         box.set_line(
             {
@@ -430,7 +430,7 @@ def test_a_retry_reaches_the_holder_past_a_stale_status_here(
     try:
         # This box takes the spec and stops it; another box then holds the line, stopped under its own claim.
         _ = box.tick()
-        _ = loop.stop(box.feature(stale), "blocked", "kit stops it here")
+        _ = stops.stop(box.feature(stale), "blocked", "kit stops it here")
         status = box.status(stale)
         box.set_line({stale: [OTHER_BOX, "stopped", OTHER_CLAIM, "its", "why"]})
 
@@ -461,7 +461,7 @@ def test_a_retry_reaches_the_holder_past_a_status_here_that_owes_its_record(
         f = box.feature(owed)
         with f.hold() as held:
             held["finishing"] = loop.FINISHING_STARTS
-        loop._stop_finishing(f, loop.FINISHING_STARTS)  # pyright: ignore[reportPrivateUsage]
+        stops.stop_finishing(f, loop.FINISHING_STARTS)
         status = box.status(owed)
         box.set_line({owed: [OTHER_BOX, "stopped", OTHER_CLAIM, "its", "why"]})
 
diff --git a/tests/test_land_edges.py b/tests/test_land_edges.py
index afcce58b..2009e16a 100644
--- a/tests/test_land_edges.py
+++ b/tests/test_land_edges.py
@@ -302,7 +302,7 @@ def test_a_remote_that_never_answers_is_a_wait(
     answer = land.land(w)
     words = answer.split()
     assert words[0] == "wait" and words[2] == "remote" and MOVER in answer, answer
-    until = stops._moment(words[1])  # pyright: ignore[reportPrivateUsage]
+    until = stops.moment(words[1])
     assert until is not None, answer
     assert abs(until - time.time() - land.LEASE_HOURS * 3600) < 600, answer
     assert _main(remote) == main
@@ -341,8 +341,8 @@ def test_a_remote_that_never_answers_is_a_wait(
     assert not w.folder.exists()
     freed = _landing(remote)
     assert freed is not None and freed[1] == "free", freed
-    assert "cannot-land" in loop.STOPS
-    assert loop.STOPS is ledger.STOPS is stops.STOPS
+    assert "cannot-land" in ledger.STOPS
+    assert stops.STOPS is ledger.STOPS
 
 
 def test_a_move_under_the_lease_stops_and_a_lease_left_behind_goes_stale(
diff --git a/tests/test_ledger_contract.py b/tests/test_ledger_contract.py
index 23068ddb..575e9aaa 100644
--- a/tests/test_ledger_contract.py
+++ b/tests/test_ledger_contract.py
@@ -34,7 +34,7 @@ from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
     _Walk,  # pyright: ignore[reportPrivateUsage]
 )
 
-from rudnik import conf, feature, loop, order, plan
+from rudnik import conf, feature, order, plan
 
 LANDS = "001-it-lands"
 STOPS = "002-it-stops"
@@ -150,7 +150,7 @@ def test_every_record_of_a_whole_walk_fits_the_contract(
             feature.log(box.name, STOPS, "gate", seconds=1)
         with pytest.raises(ValueError):
             held.log("stop", code="other", why="the test's own stop", round=0)
-        assert "other" not in loop.STOPS
+        assert "other" not in ledger.STOPS
         assert feature.records(box.name) == records
     finally:
         _end_ours(box.tmp)
diff --git a/tests/test_module_budget.py b/tests/test_module_budget.py
index 7eab8229..e836bb74 100644
--- a/tests/test_module_budget.py
+++ b/tests/test_module_budget.py
@@ -7,7 +7,7 @@ from pathlib import Path
 
 import pytest
 
-from rudnik import ledger, loop, stops
+from rudnik import ledger, stops
 
 ROOT = Path(__file__).resolve().parent.parent
 CAP = 400
@@ -212,8 +212,8 @@ def test_the_core_imports_one_way_and_the_ledger_owns_its_codes(tmp_path: Path)
     ]
     assert not [n for n in inside if isinstance(n, (ast.Import, ast.ImportFrom))]
     assert graph["rudnik.ledger"] == set()
-    assert loop.STOPS is ledger.STOPS is stops.STOPS and "blocked" in loop.STOPS
-    assert loop.WAITS is ledger.WAITS is stops.WAITS and "paused" in loop.WAITS
+    assert stops.STOPS is ledger.STOPS and "blocked" in ledger.STOPS
+    assert stops.WAITS is ledger.WAITS and "paused" in ledger.WAITS
     ledger.check("stop", {"code": "blocked", "why": "", "round": 1})
     with pytest.raises(ValueError, match="paused"):
         ledger.check("stop", {"code": "paused", "why": "", "round": 1})
diff --git a/tests/test_report.py b/tests/test_report.py
index 0c08cb16..9a02fa16 100644
--- a/tests/test_report.py
+++ b/tests/test_report.py
@@ -54,12 +54,14 @@ from rudnik import (
     detect,
     feature,
     gate,
+    ledger,
     loop,
     order,
     project,
     quota,
     review,
     seats,
+    stops,
 )
 from rudnik.verbs import doctor
 from rudnik.verbs.version import declared_version
@@ -88,7 +90,7 @@ PUNCTUATION = string.punctuation + "–—·…“”‘’"
 NUMBER = re.compile(r"\d+(?:[.,:/-]\d+)*")
 PARTS = re.compile(r"[^0-9a-z]+")
 # Words of the ledger: a line that holds one is about a spec or a stop, and two reports of one ledger agree on it.
-LEDGER_WORDS = {"spec", "rounds", *loop.WAITS, *loop.STOPS}
+LEDGER_WORDS = {"spec", "rounds", *ledger.WAITS, *ledger.STOPS}
 
 # The markers, one a source. Each is a word no report of the kit's own words can hold.
 BOX_WORD = "qxboxname"
@@ -467,7 +469,7 @@ def test_a_private_word_planted_in_every_source_reaches_no_report(
     home = tmp_path / HOME_WORD
     home.mkdir()
     monkeypatch.setattr(socket, "gethostname", lambda: BOX_WORD)
-    monkeypatch.setattr(loop, "BOX", BOX_WORD)
+    monkeypatch.setattr(stops, "BOX", BOX_WORD)
     read = detect._text  # pyright: ignore[reportPrivateUsage]
     monkeypatch.setattr(
         detect,
diff --git a/tests/test_split_plugins_md.py b/tests/test_split_plugins_md.py
index 33d7cad7..6c710fc6 100644
--- a/tests/test_split_plugins_md.py
+++ b/tests/test_split_plugins_md.py
@@ -28,8 +28,8 @@ LEDGER_TABLE = """\
   | `call` | `role`, `seat`, `model`, `family`, `state` (the call's end state), `seconds` |
   | `gate` | `verdict` (first word of the gate's line, e.g. `green`), `seconds` |
   | `review` | `verdict`, `blocking`, `model`, `family` |
-  | `wait` | `code` (in `loop.WAITS`), `why`, `until` (epoch seconds, or null) |
-  | `stop` | `code` (in `loop.STOPS`), `why`, `round` |
+  | `wait` | `code` (in `ledger.WAITS`), `why`, `until` (epoch seconds, or null) |
+  | `stop` | `code` (in `ledger.STOPS`), `why`, `round` |
   | `landed` | `commit`, `claim`, `rounds`, `authors`, `reviewer`, `waited` |
   | `cut` | `specs`, `question` |
 """
diff --git a/tests/test_status.py b/tests/test_status.py
index d62651b6..e7834d44 100644
--- a/tests/test_status.py
+++ b/tests/test_status.py
@@ -22,7 +22,7 @@ for path in (HERE, ROOT):
 import kit  # pyright: ignore[reportImplicitRelativeImport]
 from test_steps import VENDOR_PREFIXES  # pyright: ignore[reportImplicitRelativeImport]
 
-from rudnik import cli, conf, feature, loop, quota
+from rudnik import cli, conf, feature, quota, stops
 
 MINE = "upper-mine"
 OTHER = "lower-mine"
@@ -92,7 +92,7 @@ def _project(
 
 
 def _stopped(project: str, spec: str, sha: str, claim: str, why: str) -> None:
-    """A feature this box holds, stopped by loop.stop's shape in its status."""
+    """A feature this box holds, stopped by stops.stop's shape in its status."""
     f = feature.start(project, spec, sha, claim)
     with f.hold() as status:
         status["round"] = 2
@@ -161,7 +161,7 @@ def test_status_puts_the_users_stops_first_and_explains_every_wait(
     _fake(tmp_path, "claude")
     _fake(tmp_path, "codex")
 
-    box = loop.BOX
+    box = stops.BOX
     specs = {
         OLD: _spec("src/gear.py"),
         HALT: _spec("src/hoist.py"),
diff --git a/tests/test_stop_by_hand.py b/tests/test_stop_by_hand.py
index 4d90ccb3..fdb858ed 100644
--- a/tests/test_stop_by_hand.py
+++ b/tests/test_stop_by_hand.py
@@ -40,7 +40,7 @@ from test_unfinished_stops import (  # pyright: ignore[reportImplicitRelativeImp
     _ledger_back,  # pyright: ignore[reportPrivateUsage]
 )
 
-from rudnik import cli, conf, loop, order
+from rudnik import children, cli, conf, order
 from rudnik.feature import Status
 
 WHY = "wrong idea"
@@ -108,7 +108,7 @@ def _stepping(box: _Walk, spec: str) -> list[int]:
     tail = f" step {box.name} {spec}"
     return [
         pid
-        for pid, (state, _, command) in loop.ps_listing().items()
+        for pid, (state, _, command) in children.ps_listing().items()
         if command.endswith(tail) and not state.startswith("Z")
     ]
 
@@ -294,7 +294,7 @@ def test_stop_by_hand_ends_the_child_when_publishing_fails_or_adoption_is_late(
         assert code == 0, said
         assert _ended(*running[late]), (running[late], _stepping(box, late))
         assert _stepping(box, late) == []
-        loop._adopt(f, dict(record), pid, loop.ps_listing())  # pyright: ignore[reportPrivateUsage]
+        children.adopt(f, dict(record), pid, children.ps_listing())
         status = f.status
         assert _no_child(status), status
         assert box.stopped(late).get("code") == "by-hand", status
diff --git a/tests/test_stops.py b/tests/test_stops.py
index 36d5aba0..45e3ed23 100644
--- a/tests/test_stops.py
+++ b/tests/test_stops.py
@@ -44,7 +44,7 @@ from test_loop import (  # pyright: ignore[reportImplicitRelativeImport]
     _until,  # pyright: ignore[reportPrivateUsage]
 )
 
-from rudnik import cli, conf, loop, order, plan
+from rudnik import cli, conf, loop, order, plan, stops
 from rudnik.feature import Feature, Status
 
 SLOTS = 20
@@ -668,7 +668,7 @@ def test_a_stop_names_its_cause(
         # A code outside the list raises, and stops nothing.
         f = box.feature(red)
         with pytest.raises((ValueError, LookupError, cli.Refused)):
-            loop.stop(f, "nonsense", "no such cause")
+            stops.stop(f, "nonsense", "no such cause")
         assert f.status.get("stopped") is None, f.status
 
         # `red x` at gated at rounds 0 to 2, `building` between: the third stops as `rounds` at round 2, naming it,
diff --git a/tests/test_unfinished_stops.py b/tests/test_unfinished_stops.py
index a564a850..ab0522c4 100644
--- a/tests/test_unfinished_stops.py
+++ b/tests/test_unfinished_stops.py
@@ -35,7 +35,7 @@ from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
     _Walk,  # pyright: ignore[reportPrivateUsage]
 )
 
-from rudnik import cli, conf, feature, loop, order
+from rudnik import cli, conf, feature, order, stops
 
 REFUSED = "001-a-stop-the-remote-refused"
 UNRECORDED = "002-a-stop-the-ledger-would-not-take"
@@ -113,7 +113,7 @@ def test_an_unfinished_stop_is_finished_and_a_landed_one_keeps_its_folder(
         box.set_line({RETAKEN: [BOX, "building", ANOTHER_CLAIM]})
         before = box.main()
         with contextlib.suppress(cli.Refused, order.Lost, OSError):
-            loop.stop(box.feature(RETAKEN), "blocked", "taken again under another")
+            stops.stop(box.feature(RETAKEN), "blocked", "taken again under another")
         assert box.main() == before
         assert box.line(RETAKEN) == [BOX, "building", ANOTHER_CLAIM]
         assert box.records(RETAKEN, "stop") == []
@@ -121,7 +121,7 @@ def test_an_unfinished_stop_is_finished_and_a_landed_one_keeps_its_folder(
         # A stop made while the remote refuses pushes: it stands in the status, and the line still says building.
         (box.control / "refuse-push").touch()
         with contextlib.suppress(cli.Refused, OSError):
-            loop.stop(box.feature(REFUSED), "blocked", WHY_REFUSED)
+            stops.stop(box.feature(REFUSED), "blocked", WHY_REFUSED)
         (box.control / "refuse-push").unlink()
         held = box.stopped(REFUSED)
         assert held.get("code") == "blocked", held
@@ -132,7 +132,7 @@ def test_an_unfinished_stop_is_finished_and_a_landed_one_keeps_its_folder(
         # A stop made while a folder stands where the ledger was: the line says stopped, and no record could be written.
         _ledger_away(box)
         with contextlib.suppress(cli.Refused, OSError):
-            loop.stop(box.feature(UNRECORDED), "blocked", WHY_UNRECORDED)
+            stops.stop(box.feature(UNRECORDED), "blocked", WHY_UNRECORDED)
         stopped_words = {
             REFUSED: [BOX, "stopped", claims[REFUSED], *WHY_REFUSED.split()],
             UNRECORDED: [BOX, "stopped", claims[UNRECORDED], *WHY_UNRECORDED.split()],
diff --git a/tests/test_update_trial.py b/tests/test_update_trial.py
index 4a13fd32..095ba218 100644
--- a/tests/test_update_trial.py
+++ b/tests/test_update_trial.py
@@ -25,12 +25,12 @@ from test_update_release import (  # pyright: ignore[reportImplicitRelativeImpor
     Box,
 )
 
-from rudnik import cli, loop
+from rudnik import cli, stops
 
 PROJECT = "demo"
 CARDS = "refs/rudnik/card/"
 EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
-HERE_BOX = "mbox"  # this box's name, loop.BOX, for the walk
+HERE_BOX = "mbox"  # this box's name, stops.BOX, for the walk
 FIRST = "aa-11111111"  # sorts before this home's `<box>-<id>`
 LAST = "zz-22222222"  # sorts after it
 
@@ -52,7 +52,7 @@ def test_one_box_tries_a_release_first_and_the_others_follow_its_card(
     monkeypatch.setattr(os, "execv", lambda path, args: execs.append((path, args)))  # pyright: ignore[reportUnknownLambdaType]
     monkeypatch.setattr(os, "_exit", exits.append)
     monkeypatch.setattr(sys, "argv", ["rudnik", "run"])
-    monkeypatch.setattr(loop, "BOX", HERE_BOX)
+    monkeypatch.setattr(stops, "BOX", HERE_BOX)
 
     def card(name: str, kit_word: str, ago: int = 0, **more: object) -> None:
         """A card on the remote as the board's tick writes it: an empty-tree commit of one JSON object at refs/rudnik/card/<name>."""
diff --git a/tests/test_waits.py b/tests/test_waits.py
index 12fec88f..df9522af 100644
--- a/tests/test_waits.py
+++ b/tests/test_waits.py
@@ -41,7 +41,7 @@ from test_stops import (  # pyright: ignore[reportImplicitRelativeImport]
     _Walk,  # pyright: ignore[reportPrivateUsage]
 )
 
-from rudnik import cli, conf, ledger, loop, order, project, quota
+from rudnik import cli, conf, ledger, loop, order, project, quota, stops
 from rudnik.feature import Feature
 
 FAR = 7200  # a timed wait W keeps while M walks
@@ -160,7 +160,7 @@ def test_a_wait_goes_on_by_itself_and_keeps_the_count(
             TURNS, 3
         )
         with pytest.raises((ValueError, LookupError, cli.Refused)):
-            loop.wait(w, "nonsense", "no such cause")
+            stops.wait(w, "nonsense", "no such cause")
         assert box.records(settled, "wait") == [], box.records(settled, "wait")
 
         # A time as Unix seconds and the same moment as ISO Z set the same `until`; each new code is one record.
@@ -279,7 +279,7 @@ def test_a_wait_goes_on_by_itself_and_keeps_the_count(
                 f"{code}:"
             ), held
             assert w.status.get("wait") is None, w.status
-            loop.lift(w, "")
+            stops.lift(w, "")
         # `remote` with no time, once its past waits fill its clock: the backoff is its until, and it stops too.
         with w.hold() as status:
             waited = status.get("waited")
@@ -320,7 +320,7 @@ def test_a_wait_goes_on_by_itself_and_keeps_the_count(
 
         # A retry keeps the round and the turns: the round stays 2, and the next round is the cap again.
         r = box.feature(kinds["rounds"])
-        loop.lift(r, "")
+        stops.lift(r, "")
         assert r.status.get("round") == 2 and r.status.get("step") == "building", (
             r.status
         )
@@ -337,7 +337,7 @@ def test_a_wait_goes_on_by_itself_and_keeps_the_count(
             + "\nMended: the check is named.\n"
         )
         _to_main(box, {spec_file: mended})
-        loop.lift(r, "")
+        stops.lift(r, "")
         _turn(r, TURNS["rounds"][1])
         assert r.status.get("stopped") is None and r.status.get("round") == 1, r.status
         _turn(r, TURNS["rounds"][1])
diff --git a/tests/test_workers_parts.py b/tests/test_workers_parts.py
index 80589c81..ad32c10b 100644
--- a/tests/test_workers_parts.py
+++ b/tests/test_workers_parts.py
@@ -30,7 +30,7 @@ for path in (HERE, ROOT):
 
 import kit
 
-from rudnik import cli, conf, loop, project
+from rudnik import children, cli, conf, project
 
 TICKS = "rudnik.ticks"
 CLAIM = "0a1b2c3d"
@@ -239,10 +239,10 @@ def test_a_posted_part_is_answered_once_and_leaves_no_refs(
     pid = int((folder / "child").read_text(encoding="utf-8").split()[0])
 
     def exited() -> bool:
-        state = loop.ps_listing().get(pid, ("", "", ""))[0]
-        return not state or state.startswith(loop.ZOMBIE)
+        state = children.ps_listing().get(pid, ("", "", ""))[0]
+        return not state or state.startswith(children.ZOMBIE)
 
-    _until("its child's exit", exited, lambda: loop.ps_listing().get(pid))
+    _until("its child's exit", exited, lambda: children.ps_listing().get(pid))
 
     assert parts.answers(name, posted) == {
         xs[0]: (True, "green"),
diff --git a/tests/test_workers_spread.py b/tests/test_workers_spread.py
index afe3953a..42156152 100644
--- a/tests/test_workers_spread.py
+++ b/tests/test_workers_spread.py
@@ -31,7 +31,7 @@ for path in (HERE, ROOT):
 
 import kit
 
-from rudnik import cli, conf, feature, loop, project
+from rudnik import children, cli, conf, feature, project
 
 TICKS = "rudnik.ticks"
 SPEC = "200-a-spread-spec"
@@ -312,8 +312,8 @@ def _an_idle_box_answers_the_far_half(walk: Walk, merge: str) -> None:
     pid = int((folder / "child").read_text(encoding="utf-8").split()[0])
     deadline = time.monotonic() + WAIT_SECONDS
     while (
-        state := loop.ps_listing().get(pid, ("", "", ""))[0]
-    ) and not state.startswith(loop.ZOMBIE):
+        state := children.ps_listing().get(pid, ("", "", ""))[0]
+    ) and not state.startswith(children.ZOMBIE):
         assert time.monotonic() < deadline, ("its child's exit", state)
         time.sleep(0.2)
     log = (folder / x / "gate.log").read_text(encoding="utf-8")
```
