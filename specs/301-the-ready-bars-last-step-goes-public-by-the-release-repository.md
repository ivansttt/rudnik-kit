# The ready bar's last step goes public by the release repository, which ships the tree whole

## What
docs/ready.md §4 ("Going public, when two passes stand") still describes the way out that spec 160 wrote on 19 Nov 2026:
`git rm -r --cached .claude docs/ready.md` on a public branch, an orphan root commit authored by the no-reply owner, privacy runs
on it, and a push to a new repository. Spec 199 (20 Nov) replaced that way with the release repository: `tools/release.py` copies
a landing's tree whole (`git archive` of the Land; `test_a_release_carries_every_tracked_file_whatever_the_ignore_rules` walks it)
as one commit a release under the no-reply owner, runs `tools/privacy.py` on the tree and `--commits` on the commit, and the
README's clone URL is that repository. So release v0.2.1 ships `.claude/agents/explorer.md`, `.claude/agents/summarise.md` and
`docs/ready.md`, while §4 step 1 says they are left out. A reader of §4 is told to do steps that no longer exist, and the step
that does exist (cut a release, make the release repository public) is missing.

The two agree the smallest true way, by the doc: the release is spec 199's later decision, and what §4 step 1 said to leave out
holds nothing private. The tracked `.claude/` is two generic helper agents (a locating one and a log-condensing one); the
kit's own copies, `.claude/skills/` and `.claude/kit-copies`, are in `.gitignore` and in no tree
(`test_privacy.py` asserts both). docs/ready.md names no person or box and passes `tools/privacy.py` with the private list.
Taking both out of the release instead would make the release tree fail its own suite: `test_rehearse_uses_only_the_readme_on_three_fresh_systems`
reads docs/ready.md, and a stranger who runs `uv run just check` in the kit (the README's Developing) would see it fail.

The release repository is a history, not one commit: `_commit` parents each release on the release repository's `main`
(`commit-tree -p origin/main`) and runs `--commits` on the new commit alone (`<commit>^!`), and `_stage` checks the new tree
alone. Making it public publishes every earlier release's tree and commit too, so the last checks read every release, and a
finding is not mended by the next release: the earlier releases still hold it. The way out of a finding is the one the code
already has: on an empty release repository `origin/main` does not resolve, so the release's commit is a root commit holding only
the fixed tree. Its tag must be new on this repository (`git push origin refs/tags/<tag>` cannot move an existing tag), so the
fix raises the version.

After this change:
- docs/ready.md §4 says the public repository is the release repository that `tools/release.py` writes, that the tree ships whole
  (`.claude/agents/` and this file among it), that the kit's copies are ignored, and that each release's parent is the one before,
  so going public publishes every release. Its steps are: cut the release with the private list (release.py runs both privacy
  checks and refuses on a hit); in a clone of the release repository, `tools/privacy.py --commits main` and the tree check on
  every tag; the last read by another family of the newest tag's files and of every earlier release's changes (`git log -p main`);
  the owner's own read of `git log --stat main` and `git ls-tree -r --name-only v<version>`; on a finding, fix on main with the
  version raised, land it, make the release repository anew and empty, cut the release (a root commit) and go back to the checks;
  and making the release repository public. This repository stays private.
- docs/design/product.md's one sentence after "The run" says the last privacy read runs on every release the release repository
  holds and the release repository becomes public (it said "the root commit is made").
- `tests/test_rehearse.py`: spec 160's assertion that §4 step 1 names `docs/ready.md` in a `git rm --cached` line becomes the
  opposite: §4 names `tools/release.py --words <list>`, "ships whole" and "every release", and holds no `--cached` and no
  `--orphan`. Spec 160's `git grep -n 'ready\.md' -- tests rudnik tools justfile` check stays; its comment's last clause changes.

Apply exactly this diff (paths from the repository root, against main 4a4e966b; it carries no index lines, so apply it by content):
```diff
diff --git a/docs/design/product.md b/docs/design/product.md
--- a/docs/design/product.md
+++ b/docs/design/product.md
@@ -329,7 +329,7 @@ session that holds only the README installs the kit and lands the demo feature.
 6. Each run leaves `rudnik report` (machine class, families, timings, stop and wait codes; no text
    the tester or a tool wrote) as `docs/ready/<n>.md`.
 
-When two passes stand, the root commit is made, the last privacy read runs, and the repository
-becomes public.
+When two passes stand, the last privacy read runs on every release the release repository holds, and the
+release repository becomes public.
 
 ## Risks, and what each costs
diff --git a/docs/ready.md b/docs/ready.md
--- a/docs/ready.md
+++ b/docs/ready.md
@@ -41,19 +41,25 @@ run's number from 1, and commit it; the gate's privacy check reads it like every
 
 ## 4. Going public, when two passes stand
 
-1. Leave `.claude/` and this file out of the tree first (`git rm -r --cached .claude docs/ready.md` on the public
-   branch): the skills and agents are the private kit's copies (`.claude/kit-copies`), written for the owner's own
-   boxes and their projects, and the ready bar is the owner's.
-   `specs/`, `CLAUDE.md` and `AGENTS.md` ship: they are how the project builds itself.
-   Then make one root commit of the tree, authored by `ivansttt` at that account's GitHub no-reply
-   address, so no box name of the build history ships:
-   with `NOREPLY` set to that address (`<id>+ivansttt@users.noreply.github.com`, as GitHub's email
-   settings show it), `git checkout --orphan public && git commit -m "Rudnik" --author="ivansttt <$NOREPLY>"`.
-2. Run `tools/privacy.py --commits public` and `tools/privacy.py` on it, with your private list
-   in place. Both exit 0.
-3. The last read: a model of another family than the one that wrote most of the kit reads every
-   file of that commit with one question, does this identify a person, a machine, a network or a
-   private project? Fix what it finds in a new root commit and run step 2 again.
-4. Read the file list yourself: `git ls-tree -r --name-only public`.
-5. Push it as the new repository's `main` (`git push <new remote> public:main`) and make the
-   repository public.
+The public repository is the release repository, which `tools/release.py` writes (spec 199): one commit a
+release, authored by `ivansttt` at that account's GitHub no-reply address, its tree this repository's tree at a
+landing the gate passed, so no box name of the build history ships. The tree ships whole: `specs/`, `CLAUDE.md`,
+`AGENTS.md`, `.claude/agents/` and this file are how the project builds itself and how it is judged ready.
+The copies a building kit writes (`.claude/skills/`, `.claude/kit-copies`) are ignored and in no tree.
+Each release's parent is the release before it, so going public publishes every release, not the newest alone.
+
+1. Cut the release from main with your private list in place: `tools/release.py --words <list>`. It runs
+   `tools/privacy.py` on the release tree and `tools/privacy.py --commits` on the release commit, and refuses
+   on a hit.
+2. In a clone of the release repository, check every release with the same list:
+   `python3 tools/privacy.py --words <list> --commits main` reads each release commit, and for each tag of
+   `git tag -l 'v*'`, `git checkout -q <tag> && python3 tools/privacy.py --words <list>` reads its tree. Each exits 0.
+3. The last read: a model of another family than the one that wrote most of the kit reads every file of the
+   newest release's tag and every change of the releases before it (`git log -p main`) with one question,
+   does this identify a person, a machine, a network or a private project?
+4. Read the file lists yourself: `git log --stat main` and `git ls-tree -r --name-only v<version>` in that clone.
+5. A finding in step 2, 3 or 4 is not mended by the next release alone, since the releases before it still hold
+   it: fix it on main with the version raised, land it, delete the release repository and create it anew,
+   empty, and cut the release (on an empty release repository its commit is a root commit); then go back to
+   step 2.
+6. Make the release repository public. This repository stays private: its history names the boxes that built it.
diff --git a/tests/test_rehearse.py b/tests/test_rehearse.py
--- a/tests/test_rehearse.py
+++ b/tests/test_rehearse.py
@@ -3035,13 +3035,20 @@ def test_rehearse_uses_only_the_readme_on_three_fresh_systems(tmp_path: Path) ->
         host_mark,
     ]
 
-    for grep in (  # Spec 160: (the comment's first two clauses as on main), and the ready bar's §4 step 1 keeps it private.
+    for grep in (  # Spec 160: (the comment's first two clauses as on main), and no code names the ready bar's file.
         "-wiE 'his|him|he' -- docs",
         "-E 'owner.s flee[t]|private flee[t]|ruda[r]' -- docs",
         r"'ready\.md' -- tests rudnik tools justfile",
     ):
         assert not _git("grep", "-n", *shlex.split(grep), cwd=ROOT, code=1), grep
     ready = (ROOT / "docs" / "ready").with_suffix(".md").read_text(encoding="utf-8")
-    assert re.search(r"## 4\..*\n+1\. (.|\n )*?--cached [^`]*docs/ready\.md", ready)
+    # Spec 301: §4 goes public by the release repository, whose tree is this one whole (tools/release.py), so it leaves
+    # nothing out by hand; each release is a child of the last, so the checks read every release.
+    going = ready.split("## 4.", 1)[1]
+    assert "`tools/release.py --words <list>`" in going and "ships whole" in going, (
+        going
+    )
+    assert "every release" in going, going
+    assert "--cached" not in going and "--orphan" not in going, going
     checkout, tree = _checkout(tmp_path, marks)
     home = _host_home(tmp_path, host_mark, held)
     shadow = _shadow(tmp_path)
```

## Acceptance
- [x] `uv run pytest tests/test_rehearse.py` passes (2 walks). `test_rehearse_uses_only_the_readme_on_three_fresh_systems` fails
      with main's docs/ready.md (§4 holds no `tools/release.py --words <list>`), and fails with a §4 that names no "every release".
- [x] `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean with ruff 0.16.10, and `python3 tools/privacy.py`
      passes. (Trial: with specs 302 to 304 beside it on main 4a4e966b, the whole suite gave 493 passed in
      localhost/agent-base:pinned with no network, and 493 passed on a fresh Fedora 43 VM.)

## Inputs
- what: docs/ready.md §4, docs/design/product.md's going-public sentence, and the rehearsal walk's check of them
- from: the tree (`tools/release.py` `_stage` and `_commit`, spec 199)

## Files
- docs/ready.md
- docs/design/product.md
- tests/test_rehearse.py

## Depends on
-

## Size
Docs: 16 lines of docs/ready.md §4 become 22, two lines of product.md change. Tests +7. No code.

## Out of scope
- Leaving `.claude/` or docs/ready.md out of the release in tools/release.py: the owner may still want the bar private; that is a
  spec of its own, and it must first make the release tree's suite pass without docs/ready.md.
- Making tools/release.py check every earlier release, or rewrite the release repository's history itself: §4's manual steps
  cover the one time it goes public; a tool for it is a spec of its own.
- docs/design/product.md's privacy rule 4 ("The first push is one root commit"): the release repository's first commit is a root
  commit, and a release repository made anew after a finding starts with one again, so it stays true.
- Making anything public: the owner's step.
