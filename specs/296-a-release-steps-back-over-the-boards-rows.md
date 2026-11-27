# A release steps back over the board's ORDER.md rows to the landing under them

## What
Since spec 295, `tools/release.py` publishes HEAD only when HEAD itself is a `Land <spec>` commit. The board pushes its rows
(`<box> takes a spec`, `... frees silent claims`, `... stopped on ...`) as commits on top of main after a
landing, so a release can be cut only in the window before the next row. Of the last 400 non-merge commits on main, 144 are
rows. After this change `_source` walks back from HEAD over every commit that is a board row, and checks the first commit that is
not one exactly as before. If that commit is a landing the gate passed, it is released: its tree is staged (`_stage`) and
`v<version>` is tagged on it in origin.

A board row is a commit with one parent whose only change is `specs/ORDER.md`. That is the shape `order.commit` and
`order.change` write for every row. A merge or a root commit is never a row (`git diff-tree --name-only -r` lists no path for
either; on main, `git diff-tree --name-only -r 38f108c3`, a `Land` merge, prints nothing). The walk asks the commit's shape alone,
never its message: a real `Land <spec>` is a merge, so the walk always stops on it, and an ORDER.md-only commit whose message
happens to read `Land ...` is stepped over like any other row. The walk stops at any other commit, so a commit that also changes
a file other than ORDER.md, a spec file written by `rudnik add` or a split, or a hand commit is refused as today:
`release: <its sha12> is not a landing the gate passed`. A hand edit of ORDER.md alone is stepped over too. That is safe,
because what is released is the landing's own tree, never a stepped-over ORDER.md. The landing's ORDER.md must still hold its
`<spec> landed <sha12>` row.

Apply exactly this diff (paths from the repository root):
```
--- tests/test_release.py
+++ tests/test_release.py
@@ -1,5 +1,5 @@
 """The release (spec 199): one clean commit on the release repository and `v<version>` on both remotes; its proof (spec 295) is
-the gate's own landing, `Land <spec>`, not a GitHub check run.
+the gate's own landing, `Land <spec>`, not a GitHub check run; the board's rows on top of it are stepped over (spec 296).
 
 Every private string is joined from parts, so this file passes tools/privacy.py.
 """
@@ -171,7 +171,14 @@ def test_a_release_is_one_clean_commit_on_the_release_repository_and_a_tag_on_bo
         ), sha
 
     # 2. 0.1.1 with origin refusing every push: the release repository gets it, origin is named; the rerun only tags origin.
+    # Spec 296: two board rows on top of its landing, each a commit of ORDER.md alone, are stepped over: the landing is released.
     _bump(env, src, "0.1.1", base)
+    bumped = _git(env, src, "rev-parse", "HEAD")
+    for row, said in ((f"014-d {box} building", "takes"), ("014-d ready", "frees")):
+        rows = (src / "specs" / "ORDER.md").read_text(encoding="utf-8")
+        (src / "specs" / "ORDER.md").write_text(rows + row + "\n", encoding="utf-8")
+        _git(env, src, "commit", "-q", "-am", f"{box} {said} a spec")
+    _git(env, src, "push", "-q", "origin", "main")
     hook = origin / "hooks" / "pre-receive"
     hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
     hook.chmod(0o755)
@@ -184,25 +191,32 @@ def test_a_release_is_one_clean_commit_on_the_release_repository_and_a_tag_on_bo
         == f"{first}|rudnik 0.1.1"
     )
     assert "v0.1.1" not in _git(env, origin, "tag").split()
+    assert "014-d" not in _git(env, release, "show", f"{second}:specs/ORDER.md")
     hook.unlink()
     code, out = _release(env, src, words)
     assert code == 0, out
     assert _git(env, release, "rev-list", "main").split() == [second, first]
-    assert _git(env, origin, "rev-parse", "v0.1.1^{commit}") == _git(
-        env, src, "rev-parse", "HEAD"
-    )
+    assert _git(env, origin, "rev-parse", "v0.1.1^{commit}") == bumped
 
     # 3. The same version again is refused, naming the tag; 6. the release repository is unchanged.
     _refused(env, src, words, release, "v0.1.1")
 
-    # 4. A HEAD the gate did not land is refused, naming it: a commit pushed by hand, a `Land` whose ORDER.md lacks its row,
-    # a `Land` whose Tested-On is not its first parent.
+    # 4. A HEAD the gate did not land is refused, naming it: a commit pushed by hand (one that writes ORDER.md as well is no
+    # board row, and a board row on top of it is stepped over only to it), a `Land` whose ORDER.md lacks its row, a `Land`
+    # whose Tested-On is not its first parent.
     _bump(env, src, "0.1.2", base)
     (src / "hand.md").write_text("# by hand\n", encoding="utf-8")
-    _git(env, src, "add", "hand.md")
+    rows = (src / "specs" / "ORDER.md").read_text(encoding="utf-8")
+    (src / "specs" / "ORDER.md").write_text(rows + "015-e ready\n", encoding="utf-8")
+    _git(env, src, "add", "hand.md", "specs/ORDER.md")
     _git(env, src, "commit", "-q", "-m", "Land 010-hand")
+    hand = _git(env, src, "rev-parse", "HEAD")
+    (src / "specs" / "ORDER.md").write_text(
+        rows + f"015-e {box} building\n", encoding="utf-8"
+    )
+    _git(env, src, "commit", "-q", "-am", f"{box} takes a spec")
     _git(env, src, "push", "-q", "origin", "main")
-    _refused(env, src, words, release, "not a landing the gate passed")
+    _refused(env, src, words, release, "not a landing the gate passed", hand[:12])
     _ = _land(env, src, "011-rowless", row=False)
     _refused(env, src, words, release, "ORDER.md", "011-rowless")
     (src / "hand.md").write_text("# by hand again\n", encoding="utf-8")
--- tools/release.py
+++ tools/release.py
@@ -1,5 +1,5 @@
 #!/usr/bin/env python3
-"""usage: release.py --words FILE — publish HEAD as one clean commit on the release repository, tagged on it and origin."""
+"""usage: release.py --words FILE — publish main's newest landing as one clean commit on the release repository, tagged on it and origin."""
 
 import os
 import re
@@ -33,24 +33,40 @@ def _out(cwd: Path, *args: str) -> str:
     return done.stdout.strip()
 
 
-def _source(src: Path) -> tuple[str, str]:
-    """HEAD checked (origin's main, clean, a landing the gate passed); the tag and the release repository."""
+def _said(src: Path, sha: str) -> str:
+    return _out(src, "git", "log", "-1", "--format=%B", sha) + "\n"
+
+
+def _row(src: Path, sha: str) -> bool:
+    """A board row's commit: one parent, and specs/ORDER.md its one change (git diff-tree lists none for a merge or a root)."""
+    return _out(src, "git", "diff-tree", "--name-only", "-r", sha).split()[1:] == [
+        "specs/ORDER.md"
+    ]
+
+
+def _source(src: Path) -> tuple[str, str, str]:
+    """HEAD checked (origin's main, clean, on a landing the gate passed); the landing, the tag and the release repository."""
     head = _out(src, "git", "rev-parse", "HEAD")
     if _out(src, "git", "ls-remote", "origin", "refs/heads/main")[:40] != head:
         raise SystemExit(f"release: HEAD {head[:12]} is not origin's main")
     if _out(src, "git", "status", "--porcelain", "--untracked-files=normal"):
         raise SystemExit("release: the tree is dirty")
     # Since 25 Nov 2026 GitHub Actions stays off here (its failure mails), so a release's proof is the gate's own green
-    # `just check`: HEAD is a `Land <spec>` merge of a gated branch onto its `Tested-On` main, and ORDER.md says it landed.
-    parents = _out(src, "git", "rev-parse", "HEAD^@").split()
-    found = LAND.match(_out(src, "git", "log", "-1", "--format=%B", "HEAD") + "\n")
-    order = _run(src, "git", "show", "HEAD:specs/ORDER.md").stdout.splitlines()
+    # `just check`: a `Land <spec>` merge of a gated branch onto its `Tested-On` main, and ORDER.md says it landed.
+    # The board's rows (a take, a free, a stop) land on top as commits that change specs/ORDER.md alone: they are stepped
+    # over by their shape, never their message, and the landing's own tree is released.
+    land = head
+    while _row(src, land):
+        land = _out(src, "git", "rev-parse", f"{land}^")
+    parents = _out(src, "git", "rev-parse", f"{land}^@").split()
+    found = LAND.match(_said(src, land))
+    order = _run(src, "git", "show", f"{land}:specs/ORDER.md").stdout.splitlines()
     if not (found and parents[:1] == [found[2]] and len(parents) == 2):
-        raise SystemExit(f"release: HEAD {head[:12]} is not a landing the gate passed")
+        raise SystemExit(f"release: {land[:12]} is not a landing the gate passed")
     if f"{found[1]} landed {parents[1][:12]}" not in order:
         raise SystemExit(f"release: ORDER.md does not say {found[1]} landed")
     meta = tomllib.loads((src / "pyproject.toml").read_text(encoding="utf-8"))
-    return f"v{meta['project']['version']}", meta["project"]["urls"]["Repository"]
+    return land, f"v{meta['project']['version']}", meta["project"]["urls"]["Repository"]
 
 
 def _privacy(clone: Path, words: str, *args: str) -> None:
@@ -60,11 +76,11 @@ def _privacy(clone: Path, words: str, *args: str) -> None:
         raise SystemExit(f"release: privacy refuses the release: {hits}")
 
 
-def _stage(src: Path, clone: Path, url: str, words: str) -> str:
-    """The release repository cloned with HEAD's tree staged, ORDER.md's working rows settled; the tree id."""
+def _stage(src: Path, land: str, clone: Path, url: str, words: str) -> str:
+    """The release repository cloned with the landing's tree staged, ORDER.md's working rows settled; the tree id."""
     _ = _out(src, "git", "clone", "-q", url, str(clone))
     _ = _out(clone, "git", "rm", "-rq", "--ignore-unmatch", ".")
-    _ = _out(src, "git", "archive", "-o", str(clone.parent / "tree.tar"), "HEAD")
+    _ = _out(src, "git", "archive", "-o", str(clone.parent / "tree.tar"), land)
     _ = _out(clone, "tar", "-xf", str(clone.parent / "tree.tar"))
     order = clone / "specs" / "ORDER.md"
     if order.is_file():
@@ -85,11 +101,11 @@ def _commit(clone: Path, url: str, tree: str, tag: str, words: str) -> None:
 
 
 def release(src: Path, words: str) -> str:
-    """Publish HEAD; a release whose push to origin failed only gets origin's tag."""
-    tag, url = _source(src)
+    """Publish the landing HEAD is on; a release whose push to origin failed only gets origin's tag."""
+    land, tag, url = _source(src)
     with tempfile.TemporaryDirectory() as tmp:
         clone = Path(tmp) / "release"
-        tree = _stage(src, clone, url, words)
+        tree = _stage(src, land, clone, url, words)
         held = _run(clone, "git", "rev-parse", f"refs/tags/{tag}^{{tree}}")
         if held.returncode != 0:
             _commit(clone, url, tree, tag, words)
@@ -97,7 +113,7 @@ def release(src: Path, words: str) -> str:
             raise SystemExit(f"release: {tag} on {url} holds another tree")
         elif _out(src, "git", "ls-remote", "origin", f"refs/tags/{tag}"):
             raise SystemExit(f"release: {tag} is already released")
-    _ = _out(src, "git", "tag", "-f", tag, "HEAD")
+    _ = _out(src, "git", "tag", "-f", tag, land)
     _ = _out(src, "git", "push", "origin", f"refs/tags/{tag}")
     return f"released {tag} to {url} and origin"
 
```

A new file `tests/grants/296-a-release-steps-back-over-the-boards-rows.txt`, one line:
`tools +16 a release steps back over the board's ORDER.md rows to the landing under them`. tests/test_module_budget.py does not
change.

## Acceptance
- [x] `uv run pytest tests/test_release.py` passes (3 walks). The first walk fails with main's tools/release.py, at step 2:
      `release: HEAD <sha12> is not a landing the gate passed`, because two board rows sit on top of 0.1.1's landing.
- [x] Step 2 shows that the landing is released, not HEAD: the release repository's v0.1.1 ORDER.md has no `014-d` row, and
      origin's `v0.1.1` is the landing's sha. Step 4 shows that a hand commit that writes ORDER.md and hand.md is not stepped over
      even with a board row on top: the refusal names the hand commit's sha12.
- [x] The walk in `_source` is `while _row(src, land):` and asks no commit message: a row is told by its shape alone.
- [x] `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff 0.16.10, and `python3 tools/privacy.py`
      passes.
- [ ] `just check` passes in the gate image with no network. The trial of this change together with spec 297 on main at 38f108c3
      gave 486 passed.

## Inputs
- what: this repository's release tool and its walk
- from: the tree

## Files
- tools/release.py
- tests/test_release.py
- tests/grants/296-a-release-steps-back-over-the-boards-rows.txt

## Depends on
-

## Size
tools/ +16 lines (release.py: `_said` and `_row`, the walk back, and the landing passed to `_stage` and the tag). Tests +16.

## Out of scope
- A spec file pushed on top of a landing (`spec NNN: ...`, `rudnik add`, a split) is not stepped over. The release waits for the
  next landing.
- Telling a board row from a hand edit of ORDER.md by author or message: identities differ from box to box, and the released tree
  is the same either way.
- Running tools/release.py: no release is cut by this spec.
