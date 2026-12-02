# 355 — one git runner

## What
rudnik/ runs git in thirteen places, each a `subprocess.run` with its own copy of the 120 s timeout and
its own choice of text or bytes, environment and identity: rudnik/project.py:37 `git` and :90 `_origin`,
rudnik/order.py:232 `_run`, rudnik/land.py:325 `_raw` and :338 `_git`, rudnik/gate.py:376 `_git`,
rudnik/handover.py:245 `_repo_git`, rudnik/plan.py:208 `_git`, rudnik/review.py:110 `_git`, rudnik/verbs/add.py:156
`_bring`, rudnik/verbs/push.py:103 `_here` and spec 362's `_open`, rudnik/verbs/demo.py:95 `_git`, and the lock plug-in's
plugins/lock/rudnik_lock/__init__.py:131 `_tested` and :579 `_git`, two more. The timeout is written six times
(`GIT_TIMEOUT_SECONDS` in project.py:15, order.py:15 and plan.py:33, `GIT_SECONDS` in gate.py:19, land.py:17 and
handover.py:16). The kit's own commits get their author two ways: the env dict `gate.MERGE_IDENTITY` (gate.py:29, with
land.py:18's alias `IDENTITY`, demo and the lock plug-in) and `-c user.name=rudnik -c user.email=rudnik@localhost`
on the command line (rudnik/ticks/beat.py:97 `_beat_if_due`, rudnik/verbs/push.py:41 `_landing`,
rudnik/verbs/add.py:138 `_announce`).

After this spec git runs through two functions in rudnik/project.py, with the one timeout `GIT_TIMEOUT_SECONDS`:
`run(where, *args, env=None, stdin=None, cwd=None, errors="strict")`, git in `where` (`-C`; anywhere when None) as
text, and `raw(where, *args, env=None, stdin=None)`, git in bytes both ways for order.py and land.py, which must not
turn a file's CRLF into LF. `env`, when given, is laid over this process's environment, as land.py's `_git` did. The
kit's identity is one dict, `project.IDENTITY` (gate.MERGE_IDENTITY moved), and `project.git(project, *args,
identity=False)` adds it when asked. Deleted: order.py `_run` and `GIT_TIMEOUT_SECONDS`, land.py `_raw`, `_git`,
`GIT_SECONDS` and `IDENTITY`, gate.py `_git`, `GIT_SECONDS` and `MERGE_IDENTITY`, handover.py `GIT_SECONDS`, plan.py
`GIT_TIMEOUT_SECONDS`, review.py `_git`; every caller calls `project.run` or `project.raw`. Kept as one-line wrappers
that still raise their own refusal: order.py `_git`, plan.py `_git`, review.py `_out`, land.py `_out`, beat.py `_git`,
push.py `_out`, demo.py `_git`, handover.py `_repo_git` and the lock plug-in's `_git`. `project.GIT_TIMEOUT_SECONDS`
and `project.git` keep their names: the plug-ins import them.

Behaviour kept from the stricter path: the beat, push's merge of main and add's announcement now commit as rudnik
through the env dict, not `-c user.name`, so a `GIT_AUTHOR_*` or `GIT_COMMITTER_*` in the process's environment no
longer names a different author (the env dict wins over both git's config and its environment, as the gate's merge
and the landing already did). A failed commit-tree in the beat says `git commit-tree for <project>` and in push `git
commit-tree:` (both said `git -c`); no test reads either. order.py's `_run` passed its env as the whole environment;
every env it is given starts from this process's (`project.env`, `os.environ` with an index file), so laying it over
`os.environ` runs git with the same variables. Spec 362's `_open` stays as main has it, one `rev-parse --git-path`
run a mark, read as bytes and decoded with `os.fsdecode`, now through `project.raw`: a git folder whose path holds a
newline, a carriage return or a byte that is not UTF-8 is still read whole, never split or raised on. Timeouts are 120 s everywhere, as before.

Two tests patched a deleted runner and now patch its replacement: tests/test_land_edges.py (`land._git` to
`project.run`) and tests/test_plan.py (`order._run` to `project.raw`).

The suites that hold the behaviour, run before and after (the walks that reach a moved runner): tests/test_add_edges.py,
tests/test_analysers_sandbox.py, tests/test_beat.py, tests/test_bench.py, tests/test_board.py,
tests/test_board_answer.py, tests/test_build.py, tests/test_confirm.py, tests/test_demo.py, tests/test_demo_edges.py,
tests/test_fault_specs.py, tests/test_fault_take.py, tests/test_gate.py, tests/test_gate_edges.py,
tests/test_gate_quoting.py, tests/test_gemini_seat.py, tests/test_gpu.py, tests/test_hand.py, tests/test_hold.py,
tests/test_known.py, tests/test_land.py, tests/test_land_edges.py, tests/test_ledger_contract.py,
tests/test_local_lane.py, tests/test_local_seat.py, tests/test_lock.py, tests/test_lock_freeze.py, tests/test_looks.py,
tests/test_loop.py, tests/test_loop_in_process.py, tests/test_night.py, tests/test_note.py, tests/test_plan.py,
tests/test_plan_faults.py, tests/test_plan_tick.py, tests/test_push_commit.py, tests/test_push_here.py,
tests/test_readme.py, tests/test_red_judge.py, tests/test_rehearse.py, tests/test_remove.py,
tests/test_review_edges.py, tests/test_sandbox_edges.py, tests/test_spec_read.py, tests/test_split.py,
tests/test_steps.py, tests/test_steps_head.py, tests/test_stop_by_hand.py, tests/test_stops.py, tests/test_tree.py,
tests/test_tree_take_refusals.py, tests/test_unfinished_stops.py, tests/test_waits.py, tests/test_withdraw.py,
tests/test_workers.py, tests/test_workers_parts.py, tests/test_workers_spread.py.

The diff below is tried on rudnik-core 2b0a108d with the diffs of specs 357, 358 and an earlier draft of 362 applied (its `_open` hunk is written again against 362 as main has it): the suites above
pass with it (192 tests), as do tests/test_module_budget.py, tests/test_privacy.py and tests/test_spec*.py; ruff check and
format are clean.

Net lines: rudnik/ −83 (110 added, 193 deleted); the lock plug-in −11; tests 0.

## Acceptance
- [x] rudnik/project.py has `run` (text) and `raw` (bytes), the one timeout `GIT_TIMEOUT_SECONDS` and the one identity
  `IDENTITY`; `git` (project.py:37) takes `identity=False` and calls `run`; `_origin` (:90) calls `run`.
- [x] Deleted: order.py:232 `_run` and :15 `GIT_TIMEOUT_SECONDS`; land.py:325 `_raw`, :338 `_git`, :17 `GIT_SECONDS` and
  :18 `IDENTITY`; gate.py:376 `_git`, :19 `GIT_SECONDS` and :29 `MERGE_IDENTITY`; handover.py:16 `GIT_SECONDS`;
  plan.py:33 `GIT_TIMEOUT_SECONDS`; review.py:110 `_git`. Their callers, and add.py:156 `_bring`, push.py:103 `_here` and `_open` (spec 362, through `project.raw`, its bytes and `os.fsdecode` kept),
  demo.py:95 `_git`, handover.py:245 `_repo_git`, plan.py:208 `_git` and the lock plug-in's :131 `_tested` and :579
  `_git`, call `project.run` or `project.raw`.
- [x] beat.py:97, push.py:41 `_landing` and add.py:138 `_announce` commit with `identity=True` (project.IDENTITY);
  no `-c user.name` and no `subprocess` call of git is left in rudnik/ outside project.py but doctor.py's `git --version` probe.
- [x] tests/test_land_edges.py and tests/test_plan.py patch `project.run` and `project.raw` for the deleted runners.
- [ ] `just check` is green.

## Inputs
- what: none new; the walks above.

## Files
- rudnik/project.py
- rudnik/order.py
- rudnik/land.py
- rudnik/gate.py
- rudnik/handover.py
- rudnik/plan.py
- rudnik/review.py
- rudnik/ticks/beat.py
- rudnik/verbs/add.py
- rudnik/verbs/demo.py
- rudnik/verbs/push.py
- plugins/lock/rudnik_lock/__init__.py
- tests/test_land_edges.py
- tests/test_plan.py

## Depends on
- 358-the-limits-are-read-in-one-place
- 362-a-push-refuses-an-open-rebase-and-a-landing-removes-a-read-only-cache

## Out of scope
- The plug-ins' own runners, a spec of their own on `project.run`: workers (spread.py `_git_in`, reach.py's
  `cat-file --batch`, its `-c user.name` identity), update (`GIT_SECONDS`, `_git`), settings (`GIT_SECONDS`, `_git`,
  its `-c` identity), lock's freeze.py, board's ship.py and its identity, night's identity, analysers' `_git`.
- rudnik/verbs/doctor.py's `git --version` (`GIT_ASK`): a probe of git itself, with the doctor's own timeout.
- handover.py's sandbox scripts (`git config user.name rudnik` in the builder's tree, `TREE_GIT_SECONDS`): git inside
  the sandbox, not the kit's.
- order.py `_identity`, which names rudnik only where the repository names no user: a policy of its own.
- The push-to-main loops in order.py `commit` and push.py `_land`: spec 356.

## Exactly
```diff
diff --git a/plugins/lock/rudnik_lock/__init__.py b/plugins/lock/rudnik_lock/__init__.py
index 1e3346e6..774afd64 100644
--- a/plugins/lock/rudnik_lock/__init__.py
+++ b/plugins/lock/rudnik_lock/__init__.py
@@ -131,13 +131,8 @@ def main(args: list[str]) -> int:
 def _tested(name: str, each: str) -> str | None:
     """The spec's text at origin/main when its ## Files names a test path; None otherwise. Read as git's bytes
     with no newline translation, so _sha256 of it is the hash of the spec's bytes (CRLF included)."""
-    done = subprocess.run(
-        ["git", "-C", str(project.main(name)), "show", f"origin/main:specs/{each}.md"],
-        env=project.env(name),
-        capture_output=True,
-        check=False,
-        timeout=project.GIT_TIMEOUT_SECONDS,
-    )
+    shown = f"origin/main:specs/{each}.md"
+    done = project.raw(project.main(name), "show", shown, env=project.env(name))
     if done.returncode != 0:
         return None
     text = done.stdout.decode("utf-8", errors=EXACT)
@@ -560,14 +555,8 @@ def _run(name: str, where: Path | None, *args: str, stdin: str | None = None) ->
 def _git(
     name: str, where: Path | None, *args: str, stdin: str | None = None
 ) -> subprocess.CompletedProcess[str]:
-    return subprocess.run(
-        ["git", *(["-C", str(where)] if where is not None else []), *args],
-        env={**project.env(name), **gate.MERGE_IDENTITY},
-        input=stdin,
-        capture_output=True,
-        text=True,
-        check=False,
-        timeout=project.GIT_TIMEOUT_SECONDS,
+    return project.run(
+        where, *args, env=project.env(name) | project.IDENTITY, stdin=stdin
     )
 
 
diff --git a/rudnik/gate.py b/rudnik/gate.py
index b478030d..b05452a9 100644
--- a/rudnik/gate.py
+++ b/rudnik/gate.py
@@ -16,7 +16,6 @@ from pathlib import Path
 
 from rudnik import build, cli, conf, detect, feature, project, review, sandbox
 
-GIT_SECONDS = 120
 TAIL_LINES = 40
 LOG = "gate.log"
 WAITING = ("wait - killed ", "wait - out-of-time ")  # a runner passes them on
@@ -25,13 +24,6 @@ CONFLICT = (
     "red Main moved and your branch no longer merges: merge host/main, resolve the conflict"
     " with one targeted change, run the tests, commit."
 )
-# Who writes the merge commit: the kit, whatever the host's git config says.
-MERGE_IDENTITY = {
-    "GIT_AUTHOR_NAME": "rudnik",
-    "GIT_AUTHOR_EMAIL": "rudnik@localhost",
-    "GIT_COMMITTER_NAME": "rudnik",
-    "GIT_COMMITTER_EMAIL": "rudnik@localhost",
-}
 
 Record = dict[str, object]
 # Spec 201: a red check names its units in FAILED, each with no whitespace and no control character.
@@ -99,21 +91,23 @@ def _fetch_main(f: feature.Feature) -> str:
 def _head(f: feature.Feature) -> str:
     branch = f"refs/heads/{f.spec}^{{commit}}"
     return _checked(
-        "rev-parse the branch", _git(f.repo, "rev-parse", "--verify", branch)
+        "rev-parse the branch", project.run(f.repo, "rev-parse", "--verify", branch)
     )
 
 
 def _merge(f: feature.Feature, main: str, head: str) -> str | None:
     """The merge of main and head as a commit on no branch, made in the object store alone; None on a conflict."""
-    tree = _git(f.repo, "merge-tree", "--write-tree", "--no-messages", main, head)
+    tree = project.run(
+        f.repo, "merge-tree", "--write-tree", "--no-messages", main, head
+    )
     if tree.returncode == 1:
         return None
     oid = _checked("merge-tree", tree).split("\n", 1)[0]
     message = f"rudnik gate: {f.spec} merged with main"
-    made = _git(
+    made = project.run(
         f.repo,
         *("commit-tree", oid, "-p", main, "-p", head, "-m", message),
-        identity=True,
+        env=project.IDENTITY,
     )
     return _checked("commit-tree", made)
 
@@ -237,10 +231,12 @@ def clone(repo: Path, commit: str, tree: Path) -> None:
     """tree, emptied, a clone of repo at commit that owns its objects: no hard link, no alternates (spec 357)."""
     _remove(tree)
     own = ("--no-local", "--no-hardlinks", "--no-checkout", str(repo), str(tree))
-    _ = _checked("clone", _git(None, "clone", "-q", *own))
-    fetched = _git(tree, "fetch", "-q", "--no-tags", "origin", commit)
+    _ = _checked("clone", project.run(None, "clone", "-q", *own))
+    fetched = project.run(tree, "fetch", "-q", "--no-tags", "origin", commit)
     _ = _checked("fetch the merge", fetched)
-    _ = _checked("checkout the merge", _git(tree, "checkout", "-q", "--detach", commit))
+    _ = _checked(
+        "checkout the merge", project.run(tree, "checkout", "-q", "--detach", commit)
+    )
 
 
 def _set_up_and_check(
@@ -297,7 +293,7 @@ def changed(repo: Path, main: str, merge: str) -> str:
     variable cannot carry a byte that is not UTF-8, every line stays one ASCII line, and the same
     merge gives the same RUDNIK_CHANGED on every host.
     """
-    listed = _git(
+    listed = project.run(
         repo,
         *("-c", "core.quotePath=true", "diff", "--name-only", "--no-renames"),
         *(main, merge),
@@ -346,22 +342,6 @@ def _remove(scratch: Path) -> None:
     shutil.rmtree(scratch)
 
 
-def _git(
-    where: Path | None, *args: str, identity: bool = False
-) -> subprocess.CompletedProcess[str]:
-    """Git in where, a bare repository or a work tree, or anywhere when None."""
-    at = [] if where is None else ["-C", str(where)]
-    env = {**os.environ, **MERGE_IDENTITY} if identity else None
-    return subprocess.run(
-        ["git", *at, *args],
-        env=env,
-        capture_output=True,
-        text=True,
-        check=False,
-        timeout=GIT_SECONDS,
-    )
-
-
 def _checked(
     what: str, done: subprocess.CompletedProcess[str], *, strip: bool = True
 ) -> str:
diff --git a/rudnik/handover.py b/rudnik/handover.py
index 0cb20aaf..0657af4c 100644
--- a/rudnik/handover.py
+++ b/rudnik/handover.py
@@ -13,7 +13,6 @@ from rudnik import cli, feature, project, sandbox
 
 SETUP_SECONDS = 900
 BUNDLE_CAP_BYTES = 268435456  # 256 MiB
-GIT_SECONDS = 120
 TREE_GIT_SECONDS = 600
 IN_BUNDLE = "in.bundle"
 OUT_BUNDLE = "out.bundle"
@@ -248,14 +247,8 @@ def _repo_git(f: feature.Feature, *args: str) -> subprocess.CompletedProcess[str
     Git's paths and files are bytes: one that is not UTF-8 is read as U+FFFD, never raised on. Everything the host
     matches in the output (shas, ref names, digits, tabs, NULs, test-file markers) is ASCII.
     """
-    return subprocess.run(
-        ["git", "--git-dir", str(f.repo), *args],
-        cwd=f.work,
-        capture_output=True,
-        text=True,
-        errors="replace",
-        check=False,
-        timeout=GIT_SECONDS,
+    return project.run(
+        None, "--git-dir", str(f.repo), *args, cwd=f.work, errors="replace"
     )
 
 
diff --git a/rudnik/land.py b/rudnik/land.py
index a25d44d5..82e14fbd 100644
--- a/rudnik/land.py
+++ b/rudnik/land.py
@@ -4,18 +4,15 @@ No lock and no queue: the landing commit's first parent is the `main` whose orde
 that moved in between refuses the push.
 """
 
-import os
 import re
 import subprocess
 import tempfile
 import time
 from pathlib import Path
 
-from rudnik import cli, conf, feature, gate, order, project
+from rudnik import cli, conf, feature, order, project
 from rudnik.ledger import CAPS
 
-GIT_SECONDS = 120
-IDENTITY = gate.MERGE_IDENTITY
 SHORT = 12
 # One `git log -z` record: hash, parents and subject are one line each (git folds a subject to one), then the
 # Branch-Commit trailers as git reads them on one line (\x01 between them), then the trailer block as written, last.
@@ -111,11 +108,15 @@ def _turn(f: feature.Feature, at: At, answer: str) -> str:
     if (own is None) != (answer[:5] == "moved" and turns == 1):
         return answer
     repo, says = project.main(f.project), "free" if own else f"lease {f.spec}"
-    made = _out(repo, "commit-tree", f"{at[2]}^{{tree}}", "-m", says, env=IDENTITY)
+    made = _out(
+        repo, "commit-tree", f"{at[2]}^{{tree}}", "-m", says, env=project.IDENTITY
+    )
     with f.hold() as status:
         status["lease"] = own or made
     lease = f"--force-with-lease={LANDING}:{at[3]}"
-    pushed = _git(repo, "push", "-q", lease, at[0], f"{made}:{LANDING}", env=at[1])
+    pushed = project.run(
+        repo, "push", "-q", lease, at[0], f"{made}:{LANDING}", env=at[1]
+    )
     now, held = (made, None) if not pushed.returncode else _read(f, *at[:2])
     if not own and now == made:
         return answer
@@ -129,7 +130,7 @@ def _turn(f: feature.Feature, at: At, answer: str) -> str:
 
 def _found_again(f: feature.Feature, main: str, head: str) -> str | None:
     """The commit on main's first-parent line that is this head's landing, or None."""
-    listed = _raw(
+    listed = project.raw(
         project.main(f.project),
         *("log", "-z", "--first-parent", "--fixed-strings"),
         *(f"--grep=Branch-Commit: {head}", f"--format={FOUND_FORMAT}", main),
@@ -169,7 +170,9 @@ def _only_head_trailers(read: str, written: str, head: str) -> bool:
 
 
 def _order_line(f: feature.Feature, commit: str) -> list[str] | None:
-    shown = _raw(project.main(f.project), "cat-file", "blob", f"{commit}:{order.ORDER}")
+    shown = project.raw(
+        project.main(f.project), "cat-file", "blob", f"{commit}:{order.ORDER}"
+    )
     if shown.returncode != 0:
         return None
     return order.Order(_text(shown.stdout)).specs().get(f.spec)
@@ -210,7 +213,7 @@ def left(f: feature.Feature, said: str) -> bool:
 def _commit(f: feature.Feature, status: feature.Status, main: str, head: str) -> str:
     """The landing commit in f.repo: the gate's merge tree with main's order line landed, and
     the spec of the findings it leaves (`left`) added; order.Lost when not ours."""
-    shown = _raw(f.repo, "cat-file", "blob", f"{main}:{order.ORDER}")
+    shown = project.raw(f.repo, "cat-file", "blob", f"{main}:{order.ORDER}")
     if shown.returncode != 0:
         raise cli.Refused(f"{main} in {f.repo} has no {order.ORDER}")
     line = order.Order(_text(shown.stdout))
@@ -232,7 +235,9 @@ def _commit(f: feature.Feature, status: feature.Status, main: str, head: str) ->
         index = {"GIT_INDEX_FILE": str(Path(scratch) / "index")}
         _ = _out(f.repo, "read-tree", f"{gated.get('merge')}^{{tree}}", env=index)
         for path, text in files.items():
-            written = _raw(f.repo, "hash-object", "-w", "--stdin", stdin=_bytes(text))
+            written = project.raw(
+                f.repo, "hash-object", "-w", "--stdin", stdin=_bytes(text)
+            )
             if written.returncode != 0:
                 raise cli.Refused(f"git hash-object: {_text(written.stderr)}")
             entry = f"100644,{_text(written.stdout).strip()},{path}"
@@ -251,7 +256,7 @@ def _commit(f: feature.Feature, status: feature.Status, main: str, head: str) ->
     return _out(
         f.repo,
         *("commit-tree", tree, "-p", main, "-p", head, "-m", message),
-        env=gate.MERGE_IDENTITY,
+        env=project.IDENTITY,
     )
 
 
@@ -261,8 +266,10 @@ def _push(f: feature.Feature, at: At, commit: str, head: str) -> str | None:
     The lease, not the fast-forward, says main has not moved: a main moved to the head is an ancestor of commit too.
     A refused atomic push names every ref, so the landing ref read again says whether a lease stands (186)."""
     url, env, main, seen = at
-    free = _out(f.repo, "commit-tree", f"{main}^{{tree}}", "-m", "free", env=IDENTITY)
-    pushed = _git(
+    free = _out(
+        f.repo, "commit-tree", f"{main}^{{tree}}", "-m", "free", env=project.IDENTITY
+    )
+    pushed = project.run(
         f.repo,
         *("push", "--porcelain", "--atomic", url, f"{commit}:refs/heads/main"),
         *(f"--force-with-lease=refs/heads/main:{main}", f"{free}:{LANDING}"),
@@ -322,39 +329,12 @@ def _bytes(text: str) -> bytes:
     return text.encode("utf-8", errors="surrogateescape")
 
 
-def _raw(
-    repo: Path, *args: str, stdin: bytes | None = None
-) -> subprocess.CompletedProcess[bytes]:
-    """Git in repo in bytes both ways."""
-    return subprocess.run(
-        ["git", "-C", str(repo), *args],
-        input=stdin,
-        capture_output=True,
-        check=False,
-        timeout=GIT_SECONDS,
-    )
-
-
-def _git(
-    repo: Path, *args: str, env: dict[str, str] | None = None
-) -> subprocess.CompletedProcess[str]:
-    """Git in repo; env, when given, over this process's environment."""
-    return subprocess.run(
-        ["git", "-C", str(repo), *args],
-        env=None if env is None else {**os.environ, **env},
-        capture_output=True,
-        text=True,
-        check=False,
-        timeout=GIT_SECONDS,
-    )
-
-
 def _out(
     repo: Path,
     *args: str,
     env: dict[str, str] | None = None,
 ) -> str:
-    done = _git(repo, *args, env=env)
+    done = project.run(repo, *args, env=env)
     if done.returncode != 0:
         raise cli.Refused(f"git {args[0]} in {repo}: {cli.one_line(done.stderr)}")
     return done.stdout.strip()
diff --git a/rudnik/order.py b/rudnik/order.py
index d997aa66..72150950 100644
--- a/rudnik/order.py
+++ b/rudnik/order.py
@@ -3,16 +3,14 @@
 import os
 import re
 import secrets
-import subprocess
 import tempfile
 from collections.abc import Callable, Mapping
 from pathlib import Path
 
-from rudnik import cli, conf
+from rudnik import cli, conf, project
 
 ORDER = "specs/ORDER.md"
 ATTEMPTS = 5
-GIT_TIMEOUT_SECONDS = 120
 SPEC = re.compile(r"\d+-\S+")
 NEXT = re.compile(r"next (\d+)")
 HOLD = re.compile(r"hold(?: (.*))?")  # the project's hold line (spec 259)
@@ -223,31 +221,19 @@ class Order:
 def _git(
     repo: Path, *args: str, env: dict[str, str] | None = None, stdin: str | None = None
 ) -> str:
-    done = _run(repo, *args, env=env, stdin=stdin)
+    done = project.raw(
+        repo, *args, env=env, stdin=None if stdin is None else _encode(stdin)
+    )
     if done.returncode != 0:
         raise cli.Refused(f"git {args[0]} in {repo}: {_decode(done.stderr).strip()}")
     return _decode(done.stdout).strip()
 
 
-def _run(
-    repo: Path, *args: str, env: dict[str, str] | None = None, stdin: str | None = None
-) -> subprocess.CompletedProcess[bytes]:
-    """Git in bytes both ways: text mode would turn a file's CRLF into LF on the way in."""
-    return subprocess.run(
-        ["git", "-C", str(repo), *args],
-        input=None if stdin is None else _encode(stdin),
-        env=env,
-        capture_output=True,
-        check=False,
-        timeout=GIT_TIMEOUT_SECONDS,
-    )
-
-
 def _identity(repo: Path, base: Mapping[str, str]) -> dict[str, str]:
     """base, with `rudnik` at `localhost` where neither it nor the repository names one."""
     env = dict(base)
     for key, default in (("name", "rudnik"), ("email", "rudnik@localhost")):
-        if _run(repo, "config", "--get", f"user.{key}").returncode == 0:
+        if project.raw(repo, "config", "--get", f"user.{key}").returncode == 0:
             continue
         for role in ("AUTHOR", "COMMITTER"):
             env.setdefault(f"GIT_{role}_{key.upper()}", default)
@@ -256,7 +242,7 @@ def _identity(repo: Path, base: Mapping[str, str]) -> dict[str, str]:
 
 def _reader(repo: Path, base: str) -> Callable[[str], str | None]:
     def read(path: str) -> str | None:
-        done = _run(repo, "show", f"{base}:{path}")
+        done = project.raw(repo, "show", f"{base}:{path}")
         return _decode(done.stdout) if done.returncode == 0 else None
 
     return read
@@ -303,7 +289,7 @@ def commit(
         sha = _git(repo, "commit-tree", tree, "-p", base, "-m", message, env=env)
         to = f"{sha}:refs/heads/main"
         with conf.locked(repo):  # a push moves origin/main in the clone too
-            pushed = _run(repo, "push", "--porcelain", "origin", to, env=remote)
+            pushed = project.raw(repo, "push", "--porcelain", "origin", to, env=remote)
             if pushed.returncode == 0:
                 _git(repo, "update-ref", "refs/remotes/origin/main", sha)
                 return sha
diff --git a/rudnik/plan.py b/rudnik/plan.py
index 68374ffc..9abd168d 100644
--- a/rudnik/plan.py
+++ b/rudnik/plan.py
@@ -30,7 +30,6 @@ ASKS_AT_MOST = 3
 WHITESPACE = re.compile(r"\s+")
 KIT_OPTIONS = ("narrow the line to one feature", "split the line into two lines")
 LETTERS = "abcdefghijklmnopqrstuvwxyz"
-GIT_TIMEOUT_SECONDS = 120
 REFUSED_TWICE = 2  # the role asks a faulty answer once more, then fails (spec 010)
 MENDED = "The planner, on the builder's stop: "
 MEND = """A feature stopped; why is below: BLOCKED is the builder's own words, ROUNDS the last of three red checks or
@@ -206,13 +205,7 @@ def _prompt(
 
 
 def _git(cwd: Path, *args: str) -> None:
-    done = subprocess.run(
-        ["git", "-C", str(cwd), *args],
-        capture_output=True,
-        text=True,
-        check=False,
-        timeout=GIT_TIMEOUT_SECONDS,
-    )
+    done = project.run(cwd, *args)
     if done.returncode != 0:
         raise cli.Refused(f"git {args[0]} in {cwd}: {done.stderr.strip()}")
 
diff --git a/rudnik/project.py b/rudnik/project.py
index ebf497ba..134ab96c 100644
--- a/rudnik/project.py
+++ b/rudnik/project.py
@@ -6,6 +6,7 @@ import re
 import stat
 import subprocess
 import tomllib
+from collections.abc import Mapping
 from pathlib import Path
 from urllib.parse import urlsplit
 
@@ -13,6 +14,13 @@ from rudnik import cli, conf
 
 SETTINGS = ".rudnik.toml"
 GIT_TIMEOUT_SECONDS = 120
+# Who the kit's own commits are by, whatever git's config or environment say (spec 355).
+IDENTITY = {
+    "GIT_AUTHOR_NAME": "rudnik",
+    "GIT_AUTHOR_EMAIL": "rudnik@localhost",
+    "GIT_COMMITTER_NAME": "rudnik",
+    "GIT_COMMITTER_EMAIL": "rudnik@localhost",
+}
 # Printable and without a space: nothing in a token can end the header it rides in.
 TOKEN = re.compile(r"[\x21-\x7e]+")
 # A token file with any of these bits set is readable by someone else.
@@ -34,18 +42,52 @@ def projects() -> list[str]:
     )
 
 
-def git(project: str, *args: str) -> subprocess.CompletedProcess[str]:
-    """Git in the project's clone with git's environment for its remote."""
+def run(
+    where: Path | None,
+    *args: str,
+    env: Mapping[str, str] | None = None,
+    stdin: str | None = None,
+    cwd: Path | None = None,
+    errors: str = "strict",
+) -> subprocess.CompletedProcess[str]:
+    """Git in where, a work tree or a repository (anywhere when None), as text; env over this process's (spec 355)."""
     return subprocess.run(
-        ["git", "-C", str(main(project)), *args],
-        env=env(project),
+        ["git", *([] if where is None else ["-C", str(where)]), *args],
+        input=stdin,
+        env=None if env is None else {**os.environ, **env},
+        cwd=cwd,
         capture_output=True,
         text=True,
+        errors=errors,
         check=False,
         timeout=GIT_TIMEOUT_SECONDS,
     )
 
 
+def raw(
+    where: Path,
+    *args: str,
+    env: Mapping[str, str] | None = None,
+    stdin: bytes | None = None,
+) -> subprocess.CompletedProcess[bytes]:
+    """Git in where in bytes both ways: text would turn a file's CRLF into LF (spec 355)."""
+    return subprocess.run(
+        ["git", "-C", str(where), *args],
+        input=stdin,
+        env=None if env is None else {**os.environ, **env},
+        capture_output=True,
+        check=False,
+        timeout=GIT_TIMEOUT_SECONDS,
+    )
+
+
+def git(
+    project: str, *args: str, identity: bool = False
+) -> subprocess.CompletedProcess[str]:
+    """Git in the project's clone with git's environment for its remote; identity commits as the kit."""
+    return run(main(project), *args, env=env(project) | (IDENTITY if identity else {}))
+
+
 def show(project: str, path: str) -> str | None:
     """The file at origin/main as last fetched, or None when main has no such file."""
     done = git(project, "show", f"origin/main:{path}")
@@ -88,14 +130,7 @@ def _token(project: str) -> str | None:
 
 
 def _origin(project: str) -> str:
-    done = subprocess.run(
-        ["git", "-C", str(main(project)), "config", "--get", "remote.origin.url"],
-        capture_output=True,
-        text=True,
-        check=False,
-        timeout=GIT_TIMEOUT_SECONDS,
-    )
-    return done.stdout.strip()
+    return run(main(project), "config", "--get", "remote.origin.url").stdout.strip()
 
 
 def header_target(url: str) -> str | None:
diff --git a/rudnik/review.py b/rudnik/review.py
index 26eb8c20..e36fc2d3 100644
--- a/rudnik/review.py
+++ b/rudnik/review.py
@@ -107,18 +107,8 @@ def check(answer: object) -> list[str]:
     return faults
 
 
-def _git(clone: Path, *args: str) -> subprocess.CompletedProcess[str]:
-    return subprocess.run(
-        ["git", "-C", str(clone), *args],
-        capture_output=True,
-        text=True,
-        check=False,
-        timeout=project.GIT_TIMEOUT_SECONDS,
-    )
-
-
 def _out(clone: Path, *args: str) -> str:
-    done = _git(clone, *args)
+    done = project.run(clone, *args)
     if done.returncode != 0:
         raise cli.Refused(f"git {args[0]} in the review's clone: {done.stderr.strip()}")
     return done.stdout
@@ -130,12 +120,12 @@ def _base(f: Feature, clone: Path, head: str, started: str) -> str:
     # A refused or stalled git for main costs the review its main, never the review itself.
     try:
         project.fetch(f.project)
-        fetched = _git(
+        fetched = project.run(
             clone, "fetch", "-q", main, "refs/remotes/origin/main:refs/heads/main"
         )
         if fetched.returncode != 0:
             return started
-        parted = _git(clone, "merge-base", "main", head)
+        parted = project.run(clone, "merge-base", "main", head)
     except (cli.Refused, subprocess.TimeoutExpired):
         return started
     return (
diff --git a/rudnik/ticks/beat.py b/rudnik/ticks/beat.py
index cb9f6894..8ae51b44 100644
--- a/rudnik/ticks/beat.py
+++ b/rudnik/ticks/beat.py
@@ -64,8 +64,8 @@ def _held(name: str) -> set[str]:
     return set(claims.values())
 
 
-def _git(name: str, *args: str) -> str:
-    done = project.git(name, *args)
+def _git(name: str, *args: str, identity: bool = False) -> str:
+    done = project.git(name, *args, identity=identity)
     if done.returncode != 0:
         raise cli.Refused(f"git {args[0]} for {name}: {done.stderr.strip()}")
     return done.stdout.strip()
@@ -96,11 +96,7 @@ def _beat_if_due(name: str, claims: set[str], last_path: Path) -> None:
     message = json.dumps(
         {"box": loop.BOX, "id": made, "at": int(now), "claims": sorted(claims)}
     )
-    sha = _git(
-        name,
-        *("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost"),
-        *("commit-tree", "origin/main^{tree}", "-m", message),
-    )
+    sha = _git(name, "commit-tree", "origin/main^{tree}", "-m", message, identity=True)
     _ = _git(name, "push", "-q", "--force", "origin", f"{sha}:{BEATS}{loop.BOX}-{made}")
     conf.write_atomic(last_path, message + "\n")
 
diff --git a/rudnik/verbs/add.py b/rudnik/verbs/add.py
index fc4d58ff..1334410e 100644
--- a/rudnik/verbs/add.py
+++ b/rudnik/verbs/add.py
@@ -3,7 +3,6 @@
 import hashlib
 import json
 import re
-import subprocess
 import sys
 from collections.abc import Callable
 from pathlib import Path
@@ -140,9 +139,7 @@ def _announce(url: str) -> None:
     ref = ANNOUNCED + hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
     for name in project.projects():
         made = project.git(
-            name,
-            *("-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost"),
-            *("commit-tree", "origin/main^{tree}", "-m", url),
+            name, "commit-tree", "origin/main^{tree}", "-m", url, identity=True
         )
         if made.returncode != 0:
             raise cli.Refused(f"{name}: announcing {url}: {made.stderr.strip()}")
@@ -160,14 +157,7 @@ def _bring(name: str, url: str) -> None:
         return
     clone = project.main(name)
     clone.parent.mkdir(parents=True, exist_ok=True)
-    done = subprocess.run(
-        ["git", "clone", "-q", url, str(clone)],
-        env=project.env(name, url),
-        capture_output=True,
-        text=True,
-        check=False,
-        timeout=project.GIT_TIMEOUT_SECONDS,
-    )
+    done = project.run(None, "clone", "-q", url, str(clone), env=project.env(name, url))
     if done.returncode != 0:
         raise _refusal(name, f"git clone {_shown(url)}: {done.stderr.strip()}")
 
diff --git a/rudnik/verbs/demo.py b/rudnik/verbs/demo.py
index 513bbdfd..8a2c4340 100644
--- a/rudnik/verbs/demo.py
+++ b/rudnik/verbs/demo.py
@@ -1,11 +1,10 @@
 """Make a project with one feature to land, beside a bare remote of its own, and add it: `rudnik demo [folder]`."""
 
 import os
-import subprocess
 import tempfile
 from pathlib import Path
 
-from rudnik import cli, gate, project, role, route
+from rudnik import cli, project, role, route
 from rudnik.verbs import add
 
 DEFAULT_FOLDER = "rudnik-demo"
@@ -94,15 +93,8 @@ FILES = {
 
 def _git(env: dict[str, str], bare: Path, *args: str, stdin: str = "") -> str:
     """Git on bare alone, named by --git-dir; its output."""
-    done = subprocess.run(
-        ["git", "-c", "commit.gpgsign=false", "--git-dir", str(bare), *args],
-        input=stdin,
-        env=env,
-        capture_output=True,
-        text=True,
-        check=False,
-        timeout=project.GIT_TIMEOUT_SECONDS,
-    )
+    git = ["-c", "commit.gpgsign=false", "--git-dir", str(bare), *args]
+    done = project.run(None, *git, env=env, stdin=stdin)
     if done.returncode != 0:
         raise cli.Refused(f"git {' '.join(args)} in {bare}: {done.stderr.strip()}")
     return done.stdout.strip()
@@ -122,7 +114,7 @@ def _make(bare: Path) -> None:
 
     Built from blobs and a scratch index, with no work tree: no ignore rule, attribute filter or hook
     of the user's git config can drop or change a file, or refuse the commit."""
-    env = {**os.environ, **gate.MERGE_IDENTITY}
+    env = {**os.environ, **project.IDENTITY}
     _ = _git(env, bare, "init", "-q", "--bare")
     _ = _git(env, bare, "symbolic-ref", "HEAD", f"refs/heads/{BRANCH}")
     blobs = [
diff --git a/rudnik/verbs/push.py b/rudnik/verbs/push.py
index df28e8ab..9cb2249f 100644
--- a/rudnik/verbs/push.py
+++ b/rudnik/verbs/push.py
@@ -39,8 +39,8 @@ def _planned(path: Path) -> dict[str, object]:
     return {"id": path.stem, "slug": path.stem, "needs": needs, "text": body}
 
 
-def _out(name: str, *args: str) -> str:
-    done = project.git(name, *args)
+def _out(name: str, *args: str, identity: bool = False) -> str:
+    done = project.git(name, *args, identity=identity)
     if done.returncode != 0:
         raise cli.Refused(f"git {args[0]}: {cli.one_line(done.stderr.strip())}")
     return done.stdout.strip()
@@ -54,8 +54,9 @@ def _landing(name: str, sha: str, mine: set[str], base: str, main: str) -> str:
     if merged.returncode or mine & set(_paths(name, base, main)):
         raise cli.Refused(f"{name}: main moved onto a file {sha[:12]} changes: pull")
     tree, message = merged.stdout.split("\n", 1)[0], f"Merge main into {sha[:12]}"
-    who = ["-c", "user.name=rudnik", "-c", "user.email=rudnik@localhost", "commit-tree"]
-    return _out(name, *who, tree, "-p", main, "-p", sha, "-m", message)
+    return _out(
+        name, "commit-tree", tree, "-p", main, "-p", sha, "-m", message, identity=True
+    )
 
 
 def _paths(name: str, base: str, sha: str) -> list[str]:
@@ -66,12 +67,7 @@ def _paths(name: str, base: str, sha: str) -> list[str]:
 def _open(here: Path) -> str:
     """The git step left open in the clone here, by OPEN's word; "" when none or no clone (spec 362)."""
     for mark, word in OPEN.items():
         # one path a run, read as bytes: a git folder whose path holds a newline is read whole
-        done = subprocess.run(
-            ["git", "-C", str(here), "rev-parse", "--git-path", mark],
-            capture_output=True,
-            check=False,
-            timeout=project.GIT_TIMEOUT_SECONDS,
-        )
+        done = project.raw(here, "rev-parse", "--git-path", mark)
         if done.returncode != 0:
             return ""
@@ -132,22 +128,8 @@ def _here(here: Path) -> list[str]:
     """The held project the clone here pushes to, by its origin url's name, when the box holds more than one; else none."""
     held = project.projects()
     try:
-        found = subprocess.run(
-            [
-                "git",
-                "-C",
-                str(here),
-                "config",
-                "-z",
-                "--show-scope",
-                "--get-all",
-                ORIGIN,
-            ],
-            capture_output=True,
-            text=True,
-            check=False,
-            timeout=project.GIT_TIMEOUT_SECONDS,
-        ).stdout.split("\0")
+        said = project.run(here, "config", "-z", "--show-scope", "--get-all", ORIGIN)
+        found = said.stdout.split("\0")
         # -z: each scope and url ends in a NUL, so a newline or tab in a url is the url's own;
         # the clone's own files, with what they include; an origin from global, system or env config is no clone's
         scoped = zip(found[0:-1:2], found[1::2], strict=True)
diff --git a/tests/test_land_edges.py b/tests/test_land_edges.py
index afcce58b..ce02dc06 100644
--- a/tests/test_land_edges.py
+++ b/tests/test_land_edges.py
@@ -236,17 +236,17 @@ def test_a_remote_that_never_answers_is_a_wait(
         answer = land.land(f)
     assert answer.split()[:3] == ["wait", "-", "remote"], answer
 
-    run = land._git
+    run = project.run
 
     def stalled_push(
-        repo: Path, *args: str, env: dict[str, str] | None = None
+        repo: Path | None, *args: str, **kw: object
     ) -> subprocess.CompletedProcess[str]:
         if args[0] == "push":
             raise subprocess.TimeoutExpired(["git", *args], 120)
-        return run(repo, *args, env=env)
+        return run(repo, *args, **kw)  # pyright: ignore[reportArgumentType]
 
     with monkeypatch.context() as patch:
-        patch.setattr(land, "_git", stalled_push)
+        patch.setattr(project, "run", stalled_push)
         answer = land.land(f)
     assert answer.split()[:3] == ["wait", "-", "remote"], answer
     assert _main(remote) == before
@@ -477,7 +477,7 @@ def test_a_lease_step_the_remote_refuses_or_never_answers_is_a_wait(
 
     # The ref read again after a refused push never answers: a wait, main as it was, no turn.
     _regate(late)
-    run, made = land._git, land._commit  # pyright: ignore[reportPrivateUsage]
+    run, made = project.run, land._commit  # pyright: ignore[reportPrivateUsage]
     pushes: list[str] = []
     moved: list[str] = []
 
@@ -487,16 +487,16 @@ def test_a_lease_step_the_remote_refuses_or_never_answers_is_a_wait(
         return commit
 
     def stalled_read(
-        repo: Path, *args: str, env: dict[str, str] | None = None
+        repo: Path | None, *args: str, **kw: object
     ) -> subprocess.CompletedProcess[str]:
         pushes.extend(args[:1] if args[0] == "push" else [])
         if args[0] == "ls-remote" and pushes:
             raise subprocess.TimeoutExpired(["git", *args], 120)
-        return run(repo, *args, env=env)
+        return run(repo, *args, **kw)  # pyright: ignore[reportArgumentType]
 
     with monkeypatch.context() as patch:
         patch.setattr(land, "_commit", then_main_moves)
-        patch.setattr(land, "_git", stalled_read)
+        patch.setattr(project, "run", stalled_read)
         answer = land.land(late)
     assert answer.split()[:3] == ["wait", "-", "remote"] and pushes, answer
     assert [_main(remote)] == moved and _landed(late) == []
@@ -512,16 +512,16 @@ def test_a_lease_step_the_remote_refuses_or_never_answers_is_a_wait(
     _ = _move(mover, 5)
 
     def stalled_push(
-        repo: Path, *args: str, env: dict[str, str] | None = None
+        repo: Path | None, *args: str, **kw: object
     ) -> subprocess.CompletedProcess[str]:
         if args[0] == "push":
             raise subprocess.TimeoutExpired(["git", *args], 120)
-        return run(repo, *args, env=env)
+        return run(repo, *args, **kw)  # pyright: ignore[reportArgumentType]
 
     with w.hold() as status:
         status["step"] = "landing"
     with monkeypatch.context() as patch:
-        patch.setattr(land, "_git", stalled_push)
+        patch.setattr(project, "run", stalled_push)
         answer = land.land(w)
     assert answer.split()[:3] == ["wait", "-", "remote"], answer
     assert _landing(remote) == freed
@@ -638,12 +638,12 @@ def test_a_lease_take_that_timed_out_yet_went_through_is_kept_on_the_retry(
         status["step"] = "landing"
     loop.settle(f, land.land(f))
     assert _turns(f).get("moved") == 1, f.status
-    run = land._git  # pyright: ignore[reportPrivateUsage]
+    run = project.run
 
     def pushed_then_stalled(
-        repo: Path, *args: str, env: dict[str, str] | None = None
+        repo: Path | None, *args: str, **kw: object
     ) -> subprocess.CompletedProcess[str]:
-        done = run(repo, *args, env=env)
+        done = run(repo, *args, **kw)  # pyright: ignore[reportArgumentType]
         if args[0] == "push":
             raise subprocess.TimeoutExpired(["git", *args], 120)
         return done
@@ -652,7 +652,7 @@ def test_a_lease_take_that_timed_out_yet_went_through_is_kept_on_the_retry(
     with f.hold() as status:
         status["step"] = "landing"
     with monkeypatch.context() as patch:
-        patch.setattr(land, "_git", pushed_then_stalled)
+        patch.setattr(project, "run", pushed_then_stalled)
         answer = land.land(f)
     assert answer.split()[:3] == ["wait", "-", "remote"], answer
     taken = _landing(remote)
diff --git a/tests/test_plan.py b/tests/test_plan.py
index 9c9a5424..bebac1cc 100644
--- a/tests/test_plan.py
+++ b/tests/test_plan.py
@@ -28,7 +28,7 @@ for path in (ROOT, HERE):
 
 import kit
 
-from rudnik import call, conf, order, project, seats, spec
+from rudnik import call, conf, order, project, seats, spec
 
 ORDER = "specs/ORDER.md"
 PLAN = "PLAN.md"
@@ -688,7 +688,7 @@ def test_a_faulty_answer_becomes_a_question_and_a_stale_or_replaced_run_commits_
     armed = tmp_path / "armed"
     _fake(tmp_path, f"touch {shlex.quote(str(armed))}\n{good}")
     seen = {"fetch": 0, "push": 0}
-    real_run = order._run
+    real_run = project.raw
 
     def lands_other(files: dict[str, str | None]) -> None:
         text = _show(bare, ORDER)
@@ -703,7 +703,7 @@ def test_a_faulty_answer_becomes_a_question_and_a_stale_or_replaced_run_commits_
                 _push(bare, lands_other, "another spec in the race")
         return real_run(repo, *args, **kw)  # pyright: ignore[reportArgumentType]
 
-    monkeypatch.setattr(order, "_run", run)
+    monkeypatch.setattr(project, "raw", run)
     got = plan.cut("raced")
     assert _answered(got) == "stale", got
     assert seen == {"fetch": 2, "push": 2}, f"make ran {seen['fetch']} times: {seen}"
```
