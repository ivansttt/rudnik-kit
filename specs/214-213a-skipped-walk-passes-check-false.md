# The skipped-folder walk passes check=False, so main is ruff clean

## What
Split from 213-main-is-ruff-clean-again, which stopped after 3 builds without a landing. Its work so far is the tag archive/213-main-is-ruff-clean-again on GitHub: reuse what holds.

Main's gate is red on tests/test_conf.py::test_a_contributor_finds_the_project_named_and_ruff_clean_on_a_fresh_checkout. That walk trips on two things, in this order:
1. `ruff check --no-cache .` reports PLW1510 in tests/test_plugins_skipped.py because the subprocess.run in `_rudnik` has no explicit check argument. The fix: `_rudnik` passes `check=False,` because the walk reads the return code itself.
2. Once ruff is clean, the same walk runs tools/privacy.py. It refuses tests/test_creds.py:728 as `private-ip`, because spec 212 put an address from the 10/8 private range in the tuple of malformed hosts. The fix: that entry becomes `"192.0.2.1"`. That is a documentation address (TEST-NET-1) and lies outside the private ranges in tools/privacy.py's PRIVATE_NETS. It is still an IP literal, so it is still no host name, and spec 212's test still refuses it.

tools/privacy.py also scans specs/. This spec therefore writes no private-range address anywhere. The earlier text of this spec quoted one and so tripped the check itself; the planner has mended that on main. The builder does not edit specs/.

The planner checked this on a copy of main that holds this spec text. With the two one-line edits, `python3 tools/privacy.py` exits 0, `ruff check --no-cache .` and `ruff format --no-cache --check .` report nothing, and tests/test_conf.py, tests/test_plugins_skipped.py and tests/test_creds.py pass (9 passed).

The tester writes no new test and adds nothing to any file. A new test in a file the builder must edit locks that file, and that blocked spec 213 twice. The lock is the existing walk tests/test_conf.py::test_a_contributor_finds_the_project_named_and_ruff_clean_on_a_fresh_checkout. It is red on main today, goes green with these two lines, and is the walk spec 213's tester locked at 015163d5. tests/test_conf.py is the check and stays unchanged. tools/privacy.py stays unchanged. The fix adds no per-file-ignores, no global ignore, no ruff pin and no privacy allow-list entry. If a reviewer asks for a test of your own, the answer is this paragraph: the existing walk is the lock.

## Acceptance
- [ ] The subprocess.run in `_rudnik` (tests/test_plugins_skipped.py) passes `check=False`, and `ruff check --no-cache .` reports nothing.
- [ ] The malformed-host tuple in `tests/test_creds.py` holds `"192.0.2.1"` in place of its private-range entry, and `python3 tools/privacy.py` exits 0.
- [ ] `tests/test_conf.py`, `tests/test_plugins_skipped.py` and `tests/test_creds.py` pass.
- [ ] The branch changes only those two lines: `git diff --stat origin/main` names exactly tests/test_plugins_skipped.py and tests/test_creds.py, no test is added, and `tests/test_conf.py`, `tools/privacy.py` and `specs/` are unchanged.

## Files
- tests/test_conf.py
- tests/test_plugins_skipped.py
- tests/test_creds.py
