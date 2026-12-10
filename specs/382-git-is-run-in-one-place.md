# 382 — git is run in one place

## What
`project.run` is the kit's git (spec 355), but about 18 modules wrap it again in a private `_git` that differs only in the words of
its refusal: rudnik/order.py:221, rudnik/ticks/beat.py:67, rudnik/feature.py:139, rudnik/plan.py:207,
plugins/board/rudnik_board/__init__.py:152, plugins/night/rudnik_night/__init__.py:325, plugins/lock/rudnik_lock/__init__.py:555,
plugins/workers/rudnik_workers/__init__.py:21 and more. Six and more call `subprocess.run(["git", ...])` themselves and miss whatever
`project.run` pins (`DURABLE`, the timeout): plugins/lock/rudnik_lock/freeze.py:180, plugins/workers/rudnik_workers/spread.py:127,
plugins/board/rudnik_board/ship.py:68, plugins/settings/rudnik_settings/__init__.py:149, plugins/update/rudnik_update/__init__.py:721,
plugins/workers/rudnik_workers/reach.py:141 (a bounded `cat-file --batch` fed bytes on stdin: it goes through `project.raw`, which
takes bytes and the same timeout, its None-on-failure kept), and plugins/analysers/rudnik_analysers/__init__.py:609, 616.
The kit's identity is written six times: rudnik/project.py:18 and, as `-c user.name=rudnik -c user.email=rudnik@localhost`,
workers/__init__.py:15, night/__init__.py:30, settings/__init__.py:27, ship.py:67, board/__init__.py:121.

After this change `project.out(where, *args, env=None, stdin=None)` returns git's stripped stdout or raises
`cli.Refused(f"git {args[0]} in {where}: <stderr, one line>")`. It runs through `project.raw`, in bytes both ways, as order._git does
today: a `str` stdin is encoded and stdout and stderr are decoded as UTF-8 with `errors="surrogateescape"`, so non-UTF-8 bytes and
carriage returns survive a round trip unchanged (order.py's `_decode`/`_encode` move into project.py with it). Each private `_git` that
only did that is deleted and its callers call `project.out`; a `_git` with more in it (demo's `--git-dir`, a different return) may stay
as a caller of `project.out` or `project.run`. The six direct calls go through `project.run`, `project.raw` or `project.out`.
`project.IDENTITY` is the one identity: the five `-c user.name` copies are deleted.

## Acceptance
- [x] tests/test_module_budget.py gains `test_git_is_run_by_project_alone`: walking every `*.py` under rudnik/ and plugins/ with
  `ast`, the only calls of `subprocess.run` or `subprocess.Popen` whose first argument is a list beginning `"git"` are in
  rudnik/project.py, and the string `user.name=rudnik` is in no file. It fails at the base. (Named exceptions, each with its reason
  in the test: rudnik/verbs/doctor.py `GIT_ASK`, which asks whether git is there at all; nothing else.)
- [x] `just check` is green.

## Inputs
- what: the kit's own source
- from: rudnik/ and plugins/

## Files
- rudnik/**
- plugins/**
- tests/test_module_budget.py

## Depends on
- 380-a-hard-reboot-empties-no-git-file

## Size
About -90 lines under rudnik/ and plugins/; no grant.

## Out of scope
- The words a user reads change to one shape (`git <verb> in <where>: ...`); a test that pins an old wording is changed with it.
