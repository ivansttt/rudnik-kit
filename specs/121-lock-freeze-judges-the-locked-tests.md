# The lock plug-in freezes the locked tests, judged in a module and a test file of its own

## What
Split from 99-the-lock-plug-in-freezes-the-locked-tests, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/99-the-lock-plug-in-freezes-the-locked-tests on GitHub: reuse what holds.

After this, a branch that changes a locked test goes back before any model reviews it. The freeze judges what the branch's head holds, not its history, and main's own later edits to a locked file are never blamed on the builder. This is spec 99's rule with nothing taken away. It is built in its own module so it stays clear of the shared tests/test_lock.py and the long rudnik_lock/__init__.py, which held up spec 99's builds.
- plugins/lock/pyproject.toml gains `[project.entry-points."rudnik.judges"] lock = "rudnik_lock.freeze"` (spec 89). The new module `rudnik_lock/freeze.py` holds `judge(project_name, spec, tree, base, head) -> (blocking, notes)`. `base` is where main and head part. Notes are always empty.
- When the remote's `refs/rudnik/lock/<spec>`, fetched into `tree`, is an ancestor of `head`, each `Locked:` path of the lock commit is judged by its blob (`git rev-parse <commit>:<path>`). A path that isn't there counts as "absent".
  - If head's blob equals the lock's, there is no line.
  - If main changed the path after the lock was cut (its blob at `<lock>^` differs from its blob at `base`), the expected file is `git merge-file -p` with `<lock>^` as the ancestor, the lock's blob as one side and base's blob as the other. An absent side merges as empty. If that merge is clean and head's file is byte-equal to it, there is no line. If the merge conflicts, there is one blocking line: `<path> LOCKED main's later edit conflicts with the spec's locked test; the lock must be cut again`.
  - Otherwise there is one blocking line: `<path> LOCKED the spec's locked test was changed; put it back as the lock wrote it`. A deleted locked file is a change. A head that holds main's file without the lock's change is a change.
- A head that does not descend from the lock gets no line. Neither does a lock ref that cannot be fetched.
- No git error and no subprocess.TimeoutExpired escapes `judge`. Every git call catches the timeout where it is made. A lock that cannot be fetched or read gives no line.
- It does not import or change rudnik_lock/__init__.py, and the module is at most 120 lines.

## Acceptance
- [x] Test first: `tests/test_lock_freeze.py::test_a_branch_that_edits_its_locked_test_is_blocked_and_one_that_puts_it_back_is_not`. The test kit's remote holds a lock commit `Lock <spec>` with `Spec-Sha256` and one `Locked: tests/test_frozen.py` trailer, pushed to `refs/rudnik/lock/<spec>`, and a branch that starts from it. `judge`, with `base` the merge-base of main and head, returns these. A commit that edits the locked file gives one blocking line naming it. A later commit that puts the file back as the lock wrote it gives no line. A commit that edits only other files gives no line. A commit that deletes the locked file gives one blocking line. A head that does not descend from the lock gives no line. A spec with no lock ref on the remote gives no line and raises nothing. The `rudnik.judges` entry point `lock` loads `judge`. On the code as it is the test fails.
- [x] Test first: `tests/test_lock_freeze.py::test_mains_later_edit_merged_in_is_not_blamed_and_a_bad_resolution_is`. On that same setup, main commits to the locked file in lines apart from the lock's. That commit merged into the branch, keeping both sides, gives no line. A merge commit whose resolution holds main's file alone (dropping the lock's lines) gives one blocking line. A resolution that adds a line of its own to the two-sided merge gives one blocking line. Main's commit to the very lines the lock wrote, merged in, gives the one conflict line naming the path. On the code as it is the test fails.
- [x] `just check` is green.

## Files
- plugins/lock/pyproject.toml
- plugins/lock/rudnik_lock/freeze.py
- tests/test_lock_freeze.py
