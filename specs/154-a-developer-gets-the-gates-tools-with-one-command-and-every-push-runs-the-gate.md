# A developer gets the gate's tools with one command, and every push runs the gate

## What

19 Nov 2026, the publish audit: `just check` needs pytest, pytest-xdist (optional) and `just`, and nothing in the tree says so.
`pyproject.toml` has no dev group (`dependencies = []` and nothing else), the README never says how to run the tests, and there is no
`.github/` folder, so a pull request on the public repository runs nothing. The auditor guessed the tools into a venv. The README
also does not say how far along the project is.

Verified the same day in a clean clone of main 4ff7bf0, with a fresh HOME: with
`[dependency-groups] dev = ["pytest", "pytest-xdist", "ruff", "rust-just"]` added, `uv sync --group dev` and then
`uv run just check` passed (382 tests, 118 s). `rust-just` is `just` from PyPI (1.59.0), so `uv run just` needs nothing installed
by hand. `uv sync` leaves an untracked `uv.lock`.

The workflow file cannot come from a build branch: GitHub refuses a push that creates or changes anything under `.github/workflows/`
unless the token has the `workflow` scope, and the fleet's token does not. So this branch does not carry `.github/workflows/check.yml`;
the owner commits it by hand after the landing (the **you:** box below gives its exact text). Until then the locked test checks the
workflow only when the file is there, and checks it fully once it is.

The README has two line bounds dated to past specs: `tests/test_readme_report.py` holds `README_LINES_BEFORE_144 = 120` (at most
six more) and `README_LINES_BEFORE_148 = 126` (strictly fewer), and `INSTALL_LINES_BEFORE_148 = 202` for install.sh. Each holds what
a file carried on a past day; any section added now breaks them. As spec 147 recorded, such a check goes with the next spec that
meets it. `tests/test_readme.py`'s `README_MAX_LINES` stays the README's one bound.

The change:
- `pyproject.toml`: `[dependency-groups]` with `dev = ["pytest", "pytest-xdist", "ruff", "rust-just"]`.
- `.gitignore`: `uv.lock`, so a developer's lock is not carried by the tree (the rehearsal copies the untracked tree).
- README.md: a `**Status**:` line right after the opening paragraph: early, v0.x, the commands and files may still change
  between releases. A `## Developing` section before `## When it stops`: one sentence (the gate's tools come from the dev group;
  `just check` is the gate a pull request must pass) and one fenced block of `uv sync --group dev` and `uv run just check`.
- `tests/test_readme_report.py`: the three dated constants and their three assertions go.
- `tests/test_readme.py`: `README_MAX_LINES` grows by this change's README lines, its comment saying so.

## Acceptance
- [x] Test first: extend `test_every_command_the_readme_shows_is_one_the_kit_has` in `tests/test_readme.py`. The README holds a line
  beginning `**Status**:` that names `v0.`, and `pyproject.toml`'s version begins `0.`. The `## Developing` section's fenced lines are
  `uv sync --group dev` and `uv run just check`, in that order. `pyproject.toml`'s `dependency-groups.dev` names `pytest`,
  `pytest-xdist`, `ruff` and `rust-just`. When `.github/workflows/check.yml` exists, its `run:` lines, read as text, are the same two
  lines in the same order; when it does not exist, that part is passed over (the branch must not create it). On the kit as it is, the
  README has no `**Status**:` line and no `## Developing` section.
- [x] `rg -n '_BEFORE_14[48]' tests/test_readme_report.py` prints nothing and exits 1; the file's three tests pass under their names.
- [x] `tests/test_readme.py` and `tests/test_readme_report.py` pass, and `git diff --name-only origin/main` names nothing under `.github/`.
- [x] Bounded growth: README.md grows by no more than 8 lines; `tests/test_readme_report.py` shrinks.
- [ ] **you:** after the landing, commit `.github/workflows/check.yml` by hand with a token that has the `workflow` scope: `name: check`;
  `on: [push, pull_request]`; one job `check` on `ubuntu-24.04` with the steps `actions/checkout@v4`, `astral-sh/setup-uv@v6`,
  `run: uv sync --group dev` and `run: uv run just check`. Then `pytest tests/test_readme.py` checks its run lines, and a push shows the run.

## Files
- pyproject.toml
- .gitignore
- README.md
- tests/test_readme.py
- tests/test_readme_report.py

## Size
~3 lines in pyproject.toml, 1 in .gitignore, ~8 in README.md, ~14 in tests/test_readme.py;
~15 removed from tests/test_readme_report.py

## Out of scope
The workflow file itself in this branch (the fleet's token cannot push it; it is the owner's box). Committing a `uv.lock`, a lint or
type step in the workflow (the gate's analysis runs those on a branch's new findings only), and the real suite (`just real` needs a
container runtime and model logins). The README's Plug-ins and Uninstall lines are specs 159 and 161.
