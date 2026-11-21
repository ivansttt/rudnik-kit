# doctor's sandbox proof waits out a machine's cold first start before it says the sandbox fails

## What
Owner, 17 Nov 2026 (the board's "you:" box of spec 136, answered "not right"): in the rehearsal after spec 134 on fresh Ubuntu 24.04 and
Fedora 43, `rudnik doctor` said `FAIL sandbox: `true` in a gate sandbox did not finish in 120 s: (said nothing)`, yet a later sandbox in the
same VM `exited 0` and both landed the demo. The first container a fresh podman starts after the image build is slow (storage set up,
the image's layers first read) and says nothing; doctor read that as a broken sandbox, and a tester would believe it.

- When the proof does not finish in `PROOF_SECONDS` (`rudnik/verbs/doctor.py`), doctor runs it once more with the same bound. A second
  run that exits 0 is `ok sandbox: `true` exited 0 (its first start took over <n> s: a cold podman)`; a second that fails is the FAIL
  as today, naming both runs. A proof that exits non-zero is not run again.

## Acceptance
- [x] Test first: in `tests/test_doctor.py`, a stand-in `sandbox.run` that times out once then exits 0 makes doctor say ok with the cold
  start named; one that times out twice says FAIL naming both; one that times out and then raises `sandbox.Cannot` on the second run says FAIL naming the first run's timeout and the second's error; one that exits 3 runs once. On the kit as it is the first case is FAIL.
- [x] Bounded growth: `rudnik/` grows by no more than 8 lines.

17 Nov 2026 (owner's session): the reviewer found the case this box missed (a retry that cannot start, `sandbox.Cannot`); it is in the walk now, so the walk the tests lock covers it. Write the walk anew from this text, all in `tests/test_doctor.py`.

## Files
- rudnik/verbs/doctor.py
- tests/test_doctor.py

## Size
~15 lines
