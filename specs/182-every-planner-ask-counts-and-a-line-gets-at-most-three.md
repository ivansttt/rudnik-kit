# 182 — Every planner ask counts, and a line gets at most three

## What
20 Nov 2026, from the live kit's spec 2029: a planner that never gets an answer through was asked 107 times in a day. rudnik-core
caps faulty answers at two (`REFUSED_TWICE` in `rudnik/plan.py`). A plan run that fails, times out, waits or comes back stale drops
the claim instead, and the next tick (20 s) starts a new cut on the same line, with no limit. After this, every cut that takes the
claim on a line (`cut` in `rudnik/plan.py`, at its "plan: claim a line to cut" commit) counts as one ask, whether or not it is
answered. The count is written by the cut itself, not by the tick that spawns it. So a start that dies before it claims the line is
not an ask: the tick's own record already handles that case, and `test_a_cut_whose_start_died_before_its_pid_is_found_and_never_doubled`
in `tests/test_plan_tick.py` covers it. That test starts fake and sleeping `rudnik plan` children that never claim, and it stays
unchanged and green. The count lives in the line's plan state and survives a stale answer being voided. At the third ask that gives
no spec, the cut lands the same kit question `REFUSED_TWICE` raises, through `run.land`. The line is then a question, so it is never
cut again until the owner answers or edits the line. An edit to the line starts its count again.

## Acceptance
- [x] Test first: extend `test_a_faulty_answer_becomes_a_question_and_a_stale_or_replaced_run_commits_no_spec` in
  `tests/test_plan.py` with a seat that never answers. Three plan runs claim the line. Then it is a question, and further ticks
  start none. An edit to the line lets a plan run start again. On the kit as it is, a fourth run starts.
- [x] `tests/test_plan_tick.py::test_a_cut_whose_start_died_before_its_pid_is_found_and_never_doubled` passes unchanged: a start
  that never claims the line is not counted.
- [x] Bounded growth: `rudnik/` grows by no more than 10 lines.

## Files
- rudnik/plan.py
- rudnik/ticks/plan.py
- tests/test_plan.py

## Size
~10 lines in rudnik, ~12 in the walk

## Out of scope
- Build rounds: spec 181.
- The tick's spawn path in `rudnik/ticks/plan.py` does not count asks. A start that dies before its claim is spec 026's record,
  not an ask.
