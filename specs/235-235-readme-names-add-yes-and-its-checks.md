# the README names add's --yes and the checks add finds

## What
Split from 231-add-with-no-answer-is-refused-and-names-yes, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/231-add-with-no-answer-is-refused-and-names-yes on GitHub: reuse what holds.

The README's "Your first feature" never says `--yes` for `rudnik add` (only for `./install.sh`). It also says only "a Git repository with a test command", while add finds a check only in a justfile `check` recipe, an npm `test` script or Python test signs. In README.md (152 lines now), change existing lines and add none, so the README stays at most 152 lines. That is the bound of tests/test_creds.py's `README_MAX_LINES` (152), which is tighter than tests/test_readme.py's `README_MAX_LINES` (154, set by spec 219). Neither constant changes. The fenced line `rudnik add <git url>        # or bring your own repository in` gains `; --yes with no terminal` at the end of its comment. The sentence ending "the kit reads only the lines that begin `- [ ] ` on the remote's `main`." gains, on the same line: ` add finds the check in a justfile's `check` recipe, an npm `test` script or pytest; for any other, push `.rudnik.toml` holding `check = "<command>"` to main first.` No code changes.

## Acceptance
- [x] `test_every_command_the_readme_shows_is_one_the_kit_has` (tests/test_readme.py) is extended: the README's fenced line that begins `rudnik add <git url>` holds `--yes`, and a README line holding `.rudnik.toml` holds `check = "<command>"`, `check` recipe, `npm` and `pytest`. Neither `README_MAX_LINES` constant changes: tests/test_readme.py's stays 154 and tests/test_creds.py's stays 152.
- [x] `grep -c '' README.md` prints at most 152; `grep -F 'rudnik add <git url>' README.md` prints a line holding `--yes`; `grep -F '.rudnik.toml' README.md` prints a line holding `check = "<command>"`.
- [x] tests/test_readme.py and tests/test_creds.py pass.

## Files
- README.md
- tests/test_readme.py
