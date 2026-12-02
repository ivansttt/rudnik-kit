# 357 — the gate and the lock clone a commit one way

## What
Two functions clone a tree at a commit, each a full, unshared clone (`--no-local --no-hardlinks --no-checkout`, then
`fetch origin <commit>` and `checkout --detach <commit>`): rudnik/gate.py:236 `_clone(repo, commit, tree)`, which the
check runs after emptying the tree (rudnik/gate.py:273-274), and plugins/lock/rudnik_lock/__init__.py:547
`_clone(name, commit, where)`, which empties `where` with `shutil.rmtree` and clones the project's clone
(`project.main(name)`) for `_lock` (line 229), `_reprove` (line 265) and `_written` (line 302).

After this spec the gate's is the one clone-at-commit, public as `gate.clone(repo, commit, tree)`: it empties `tree`
first with gate.py's own `_remove` (which also clears a folder a check left read-only), then clones as before. The lock's
`_clone` is deleted and its three callers call `gate.clone(project.main(name), commit, where)`. Git is invoked with the
same arguments and the same 120-second timeout as both before.

What differs for the lock, and why it holds: its clone is of a local path, so the remote-auth environment it used to pass
(`project.env(name)`, `gate.MERGE_IDENTITY`) changes nothing a clone, fetch or checkout of a folder reads. A clone that
fails now raises `cli.Refused` ("git clone: ...") instead of the lock's `_Wait`; both end the lock's tick with one
stderr line and nothing counted (`loop._extensions` prints a plug-in's raise, `tick` prints a `_Wait`), the claim is
dropped by `_lock`'s `except Exception` either way, and the lock's `gate.check` already raised the gate's `Refused` for
the same failure inside it.

The suites that hold the behaviour, run before and after: tests/test_gate.py, tests/test_gate_edges.py,
tests/test_gate_quoting.py, tests/test_lock.py, tests/test_lock_freeze.py, tests/test_workers_spread.py,
tests/test_workers.py.

Net lines: rudnik/ −12 (8 added, 20 deleted); with the lock plug-in −31.

## Acceptance
- [x] rudnik/gate.py:236 `_clone` is `clone`, public, and empties its tree with `_remove` before it clones;
  `_set_up_and_check` (rudnik/gate.py:273-274) calls `clone(repo, commit, tree)` without its own `_remove(tree)`.
- [x] plugins/lock/rudnik_lock/__init__.py:547 `_clone` is deleted; `_lock`, `_reprove` and `_written` call
  `gate.clone(project.main(name), main_commit, ...)`.
- [x] No name `_clone` is left under rudnik/ or plugins/; no test changes.
- [x] `just check` is green.

## Inputs
- what: the project's clone (`project.main(name)`) or a feature's repo, and a commit in it, as on main.

## Files
- rudnik/gate.py
- plugins/lock/rudnik_lock/__init__.py

## Depends on

## Out of scope
- One git runner for rudnik/ (gate.py's `_git`, the lock's `_git`/`_run` and the rest): another spec; this one changes no
  git invocation.

## Exactly
```diff
diff --git a/plugins/lock/rudnik_lock/__init__.py b/plugins/lock/rudnik_lock/__init__.py
index 24d9c0ad..1e3346e6 100644
--- a/plugins/lock/rudnik_lock/__init__.py
+++ b/plugins/lock/rudnik_lock/__init__.py
@@ -226,7 +226,7 @@ def _lock(name: str, each: str, text: str, old: str | None) -> None:
     url = _run(name, project.main(name), "config", "--get", "remote.origin.url")
     clone = folder / "clone"
     try:
-        _clone(name, main_commit, clone)
+        gate.clone(project.main(name), main_commit, clone)
         _ = _run(name, clone, "remote", "set-url", "origin", url)
         claim = _claim(name, each, clone)
         if claim is None:
@@ -262,7 +262,7 @@ def _reprove(name: str, each: str, text: str) -> None:
     main_commit = _run(name, project.main(name), "rev-parse", "origin/main")
     clone = folder / "clone"
     try:
-        _clone(name, main_commit, clone)
+        gate.clone(project.main(name), main_commit, clone)
         _prove(name, clone, main_commit, _test_paths(text))
     except _Aside as why:
         _unlocked(name, each, why)
@@ -299,7 +299,7 @@ def _written(name: str, each: str, text: str, main_commit: str, clone: Path) ->
     if _probed(name) is None:
         _prove(name, clone, main_commit, paths)
     tree = folder / "tree"
-    _clone(name, main_commit, tree)
+    gate.clone(project.main(name), main_commit, tree)
     (folder / "homes").mkdir(mode=0o700, exist_ok=True)
     got = role.ask(
         "build",
@@ -544,25 +544,6 @@ def _refuse(name: str, each: str, line: str) -> None:
     _say(name, f"lock {each} refused {count}: {line}")
 
 
-def _clone(name: str, commit: str, where: Path) -> None:
-    """A clone of the project's clone at commit that owns its objects."""
-    shutil.rmtree(where, ignore_errors=True)
-    source = str(project.main(name))
-    _ = _run(
-        name,
-        None,
-        "clone",
-        "-q",
-        "--no-local",
-        "--no-hardlinks",
-        "--no-checkout",
-        source,
-        str(where),
-    )
-    _ = _run(name, where, "fetch", "-q", "--no-tags", "origin", commit)
-    _ = _run(name, where, "checkout", "-q", "--detach", commit)
-
-
 def _push(name: str, clone: Path, *args: str) -> bool:
     """Whether the push to the remote went through; a lease rejected is False."""
     return _git(name, clone, "push", "-q", "origin", *args).returncode == 0
diff --git a/rudnik/gate.py b/rudnik/gate.py
index 6a5194ab..c7cc05c7 100644
--- a/rudnik/gate.py
+++ b/rudnik/gate.py
@@ -233,24 +233,13 @@ def _run_by(
     return line
 
 
-def _clone(repo: Path, commit: str, tree: Path) -> None:
-    """A clone of repo at commit that owns its objects: no hard link, no alternates."""
-    _ = _checked(
-        "clone",
-        _git(
-            None,
-            "clone",
-            "-q",
-            "--no-local",
-            "--no-hardlinks",
-            "--no-checkout",
-            str(repo),
-            str(tree),
-        ),
-    )
-    _ = _checked(
-        "fetch the merge", _git(tree, "fetch", "-q", "--no-tags", "origin", commit)
-    )
+def clone(repo: Path, commit: str, tree: Path) -> None:
+    """tree, emptied, a clone of repo at commit that owns its objects: no hard link, no alternates (spec 357)."""
+    _remove(tree)
+    own = ("--no-local", "--no-hardlinks", "--no-checkout", str(repo), str(tree))
+    _ = _checked("clone", _git(None, "clone", "-q", *own))
+    fetched = _git(tree, "fetch", "-q", "--no-tags", "origin", commit)
+    _ = _checked("fetch the merge", fetched)
     _ = _checked("checkout the merge", _git(tree, "checkout", "-q", "--detach", commit))
 
 
@@ -269,8 +258,7 @@ def _set_up_and_check(
 ) -> str:
     """Clone repo at commit into tree, set it up into deps with the network, then run the check in it with none."""
     try:
-        _remove(tree)
-        _clone(repo, commit, tree)
+        clone(repo, commit, tree)
         _remove(tree / FAILED)  # one the commit carries names no unit
         failed = build.install(project_name, tree, deps, setup_log)
         if failed is not None:
```
