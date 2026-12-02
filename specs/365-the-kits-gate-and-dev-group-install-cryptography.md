# The kit's gate and dev group install cryptography

## What
Split from 346-each-alert-also-reaches-the-phone-by-web-push, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/346-each-alert-also-reaches-the-phone-by-web-push on GitHub: reuse what holds.

Web Push (364-alerts-reach-the-phone-by-web-push) needs `cryptography` (AES-GCM, ECDH, ECDSA, HKDF; never hand-rolled). The kit's gate runs `setup` from origin/main's `.rudnik.toml` (rudnik/project.py `settings`), and that line installs only `-e . pytest pytest-xdist ruff`. So a branch that imports `cryptography` stays red in the gate until main's setup installs it. This spec lands only that setup step, with no import of cryptography anywhere:
- `.rudnik.toml`'s `setup` becomes `python3 -m pip install -q -e . pytest pytest-xdist ruff cryptography`.
- pyproject.toml's `[dependency-groups] dev` gains `"cryptography>=42"`, since tests load plug-ins from their folders (tests/kit.py `plugin`) and do not install them. The core's `dependencies = []` is left as is, because the core stays standard library only.
- tests/test_readme.py's `test_every_command_the_readme_shows_is_one_the_kit_has` adds `cryptography` to its required dev tools `{"pytest", "pytest-xdist", "ruff", "rust-just"}`. It also reads `ROOT / ".rudnik.toml"` with `tomllib` and asserts that `"cryptography" in str(kit.get("setup", "")).split()`.
Out of scope: any import of `cryptography` under rudnik/ or plugins/ (that is 364), and `cryptography` in the core's `dependencies`.

## Acceptance
- [x] tests/test_readme.py's `test_every_command_the_readme_shows_is_one_the_kit_has`: the dev group's tools it requires include `cryptography`, and the `setup` of the `.rudnik.toml` at the repository's root, read with `tomllib`, has `cryptography` as one of its words. It fails at the base (the dev group lacks `cryptography`).
- [x] tests/test_readme.py, tests/test_update*.py and tests/test_spec*.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Files
- .rudnik.toml
- pyproject.toml
- tests/test_readme.py
