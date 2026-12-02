# 367 — The loop proves a release in a child and never waits for it

## What
The update plug-in's loop pass proves a new release inline: `tick` → `_guarded` → `_pass` → `_prove` → `_tests` runs the
release's install, doctor and own suite (up to `CHECKS` = 2 runs, each bounded by `TESTS_SECONDS` = 3600) in the loop's own
process. While it runs, the loop ticks nothing: on the three-VM rehearsal fleet (2 Dec 2026, VM times UTC) b2's loop did not
tick 05:46–05:58 (v0.3.2's proof) or 05:58–06:13 (v0.3.3's, two runs of about 14 minutes). Its beat went silent, so the board
and b1 freed its claim on 003-reverse-top-words three times (05:35:44, 05:41:44, 05:58:11), and the third free stopped the
spec (`stop`, code `by-hand`, "freed 3", 06:13:39). A proof must never cost a box its claims.

After this spec the loop never proves inline:
1. `_pass` takes `in_loop`. In the loop, a newest tag with no proof is not proved there: `_pass` returns that tag and logs
   nothing. It returns None in every other case.
2. `_guarded`, once the `with` block has let the update lock go, starts `rudnik update` as a child through the new
   `children.start(argv, cwd, log)` in `<state>/update`, its output appended to `<state>/update/pass.log`, and prints
   `update: <tag> is proved by a child, its output in pass.log`. The child is a by-hand pass: it takes the lock, stamps and
   proves as `rudnik update` does today. Starting it after the lock is let go means the child never finds the lock held by
   its own parent. A loop tick within the child's proof sees a fresh stamp, or the held lock, and does nothing, as today.
3. A by-hand pass whose proof says `proved` dates the stamp `PASS_SECONDS` back, so the loop's next tick (20 s on) switches
   the proved release rather than an hour later (zero waiting). A `rejected` or `not-yet` proof keeps the fresh stamp, as today.
4. The switch stays in the loop: `_trial`, `_switch` and the put-back are unchanged.

`children.start` is the one place a tick starts a child of its own session: `children.spawn` (a step), rudnik/ticks/plan.py's
`_start` (a cut), the night plug-in's `start` and the workers plug-in's part start each had their own `Popen` and their own
list of children to reap; they now call `children.start`, whose child goes on `children._started`, which `loop.tick` already
reaps first on each tick (`children.reap()`). plan.py, night and workers lose their lists and their reap lines. The workers'
part child now runs in its part folder (`<state>/<project>/workers/<part>`) rather than the loop's cwd.

A child runs in a folder other than its parent's cwd, and `conf._home_path` reads RUDNIK_STATE and RUDNIK_CONFIG as given,
so a relative one would name another folder in the child (another state, config and update lock). `children.start` hands
the child the parent's environment with each of the two that is set made absolute against the parent's cwd
(`Path(value).absolute()`, as conf would read it there; no `~` expansion, which conf does not do either); every other
variable passes as it is. Every child `children.start` starts reads the same folders as the process that started it.

rudnik/ grows by 3 lines (children.py +15, ticks/plan.py -12): granted by
tests/grants/367-the-loop-proves-a-release-in-a-child-and-never-waits-for-it.txt, `rudnik +3`.

The change is exactly the diff below (tried on rudnik-core b33e5251, which main eb9e0ed2 leaves unchanged in these files:
tests/test_update_switch.py's `test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one` fails at the base
with `AssertionError: update: v0.2.0 proved; the loop switches it` (the loop proved inline), fails without `env=env` with
`AssertionError: [['update', 'fresh-state']]` (the child got the relative path) and passes with the change, three runs of
three; tests/test_update_*.py,
tests/test_loop*.py, tests/test_night.py, tests/test_plan*.py, tests/test_steps*.py, tests/test_workers*.py,
tests/test_role_cut_off.py, tests/test_spec*.py, tests/test_module_budget.py and tests/test_privacy*.py pass, 104 tests;
ruff check and format clean).

## Acceptance
- [x] tests/test_update_switch.py's `test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one`, in its fresh
  state folder with v0.2.0 unproved, named by a relative RUDNIK_STATE (`fresh-state`, the test's cwd its tmp folder): a loop
  tick prints `update: v0.2.0 is proved by a child`, makes no uv call, runs no doctor, logs nothing to log.jsonl, neither
  switches nor exits, and the stand-in `rudnik` first on PATH runs once with the argument `update` and RUDNIK_STATE the
  fresh state folder's absolute path. `rudnik update` by hand then proves v0.2.0, and the next loop tick, with the stamp not
  aged, switches to it (`os.execv` of the installed rudnik, logged `switched`); the stand-in ran that one time only. It
  fails at the base, and with `children.start` passing no `env`.
- [x] tests/test_update_*.py, tests/test_loop*.py, tests/test_night.py, tests/test_plan*.py, tests/test_steps*.py,
  tests/test_workers*.py, tests/test_module_budget.py, tests/test_privacy*.py and tests/test_spec*.py pass; `ruff check` and
  `ruff format --check` are clean.

## Inputs
- what: the kit's newest origin release tag with no proof on this box, met by the loop's hourly update pass
- from: the kit's checkout (`_tags`, `_newest`) and `<state>/update/<tag>/proved`

## Files
- rudnik/children.py
- rudnik/ticks/plan.py
- plugins/update/rudnik_update/__init__.py
- plugins/night/rudnik_night/__init__.py
- plugins/workers/rudnik_workers/__init__.py
- tests/test_update_switch.py
- tests/grants/367-the-loop-proves-a-release-in-a-child-and-never-waits-for-it.txt

## Depends on

## Out of scope
- A proof that hangs past its bounds: `_run`'s and `_tests`' timeouts bound the child as they bound a by-hand pass.
- Showing the child's progress on the board; pass.log and log.jsonl hold it.
- The board's or a peer's claim free timing (spec 173/187): a loop that ticks keeps its beat, which is the fix.

## Exactly
Against main b33e5251.
```diff
diff --git i/plugins/night/rudnik_night/__init__.py w/plugins/night/rudnik_night/__init__.py
index 406c7ca6..89ec285c 100644
--- i/plugins/night/rudnik_night/__init__.py
+++ w/plugins/night/rudnik_night/__init__.py
@@ -6,12 +6,11 @@ Spec 95.
 import json
 import re
 import shutil
-import subprocess
 import tempfile
 import time
 from pathlib import Path
 
-from rudnik import cli, conf, gate, order, project, stops
+from rudnik import children, cli, conf, gate, order, project, stops
 
 NIGHT = "refs/rudnik/night/"
 GREEN = NIGHT + "green"
@@ -33,8 +32,6 @@ LOG = "night.log"
 LISTED = "%(refname) %(objectname) %(contents:subject)"
 RUN_WORDS = 4  # run <project> <date> <record sha>
 Judged = dict[str, str]  # the gate's line on each sha of main checked tonight
-# Every child this process started and has not reaped.
-_started: list[subprocess.Popen[bytes]] = []
 
 
 def now() -> float:
@@ -44,7 +41,6 @@ def now() -> float:
 
 def tick(name: str) -> None:
     """Take today's night when it is due and no box has it, and start the child that checks main; never wait for it."""
-    _started[:] = [child for child in _started if child.poll() is None]
     project.fetch(name)
     started = now()
     local = time.localtime(started)  # the box's local date and time of day
@@ -77,16 +73,7 @@ def start(argv: list[str]) -> None:
     folder; never waited for: a child that dies leaves its record running, and the three-hour takeover runs it again."""
     folder = conf.state_dir() / argv[3] / "night"
     folder.mkdir(parents=True, exist_ok=True)
-    with (folder / LOG).open("ab") as log:
-        child = subprocess.Popen(
-            argv,
-            cwd=folder,
-            stdin=subprocess.DEVNULL,
-            stdout=log,
-            stderr=subprocess.STDOUT,
-            start_new_session=True,
-        )
-    _started.append(child)
+    _ = children.start(argv, folder, folder / LOG)
 
 
 def run(name: str, date: str, taken: str) -> None:
diff --git i/plugins/update/rudnik_update/__init__.py w/plugins/update/rudnik_update/__init__.py
index 7dc6c0cc..4e3bcbbe 100644
--- i/plugins/update/rudnik_update/__init__.py
+++ w/plugins/update/rudnik_update/__init__.py
@@ -8,6 +8,8 @@ rudnik-board.service, so the board runs the kit installed rather than the one it
 proved only when its own tests pass in the sandbox, as the gate runs a project's (spec 341). A switched kit whose loop
 faults soon after the switch is put back by the loop itself (spec 342).
 `rudnik update --again <tag>` takes a rejected tag out of rejected, so the next pass proves it again (spec 349).
+The loop never proves a release itself: its pass starts `rudnik update` as a child in its own session and goes on
+(spec 367).
 """
 
 import fcntl
@@ -26,7 +28,7 @@ from importlib import metadata
 from pathlib import Path
 from urllib.parse import unquote, urlparse
 
-from rudnik import cli, conf, feature, project, sandbox
+from rudnik import children, cli, conf, feature, project, sandbox
 from rudnik.verbs.service import UNITS
 from rudnik.verbs.version import declared_version
 
@@ -35,6 +37,7 @@ GIT_SECONDS = 120
 INSTALL_SECONDS = 600
 SWITCH_SECONDS = 300
 PASS_SECONDS = 3600
+PASS_LOG = "pass.log"  # <state>/update/pass.log: the output of the proofs the loop started as children (spec 367)
 # How long another box runs a release clean, as this box saw it on the board, before this box takes it (spec 273).
 TRIAL_SECONDS = 3600
 BOARD_SECONDS = 60
@@ -116,10 +119,15 @@ def _guarded(in_loop: bool, switch: bool = False, back: bool = False) -> int:
                     return 0
                 raise CannotRun("another pass is running") from err
             (folder / "stamp").touch()
+            owed = None
             if back:
                 _put_back(checkout, folder)
             else:
-                _pass(checkout, folder, switch)
+                owed = _pass(checkout, folder, switch, in_loop)
+        # Started once the lock is let go, so the child takes it (spec 367).
+        if owed is not None:
+            _ = children.start(["rudnik", "update"], folder, folder / PASS_LOG)
+            print(f"update: {owed} is proved by a child, its output in {PASS_LOG}")
     except CannotRun as why:
         print(f"update: {why}")
         return cli.EXIT_REFUSED
@@ -181,25 +189,33 @@ def _source(dist: metadata.Distribution) -> Path | None:
     return Path(unquote(url.path)).resolve() if url.scheme == "file" else None
 
 
-def _pass(checkout: Path, folder: Path, switch: bool) -> None:
+def _pass(checkout: Path, folder: Path, switch: bool, in_loop: bool) -> str | None:
+    """The pass; in the loop, the tag a child is to prove, which the loop's own process never does (spec 367)."""
     running = declared_version()
     tags = _tags(checkout)
     tag = _newest(tags, folder, running)
     if tag is None:
         result, line = "none", f"v{running} is the newest"
     elif not _proved(folder / tag):
+        if in_loop:
+            return tag
         result, line = _prove(checkout, folder / tag, tag)
+        # The loop's next tick switches it, not an hour on (spec 367).
+        if result == "proved":
+            then = time.time() - PASS_SECONDS
+            os.utime(folder / "stamp", (then, then))
     elif switch and f"v{running}" not in tags:
         result, line = "waiting", f"{tag} proved; no v{running} on origin to put back"
     elif switch and not _busy():
         waits = _trial(folder, tag)
         if waits is None:
             _switch(checkout, folder, running, tag)
-            return
+            return None
         result, line = "waiting", f"{tag} proved; {waits}"
     else:
         result, line = "waiting", f"{tag} proved; the loop switches it"
     _say(folder, running, tag, result, line)
+    return None
 
 
 def _put_back(checkout: Path, folder: Path) -> None:
diff --git i/plugins/workers/rudnik_workers/__init__.py w/plugins/workers/rudnik_workers/__init__.py
index 2b287bb8..fefea59b 100644
--- i/plugins/workers/rudnik_workers/__init__.py
+++ w/plugins/workers/rudnik_workers/__init__.py
@@ -2,10 +2,8 @@
 
 import json
 import re
-import subprocess
 import time
 from pathlib import Path
-from subprocess import DEVNULL, STDOUT
 
 from rudnik import children, cli, conf, feature, gate, project, stops
 
@@ -18,7 +16,6 @@ IDENTITY = ("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost")
 MAIN_LOG = ("log", "-g", "--format=%H", "refs/remotes/origin/main")  # every move of it
 PAUSES_SECONDS = (1, 2, 4, 0)  # after the push and each of its three retries
 NO_PROCESS = (children.ZOMBIE, "", "")
-_children_to_reap: list[subprocess.Popen[bytes]] = []
 
 
 def _git(name: str, *args: str) -> str:
@@ -71,7 +68,6 @@ def _idle() -> bool:
 
 def tick(name: str) -> None:
     """On an idle box, take the oldest free part on the remote and start its child."""
-    _children_to_reap[:] = [c for c in _children_to_reap if c.poll() is None]
     with conf.locked(conf.state_dir() / "workers"):  # idle, take, record: one box-wide
         _take(name)
 
@@ -88,11 +84,7 @@ def _take(name: str) -> None:
     folder = conf.state_dir() / name / "workers"
     (folder / x).mkdir(parents=True, exist_ok=True)
     argv = ["rudnik", "workers", "part", name, x]
-    with (folder / x / "child.log").open("ab") as log:
-        child = subprocess.Popen(
-            argv, stdin=DEVNULL, stdout=log, stderr=STDOUT, start_new_session=True
-        )
-    _children_to_reap.append(child)
+    child = children.start(argv, folder / x, folder / x / "child.log")
     started = children.ps_listing().get(child.pid, NO_PROCESS)[1]
     conf.write_atomic(folder / "child", f"{child.pid} {started}")
 
diff --git i/rudnik/children.py w/rudnik/children.py
index 3351d0c9..89a55515 100644
--- i/rudnik/children.py
+++ w/rudnik/children.py
@@ -16,6 +16,8 @@ PS_SECONDS = 30
 ZOMBIE = "Z"
 LSTART_WORDS = 5  # Thu Nov 13 10:00:00 2026
 ROW_WORDS = 4  # pid ppid pgid stat
+# Read against the cwd when relative (conf._home_path): a child started in another folder is given them absolute.
+HOME_VARIABLES = ("RUDNIK_STATE", "RUDNIK_CONFIG")
 
 # Every child this process started and has not reaped.
 _started: list[subprocess.Popen[bytes]] = []
@@ -111,18 +113,31 @@ def gating(listing: Listing) -> bool:
 
 
 def spawn(f: Feature, log: Path) -> int:
-    """Start `rudnik step <project> <spec>` for f in its own session, its output appended to log; its pid."""
+    """Start `rudnik step <project> <spec>` for f; its pid."""
+    return start(["rudnik", "step", f.project, f.spec], f.folder, log).pid
+
+
+def start(argv: list[str], cwd: Path, log: Path) -> subprocess.Popen[bytes]:
+    """Start argv in cwd in its own session, stdin closed, its output appended to log, RUDNIK_STATE and RUDNIK_CONFIG
+    made absolute against this process's cwd so they name the folders they name here; never waited for: the loop's
+    next tick reaps it (spec 367)."""
+    env = os.environ | {
+        name: str(Path(os.environ[name]).absolute())
+        for name in HOME_VARIABLES
+        if os.environ.get(name)
+    }
     with log.open("ab") as out:
         child = subprocess.Popen(
-            ["rudnik", "step", f.project, f.spec],
-            cwd=f.folder,
+            argv,
+            cwd=cwd,
+            env=env,
             stdin=subprocess.DEVNULL,
             stdout=out,
             stderr=subprocess.STDOUT,
             start_new_session=True,
         )
     _started.append(child)
-    return child.pid
+    return child
 
 
 def reap() -> None:
diff --git i/rudnik/ticks/plan.py w/rudnik/ticks/plan.py
index 31954010..6d7180a8 100644
--- i/rudnik/ticks/plan.py
+++ w/rudnik/ticks/plan.py
@@ -6,7 +6,6 @@ that dies in a start leaves a record, never a running cut with none. With no PLA
 """
 
 import json
-import subprocess
 from pathlib import Path
 
 from rudnik import children, conf, order, plan, project, split, take
@@ -16,14 +15,10 @@ CUT_LOG = "cut.log"
 DONE_BOX = "- [x] "
 MARK_HEAD, MARK_TAIL = "<!-- spec ", "-->"
 
-# Every cut child this process started and has not reaped.
-_started: list[subprocess.Popen[bytes]] = []
-
 
 def tick(name: str) -> None:
-    """Reap the cuts that exited; then, with a PLAN.md on main, start a cut when one is due and tick the lines
-    whose specs landed. A `ps` that fails starts no cut and raises, after the lines are ticked."""
-    _started[:] = [child for child in _started if child.poll() is None]
+    """With a PLAN.md on main, start a cut when one is due and tick the lines whose specs landed. A `ps` that fails
+    starts no cut and raises, after the lines are ticked."""
     text = project.show(name, plan.PLAN)
     if text is None and split.due(name) is None:
         return
@@ -98,16 +93,9 @@ def _named(text: bytes) -> tuple[int | None, str]:
 
 def _start(name: str, record: Path) -> None:
     conf.write_atomic(record, json.dumps({"starting": True}))
-    with (record.parent / CUT_LOG).open("ab") as log:
-        child = subprocess.Popen(
-            ["rudnik", "plan", name],
-            cwd=record.parent,
-            stdin=subprocess.DEVNULL,
-            stdout=log,
-            stderr=subprocess.STDOUT,
-            start_new_session=True,
-        )
-    _started.append(child)
+    child = children.start(
+        ["rudnik", "plan", name], record.parent, record.parent / CUT_LOG
+    )
     try:
         listing = children.ps_listing()
     except children.Cannot:
diff --git i/tests/grants/367-the-loop-proves-a-release-in-a-child-and-never-waits-for-it.txt w/tests/grants/367-the-loop-proves-a-release-in-a-child-and-never-waits-for-it.txt
new file mode 100644
index 00000000..bb265ebe
--- /dev/null
+++ w/tests/grants/367-the-loop-proves-a-release-in-a-child-and-never-waits-for-it.txt
@@ -0,0 +1 @@
+rudnik +3 a child started in a folder of its own is given RUDNIK_STATE and RUDNIK_CONFIG absolute
diff --git i/tests/test_update_switch.py w/tests/test_update_switch.py
index 0ca3e4db..0521e09e 100644
--- i/tests/test_update_switch.py
+++ w/tests/test_update_switch.py
@@ -16,6 +16,7 @@ import os
 import re
 import subprocess
 import sys
+import time
 import tomllib
 from pathlib import Path
 
@@ -41,7 +42,7 @@ PROJECT = "demo"
 FEATURE = "7-busy"
 
 _DECOY = """#!/bin/sh
-printf '%s\\n' "$0 $*" >> {runs}
+printf '%s\\n' "$0 $* $RUDNIK_STATE" >> {runs}
 exit 0
 """
 
@@ -275,17 +276,33 @@ def test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one(
     assert stand.doctor_runs()[runs:] == [] and execs == [] and exits == [], said
     assert box.log()[-1]["result"] == "none", box.log()
 
-    # In a fresh state folder, a green installed doctor: the switch logged, then os.execv of <UV_TOOL_BIN_DIR>/rudnik with
-    # the same arguments. The rudnik first on PATH never ran.
+    # Spec 367: in a fresh state folder the loop owes v0.2.0 a proof. Its tick proves nothing in the loop's own process (no
+    # uv call, no doctor run, no log line) but starts `rudnik update`, the rudnik first on PATH, and goes on.
     box.state = box.tmp / "fresh-state"
     box.updates = box.state / "update"
-    box.env["RUDNIK_STATE"] = str(box.state)
+    # Relative, read against the test's cwd: the child, started in <state>/update, is given it absolute.
+    box.env["RUDNIK_STATE"] = "fresh-state"
+    monkeypatch.chdir(box.tmp)
     box.state.mkdir()
     project(busy=False)
+    calls, runs = len(stand.uv_calls()), len(stand.doctor_runs())
+    said = tick()
+    assert "update: v0.2.0 is proved by a child" in said, said
+    assert stand.uv_calls()[calls:] == [] and stand.doctor_runs()[runs:] == [], said
+    assert box.log() == [] and execs == [] and exits == [], said
+    deadline = time.monotonic() + 30
+    # The stand-in's shell makes the file before it writes its line.
+    while time.monotonic() < deadline:
+        if decoy_runs.exists() and decoy_runs.read_text().endswith("\n"):
+            break
+        time.sleep(0.05)
+    child = [line.split()[1:] for line in decoy_runs.read_text().splitlines()]
+    assert child == [["update", str(box.state.resolve())]], child
+    # That child's pass (here `rudnik update` by hand) proves it; the loop's next tick, with no hour between, switches with
+    # a green installed doctor: the switch logged, then os.execv of <UV_TOOL_BIN_DIR>/rudnik with the same arguments.
     code, said = box.update(capsys)
     assert code == 0, said
     assert PROVED.format(tag="v0.2.0") in said, said
-    age()
     calls, runs, lines = len(stand.uv_calls()), len(stand.doctor_runs()), len(box.log())
     said = tick()
     (switch,) = tool_installs(calls)
@@ -302,7 +319,7 @@ def test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one(
     assert logged == "switched", execs
     assert exits == []
     assert len(box.log()) == lines + 1 and box.log()[-1]["result"] == "switched"
-    assert not decoy_runs.exists(), decoy_runs.read_text(encoding="utf-8")
+    assert len(decoy_runs.read_text(encoding="utf-8").splitlines()) == 1
     assert not any(
         box.checkout / EXTRA in mentioned(call) for call in stand.uv_calls()
     ), stand.uv_calls()
```
