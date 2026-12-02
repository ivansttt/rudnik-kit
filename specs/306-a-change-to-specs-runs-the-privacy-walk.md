# A change to specs/ runs the privacy walk in its gate (withdrawn: landed as spec 307)

## What
This spec is withdrawn and nothing is left to build. It put its locked walk, `test_collecting_this_walk_opens_the_specs_folder`,
in `tests/test_privacy_specs.py`, the same file the build had to change. The lock froze that file, so the fix could not land, and
the build stopped on it. Spec 307 (`307-the-privacy-walk-reaches-every-spec`) rewrote this spec with the walk in a file of its
own, and it landed on main as fd2d2586 (merge a48fb817).

Main now has all of this spec's work. `tests/test_privacy_specs.py` opens the `specs` folder at module level, after `PRIVATE`, so
every load record of the privacy walk names `specs`, a collect-only record too. That means a change to any file under `specs/`,
including one newer than the record, runs the walk in its gate. `tests/test_privacy_specs_folder.py`
`test_collecting_the_privacy_walk_opens_the_specs_folder` is spec 307's lock for it. `specs/ORDER.md` already lists this spec as
withdrawn.

This spec has no build, no locked test and no tests commit. It is not started again: every box below is checked on main, and a
build of it would have no test to commit, which is the "commit once" stop it last hit.

## Acceptance
- [x] `uv run pytest tests/test_privacy_specs_folder.py tests/test_privacy_specs.py` passes on main (2 passed; checked on
      a48fb817).
- [x] Nothing outside `specs/` changed for this spec: `git diff --stat a48fb817 355248c7 -- . ':(exclude)specs'` is empty
      (checked 27 Nov 2026; the only commits since are spec and ORDER edits).

## Inputs
- what: spec 307's landing (the open of `specs` in tests/test_privacy_specs.py and tests/test_privacy_specs_folder.py)
- from: main a48fb817

## Files
- tests/test_privacy_specs.py (read only: it already opens `specs` at collection)

## Depends on
- 307-the-privacy-walk-reaches-every-spec

## Size: 0 lines
No change: spec 307 landed the work.

## Out of scope
- Any further change to the privacy walk or its records: spec 307 covered it.
- rudnik's own gate reach (`plugins/workers/rudnik_workers/reach.py` `units`, spec 283): it needs no change.
- A build or a lock of this spec: it is withdrawn, so its ORDER line stays `withdrawn` and no builder takes it.
