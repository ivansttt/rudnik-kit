# 377 — The tree names no trial word, so a box proves the next release

## What
A box's update loop proves a release by running that release's own tests (spec 341, `_tests` in plugins/update). One of them,
tests/test_privacy.py `test_this_repository_passes_its_own_check`, runs tools/privacy.py with the release's list: the hosts this
history names and the trial's word, written `p[i]lot` here (the bracketed form never matches its own text). Spec 375 (landed
c8ea4fe1, released as v0.4.0) wrote that word twice, on its lines 6 and 7: "and a <word> who clones the README's release" and
"The <word> rehearsal (2 Dec 2026, ...". The gate ran only the units 375's files reach, so it never ran that test, and v0.4.0
and main 5e2278753 are red on it.

The HP mini-PC rehearsal (2 Dec 2026: a fresh minimal Arch VM, the kit installed from v0.4.0) proved two rehearsal releases
cut on v0.4.0 (v0.4.1 and v0.4.2: the version bumped, nothing else). `rudnik update` rejected both with
`its tests failed: error: Recipe check failed with exit code 2`: 329 passed and 1 failed,
`AssertionError: specs/375-release-0-4-0.md:6: private-list / specs/375-release-0-4-0.md:7: private-list`. The test fails the same
way on a clean v0.4.0 checkout. So every box rejects every release cut from main until those two lines change, and no box
updates itself past v0.4.0.

After this spec no tracked file matches `p[i]lot` (case-insensitive, as tools/privacy.py reads a list; ORDER.md's working rows
aside, which release.py settles). The specs walk lists `p[i]lot` too, so a later spec that writes the word is red at the gate,
as spec 370 did for the older kit's name.

1. specs/375-release-0-4-0.md: on line 6, "and a <word> who clones the README's release" becomes "and a newcomer who clones the
   README's release". On line 7, "only. The <word> rehearsal (2 Dec 2026," becomes "only. The rehearsal (2 Dec 2026,". No other
   line of 375 changes.
2. tests/test_privacy_specs.py: `PRIVATE` gets a seventh entry `"p[i]lot"` after `"fleet-ki[t]"`. The comment above it becomes
   `# The five entries of the spec's grep, the older kit's name (spec 370) and the release's trial word (spec 377), each a pattern`
   / `# that never matches its own text.` (two lines).

## Acceptance
- [x] On main 5e2278753 with step 2 alone, `python3 -m pytest tests/test_privacy.py tests/test_privacy_specs.py` fails both
      `test_this_repository_passes_its_own_check` and `test_the_specs_name_no_box_of_ours` on specs/375 lines 6 and 7. With steps
      1-2 all 3 tests pass (localhost/agent-base:pinned, `--network none`). `ruff check` and `ruff format --check` are clean on
      tests/test_privacy_specs.py.
- [x] `git grep -n -i -E 'p[i]lot' -- . ':!specs/ORDER.md'` prints nothing.
- [x] `just check` is green.

## Inputs
- what: the tracked files of this repository
- from: the tree

## Files
- specs/375-release-0-4-0.md
- tests/test_privacy_specs.py

## Exactly
Step 1 is in words above only: a diff of it would write the word again. Step 2, against main 5e2278753 (`git apply --check` clean):
```diff
diff --git i/tests/test_privacy_specs.py w/tests/test_privacy_specs.py
index 6c9a71bc..64611df2 100644
--- i/tests/test_privacy_specs.py
+++ w/tests/test_privacy_specs.py
@@ -11,7 +11,8 @@ from pathlib import Path
 ROOT = Path(__file__).resolve().parent.parent
 TOOL = ROOT / "tools" / "privacy.py"
 
-# The five entries of the spec's grep and the older kit's name (spec 370), each a pattern that never matches its own text.
+# The five entries of the spec's grep, the older kit's name (spec 370) and the release's trial word (spec 377), each a pattern
+# that never matches its own text.
 PRIVATE = (
     "okn[o]-",
     "[Š]ef",
@@ -19,6 +20,7 @@ PRIVATE = (
     "fleet.s sea[t]",
     "private flee[t]",
     "fleet-ki[t]",
+    "p[i]lot",
 )
 
 # The folder the walk reads, opened at collection: the gate's load record of a unit names what its process opened, and one
```
