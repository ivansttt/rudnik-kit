# 232-sweep-ends-a-client-on-a-python-without-pidfd's review, after it landed

## What
232-sweep-ends-a-client-on-a-python-without-pidfd landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, add one test of your own for the defect, beside the locked walk in the same file, that fails on main; never change the locked walk (spec 1877). Run the checks, commit:
BUG | rudnik/sweep.py:273 | REPEAT: The fallback still exceeds the END_SECONDS deadline because its final sleep is not bounded by the remaining time. | With pidfd_open absent, a client remaining in state D, and each post-kill _stat read taking 0.02 seconds, a mocked monotonic clock shows Cannot raised 10.01 seconds after SIGKILL: the unconditional 0.05-second sleep crosses the 10-second deadline. | cites: "specs/232-sweep-ends-a-client-on-a-python-without-pidfd.md: "reads `_stat(pid)` every 0.05 s for at most `END_SECONDS`"." (id b3e60f9a6af9)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
rudnik/sweep.py:262 ruff TRY003: Avoid specifying long messages outside the exception class (id 3d38f8be0f07)
tests/test_sandbox_sweep.py:303 ruff S603: `subprocess` call: check for execution of untrusted input (id d3e55542219b)
tests/test_sandbox_sweep.py:304 ruff S607: Starting a process with a partial executable path
tests/test_sandbox_sweep.py:351 ruff SIM105: Use `contextlib.suppress(ProcessLookupError)` instead of `try`-`except`-`pass` (id da6615efe7b8)
rudnik/sweep.py:17 semgrep opt.analysers.semgrep-learned.sql.sql-value-exceeds-column-length: String constant longer than the String(16)/VARCHAR(16) column it is persisted into. (id 1fa089c8b5fe)
rudnik/sweep.py:222 semgrep opt.analysers.semgrep-learned.sql.sql-feature-gated-on-never-true-condition: A cache or optimization branch is gated on a condition that is never satisfied at its callsites (e.g. `if not nullpool:` when every caller passes `nullpool=True` by default), leaving the branch permanently dormant. (id 72112901edd9)
rudnik/sweep.py:257 semgrep opt.analysers.semgrep-learned.python.python-exception-for-control-flow: Exception is caught for normal control flow. Prefer a direct lookup that returns a None sentinel instead of raising and catching an exception. (id 64e091810eab)
rudnik/sweep.py:271 semgrep opt.analysers.semgrep-learned.python.python-truthiness-instead-of-none-check: Optional value tested for truthiness instead of `is not None`; None and empty values are treated the same. (id 1c6bfd257b01)
rudnik/sweep.py:273 semgrep opt.semgrep-rules.python.lang.best-practice.arbitrary-sleep: time.sleep() call; did you mean to leave this in? (id c3bc32de119f)
tests/test_sandbox_sweep.py:301 semgrep opt.analysers.semgrep-learned.sql.sql-adjacent-strings-not-concatenated: Adjacent string literals are not concatenated (id 193b916f110b)
tests/test_sandbox_sweep.py:303 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'Popen' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id 49df597758e9)
tests/test_sandbox_sweep.py:308 ruff S603: `subprocess` call: check for execution of untrusted input (id 1c9e6fa3b3d7)
tests/test_sandbox_sweep.py:309 ruff S607: Starting a process with a partial executable path (id 3ec837820a98)
tests/test_sandbox_sweep.py:331 ruff S603: `subprocess` call: check for execution of untrusted input (id 6d11ab651889)
tests/test_sandbox_sweep.py:332 ruff S607: Starting a process with a partial executable path (id 9d4ee7aac746)
tests/test_sandbox_sweep.py:302 semgrep opt.analysers.semgrep-learned.sql.sql-adjacent-strings-not-concatenated: Adjacent string literals are not concatenated (id 616ae090ec1b)
tests/test_sandbox_sweep.py:308 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'Popen' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id afc40b337c54)
tests/test_sandbox_sweep.py:331 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'Popen' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id 449b8687b7bd)
tests/test_sandbox_sweep.py:351 semgrep opt.analysers.semgrep-learned.python.python-exception-for-control-flow: Exception is caught for normal control flow. Prefer a direct lookup that returns a None sentinel instead of raising and catching an exception. (id 9fc5e151f572)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## The bar, as the planner reads it (21 Nov 2026)
A read of `/proc/<pid>/stat` blocks for a time the code cannot know before it returns, so "at most `END_SECONDS`" means what the
code controls: no sleep ends past the deadline, and no read starts at or past it. In `_kill_and_watch`, after a read that finds the
client still running, the loop raises `Cannot` (the same `STILL_RUNS` text) at once when `time.monotonic()` is at or past the
deadline, and otherwise sleeps `min(WATCH_SECONDS, deadline - time.monotonic())`. Cannot then comes at most one read's own length
past the deadline; that one read is the only overshoot, and the review's 10.01 s case (a 0.05 s sleep from 9.96 s) is gone.

## Depends on
- 232-sweep-ends-a-client-on-a-python-without-pidfd

## Size
about +4 lines in rudnik/sweep.py, about +35 in the new test. rudnik/ adds no import and no module: tests/test_module_budget.py
passes on main (checked 21 Nov 2026) and is not in ## Files, so a red there is this change's own growth or import; keep the fix
inside the loop of `_kill_and_watch`.

## Acceptance
- [ ] A new test beside the locked walk in tests/test_sandbox_sweep.py (the walk unchanged) monkeypatches, on `rudnik.sweep`, a
  fake `time.monotonic` and `time.sleep` that advance one clock, `os.kill` as a no-op, `os.pidfd_open` absent, and `_stat` giving
  `("D", <same start>)` and advancing the clock 0.02 s per read. Calling the fallback raises `Cannot` with the `STILL_RUNS` text;
  every sleep ends at or before the kill time + `END_SECONDS`, no read starts at or past it, and Cannot comes at most 0.02 s past
  it. On main it fails (a sleep ends at 10.01 s).
- [ ] tests/test_sandbox_sweep.py, tests/test_sandbox_sweep_unjudged.py, tests/test_sandbox_sweep_empty.py and
  tests/test_module_budget.py pass.
- [ ] Each analyser note above is either fixed in the two files or answered with a `NOTE-WRONG: <id>: <why>` line in the commit.

## Files
- rudnik/sweep.py
- tests/test_sandbox_sweep.py
