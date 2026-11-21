# A cut-off answer is a miss

## What
A model's answer whose outer JSON is cut off or broken is a miss, never the object nested inside it (Codex audit, 13 Nov 2026:
`{"wrapper": {"findings": []}, "unfinished":` passed `review.check` as a clean review). `role.scan` reads only objects that open at
the top level of the text: once a `{` outside any value read fails to decode, the brackets inside its span are not read as top-level
objects. A text that holds one whole object beside prose still reads as today.

## Depends on

## Size: ~20 lines

## Acceptance
- [x] In the walk `test_an_answer_is_checked_whole_asked_once_more_and_then_fails` (tests/test_role.py): an answer
  `{"wrapper": {"findings": []}, "unfinished":` is asked once more and then fails, its fault naming no object read; an answer of prose
  around one whole object still passes.
- [x] `just check` is green.

## Files
- rudnik/role.py
- tests/test_role.py
