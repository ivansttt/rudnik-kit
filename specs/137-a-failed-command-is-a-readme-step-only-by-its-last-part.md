# A failed command is a README step only by a part that can give its exit

## Size: ~5 lines
Bounded growth: tools/rehearse.py changes at most 6 lines and grows by at most 2; nothing else in the core changes.

## What
Owner, 17 Nov 2026, on publishing rudnik-core: "just goooo", and the code "tight robust nonslop". The rehearsal's report
decides whether the README is ready, so any reason it gives must be the true one.

17 Nov 2026 rehearsal (origin/main 28c497d), Ubuntu: the session ran its own check
`export PATH="$HOME/.local/bin:$PATH"; cd ~; timeout 110 rudnik doctor 2>&1 | grep -E 'sandbox|seat|families'`, and its
own `timeout 110` killed doctor (exit 143, "Terminated"). For this command the report says "why it fails: a step of the session failed"
and cites "failed step `export PATH="$HOME/.local/bin:$PATH"`: README line 30", which is the one part that ran fine.
In tools/rehearse.py, `_readme_step` splits a command into parts with `STEP_SPLIT` (`&&`, `||`, `;`, newline), scans them
from the last, and returns the first part that is a README row, wherever that part stands. So any command that starts with a
README row counts as a failed README step, whatever failed after it.

Which parts can give a chain its exit status:
- After `;`, a newline or `||`, the chain's exit comes from what follows, so the parts before such a separator never give it.
- An `&&` short-circuits. In the trailing `&&` run (the parts after the last `;`, newline or `||` that is not blank), any part may be the
  one that stopped the chain, and the report cannot tell which without the output.

After this change, `_readme_step` scans only that trailing `&&` run, from its last part, and returns the first part that is a README
row (equal to the row, or longer than `SHORT_ROW` and inside it), with its line. The command is then a README step cited by
that row. If no part of the run is a README row, the command is the session's own step and gets a note (spec 88).
- `cd x; ./install.sh` failing cites `./install.sh`.
- `./install.sh && printf done` failing still cites `./install.sh`, so a failed README step is never read as a pass.
- `./install.sh; my-check` failing is a note, because `my-check` gave the exit.
- `false && ./install.sh` failing cites `./install.sh`. When an `&&` run holds a README row, the README answers for that run.
`_judge_failed` and `_failed_steps` keep calling `_readme_step` as they do now.

## Acceptance
- [x] Test first. In `tests/test_rehearse.py`, add the Ubuntu command above, failing with `Terminated`, to the walk's
  `habits` fault (the `HABITS` steps). The habits system still passes with that command among its notes (`len(noted)`
  becomes 4), and its section has no `failed step` or `README line 30`. In the walk's `dnf` fault, the failing command becomes the
  README row followed by ` && printf done`, and it is still "a step of the session failed", cited by the dnf row's README line.
  On the code as it is, the habits system fails (the test fails).
- [x] `pytest tests/test_rehearse.py tests/test_rehearse_plea_judged.py` passes.

## Files
- tools/rehearse.py
- tests/test_rehearse.py

## Depends on
-

## Out of scope
Telling, from the output, which part of an `&&` run stopped the chain. A README step decorated by the session
(`./install.sh 2>&1 | tail -3`); pipes are not split, and matching such a step is a wider question than this misattribution.
What else fails a system.
