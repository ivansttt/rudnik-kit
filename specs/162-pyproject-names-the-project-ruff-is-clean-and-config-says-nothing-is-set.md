# pyproject names the project, ruff is clean, and config says when nothing is set

## What
19 Nov 2026, the publish audit, reproduced on main 6ecf7c9 with the ruff the sandbox has (0.16.10):

- `pyproject.toml` has no `[project.urls]`, `classifiers` or `keywords`, so the package page links nowhere and a search cannot
  find it. Its `[tool.ruff.lint.per-file-ignores]` (seven entries, with their comments and the table's two-line lead-in about 17
  lines) exempts seven test files from ANN rules, and no `select` turns ANN on: the entries exempt files from rules that never run.
- `ruff check .` gives 8 findings, all in tests:
  `tests/test_rehearse_plea_judged.py:46`, `:48`, `:63` (ISC004), `:82` (B023), `:252` (RUF059);
  `tests/test_split_plugins_md.py:39` (PLW1510); `tests/test_tree.py:563` (PIE810); `tests/test_plugins.py:189` (FURB167, `re.I`).
  `ruff format --check .` would reformat 6: `tests/test_add.py`, `tests/test_guidance.py`, `tests/test_image.py`,
  `tests/test_init.py`, `tests/test_init_config.py`, `tests/test_seats.py`. `rudnik/` is clean on both. A contributor's first
  `ruff check` is red on code they did not touch.
- The formatter joins an implicit concatenation that fits on one line. `tests/test_image.py`, `tests/test_init.py` and
  `tests/test_seats.py` hold credential-shaped literals split on purpose (`"sk-" "ant-oat01-..."`) so that
  `tools/privacy.py` does not read a secret; formatted as they are, they join, and `tests/test_privacy.py::test_this_repository_passes_its_own_check`
  goes red. Written `"sk-" + "ant-oat01-..."`, the formatter leaves the split alone and no lint rule fires (checked on 0.16.10).
- `rudnik config` before `rudnik init` prints the two paths, a blank line, an empty dump (another blank line) and `yours:` with
  nothing after it (`rudnik/verbs/config.py`).

The change:
- `pyproject.toml`: `[project.urls]` Repository `https://github.com/ivansttt/rudnik-core` and Issues (its `/issues`); `keywords`
  (`llm`, `coding-agents`, `ci`, `git`); `classifiers` (Development Status 3 - Alpha, Environment Console, Intended Audience
  Developers, Operating System POSIX Linux, Programming Language Python 3, Topic Software Development Build Tools). The ANN
  per-file-ignores table, its seven entries and all their comments go.
- The 8 findings fixed as ruff's message says: the B023 one by binding the loop variable, the FURB167 one by `re.IGNORECASE`.
- Every split credential-shaped literal in `tests/test_image.py`, `tests/test_init.py` and `tests/test_seats.py` becomes an
  explicit `+` of the same two pieces, first; then the 6 files are formatted with `ruff format`. A trailing comment that would
  push such a line past the width moves to its own line above it. Each string's value stays the same; no test's assertions change.
- `rudnik/verbs/config.py`: with an empty effective configuration it prints `nothing set yet: rudnik init writes found.toml` in place
  of the dump; the `yours:` line is printed only when something is yours.

## Acceptance
- [x] Test first: extend `test_what_you_set_wins_over_what_was_found_and_a_broken_file_is_named` in `tests/test_conf.py`. Before
  `conf.write_found(found)`, `cli.main(["config"])` returns 0, its output holds `nothing set yet` and no line `yours:`. The
  existing end, `lines[-1].strip() == "yours: limits.slots"`, stays. On the kit as it is, the output ends with a bare `yours:`.
- [x] `ruff check --no-cache .` and `ruff format --no-cache --check .` exit 0 with the ruff the sandbox has.
- [x] `tests/test_privacy.py` passes: no credential-shaped literal is whole after formatting.
- [x] `uv build --out-dir <temp>` builds both, and the wheel's `METADATA` holds `Project-URL: Repository, https://github.com/ivansttt/rudnik-core`.
- [x] `tests/test_conf.py`, `tests/test_rehearse_plea_judged.py`, `tests/test_split_plugins_md.py`, `tests/test_tree.py`,
  `tests/test_plugins.py` and the six formatted files pass.
- [x] Bounded growth: `pyproject.toml` grows by no more than 6 lines; `rudnik/verbs/config.py` by no more than 3.

## Files
- pyproject.toml
- rudnik/verbs/config.py
- tests/test_conf.py
- tests/test_rehearse_plea_judged.py
- tests/test_split_plugins_md.py
- tests/test_tree.py
- tests/test_plugins.py
- tests/test_add.py
- tests/test_guidance.py
- tests/test_image.py
- tests/test_init.py
- tests/test_init_config.py
- tests/test_seats.py

## Size
~14 lines added and ~17 removed in pyproject.toml, ~3 in rudnik/verbs/config.py, ~6 in tests/test_conf.py, ~10 across the
eight ruff fixes, ~15 split literals given a `+`; the rest of the format changes are whitespace and line breaks

## Depends on
158 (it extends a walk in `tests/test_image.py`, which this one formats)

## Out of scope
A `ruff` step in `just check` or the workflow: the gate's analysis runs ruff and blocks only a branch's new findings (the justfile
says why). Pinning ruff's version, and any finding a later ruff (the dev group spec 154 brings) adds: that one is its own.
GitHub topics and homepage, CONTRIBUTING, SECURITY and CHANGELOG (the audit's P6, not taken).
