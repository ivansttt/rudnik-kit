# The no-pidfd sweep fallback never sleeps past its END_SECONDS deadline

## What
Split from 236-232-review-left, which stopped after 3 builds without a landing. The project session decided to split the spec or change it. That work is on the GitHub tag archive/236-232-review-left; reuse whatever still holds.

In rudnik/sweep.py `_kill_and_watch` (the fallback when os.pidfd_open is absent), the watch loop must stop sleeping past the deadline. After a `_stat(pid)` read finds the client still running (same start, not a zombie), the loop reads the clock once and uses that one reading for both the check and the sleep:

```python
        left = deadline - time.monotonic()
        if left <= 0:
            raise Cannot(STILL_RUNS.format(pid, END_SECONDS))
        time.sleep(min(WATCH_SECONDS, left))
```

This replaces the bare `time.sleep(WATCH_SECONDS)`. Do not call `time.monotonic()` once for the check and again for the sleep: if the deadline passes between the two calls, the sleep gets a negative length and raises ValueError instead of Cannot. Keep the rest of the loop: `deadline = time.monotonic() + END_SECONDS`, `while time.monotonic() < deadline`, the read and its excepts, and the final `raise Cannot(STILL_RUNS...)`. Do not predict a read's length from an earlier read. A /proc read blocks for a time the code cannot know beforehand, so the one allowed overshoot is the length of the last read.

Add no import or module to rudnik/, and keep the change inside that loop (about +3 lines), so tests/test_module_budget.py stays green. This closes review finding b3e60f9a6af9 on 232: Cannot came 10.01 s after SIGKILL because an unbounded 0.05 s sleep started at 9.96 s.

## The analyser notes, and how each is answered
These are the notes 236 listed. Each one with an id is either fixed or answered in the commit message with a line `NOTE-WRONG: <id>: <why>`.
- rudnik/sweep.py notes: 3d38f8be0f07 (TRY003), 1fa089c8b5fe, 72112901edd9, 64e091810eab, 1c6bfd257b01, c3bc32de119f (arbitrary-sleep; the sleep is the watch's poll interval). Fix one only when the fix stays inside the `_kill_and_watch` loop and adds no import. Answer every other one with a NOTE-WRONG line.
- tests/test_sandbox_sweep.py notes: d3e55542219b, 1c9e6fa3b3d7, 6d11ab651889 (S603); 3ec837820a98, 9d4ee7aac746 (S607); da6615efe7b8 (SIM105); 193b916f110b, 616ae090ec1b (adjacent strings); 49df597758e9, afc40b337c54, 449b8687b7bd (subprocess audit); 9fc5e151f572 (exception for control flow). All of them sit inside the locked walk `test_a_dead_owners_client_is_killed_before_the_listing` (lines 296-355), which must not change. So each one is answered with a NOTE-WRONG line, never fixed.
- The S607 note at tests/test_sandbox_sweep.py:304 has no id. It needs no line and is outside this spec's box. It is the same rule and the same `["sh", ...]` argv as 3ec837820a98, whose answer covers it.

## Depends on
- 232-sweep-ends-a-client-on-a-python-without-pidfd

## Size
About +3 lines in rudnik/sweep.py and about +35 in the new test. rudnik/ gains no import and no module. tests/test_module_budget.py passes on main (checked 21 Nov 2026), so a red there comes from this change's own growth.

## Acceptance
- [x] A new test beside the locked walk in tests/test_sandbox_sweep.py (the walk unchanged) monkeypatches these on `rudnik.sweep`:
  - a fake `time.monotonic` and `time.sleep` that advance one clock; the fake sleep raises ValueError on a negative length, as the real one does
  - `os.kill` as a no-op
  - `os.pidfd_open` absent
  - `_stat` giving `("D", <same start>)` and advancing the clock 0.02 s per read

  Calling the fallback must raise `Cannot` with the `STILL_RUNS` text. Every sleep ends at or before the kill time + `END_SECONDS`, no read starts at or past that time, and Cannot comes at most 0.02 s past it. On main the test fails (a sleep ends at 10.01 s).
- [x] tests/test_sandbox_sweep.py, tests/test_sandbox_sweep_unjudged.py, tests/test_sandbox_sweep_empty.py and tests/test_module_budget.py pass.
- [x] Each analyser note with an id, listed above, is either fixed in rudnik/sweep.py inside the loop or answered with a `NOTE-WRONG: <id>: <why>` line in the commit. The tests/test_sandbox_sweep.py notes are all answered, since the locked walk stays unchanged.

## Files
- rudnik/sweep.py
- tests/test_sandbox_sweep.py
