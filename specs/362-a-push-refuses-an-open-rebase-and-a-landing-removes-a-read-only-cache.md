# 362 — a push refuses an open rebase, and a landing removes a read-only cache

## What
Two land-side cases the kit's predecessor guarded and rudnik-core does not.

A push from a clone with a git step left open. `rudnik push` with no file lands the HEAD of the clone it runs in
(rudnik/verbs/push.py `_commit`, then `_land`). Nothing checks whether that clone has a rebase, merge, cherry-pick or
revert open. After `git pull --rebase` stops on a conflict, HEAD is main's tip and the work sits in the open rebase:
`_land` finds HEAD on main and says "main holds <sha> already", exit 0, though the work never landed. With some picks
applied, it gates and pushes the partly rebased HEAD instead: the wrong commit lands. On a three-box fleet the
predecessor once pushed main exactly that way, mid-rebase.

After this spec `_commit` first asks git where each open-step mark of the clone lives (the new `_open`: one
`git -C <here> rev-parse --git-path <mark>` run for each mark of the new `OPEN`: `rebase-merge`, `rebase-apply`,
`MERGE_HEAD`, `CHERRY_PICK_HEAD`, `REVERT_HEAD`), and when one exists it refuses with "<here> has a
<rebase|merge|cherry-pick|revert> open: finish or abort it" (exit 2, nothing fetched, gated or pushed). Each run's
output is read as bytes, only git's one closing newline cut, and decoded with `os.fsdecode`: a git folder whose path
holds a newline (a linked worktree's, say) or a carriage return is read whole, never split into fragments that miss
the mark. A folder that is no clone (git fails) has no open step, and `_land` refuses it with git's words as today.
The check sits inside `_commit`'s `try`, so a stalled git is refused like any other, with no traceback.

A landing whose folder holds a read-only folder. A feature's folder holds the builder's home and the deps folders
(rudnik/feature.py `homes`, `deps`), and a tool run there can leave folders mode 0555: `go mod download` makes its module
cache read-only, folders and files alike. `Feature.remove` is a bare `shutil.rmtree`, which cannot unlink a file in such
a folder, so the landing's last step (rudnik/land.py `_done`, after the push and the `landed` record) raises
PermissionError. The landing step dies after the push; the loop starts it again until `FINISHING_STARTS`, then stops a
feature that has landed; and the removal it cut short can take `work/status.json` and leave the rest, a folder with no
status that the loop's sweep cannot remove either (spec 363).

After this spec `Feature.remove` calls the new module function `feature.remove_folder(folder)`: every folder under
folder that is not a link is made `0700` (`stat.S_IRWXU`) top-down, then the tree is removed. Links are never followed
or chmodded, the folder itself included: `os.walk` enters the folder it starts at even when that is a link, so a
folder that is a link is not walked at all and goes straight to `shutil.rmtree`, which refuses it as it does today
(nothing outside the feature is chmodded). Every caller of `Feature.remove` gets it: land.py `_done`, loop.py's
`_ended` and `_not_mine`, take.py. rudnik/gate.py's own `_remove` for its scratch clone is unchanged.

The change adds 40 lines under rudnik/, granted by `tests/grants/362-a-push-refuses-an-open-rebase-and-a-landing-removes-a-read-only-cache.txt`.

The change is exactly the diff below (tried on rudnik-core 43b4ca6f: tests/test_push_commit.py's
`test_a_hand_commit_lands_on_main_only_through_a_green_gate_and_a_main_that_takes_it` fails at the base with
`AssertionError: (0, '<project>: main holds <sha> already\n', '')`, and tests/test_land.py's
`test_a_judged_head_lands_in_one_commit_with_its_order_line_and_its_trailers` fails at the base with
`PermissionError: [Errno 13] Permission denied: '.../features/081-the-tally-counts-each-rivet-once/homes/build/go/pkg/mod/example.com/m@v1.0.0'`;
both pass with the change; the suites below pass, 63 tests; ruff check and format clean).

## Acceptance
- [x] tests/test_push_commit.py's `test_a_hand_commit_lands_on_main_only_through_a_green_gate_and_a_main_that_takes_it`,
  grown by a step 6b after step 6 (main moved onto code.txt, the clone's own commit changes code.txt): `git pull
  --rebase origin main` in the clone fails on the conflict and leaves HEAD at main's tip; `rudnik push <project>` then
  exits `cli.EXIT_REFUSED` with "<clone> has a rebase open: finish or abort it" on stderr, and the remote's main is
  unchanged; `git rebase --abort` and step 7 go on as before. It fails at the base.
- [x] tests/test_land.py's `test_a_judged_head_lands_in_one_commit_with_its_order_line_and_its_trailers`, grown at the
  step "The push done and the folder put back": the builder's home in the put-back folder holds
  `go/pkg/mod/example.com/m@v1.0.0/go.mod` with that folder and its three parents up to `pkg` mode 0555; `land.land`
  answers `landed`, nothing is pushed, one `landed` record stays, and the folder is gone. It fails at the base.
- [x] tests/test_push_commit.py, tests/test_land.py, tests/test_land_edges.py, tests/test_loop.py,
  tests/test_module_budget.py, tests/test_privacy*.py and tests/test_spec*.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: a clone that `rudnik push` runs in, with or without an open git step, from tests/test_push_commit.py's walk;
  a feature folder whose builder's home holds read-only folders, from tests/test_land.py's walk.

## Files
- rudnik/verbs/push.py
- rudnik/feature.py
- tests/test_push_commit.py
- tests/test_land.py
- tests/grants/362-a-push-refuses-an-open-rebase-and-a-landing-removes-a-read-only-cache.txt

## Depends on
-

## Out of scope
- A clone in the middle of a `git bisect`, or with uncommitted changes: `rudnik push` lands HEAD as it is, as today.
- A folder that cannot be made writable (owned by another user, a mount): `remove_folder` raises as `shutil.rmtree`
  did; the loop's sweep of such a folder is spec 363's.
- A feature folder that is itself a link: `remove_folder` leaves it to `shutil.rmtree`, which refuses it as today;
  keeping such a folder out of `Feature.features` is not this spec's.
- A link swapped in for a folder between the walk's look and its chmod (a race inside the feature's own folder).
- Using `remove_folder` in rudnik/gate.py `_remove`: that helper keeps its own walk.
- The `sequencer` folder of a multi-pick cherry-pick stopped on an empty pick: only the five marks in `OPEN` are read.

## Exactly
```diff
diff --git a/rudnik/feature.py b/rudnik/feature.py
index 0deab3985..f0a621f62 100644
--- a/rudnik/feature.py
+++ b/rudnik/feature.py
@@ -75,7 +75,18 @@ class Feature:
 
     def remove(self) -> None:
         """The landing's last step; a stopped feature is never removed."""
-        shutil.rmtree(self.folder)
+        remove_folder(self.folder)
+
+
+def remove_folder(folder: Path) -> None:
+    """folder removed whole, its read-only folders (a Go module cache in a home) made writable first (spec 362)."""
+    # os.walk enters the folder it starts at even when a link: a linked folder is left to rmtree, which refuses it
+    if not folder.is_symlink():
+        for root, folders, _ in os.walk(folder):
+            for name in folders:
+                if not (path := Path(root) / name).is_symlink():
+                    path.chmod(stat.S_IRWXU)
+    shutil.rmtree(folder)
 
 
 def _ledger(project_name: str) -> Path:
diff --git a/rudnik/verbs/push.py b/rudnik/verbs/push.py
index 7bec6ae08..548278435 100644
--- a/rudnik/verbs/push.py
+++ b/rudnik/verbs/push.py
@@ -1,5 +1,6 @@
 """Land work done by hand: `rudnik push [project] <file.md>...` numbers specs; with no file, the commit checked out here, gated."""
 
+import os
 import subprocess
 import sys
 from pathlib import Path
@@ -12,6 +13,14 @@ ORIGIN = "remote.origin.url"
 # a repository's own config files, as --show-scope names them
 CLONE_SCOPES = {"local", "worktree"}
 HELD = "refs/rudnik/push"  # a commit pushed by hand, held in the kit's clone (spec 250)
+# What a git step leaves open in a clone, by its `rev-parse --git-path` (spec 362): HEAD is then not the work.
+OPEN = {
+    "rebase-merge": "rebase",
+    "rebase-apply": "rebase",
+    "MERGE_HEAD": "merge",
+    "CHERRY_PICK_HEAD": "cherry-pick",
+    "REVERT_HEAD": "revert",
+}
 
 
 def _planned(path: Path) -> dict[str, object]:
@@ -54,11 +63,31 @@ def _paths(name: str, base: str, sha: str) -> list[str]:
     return gate.changed(project.main(name), base, sha).splitlines()
 
 
+def _open(here: Path) -> str:
+    """The git step left open in the clone here, by OPEN's word; "" when none or no clone (spec 362)."""
+    for mark, word in OPEN.items():
+        # one path a run, read as bytes: a git folder whose path holds a newline is read whole
+        done = subprocess.run(
+            ["git", "-C", str(here), "rev-parse", "--git-path", mark],
+            capture_output=True,
+            check=False,
+            timeout=project.GIT_TIMEOUT_SECONDS,
+        )
+        if done.returncode != 0:
+            return ""
+        if (here / os.fsdecode(done.stdout.removesuffix(b"\n"))).exists():
+            return word
+    return ""
+
+
 def _commit(name: str, here: Path) -> int:
     """Here's HEAD onto main, one push of a project at a time: they share HELD and the gate's folder."""
     folder = conf.state_dir() / name / "push"
     folder.mkdir(parents=True, exist_ok=True)
     try:
+        # mid-rebase HEAD is main's tip: "held already" would hide the work (spec 362)
+        if step := _open(here):
+            raise cli.Refused(f"{here} has a {step} open: finish or abort it")
         with conf.locked(folder):
             return _land(name, here, folder)
     except subprocess.TimeoutExpired as err:  # a stalled git: refused, no trace
diff --git a/tests/grants/362-a-push-refuses-an-open-rebase-and-a-landing-removes-a-read-only-cache.txt b/tests/grants/362-a-push-refuses-an-open-rebase-and-a-landing-removes-a-read-only-cache.txt
new file mode 100644
index 000000000..95211e897
--- /dev/null
+++ b/tests/grants/362-a-push-refuses-an-open-rebase-and-a-landing-removes-a-read-only-cache.txt
@@ -0,0 +1 @@
+rudnik +40 a push refuses an open rebase and a landing removes a read-only cache
diff --git a/tests/test_land.py b/tests/test_land.py
index 50bffe985..b4a00b4da 100644
--- a/tests/test_land.py
+++ b/tests/test_land.py
@@ -232,8 +232,14 @@ def test_a_judged_head_lands_in_one_commit_with_its_order_line_and_its_trailers(
     assert record["reviewer"] == "openai"
     assert _seconds(record["waited"]) == 130, record
 
-    # The push done and the folder put back as before it: found again, nothing pushed, one record.
+    # The push done and the folder put back as before it: found again, nothing pushed, one record. The builder's
+    # home holds a read-only module cache, as `go mod download` leaves one: the folder goes all the same (spec 362).
     _ = shutil.copytree(backup, f.folder, symlinks=True)
+    cache = f.homes / "build" / "go" / "pkg" / "mod" / "example.com" / "m@v1.0.0"
+    cache.mkdir(parents=True)
+    (cache / "go.mod").write_text("module example.com/m\n", "utf-8")
+    for folder in (cache, *cache.parents[:3]):
+        folder.chmod(0o555)
     answer = land.land(f)
     assert answer.split()[0] == "landed", answer
     assert _main(remote) == landed
diff --git a/tests/test_push_commit.py b/tests/test_push_commit.py
index f29ac8e3..f5410f2b 100644
--- a/tests/test_push_commit.py
+++ b/tests/test_push_commit.py
@@ -1,6 +1,7 @@
 """`rudnik push [project]` with no spec file lands the commit checked out here through the gate, only while main
 takes it (spec 250): walked over a project added from the kit's remote, its main moved by a second hand."""
 
+import subprocess
 import sys
 from pathlib import Path
 
@@ -132,6 +133,23 @@ def test_a_hand_commit_lands_on_main_only_through_a_green_gate_and_a_main_that_t
     assert "main moved onto a file" in err and "pull" in err, err
     assert main_at("main") == before
 
+    # 6b. Pulled with --rebase, stopped on the conflict: HEAD is main's tip, the work is in the open rebase. Refused,
+    # not "main holds it already", and main is unchanged (spec 362).
+    pulled = subprocess.run(
+        ["git", *at, "pull", "-q", "--rebase", "origin", "main"],
+        env=env,
+        capture_output=True,
+        check=False,
+    )
+    assert (
+        pulled.returncode != 0 and _git(env, *at, "rev-parse", "HEAD") == before[0]
+    ), pulled
+    code, out, err = push(name)
+    assert code == cli.EXIT_REFUSED, (code, out, err)
+    assert f"{mine} has a rebase open: finish or abort it" in err, err
+    assert main_at("main") == before
+    _ = _git(env, *at, "rebase", "--abort")
+
     # 7. A folder that holds no clone is refused with git's words.
     nowhere = tmp_path / "nowhere"
     nowhere.mkdir()
```
