# 115-update-switches-a-proved-release's review, after it landed

## What
115-update-switches-a-proved-release landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, extend the spec's locked walk where it shows the defect, run the checks, commit:
BUG | plugins/update/rudnik_update/__init__.py:179 | The reused put-back tree can contain local edits, so rollback installs modified code instead of the running version's origin release. | After switching to v0.2.0, edit a tracked source file in <state>/update/v0.2.0/tree without committing. Prove v0.3.0 and let its installed doctor fail. HEAD still equals origin's v0.2.0 commit, so _worktree returns without removing the edit, and the put-back installs the modified v0.2.0 tree. | cites: "specs/115-update-switches-a-proved-release.md: "The put-back never uses the old checkout's working tree, which may have moved since the running kit was installed."" (id a940620e12c0)

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_update_switch.py:184 jscpd duplicate: 8 lines (60 tokens) also at tests/test_update_switch.py:215 (id 4ff9c9c4d43d)
tests/test_update_switch.py:56 lizard CCN: test_the_loop_switches_a_proved_release_when_idle_and_puts_back_a_red_one has cyclomatic complexity 19, over 15 (id a9ed58617fbb)
plugins/update/rudnik_update/__init__.py:62 ruff TRY003: Avoid specifying long messages outside the exception class (id 80c62032038b)
plugins/update/rudnik_update/__init__.py:239 ruff S606: Starting a process without a shell (id 10ab117f8b36)
tests/test_update_switch.py:1 ruff INP001: File `tests/test_update_switch.py` is part of an implicit namespace package. Add an `__init__.py`. (id 82cd62ca5c1b)
tests/test_update_switch.py:20 ruff E402: Module level import not at top of file (id 25a36059bd44)
tests/test_update_switch.py:40 ruff PLC0207: String is split more times than necessary (id e0fc08a2cbc0)
tests/test_update_switch.py:112 ruff S101: Use of `assert` detected (id 1998e50eaae3)
tests/test_update_switch.py:160 ruff PT018: Assertion should be broken down into multiple parts (id 3c92f0585699)
plugins/update/rudnik_update/__init__.py:239 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-os-exec-audit: Found dynamic content when spawning a process. This is dangerous if external data can reach this function call because it allows a malicious actor to execute commands. Ensure no external data reaches here. (id cd12f509c331)
tests/test_update_switch.py:215 jscpd duplicate: 8 lines (60 tokens) also at tests/test_update_switch.py:184 (id f7df258730c6)
plugins/update/rudnik_update/__init__.py:127 ruff TRY003: Avoid specifying long messages outside the exception class (id 15f769d2c533)
plugins/update/rudnik_update/__init__.py:178 ruff TRY003: Avoid specifying long messages outside the exception class (id 27dbb5a23770)
tests/test_update_switch.py:28 ruff E402: Module level import not at top of file (id d4922ca68395)
tests/test_update_switch.py:134 ruff S101: Use of `assert` detected (id 422df1ce4c20)
tests/test_update_switch.py:135 ruff S101: Use of `assert` detected (id fcbabf4f802a)
tests/test_update_switch.py:136 ruff S101: Use of `assert` detected (id 85bd1db92983)
tests/test_update_switch.py:141 ruff S101: Use of `assert` detected (id f959ae64f4ea)
tests/test_update_switch.py:144 ruff S101: Use of `assert` detected (id a51806e52a22)
tests/test_update_switch.py:145 ruff S101: Use of `assert` detected (id b404e924da64)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 115-update-switches-a-proved-release

## Size
~60 lines

## Acceptance
- [ ] Each defect above is gone, each shown by a test that fails on main before the fix.

## Files
- plugins/update/rudnik_update/__init__.py
- tests/test_update_switch.py
