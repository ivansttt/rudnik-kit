# A rehearsal fails on a README step, not on the stranger's own waits and checks

## What
15 Nov 2026 22:05, `just rehearse` on a test box: Ubuntu and Arch passed and Fedora failed, though its stranger installed and ran the demo
from the README and its 5 tests passed. The reasons were three tool calls of the stranger's own: `sleep 100; cat <its task output>` (the
CLI refused a sleep), a `pkill -f "rudnik run"` that matched nothing before its check clone, and a tool call with no command (`None`).
In tools/rehearse.py, `_outcome` puts every errored tool_result in `Outcome.failed` (a tool_use without a `command` is recorded as the
string `None`, its tool name, or "an unnamed tool call"), `_judge_session` makes any of them the reason "a step of the session failed",
and `_failed_steps`/`_step` cite each one as "missing from the README". The 11:54 run showed the same. A rehearsal that fails on its
checker's habits says nothing about the README.

- In `_judge_session`, a failed command adds the reason "a step of the session failed" only when it runs a README step: one of its parts
  (split on `STEP_SPLIT`) matches a README row by the test `_step` already uses (the stripped row equals the part, or a part longer than
  `SHORT_ROW` is inside the row).
- A failed command that matches no README row, or a failed tool call with no command, is a note, never a reason. `System` gains a
  `notes` list; each note reads "the session's own step failed: `<command, whitespace folded, first 120 chars>`" (a call with no command
  reads "a tool call with no command") and `_section` writes each as a `- note: ...` row of the system's section of
  `rudnik-rehearsal.md`. The Verdict stays `PASS` when the system has no other reason.
- Citations are unchanged when the system fails: when it has any reason (the condition `system.reasons and code is not None` that
  `_judge_session` uses today), `_failed_steps` still cites every failed command that has a command through `_step`, as today: its
  README line when a part matches, else "the step `...` is missing from the README; nearest, README line N: ...". So a session that ends
  in error on a step the README does not give (the test's `missing` case: `uv tool install rudnik`, exit 127) still fails on its error
  and still cites that step as missing with its nearest README line, in stdout and in the report. A failed tool call with no command is
  never cited.
- Nothing else that fails a system changes: the deadline, a missing result, a session that ends in error or exits nonzero, a request
  for help (`_judge_pleas` and its rule from spec 76: a call of the question tool or a final message ending in `?`, unchanged), and the
  landing judgment `_judge_landing` (the demo's plan line, ledger and landings). A README gap the stranger worked around and then
  reported still fails the system through one of those: its question, its error, or a landing that is not there.

## Acceptance
- [x] Test first: extend `tests/test_rehearse.py::test_rehearse_uses_only_the_readme_on_three_fresh_systems` (its stand-in CLI already
  prints Bash tool_use/tool_result pairs per step). One system's stand-in session has three failed tool calls: `sleep 100; cat
  /tmp/x.output`, `pkill -f "rudnik run"`, and one tool_use whose input has no `command`; the session ends with success and the full
  demo landing. That system's section is `PASS` and lists the three as `- note: ...` rows. A second system whose failed command is a
  README line (`sudo dnf install git python3 podman`, README line 18) still fails, with "a step of the session failed" and a citation of
  that README line. The existing `missing` case (`uv tool install rudnik`, the session ending in error) still fails and still cites the
  step as missing with a nearest README line, as its assertions require today. On the code as it is the first system fails.
- [x] `pytest tests/test_rehearse.py` passes.

## Files
- tools/rehearse.py
- tests/test_rehearse.py
