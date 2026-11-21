# The skipped-folder walk passes check=False and the malformed-host tuple uses a documentation address, so main's fresh-checkout walk is green

## What
Split from 214-213a-skipped-walk-passes-check-false, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/214-213a-skipped-walk-passes-check-false on GitHub: reuse what holds.

Split from 214-213a-skipped-walk-passes-check-false, which reached 3 builds without a landing because its spec text was wrong, not its fix. Its work is the tag archive/214-213a-skipped-walk-passes-check-false. Main's gate is red on tests/test_conf.py::test_a_contributor_finds_the_project_named_and_ruff_clean_on_a_fresh_checkout. Two one-line edits fix it, and nothing else should change. (1) In tests/test_plugins_skipped.py, the subprocess.run in `_rudnik` gets `check=False,` after `timeout=60,`, because the walk reads the return code itself. This clears ruff PLW1510. (2) In tests/test_creds.py, the malformed-host tuple (near line 728) has one entry in a private IPv4 range. Replace it with "192.0.2.1" (TEST-NET-1). That address is outside tools/privacy.py's PRIVATE_NETS and is still an IP literal, so spec 212's test still refuses it. This was checked on a copy of main: with both edits, `python3 tools/privacy.py` exits 0, `ruff check --no-cache .` and `ruff format --no-cache --check .` are clean, and the three test files give 9 passed. The tester writes no new test and adds nothing to any file. The lock is the existing walk in tests/test_conf.py, which is red on main and goes green with these two lines. If a reviewer asks for a new test, point them to this paragraph. The builder does not edit specs/, tests/test_conf.py or tools/privacy.py. The fix adds no ruff ignore, no ruff pin and no privacy allow-list entry. Never write a private-range address anywhere, including commit messages and notes.

## Acceptance
- [ ] The subprocess.run in `_rudnik` (tests/test_plugins_skipped.py) passes `check=False`, and `ruff check --no-cache .` reports nothing.
- [ ] The malformed-host tuple in tests/test_creds.py holds "192.0.2.1" in place of its private-range entry, and `python3 tools/privacy.py` exits 0.
- [ ] tests/test_conf.py, tests/test_plugins_skipped.py and tests/test_creds.py pass.
- [ ] `git diff --stat origin/main` names only tests/test_plugins_skipped.py and tests/test_creds.py, with one line changed or added in each. No test is added, and tests/test_conf.py, tools/privacy.py and specs/ are unchanged.

## Files
- tests/test_conf.py
- tests/test_plugins_skipped.py
- tests/test_creds.py
