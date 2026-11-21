# The lock plug-in freezes the locked tests

## Size: ~50 lines
Bounded growth: the lock plug-in grows by at most 50 lines.

## What
After this, a branch that changes a locked test goes back before any model reviews it. A lock the builder can edit is no lock.
Ported from the private kit's freeze, with its rule that main's own later edits to a locked file are never blamed on the builder
(10 Nov 2026). The freeze judges what the branch's head holds, not its history: an edit the builder put back is no edit, and an
edit made inside a merge commit is still one. A locked test file is shared: other specs' locks and main's own landings edit the same
file after this lock was cut, and an honest merge of main keeps both sides (16 Nov 2026: spec 120 edited tests/test_lock.py after
this spec's lock wrote it, and the old rule blocked the merge that kept both). So what head must hold is the lock's change laid onto
main's file, not either one alone.

- The lock plug-in gains a `rudnik.judges` entry point `lock` (spec 89).
- `judge(project_name, spec, tree, base, head)`: `base` is where main and the head part (spec 89). When the remote's
  `refs/rudnik/lock/<spec>` (fetched into `tree`) is an ancestor of `head`, each `Locked:` path of the lock commit is judged by
  its blob (`git rev-parse <commit>:<path>`; a path not there is its own value, "absent"):
  - head's blob equals the lock's: no line;
  - main changed the path since the lock was cut (its blob at `<lock>^` differs from its blob at `base`): the expected file is
    the three-way merge of the path with `<lock>^` as the ancestor, the lock's blob as one side and base's blob as the other, as
    `git merge-file -p` makes it (an absent side merges as empty). When that merge is clean and head's file is byte-equal to it:
    no line, for the difference from the lock is main's own and came in through a merge. When that merge conflicts, one
    blocking line: `<path> LOCKED main's later edit conflicts with the spec's locked test; the lock must be cut again`;
  - otherwise one blocking line: `<path> LOCKED the spec's locked test was changed; put it back as the lock wrote it`.
  A deleted locked file is a change. A head that holds main's file without the lock's change is a change. No notes.
- A head that does not descend from the lock (built before the lock existed, or from a lock since replaced) gets no line: the
  freeze judges only the lock its branch started from.
- A lock ref that cannot be fetched gives no line and no error: the lock is not there to judge by.

## Acceptance
- [ ] Test first: extend `tests/test_lock.py::test_a_specs_tests_are_written_first_proved_red_and_the_build_starts_from_them`.
  On the branch that started from the lock, `judge` with `base` the merge-base of main and head: a commit that edits the locked
  test returns one blocking line naming it; a later commit that puts the file back as the lock wrote it returns no line; a
  commit that edits only other files returns no line; main's own commit to the locked file, in lines apart from the lock's,
  merged into the branch keeping both sides, returns no line; a merge commit whose resolution makes the locked file differ from
  that two-sided merge (it drops the lock's lines and holds main's file alone, or adds a line of its own) returns one blocking
  line; main's commit to the very lines the lock wrote, merged in, returns the one conflict line naming the path.
  On the code as it is the new cases fail.
- [ ] `just check` is green.

## Files
- plugins/lock/pyproject.toml
- plugins/lock/rudnik_lock/__init__.py
- tests/test_lock.py

## Depends on
- 89-a-plug-in-judges-the-branch-before-the-review
- 98-the-lock-plug-in-writes-a-specs-tests-first
