# sweep ends a client on a Python without pidfd

## What
21 Nov 2026: the gate's suite, run with `uv run` on a box whose uv picked its cached managed CPython 3.13.1, failed
tests/test_sandbox_sweep.py::test_a_dead_owners_client_is_killed_before_the_listing with
`AttributeError: module 'os' has no attribute 'pidfd_open'` in rudnik/sweep.py `_kill_and_wait`. Some managed (standalone)
CPython builds lack `os.pidfd_open` and `signal.pidfd_send_signal`; the system Python 3.14 and a managed 3.12.16 on the same box
have them. `uv tool install` of the kit may pick such a build, and then every sweep that finds a dead owner's client crashes the
tick instead of ending the client.

In rudnik/sweep.py, `_kill_and_wait(pid)`:
- When `os` has no `pidfd_open` (checked with `hasattr` at call time, not import time), it first reads the client's start with
  the module's own `_stat(pid)`, the `(state, start)` of `/proc/<pid>/stat`. A `FileNotFoundError` or `ProcessLookupError`
  returns (the client is already gone); another `OSError`, or a `None` from `_stat`, raises `Cannot` with
  `cannot read /proc/<pid>/stat to end process <pid>`. It then sends `os.kill(pid, signal.SIGKILL)` (a `ProcessLookupError`
  returns, another `OSError` raises `Cannot` with `cannot end process <pid>: <err>`) and reads `_stat(pid)` every 0.05 s for at
  most `END_SECONDS`. The client has ended when the file is gone (`FileNotFoundError` or `ProcessLookupError`), when `_stat`
  gives `None`, when the state is `Z`, or when the start is not the one read before the kill: the client was reaped and its pid
  went to another process, which this loop never waits on or kills. Past `END_SECONDS` it raises `Cannot` with the same text
  the pidfd path uses: `process <pid>, a client of a dead owner, still runs <END_SECONDS> s after SIGKILL`.
- With `os.pidfd_open` present, the pidfd path is unchanged.

## Acceptance
- [x] `test_a_dead_owners_client_is_killed_before_the_listing` (tests/test_sandbox_sweep.py) takes `monkeypatch` and, after its
  present assertions and before its `finally`, runs the same case again with `monkeypatch.delattr(os, "pidfd_open",
  raising=False)`: a second orphan `sh -c script x --label <OWNER>=<dead owner>` is started and watched with `own`,
  `runtime.seed({})`, `sandbox.sweep() == []`, the orphan's `wait(timeout=WAIT_SECONDS)` is `-signal.SIGKILL`, and every
  `runtime.seen()` entry recorded after the second sweep began has the orphan not running and `own` running. The `finally` also
  kills the second orphan's group.
- [x] The test passes under the system python3 (which has `os.pidfd_open`) and fails at the base on the second case.
- [x] The fallback ends its wait when the pid's start differs from the one read before the kill, so a reused pid is never
  waited on as the client (the code reads; the walk does not stage a reuse).
- [ ] tests/test_module_budget.py raises `RUDNIK_LINES_BEFORE_143` by the lines rudnik/ grows past the 20 the test allows
  (at most 22), with the line `# sweep ends a client on a Python without pidfd (232): +<n>.` among the unbroken `#` lines
  directly above the constant, placed directly above the 226 line `# doctor names the reboot a kernel upgrade needs (226): +12.`,
  which stays the last line before the constant (tests/test_doctor.py reads it there) while 230's grant stays in that block
  (test_module_budget reads it there). No other line of that file changes.
- [x] tests/test_sandbox_sweep.py, tests/test_sandbox_sweep_unjudged.py, tests/test_sandbox_sweep_empty.py,
  tests/test_module_budget.py and tests/test_doctor.py pass.

## Files
- rudnik/sweep.py
- tests/test_sandbox_sweep.py
- tests/test_module_budget.py

## Depends on
- 234-234-add-with-no-answer-is-refused
- 235-235-readme-names-add-yes-and-its-checks

## Size
about +22 lines in sweep.py, about +25 in the walk; rudnik/ stood 19 past the constant when this was mended, so the raise is
about 21.

## Out of scope
- Pinning the Python that `./install.sh` or `uv tool install` picks.
- Any other use of a pidfd: rudnik/ has none besides `_kill_and_wait`.
- The window between the listing and the start read (or `pidfd_open`): both paths share it and it is not this spec's.
