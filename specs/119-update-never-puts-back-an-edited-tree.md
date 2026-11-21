# The update plug-in never puts back a running tree that has local changes

## What
Split from 116-115-review-left, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/116-115-review-left on GitHub: reuse what holds.

This is spec 115's review defect a940620e12c0. When the running kit's checkout is `<state>/update/v<running>/tree` (a release the loop switched to earlier), `_worktree` reuses that tree if HEAD equals origin's tag, even when files in it were edited. A failed switch then puts back modified code.

After this spec, `_worktree` runs `git status --porcelain --untracked-files=normal --ignore-submodules=none` on that tree before reusing it. The flags are required. They override any `status.showUntrackedFiles` or `status.ignoreSubmodules` setting in the user's git config, at any level. Without them, `status.showUntrackedFiles=no` hides untracked files and the tree looks clean. Any output line means local changes: a tracked edit, or an untracked file that is not ignored (a nested repository included). With local changes there is no switch. The pass ends with result `not-yet` and line `update: <tag> not yet: the running kit's checkout <path> has local changes`. No `uv tool install` runs, the tag stays proved and is not rejected, and the next pass tries again.

The running kit's tree is only ever read: never reset, cleaned, stashed, checked out or removed. Earlier attempts did those things and the review rejected each one, because they lose the user's work or leave a nested repository behind. A clean tree is reused as before.

Every other caller of `_worktree` keeps its behaviour. Do not edit tests/test_update_switch.py: it is spec 115's lock. Its stand-ins are imported, never copied.

## Acceptance
- [x] Test first: `tests/test_update_putback.py::test_a_running_tree_with_local_changes_is_never_put_back`. It uses the stand-ins of tests/test_update_release.py and tests/test_update_switch.py, imported rather than copied. It switches the loop to v0.2.0 so the running kit's checkout is `<state>/update/v0.2.0/tree`. Then it edits a tracked source file there without committing and proves v0.3.0 with a red installed doctor. The walk checks that:
- the pass ends `not-yet` with the line naming local changes;
- no `uv tool install` ran;
- the edit is still in the tree, byte for byte;
- v0.3.0 is not rejected.
The same holds for an untracked file in the tree, with `status.showUntrackedFiles=no` set in that tree's own git config (`git config` run in the tree, so the user's global config is never touched). Once the edit and the file are removed, the next pass switches, the red doctor puts back, and the tree installed by the put-back has no change against origin's v0.2.0. On the code as it is the walk fails.
- [x] `just check` is green.

## Files
- plugins/update/rudnik_update/__init__.py
- tests/test_update_putback.py
