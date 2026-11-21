# A green, reviewed branch lands on `main` as fetched

## Size: ~130 lines

## What
After this, a feature that passed its gate and its review reaches the remote's `main` in one push,
with no lock and no queue. Why one commit: the code and the order line `landed` travel together,
so the remote never shows a landed feature the order calls building, or the other way round.

Why the landing asks "is this still mine?": a box can go silent, lose its spec to another box, and
come back with a green, reviewed branch. Its judgement is real and its claim is gone. A landing
that only checked the commits would write `landed` over the new holder's line.

In what follows, `<head>` is the feature branch's full commit hash and `<short>` is `head[:12]`,
its first 12 characters. The order line carries `<short>`; the trailers and the commit's parents
carry the full `<head>`.

`land.land(f)` walks, and answers one line:
1. **Found again.** It fetches `main`. A commit on `origin/main`'s first-parent line counts as
   this feature's landing only when all of these hold: its message's first line is `Land <spec>`,
   it carries the trailer `Branch-Commit: <head>`, its second parent is `<head>`, and the order
   file in its own tree has the line `<spec> landed <short>`. Then the feature landed before a
   crash: it goes on at step 7 with that commit. A commit that carries the trailer and fails any
   of the other three is not a landing of this feature; it is ignored and the walk goes on at
   step 2.
2. **Still judged.** When the fetched `main` is not the commit the gate judged
   (`status["gated"]["main"]`), the gate is not green, or the gate or the review is of another
   head, it answers `moved`. The loop judges again; the review stands while the head is the same.
3. **Still independent.** The reviewer's family (`status["reviewed"]["family"]`) must not be in
   `status["authors"]`. This is the rule of spec 009, checked once more where it counts. A
   review that fails it is removed in a hold, and the answer is `moved`.
4. **Still mine.** On the order file of the `main` just fetched,
   `Order.land(spec, <short>, claim)` with the feature's claim (spec 016), so the line becomes
   `<spec> landed <short>`. `order.Lost` answers `lost`, and nothing is pushed.
5. **The commit.** In `f.repo`, by git plumbing: the gate's merge tree with that order file;
   parents `main` and the full `<head>`; the message

   ```
   Land <spec>

   Branch-Commit: <head>
   Tested-On: <main>
   Built-By: <each model that was let write>
   Reviewed-By: <model>
   ```

   with `<head>` and `<main>` as full hashes.
6. **The push.** The commit goes to the remote's `main` with `project.env`. No token is on a
   command line or in a sandbox. Its parent is the `main` whose order line was checked, so a
   line that changes in between moves `main`, and the push is refused: the answer is `moved`. A
   remote out of reach or a missing credential answers `wait - remote <why>`.
7. **Done.** One `landed` record goes to the ledger, then `f.remove()` deletes the feature's
   folder, and the answer is `landed <commit>`. The record holds the feature's whole story,
   because the folder that held it is about to go: `commit`, `claim`, `rounds`
   (`status["round"]`), `authors` and `reviewer` (their families), and `waited`, the seconds it
   stood still by wait code (`status["waited"]`; spec 027 counts them, and until then it is
   empty). It is written once: a landing found again writes it only when the ledger holds none
   of this claim.

## Acceptance
- [x] `test_a_judged_head_lands_in_one_commit_with_its_order_line_and_its_trailers`, on a project
  from the kit's remote with a feature whose branch holds one commit and whose status records a
  green gate and a clean review by another family:
  - `land(f)` answers `landed`; the remote's `main` is a merge of the old `main` and the full
    head; its tree holds the feature's file and an order line `<spec> landed <head[:12]>`;
  - its message holds the four trailers, `Branch-Commit` with the full head, with the builders'
    and the reviewer's models;
  - the feature's folder is gone, and the ledger holds a `landed` record with the commit, the
    claim, the round count, the authors' families, the reviewer's family and, from a status
    that held `{"paused": 130}` as `waited`, that sum;
  - with a new commit on the remote's `main` first, `land` answers `moved` and pushes nothing;
  - with the push done and the folder put back as before it, `land` answers `landed`, the
    remote's `main` has not moved again, and the ledger still holds one `landed` record; with
    that record cut from the ledger too, as a crash before it would leave things, it is written;
  - a commit pushed to the remote's `main` whose message carries `Branch-Commit: <head>` but
    whose order line for the spec is not `landed <head[:12]>`: `land` does not take it as found
    again, does not answer `landed` on its strength, and the feature's folder stays;
  - a remote that is gone answers `wait`.
- [x] `test_a_landing_needs_its_claim_and_a_reviewer_that_never_wrote`, each on a feature that is
  green and reviewed:
  - the order line freed and taken by another box under a new claim, then gated again here so
    that `main` matches: `land` answers `lost`, the remote's `main` has not moved, and the line
    still names the other box and its claim;
  - the line taken again by this same box's name under a new claim: `lost` as well;
  - a status whose reviewer's family is among the authors: `moved`, nothing pushed, and the
    status holds no `reviewed`.
- [x] `just check` is green.

## Files
- rudnik/land.py
- tests/test_land.py

## Depends on
- 024-the-gate-and-the-review-run-side-by-side-and-one-parent-saves
