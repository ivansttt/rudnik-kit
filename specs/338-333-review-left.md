# 333-the-tools-that-update-themselves-are-upgraded-once-a-day's review, after it landed

## What
333-the-tools-that-update-themselves-are-upgraded-once-a-day landed on its last build with a green gate; its review still named these defects (owner, 13 Nov 2026: "ship any feature in max 3
builds", a defect left becomes its own spec). Fix each, and every case of its flaw:

The reviewer found defects. Each names one case of a flaw: fix every case of that flaw in your change, not the named one alone (owner, 27 Oct 2026: three rounds mended one phrasing of the same fault each). Make one targeted fix for each, add one test of your own for the defect, beside the locked walk in the same file, that fails on main; never change the locked walk (spec 1877). Run the checks, commit:
BUG | rudnik/ticks/upgrade.py:28 | REPEAT: Resetting the stamp after a backward clock adjustment allows the updaters to run twice within a day when the clock is corrected. | A tick runs the updaters at timestamp 200000. Seconds later, the clock temporarily moves back to 100000 and another tick resets the stamp to 100000. Correcting the clock to 200001 makes the next tick see an age of 100001 seconds and run every updater again, seconds after the first run. | cites: "specs/333-the-tools-that-update-themselves-are-upgraded-once-a-day.md, ## What: "runs each tool's own updater at most once a day per box" and "every other finds the fresh stamp, so no updater runs twice in a day."" (id d635bf75acd9)

### The rule that fixes it and keeps the locked walk
The locked walk `test_a_clock_set_back_does_not_run_the_updaters_twice_in_a_day` and this defect do not conflict. The stamp's mtime alone cannot tell them apart, but the stamp's text can: the lock is the separate `<state>/upgraded.lock`, so the text of `<state>/upgraded` is free. In `tick`, under `conf.locked(stamp)`, with `now = time.time()` read once:
- **Clock went back** (the mtime is later than `now`): the stamp's text becomes the claimed run, the larger of the text already held and that future mtime. Its mtime is set to `now` with `os.utime(stamp, (now, now))`, and the tick returns. The day counts from now, as before, and the run it claimed is kept.
- **The clock has reached the claimed run again** (the text holds a time at or before `now`): the age is the smaller of `now - mtime` and `now - claimed`. So a clock corrected to within a day of the claimed run runs nothing.
- **A claimed run still ahead of `now`** (the clock stays back) is ignored: the day counts from the mtime, as the locked walk asks after its year.
- **A run** (age at least `DAY`) empties the text and sets the mtime to `now` with `os.utime`, never `touch()`. Every time the stamp holds then comes from `time.time()`, so one clock decides.

This rule was tried on a copy of main (1 Dec 2026). The two locked walks pass. The walk below passes with the rule and fails on main. It adds about 10 lines under rudnik/.

The test of your own: put it beside the locked walk in tests/test_upgrade_tick.py, a `uv` stand-in in the home's `.local/bin` as the locked walk sets it up, and `monkeypatch.setattr(upgrade.time, "time", ...)` drives the clock. At 200000 a tick runs `uv self update`. At 100000 a tick runs nothing. At 200001 a tick runs nothing. At 200000 + 86401 a tick runs `uv self update` once more.

A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes, no red:
tests/test_tidy_links.py:11 jscpd duplicate: 11 lines (51 tokens) also at tests/test_upgrade_tick.py:13 (id ea8ce47527c2)
rudnik/ticks/upgrade.py:41 ruff S603: `subprocess` call: check for execution of untrusted input (id d8ad46243a8e)
tests/test_upgrade_tick.py:1 ruff INP001: File `tests/test_upgrade_tick.py` is part of an implicit namespace package. Add an `__init__.py`. (id f482fcbc039c)
tests/test_upgrade_tick.py:21 ruff E402: Module level import not at top of file (id 8ff3bc821b93)
rudnik/ticks/upgrade.py:15 semgrep opt.analysers.semgrep-learned.sql.sql-config-dict-defaults-overwritten: Config defaults for individual keys are stored as entries in one shared config dict. A user who overrides the dict with a single key replaces the whole dict and silently drops the other keys' defaults. (id bbc4e5fabe70)
rudnik/ticks/upgrade.py:41 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'run' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id bf48fbf5105b)
rudnik/ticks/upgrade.py:50 semgrep opt.analysers.semgrep-learned.python.python-string-interpolation-missing-f-prefix: String literal contains a {placeholder} but is missing the f prefix, so it is emitted literally. (id 105fb5ccd87b)
rudnik/ticks/upgrade.py:50 semgrep opt.analysers.semgrep-learned.sql.sql-duplicate-join-on-filtered-table: query.join(...) adds a join to a table the base filter already joins, duplicating the join and changing the result. Use a subquery filter instead, e.g. query.filter(SqlaTable.database_id.in_(select(...))). (id e673160c8b46)
tests/test_upgrade_tick.py:29 semgrep opt.analysers.semgrep-learned.sql.sql-value-exceeds-column-length: String constant longer than the String(16)/VARCHAR(16) column it is persisted into. (id 1a621fa20009)
tests/test_upgrade_tick.py:49 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 1b5cff836dd0)
tests/test_upgrade_tick.py:13 jscpd duplicate: 11 lines (51 tokens) also at tests/test_tidy_links.py:11 (id af52f3b3babc)
tests/test_upgrade_tick.py:23 ruff E402: Module level import not at top of file (id 10eecb8c88b4)
rudnik/ticks/upgrade.py:54 semgrep opt.analysers.semgrep-learned.python.python-string-interpolation-missing-f-prefix: String literal contains a {placeholder} but is missing the f prefix, so it is emitted literally. (id 767b13b168fb)
rudnik/ticks/upgrade.py:54 semgrep opt.analysers.semgrep-learned.sql.sql-duplicate-join-on-filtered-table: query.join(...) adds a join to a table the base filter already joins, duplicating the join and changing the result. Use a subquery filter instead, e.g. query.filter(SqlaTable.database_id.in_(select(...))). (id 155efadd72b6)
tests/test_upgrade_tick.py:26 semgrep opt.analysers.semgrep-learned.python.python-string-interpolation-missing-f-prefix: String literal contains a {placeholder} but is missing the f prefix, so it is emitted literally. (id fade30742fa1)
tests/test_upgrade_tick.py:30 semgrep opt.analysers.semgrep-learned.python.python-string-interpolation-missing-f-prefix: String literal contains a {placeholder} but is missing the f prefix, so it is emitted literally. (id 5c8773db15f7)
tests/test_upgrade_tick.py:53 semgrep opt.analysers.semgrep-learned.sql.sql-duplicate-join-on-filtered-table: query.join(...) adds a join to a table the base filter already joins, duplicating the join and changing the result. Use a subquery filter instead, e.g. query.filter(SqlaTable.database_id.in_(select(...))). (id fa769ab3f46e)
tests/test_upgrade_tick.py:58 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id fcbc1623ec92)
tests/test_upgrade_tick.py:85 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 61662b06902b)
tests/test_upgrade_tick.py:98 semgrep opt.analysers.semgrep-learned.sql.sql-single-element-tuple: Parenthesized string is not a tuple; add a trailing comma. (id 1c279b709afb)
A note or finding you find wrong you answer in your commit message, a line `NOTE-WRONG: <its id>: <why>`: a third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).

## Depends on
- 333-the-tools-that-update-themselves-are-upgraded-once-a-day

## Size: ~60 lines

## Acceptance
- [ ] Each defect above is gone, shown by a test that fails on main before the fix; one you find wrong, unbuilt: `.work/artifacts/BLOCKED` begins `SPEC: wrong:` and names the code on main that answers it (spec 2015: a commit line alone answers nothing).
- [ ] tests/test_upgrade_tick.py's two locked walks pass unchanged beside the new test, and the lines added under rudnik/ are granted by `tests/grants/338-333-review-left.txt`.

## Files
- rudnik/ticks/upgrade.py
- tests/test_tidy_links.py
- tests/test_upgrade_tick.py
- tests/grants/338-333-review-left.txt
