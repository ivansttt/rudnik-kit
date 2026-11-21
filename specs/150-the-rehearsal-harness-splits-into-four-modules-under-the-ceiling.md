# The rehearsal harness splits into four modules, each under the 400-line ceiling, and the ceiling covers tools/


## What
docs/design/product.md: "no module over 400". Spec 126 made the gate check that rule, but only under rudnik/. tools/ ships in the same
public repository, and `tools/rehearse.py` holds 1155 lines (19 Nov 2026, `wc -l`), almost three times the ceiling. The other two Python
files there are under it: privacy.py 313, plugins_md.py 68. Nobody checks tools/, so the file grew one spec at a time (123, 134, 135 each
added 15 to 35 lines).

The file already does four jobs, and they depend on each other in one direction only. The three new modules import nothing of
rehearse.py, and judge and vm do not import each other, so there is no import cycle:

    rehearse.py -> rehearse_stage, rehearse_vm, rehearse_judge
    rehearse_vm.py -> rehearse_stage
    rehearse_judge.py -> rehearse_stage

**`tools/rehearse_stage.py`** (new, ~330 lines): the shared types, running a command, and what the rehearsal stages from this checkout and the
session's logins.
- `ROOT` and its `sys.path` line, the `rudnik.seats._pairs` import, `SETUP_SECONDS`, `REMOTE`, `ENV_NAME`, `HOME_FILE`, `LOGIN`, `SECRET_MIN`
- `Cloud`, `SYSTEMS`, `Setup`, `Staged`, `System`, `_Stop`, `_run`, `_git`, `_runtime`
- `_stage`, `_keys_rows`, `_opt_in`, `_staged_text`, `_codex_counts`, `_logins`, `_leaves`, `_file_secrets`, `_scrub`

**`tools/rehearse_vm.py`** (new, ~360 lines): the cloud images, the runner image and one VM's life up to its session.
- the `rudnik.verbs.doctor` import, `TASK`, `USER`, `HOME`, `CLAUDE`, `SUM_ROW`, `RUNNER`, `RUNNER_FILE`, `OVERLAY_GIB`, `VM_MEMORY`, `VM_CPUS`,
  `VM_DIR`, `BASE_DIR`, `SSH_OPTIONS`, `SSH_RETRY_SECONDS`, `BOOTSTRAP`, `SESSION_ENV`, `SESSION`
- `_cache`, `_sha256`, `_published`, `_download`, `_base`, `_runner`, `_ssh_env`, `Vm`, `_free_port`, `_seed`, `_boot`, `_ready`, `_answers`,
  `_space`, `_prepare`, `_session`

**`tools/rehearse_judge.py`** (new, ~300 lines): reading what the session did and the landing it left.
- `ASK_TOOL`, `PLAN_ROW`, `MARK`, `RUN_SPLIT`, `SHORT_ROW`, `WORD`, `CLOSING`
- `_events`, `Outcome`, `_parts`, `_tool_use`, `_outcome`, `_nearest`, `_readme_step`, `_step`, `_asked`, `_ends_in_question`, `_judge_pleas`,
  `_judge_session`, `_judge_failed`, `_folded`, `_own_step`, `_failed_steps`, `_ledger`, `_lands`, `_families`, `_gap`, `_landing`, `_judge_landing`

**`tools/rehearse.py`** (kept, ~235 lines): the entry `just rehearse` runs. Its docstring stays, and so do the rehearsal's run and its report.
- `REPORT`, `TRANSCRIPTS`, `DEFAULT_DEADLINE_SECONDS`, `CLEANUP_SECONDS`, `INTERRUPTED`, `DEMO_REMOTE`, `STATE`
- `_collect`, `_remove`, `_rehearse`, `_quoted`, `_section`, `_report`, `_said`, `main`, and the `if __name__` line

The move follows spec 126's rules:
- A move, not a rewrite. Each function, class and constant goes with its comments, unchanged, under the same name. The justfile recipe still
  runs `tools/rehearse.py`.
- Python puts the script's own folder first on `sys.path`, so a module imports its siblings by name. It does so the way
  tests/test_rehearse_plea_judged.py imports test_rehearse: `from rehearse_stage import (  # pyright: ignore[reportImplicitRelativeImport]`
  and then the names it uses. No test replaces a name inside the harness. Both rehearsal tests run it as a program through
  `just rehearse`, so a name bound by import is safe.
- rehearse_vm.py imports from rehearse_stage before its `rudnik.verbs.doctor` line (stage's `sys.path` line makes the checkout importable),
  and that line keeps its spec 86 comment. A constant one module defines and another reads is imported from its home, never copied:
  `SETUP_SECONDS`, `ROOT`, `REMOTE`, `TASK`, `RUNNER`.
- Nothing a module holds changes while the harness runs: no function writes a module global. So no state is shared across a seam beyond the
  constants above.
- The test files copy the checkout's tree (`git ls-files -co`), so the new modules reach the copy the walk runs, with no test edit.

The lock extends the existing size walk; it does not delete one. On main the extended walk is red, because rehearse.py's 1155 lines are
over 400. No ceiling line is added to `tests/module_ceilings.toml`: every module here comes in at 400 lines or under.

## Acceptance
- [x] Test first: extend `tests/test_module_budget.py::test_no_module_passes_its_ceiling`. Its last line, `_breaches(ROOT / "rudnik", ...) == []`,
  also holds for `ROOT / "tools"` with the same ceilings file, and its docstring says rudnik/ and tools/. On the code as it is, the test names
  `rehearse.py: 1155 > 400`. After the move it passes.
- [x] `pytest tests/test_rehearse.py tests/test_rehearse_plea_judged.py` passes with neither file edited.
- [x] Bounded growth: tools/ grows by at most 80 lines; tests/test_module_budget.py by at most 3; nothing under rudnik/ changes.

## Files
- tools/rehearse.py
- tools/rehearse_stage.py
- tools/rehearse_vm.py
- tools/rehearse_judge.py
- tests/test_module_budget.py


## Size
~1155 lines moved, ~80 new (three module docstrings and import lists), 2 test lines.

## Out of scope
Any change to what the rehearsal does or reports. The `RUDNIK_LINES_BEFORE_143` total in the one-way-imports test, which 147 left for the next spec
that meets it: this spec touches nothing under rudnik/, and only the locked test may change in a locked file.
