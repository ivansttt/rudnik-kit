# A reviewer of another family names defects only

## Size: ~140 lines

## What
After this, a built branch is read once by a model that did not write it, and only a defect sends
it back. Why another family: a model shares its family's blind spots. Why defects only: a review
that also argues style costs a build round for every opinion.

Why the answer is checked whole: `{"findings": [{"severity": "bug", "claim": "Deletes user
data"}]}` names a real defect in a shape the kit did not ask for. A reader that turns an unknown
severity into a note, or drops a finding with a missing field, lands that branch as clean. So an
answer fits whole, or it is no review: it is asked again, and it never becomes `clean`.

`review.run(f)` returns one line and a record. It writes nothing to the status (spec 024).
1. A head already reviewed (`status["reviewed"]["head"]`) by a family that is still no author is
   not reviewed again: `clean`.
2. The reviewer runs in a `read` sandbox on a scratch clone of `f.repo` at the head, with
   `creds.box` (spec 014), so it can open any file and change none. The scratch clone is removed
   whatever the end.
3. **The comparison commit.** `feature.start` gives `f.repo` the branch only, and `build.give`
   (spec 020) is not needed here. The review gets `main` for itself: `project.fetch(f.project)`,
   then the project clone's `origin/main` is fetched into the scratch clone as `main`, and the
   base is `git merge-base main <head>`. So the diff is the branch's own work: a change `main`
   gained after the start is not in it, and neither is `main` merged into the branch.
   When the fetch fails (`cli.Refused`) or there is no merge base, the base is `status["base"]`,
   the commit the feature started from, which `f.repo` always holds. The review goes on; it never
   waits or fails for want of `main`.
4. The prompt holds, in this order: the user's rulings; the contract below; the spec's text; the
   diff of the base to the head. It holds nothing of the builder's session.
5. The contract: report only defects. `BUG` (wrong behaviour or a crash on an input the code
   allows), `SECURITY` (a path someone else's input can exploit), `DATA-LOSS`, `BLOAT` (a new
   dependency, a copy of what the repository has, dead code). Each names the input that goes wrong.
   Never style, naming or a missing test. A `**you:**` box is the owner's and no finding. What
   does not block is a `NOTE`. Answer one JSON object and nothing else:
   `{"findings": [{"severity", "file", "line", "claim", "scenario"}]}`.
6. **`review.check(object)`** returns every fault, one line each:
   - the object's only key is `findings`, and it is a list;
   - each finding is an object with exactly the five keys;
   - `severity` is one of `BUG`, `SECURITY`, `DATA-LOSS`, `BLOAT`, `NOTE`, spelled so;
   - `claim` and `file` are strings that are not empty; `line` is a whole number or null;
   - `scenario` is a string, and not empty for the four severities that block.
7. It asks `role.ask("review", ..., authors=status["authors"], check=review.check)`. The role
   keeps the reviewer off every family that was let write, asks a faulty answer once more with
   its faults, and fails on the second (specs 009, 010).
8. **The answer is one of four**, and only these four (spec 024's table has a row for each):
   - `clean`: the role answered `ok`, the answer passed the check and no finding blocks. The
     record is `{"head", "model", "family"}`.
   - `findings`: `ok`, and a finding blocks. The brief is one line a blocking finding,
     `<file>:<line> <SEVERITY> <claim> (<scenario>)`, then the notes under "not blocking".
   - `wait <until> <code> <why>`: the role answered `wait`, passed on as it came.
   - `failed <why>`: the role answered `failed`, or any other end it can return when every
     reviewer it tried is spent: `refused`, `timeout`, `quota`, `throttled`, `login`, or a state
     this list does not name. The why is `<state>: <the role's why>`. No review was had, so there
     is no record, and spec 027 asks it anew and stops at the third (`no-review`). It is never
     `clean`.
   Only `clean` has a record.
9. `work/review.md` holds the last review as the user reads it. One `review` record goes to the
   ledger, and each attempt is one `call` record.

## Acceptance
- [x] `test_the_review_goes_to_another_family_and_only_defects_block`, with no sandbox, a feature
  started from the kit's remote with one built commit, whose status says `anthropic` wrote it,
  and fakes for `claude` and `codex`:
  - Codex answers one `BUG` and one `NOTE`: the line is `findings`, the brief's first line holds
    the file, the line number, `BUG` and the claim, the note is under "not blocking", and the fake
    `claude` was not called;
  - Codex's prompt holds the spec's text and the diff of the built commit, and opens with a ruling
    set in the status; after `main` gains a file on the remote, the next prompt's diff still holds
    the built commit and not that file;
  - with the remote moved away, the review still runs and its diff holds the built commit;
  - Codex answers `{"findings": []}`: `clean`, and the record names the head, Codex's model and
    `openai`; with that record in the status, the same head again calls no model;
  - with `openai` added to the authors, that head is reviewed again and the line is `wait`: no
    family is left, and Claude is not called;
  - Codex answering with rate-limit words is `wait`, never `clean`;
  - no scratch clone is left after any case.
- [x] `test_a_review_answer_that_does_not_fit_whole_is_never_clean`:
  - `{"findings": [{"severity": "bug", "claim": "Deletes user data"}]}` twice: the line is
    `failed`, the second prompt names the severity and the missing keys, and there is no record;
  - `check` names a fault for each of: a severity `CRITICAL`; a finding with no `claim`; an
    empty `scenario` on a `BUG`; a sixth key; a second top-level key; `findings` that is no list;
  - the same faulty answer and then a well-formed one with a `DATA-LOSS` is `findings`;
  - with `role.ask` replaced by one that answers `refused`, then `timeout`, then `login`: each
    line is `failed` and starts with that state after `failed `, and there is no record.
- [x] `just check` is green.

## Files
- rudnik/review.py
- tests/test_review.py

## Depends on
- 010-an-outage-moves-a-call-and-a-bad-answer-never-does
- 014-a-call-gets-one-credential-in-a-home-of-its-own
- 019-a-feature-is-one-folder-and-one-status-file
