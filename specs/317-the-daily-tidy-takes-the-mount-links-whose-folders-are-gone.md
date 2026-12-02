# 317 — the daily tidy takes the mount links whose folders are gone

## What
Every bind mount a run makes goes through the kit's own link to the folder (`rudnik/mounts.py` `_link_to`; the
rule above `MOUNT_LINKS` says why), kept in the private links folder `<temp>/rudnik-mounts-<uid>` (`_links_folder`). A
link is named by the hash of the folder's path and is never removed: when a feature's tree is removed after it lands, its
links stay, pointing nowhere. On a three-box fleet after four landed specs, 27 of the 30 links on one box pointed at
folders that were gone, and the folder only grows.

After this spec, the daily tidy (`rudnik/ticks/tidy.py` `tick`, spec 192) also calls the new `_links(now)` before its
stamp. `_links` takes the links folder from `mounts._links_folder()` (a box with no temporary folder outside the state,
`sweep.Cannot`, is left as it is) and, holding `conf.locked(links / mounts.MOUNT_LINKS_LOCK)`, removes each entry that
does not resolve (`not link.exists()`) and whose own lstat mtime is more than `DAY` old. A link whose folder is there
stays however old it is. An entry gone in between (`FileNotFoundError`) is skipped. The tick's docstring names spec 317.

A link a run has just been given is never taken. Today `_link_to` hands back an existing link that already points at the
folder without touching it, so a link made two days ago and given again a minute ago looks old (the review's stop,
rudnik/mounts.py:193-196). After this spec `_link_to` does all its work under the same lock (`MOUNT_LINKS_LOCK =
"links"`, the file `links.lock` inside the private links folder, a regular file the tidy keeps since it resolves), and
stamps a link it keeps now (`os.utime(link, follow_symlinks=False)`); a link it makes is new, so it is stamped now too.
Because the run's check-and-stamp and the tidy's check-and-unlink cannot interleave, either the run comes first and the
link is a day short of old, so it stays, or the tidy comes first and the run makes the link again. A run mounts within
the day it was given its link.

The change adds 21 lines under rudnik/ (6 in mounts.py, 15 in tidy.py), granted by
`tests/grants/317-the-daily-tidy-takes-the-mount-links-whose-folders-are-gone.txt`.

The change is exactly the diff below (tried on rudnik-core 4944ce1c: tests/test_tidy_links.py fails at the base with
`'gone'` left among the links, fails with the tidy alone (no `_link_to` stamp) with `'given'` taken, and passes with the
whole change; tests/test_loop.py, test_module_budget.py, test_sandbox.py, test_sandbox_edges.py, test_tree.py,
test_selinux_walks.py, test_rehearse.py, test_doctor.py, test_analysers_sandbox.py and test_gpu.py pass; ruff check and
format clean; `tools/privacy.py` clean on the three files).

## Acceptance
- [x] tests/test_tidy_links.py's new `test_the_daily_tidy_takes_a_mount_link_whose_folder_is_gone_a_day_on` passes. With
  the temporary folder the test's own, five folders are linked by `mounts._link_to` into
  `<temp>/rudnik-mounts-<uid>`; `gone`, `old` and `given` have their links' mtimes set two days back, then `given` is
  linked again (`_link_to` returns the same link); `gone`, `fresh` and `given` have their folders removed. After
  `tidy.tick("demo")` the links left are `kept`, `fresh`, `old` and `given`, and `kept` still points at its folder. A
  second tick the same day, with `fresh` aged two days, takes nothing (the tidy is once a day). It fails at the base,
  and it fails with the tidy change alone.
- [x] tests/test_loop.py (its tidy walks among them), tests/test_module_budget.py, tests/test_sandbox.py and
  tests/test_sandbox_edges.py (their mounts go through `_link_to`) pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: the links `mounts._link_to` makes and gives again, in the folder `mounts._links_folder` gives, with
  `tempfile.tempdir` the test's own folder.

## Files
rudnik/mounts.py
rudnik/ticks/tidy.py
tests/test_tidy_links.py
tests/grants/317-the-daily-tidy-takes-the-mount-links-whose-folders-are-gone.txt

## Depends on
-

## Out of scope
- Other temporary leftovers (`rudnik-analysers-*` scratch folders are TemporaryDirectory and go by themselves), old
  update trees under `<state>/update/`, and reporting leftovers as a fault.
- A staged link (`.<hash>.<hex>`) whose folder is there: it is taken only once its folder is gone, like any link.
- A run that waits more than a day between getting its link and mounting it.

## Exactly
```diff
diff --git i/rudnik/mounts.py w/rudnik/mounts.py
index edb98ab..6714bb4 100644
--- i/rudnik/mounts.py
+++ w/rudnik/mounts.py
@@ -22,6 +22,7 @@ CSV_SPECIAL = (",", '"', "\n", "\r")
 # A mount's source is the kit's own link to the folder, named by hex alone: a folder's name is text the runtime's
 # parser would read (docker refuses a value that ends in a space), so it never reaches the runtime.
 MOUNT_LINKS = "rudnik-mounts-{uid}"
+MOUNT_LINKS_LOCK = "links"  # held to give a run a link and to take one, so the tidy never takes a link just given
 TOOLS = (
     "/opt/rudnik-tools"  # where a run sees the kit's tools folder, read-only (spec 309)
 )
@@ -186,20 +187,25 @@ def _label_for_containers(folder: Path) -> None:
 
 
 def _link_to(folder: Path) -> Path:
-    """The kit's link to folder, named by the hash of its path; the kernel follows it when the bind is made."""
+    """The kit's link to folder, named by the hash of its path; the kernel follows it when the bind is made.
+
+    A link kept is stamped now, under the lock the daily tidy takes links under, which takes one a day old (spec 317).
+    """
     links = _links_folder()
     name = hashlib.sha256(os.fsencode(folder)).hexdigest()[:MOUNT_LINK_HEX]
     link = links / name
-    with suppress(FileNotFoundError):
-        if link.readlink() == folder:
-            return link
-    staged = links / f".{name}.{secrets.token_hex(6)}"
-    staged.symlink_to(folder, target_is_directory=True)
-    try:
-        staged.replace(link)
-    except OSError:
-        staged.unlink(missing_ok=True)
-        raise
+    with conf.locked(links / MOUNT_LINKS_LOCK):
+        with suppress(FileNotFoundError):
+            if link.readlink() == folder:
+                os.utime(link, follow_symlinks=False)
+                return link
+        staged = links / f".{name}.{secrets.token_hex(6)}"
+        staged.symlink_to(folder, target_is_directory=True)
+        try:
+            staged.replace(link)
+        except OSError:
+            staged.unlink(missing_ok=True)
+            raise
     return link
 
 
diff --git i/rudnik/ticks/tidy.py w/rudnik/ticks/tidy.py
index 6a3bdfd..2df9f29 100644
--- i/rudnik/ticks/tidy.py
+++ w/rudnik/ticks/tidy.py
@@ -4,15 +4,16 @@ import os
 import re
 import tempfile
 import time
+from contextlib import suppress
 
-from rudnik import cli, conf, feature, sandbox, stops, sweep, take
+from rudnik import cli, conf, feature, mounts, sandbox, stops, sweep, take
 
 DAY, LOG_DAYS, LEDGER_DAYS, LOG_MAX_BYTES = 86400, 14, 90, 50 * 1024 * 1024
 OURS = re.compile(r"(?:localhost/)?(rudnik:[0-9a-f]+)", re.ASCII)
 
 
 def tick(name: str) -> None:
-    """Once a day, old logs, ledger rows and unrecorded images go (spec 192); then stamp."""
+    """Once a day, old logs, ledger rows, unrecorded images and dead mount links go (specs 192, 317); then stamp."""
     state, now = conf.state_dir() / name, time.time()
     stamp, ledger = state / "tidy", state / feature.LEDGER
     if now - _at(stamp.read_bytes() if stamp.is_file() else b"", 0) < DAY:
@@ -30,6 +31,7 @@ def tick(name: str) -> None:
                 _ = handle.write(b"".join(kept) + tail)
             os.replace(handle.name, ledger)
     _images(name)
+    _links(now)
     moment = time.strftime(stops.ISO_Z, time.gmtime(now))
     _ = stamp.write_text(json.dumps({"at": moment}), encoding="utf-8")
 
@@ -58,3 +60,16 @@ def _images(name: str) -> None:
     gone = [n for n in names if (m := OURS.fullmatch(n)) and m[1] not in kept]
     if gone and (removed := ask(runtime, "rmi", *gone)).returncode != 0:
         take.say(name, f"tidy: {runtime} rmi: {removed.stderr.strip()}")
+
+
+def _links(now: float) -> None:
+    """Spec 317: a mount link whose folder is gone goes a day after a run was last given it, under the links' lock."""
+    try:
+        links = mounts._links_folder()  # pyright: ignore[reportPrivateUsage]
+    except sweep.Cannot:
+        return
+    with conf.locked(links / mounts.MOUNT_LINKS_LOCK):
+        for link in links.iterdir():
+            with suppress(FileNotFoundError):  # gone in between
+                if not link.exists() and now - link.lstat().st_mtime > DAY:
+                    link.unlink()
diff --git i/tests/grants/317-the-daily-tidy-takes-the-mount-links-whose-folders-are-gone.txt w/tests/grants/317-the-daily-tidy-takes-the-mount-links-whose-folders-are-gone.txt
new file mode 100644
index 0000000..3c4e073
--- /dev/null
+++ w/tests/grants/317-the-daily-tidy-takes-the-mount-links-whose-folders-are-gone.txt
@@ -0,0 +1 @@
+rudnik +21 the daily tidy takes the mount links whose folders are gone
diff --git i/tests/test_tidy_links.py w/tests/test_tidy_links.py
new file mode 100644
index 0000000..fc1b4d2
--- /dev/null
+++ w/tests/test_tidy_links.py
@@ -0,0 +1,61 @@
+"""The daily tidy takes the mount links whose folders are gone (spec 317).
+
+The kit's home is tests/test_steps.py's `_home`; the temporary folder, where the links folder lies, is one of the test's
+own. The links are made and given again as a run gets them, by `mounts._link_to`; the tidy is the loop's `tidy.tick`."""
+
+import os
+import shutil
+import sys
+import tempfile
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
+from rudnik import conf, mounts
+from rudnik.ticks import tidy
+
+
+def test_the_daily_tidy_takes_a_mount_link_whose_folder_is_gone_a_day_on(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    _ = _home(tmp_path, monkeypatch)
+    temp = tmp_path / "temp"
+    temp.mkdir()
+    monkeypatch.setattr(tempfile, "tempdir", str(temp))
+    (conf.state_dir() / "demo").mkdir(parents=True)
+    work = tmp_path / "work"
+    folders = {name: work / name for name in ("kept", "gone", "fresh", "old", "given")}
+    for folder in folders.values():
+        folder.mkdir(parents=True)
+    link_to = mounts._link_to  # pyright: ignore[reportPrivateUsage]
+    links = {name: link_to(folder) for name, folder in folders.items()}
+    assert {link.parent for link in links.values()} == {
+        temp / mounts.MOUNT_LINKS.format(uid=os.getuid())
+    }, links
+    two_days = time.time() - 2 * tidy.DAY
+    for name in ("gone", "old", "given"):
+        os.utime(links[name], (two_days, two_days), follow_symlinks=False)
+    # A run given a link made two days ago gets that same link, stamped now.
+    assert link_to(folders["given"]) == links["given"], links["given"]
+    for name in ("gone", "fresh", "given"):
+        shutil.rmtree(folders[name])
+
+    tidy.tick("demo")
+
+    # A link made two days ago whose folder is gone goes; one whose folder is there stays, however old; a link made or
+    # given today stays though its folder is gone, as a run may be about to mount it.
+    left = {name for name, link in links.items() if link.is_symlink()}
+    assert left == {"kept", "fresh", "old", "given"}, left
+    assert links["kept"].readlink() == folders["kept"], links["kept"]
+
+    # The tidy is once a day: a second tick the same day takes nothing.
+    os.utime(links["fresh"], (two_days, two_days), follow_symlinks=False)
+    tidy.tick("demo")
+    assert links["fresh"].is_symlink(), links["fresh"]
```
