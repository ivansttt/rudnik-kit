# A Python project installs what pyproject declares

## What
`rudnik add` on a Python project with a pyproject.toml proposes a setup that installs the project itself with its declared dependencies:
`python3 -m pip install -e . pytest`, with ` -r requirements.txt` added when that file is there. A src-layout package whose dependencies
live only in pyproject.toml then passes its own check in the clean gate (Codex audit, 13 Nov 2026: only pytest and requirements.txt were
installed). A Python project with no pyproject.toml (a pytest.ini or a tests/ folder) is proposed today's line, `python3 -m pip install pytest`
with the same optional ` -r requirements.txt`. Detection does not change: a requirements.txt is still not a Python sign by itself.

This replaces the Python setup rule of spec 018 (specs/018-add-brings-a-project-in.md, step 4, the `pyproject.toml, pytest.ini or tests/`
bullet): that bullet is rewritten to say the two lines above, so the two specs agree.

## Depends on

## Size: ~15 lines

## Acceptance
- [x] In the walk `test_add_brings_a_project_in_and_proposes_its_check` (tests/test_add.py): a src-layout project (src/<pkg>/__init__.py)
  whose pyproject.toml names one dependency is proposed a setup that holds `pip install -e . pytest`; a project with a tests/ folder and a
  requirements.txt but no pyproject.toml is proposed `python3 -m pip install pytest -r requirements.txt`, without `-e .`.
- [x] The Python bullet of step 4 in specs/018-add-brings-a-project-in.md names `python3 -m pip install -e . pytest` for a pyproject.toml
  and `python3 -m pip install pytest` otherwise, each with `-r requirements.txt` added when that file is there.
- [x] `just check` is green.

## Files
- rudnik/verbs/add.py
- tests/test_add.py
- specs/018-add-brings-a-project-in.md
