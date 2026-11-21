# 184 — A push refused the same way twice stops

## What
From the live kit's spec 1945: a push that git refuses for good (a protected branch, a hook, a token without write access) becomes
`wait - remote <git's words>` (`rudnik/land.py`). It is tried again every 10 minutes with no count, so the feature never finishes
and nobody is told. After this, the landing keeps the words of the last remote refusal, along with main's sha and the head's. When the
same words come back on the same heads, the feature stops as `cannot-land`, and the stop names git's words. A timeout or a failed
fetch stays a wait. So does a refusal whose heads have moved. The new code lives where every stop code lives: in `ledger.STOPS`
(`rudnik/ledger.py`). `stops.py` and `loop.py` read that one tuple, and the board and `rudnik status` name a stop from it. No other
module defines its own copy (`tests/test_module_budget.py::test_the_core_imports_one_way_and_the_ledger_owns_its_codes`).

## Acceptance
- [x] Test first: extend `test_a_remote_that_never_answers_is_a_wait` in `tests/test_land_edges.py` with a pre-receive hook that
  rejects every push. The first landing is `wait - remote`, and the second on the same heads stops as `cannot-land` with the hook's
  words. A remote that never answers is still a wait. On the kit as it is, the second landing waits again.
- [x] `cannot-land` is added to `STOPS` in `rudnik/ledger.py`. That makes it a stop code that `stops.stop` and `ledger.check` accept, and one the board and `rudnik status` name like the others. `loop.STOPS`, `stops.STOPS` and `ledger.STOPS` stay the one object.
- [x] Bounded growth: `rudnik/` grows by no more than 10 lines.

## Files
- rudnik/ledger.py
- rudnik/land.py
- rudnik/loop.py
- tests/test_land_edges.py

## Size
~10 lines, ~10 in the walk
