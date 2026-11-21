# 183 — A broken locked test is mended before the gate, in the same session

## What
From the live kit's spec 1950: a builder that edits a locked test is caught only at review (`rudnik/review.py`, the freeze judge).
By then the gate has run, and the fix needs another round, one of the three (spec 181). After this, `rudnik/build.py`'s `round`
runs the lock plugin's freeze judge (`plugins/lock/rudnik_lock/freeze.py`, `judge`) on the branch's new head as soon as the build
call answers `ok` with a head. The judge gets the same arguments review gives it: the project, the spec, a git tree holding the head,
and the feature's `base`. A FROZEN result makes `round` ask the build role once more, in the same round. The prompt names the spec and
the judge's lines and says to put the locked test back as the lock wrote it, and commit. The call passes the same `sessions` dict the
first call filled. It goes warm when the first call left its seat a session id. When it left none, `role.ask` starts a fresh session, as
it does today; the prompt above is enough for a cold session, so either case has an outcome. The mend call is one more `role.ask`
with role's own per-call build timeout, like every call. HEAD has no round deadline and this spec adds none. The mend does not
count as a round: the round stays one of spec 181's three, and the gate runs once after it. After the mend `round` takes the head
again and judges it once more. A clean head answers `built`. A head that is still FROZEN, a CONFLICT, a mend call that does not
answer `ok`, or a mend that leaves no new commit: each answers exactly as today with the first head, and review still runs the judge
and sends it back. No new mechanism: the judge is the one review already uses, and the mend is the one build call `round` already makes.

## Acceptance
- [x] Test first: extend `test_a_branch_that_edits_its_locked_test_is_blocked_and_one_that_puts_it_back_is_not` in
  `tests/test_lock_freeze.py`. Fake the build call and the take the way `tests/test_build.py` does. A fake builder edits the locked test,
  then puts it back when the second prompt asks. `build.round` answers `built` with the mended head, the builder is asked exactly twice
  in that one round, and the judge on the built head finds nothing frozen. In a second case the fake builder leaves no session id, and
  the mend still runs and answers `built`. A builder that breaks the test again on the mend is answered as today, with the head
  unmended and no third call. On the kit as it is, the first break answers `built` with the frozen head and reaches review.
- [x] Bounded growth: `rudnik/` and `plugins/lock/` together grow by no more than 15 lines.

## Files
- rudnik/build.py
- plugins/lock/rudnik_lock/freeze.py
- tests/test_lock_freeze.py

## Size
~15 lines, ~15 in the walk

## Out of scope
- A round-wide deadline shared by both calls. `role.ask` takes none today; each call keeps its own per-call timeout.
- Changing `rudnik/role.py` or how sessions are kept.
