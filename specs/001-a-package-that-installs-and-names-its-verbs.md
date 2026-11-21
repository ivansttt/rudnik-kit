# A package that installs and names its verbs

## Size: ~70 lines

## What
After this, `uv tool install .` from a checkout gives the command `rudnik`, and every later spec adds
a verb as one new file. Why one file a verb: specs that each edit one dispatch table land one a
round; specs that each add a file land side by side.

- `rudnik <verb> [args]` imports `rudnik.verbs.<verb>` (a `-` in the verb reads as `_`) and returns
  its `main(args: list[str]) -> int`.
- `rudnik` alone, or `rudnik help`, lists every module of `rudnik.verbs` with the first line of its
  docstring, in name order, and exits 0.
- An unknown verb exits 2. A verb that raises `cli.Refused(why)` exits 2. Each prints one line on
  stderr, `rudnik: <why>`. No other exception is caught: a traceback is a bug to see.
- `rudnik version` prints the version `pyproject.toml` declares.
- The package needs Python 3.11 and has no dependency. Its `*.toml` data files install with it.
- `just check` runs `python3 -m pytest -q` on the test files named in `RUDNIK_ONLY` (or in
  `FLEET_ONLY`, the name the building fleet uses), and on all tests when neither is set.
- `LICENSE` is MIT with the private repository's line, `Copyright (c) 2026 ivansttt`.
  `pyproject.toml` names the same author and no address. The owner decided it: his personal
  account, not a project organisation.
- `.gitignore` names `ref/`, `.work`, `out`, `err`, `prompt.md`, `__pycache__/`, `.venv/`, `dist/`.

## Acceptance
- [x] `test_rudnik_lists_its_verbs_runs_one_and_refuses_an_unknown_one` walks `cli.main`:
  - `["version"]` prints the version in `pyproject.toml` and returns 0;
  - `LICENSE` holds the line `Copyright (c) 2026 ivansttt`;
  - `[]` prints a line that starts with `version` and holds that module's docstring line;
  - a file `hello.py` in a temporary folder appended to `rudnik.verbs.__path__` runs as
    `["hello"]` and is listed, with no other edit;
  - `["nope"]` returns 2 and stderr is one line that starts with `rudnik: `;
  - a verb that raises `cli.Refused("why")` returns 2 with the line `rudnik: why`.
- [x] `just check` is green.

## Files
- pyproject.toml
- justfile
- LICENSE
- .gitignore
- rudnik/__init__.py
- rudnik/cli.py
- rudnik/verbs/__init__.py
- rudnik/verbs/version.py
- tests/test_cli.py

## Depends on
- -
