# Every test environment turns the phone off

## What
Split from 102-the-alerts-plug-in-tells-the-phone-of-a-stop, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/102-the-alerts-plug-in-tells-the-phone-of-a-stop on GitHub: reuse what holds.

After this, no test run can reach a phone (15 Sep 2026: fake alerts had). Part of spec 102 (stopped after 3 builds), whose alerts plug-in sends nothing while `RUDNIK_NO_ALERTS` is set to any value. The variable is set for every test environment. `tests/conftest.py` sets `os.environ["RUDNIK_NO_ALERTS"] = "1"` at import. `tests/kit.py::home` puts `RUDNIK_NO_ALERTS=1` in the environment it builds, after it strips every other `RUDNIK_*`. `tests/real/kit.py::Kit` puts it in `self.env` in its constructor, and `use()` makes that the whole process environment. Nothing else in those files changes; the conftest unit bound stays as it is. Each file grows by at most 3 lines.

## Acceptance
- [x] Test first: `tests/test_no_alerts_env.py::test_every_test_environment_turns_the_phone_off`. The walk checks these points. `RUDNIK_NO_ALERTS` is set in `os.environ` while the test runs. With an extra `RUDNIK_FOO` set by monkeypatch, `kit.home(tmp)` returns an environment that holds `RUDNIK_NO_ALERTS` but not `RUDNIK_FOO`. A `tests/real/kit.py` `Kit()`, constructed and not entered, has `RUDNIK_NO_ALERTS` in `env`. On the code as it is the walk fails.
- [x] `just check` is green.

16 Nov 2026: the three builds that reached the ceiling were stopped by main's own red tests (test_loop's walk over 60 s, test_privacy, test_rehearse under the gate's load), fixed on main at c9d6ac4. The spec's work stands as written.

## Files
- tests/conftest.py
- tests/kit.py
- tests/real/kit.py
- tests/test_no_alerts_env.py
