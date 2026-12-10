# 380 — a hard reboot empties no git file

## What
A box that loses power can leave a loose git object or ref file empty: git on Linux does not sync them unless told to. The kit
knows the damage only by its words (rudnik/faults.py:18, `"git-objects": r"objects/\S+ is empty|loose object .* is corrupt"`) and
turns it into a fault spec; nothing prevents it. After this change every git the kit runs carries
`-c core.fsync=loose-object,reference -c core.fsyncMethod=batch`: `project.run` and `project.raw` (rudnik/project.py:55, 75) put
them before `-C`, from one constant `project.DURABLE`.

## Acceptance
- [x] tests/test_gate.py's `test_the_gate_judges_the_branch_merged_with_main_as_it_is_now` runs with a `git` on PATH that appends its
  arguments to a file and then runs the real git: every line of that file written through `project.run` or `project.raw` begins
  `-c core.fsync=loose-object,reference -c core.fsyncMethod=batch`. It fails at the base.
- [x] tests/test_gate*.py, tests/test_order*.py, tests/test_push*.py and tests/test_module_budget.py pass; `ruff check` and
  `ruff format --check` are clean.

## Inputs
- what: every git command the kit runs in a project's clone or a feature's clone
- from: rudnik/project.py `run` and `raw`

## Files
- rudnik/project.py
- tests/test_gate.py

## Depends on
-

## Size
+4 lines under rudnik/ (rudnik/project.py).

## Out of scope
- The git calls that do not go through `project.run` (spec "git is run in one place" brings them in).
- Mending a clone already damaged: `faults.KNOWN` still names it.
