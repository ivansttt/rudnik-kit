# A fresh checkout is ruff clean, whatever a newer ruff formats in markdown

## What
`tests/test_conf.py::test_a_contributor_finds_the_project_named_and_ruff_clean_on_a_fresh_checkout` fails on main with ruff 0.17.6,
the ruff `uv run` installs today (the project has no lock file and does not pin ruff). `ruff format --check .` names two files:

- `specs/245-note-tells-a-building-feature-and-reject-sends-a-landing-back.md`: ruff 0.17 formats python code fences inside markdown,
  and one fenced line in that spec is longer than the default line length. Specs are prose: a fence shows a builder the shape of a
  change and is never run. A spec once on main is not rewritten by a builder.
- `tests/test_rehearse.py` line 4511, in `test_rehearse_uses_only_the_readme_on_three_fresh_systems`: one assert of 92 characters.

Two changes, both independent of the ruff version:

1. pyproject.toml gets a ruff table that keeps specs out of ruff, appended at the end of the file:

```toml
[tool.ruff]
extend-exclude = ["specs"]
```

   Nothing else goes in that table (test_conf already asserts that `[tool.ruff.lint]` holds no `per-file-ignores`).

2. In `test_rehearse_uses_only_the_readme_on_three_fresh_systems`, the line

```
            assert "byte-order-mark" in fenced and rudnik_spec.size(text) == 30, (each, text)
```

   becomes these two lines, each under 88 characters, so no ruff version wraps them:

```
            exact = "byte-order-mark" in fenced and rudnik_spec.size(text) == 30
            assert exact, (each, text)
```

   The test asserts exactly what it asserted before. Change no other line of the test.

Do not pin ruff and do not add a lock file in this spec. Do not edit any file under specs/ other than ORDER.md lines the kit writes.

## Acceptance
- [x] `ruff format --no-cache --check .` and `ruff check --no-cache .` exit 0 at the repository root with ruff 0.17.6
- [x] `tests/test_conf.py::test_a_contributor_finds_the_project_named_and_ruff_clean_on_a_fresh_checkout` passes; on main it fails
      naming specs/245-note-tells-a-building-feature-and-reject-sends-a-landing-back.md and tests/test_rehearse.py
- [x] a new test in tests/test_conf.py, `test_specs_stay_out_of_ruff`, reads pyproject.toml with tomllib and asserts
      `"specs"` is in `tool.ruff.extend-exclude`
- [x] `test_rehearse_uses_only_the_readme_on_three_fresh_systems` passes
- [x] `uv run just check` passes (450 passed on a trial of this change over main efac949d)

## Size
pyproject.toml +3 lines, tests/test_rehearse.py +1 line, tests/test_conf.py about +8 lines. Nothing under rudnik/ or plugins/
changes, so tests/test_module_budget.py is untouched.

## Files
- pyproject.toml
- tests/test_rehearse.py
- tests/test_conf.py
