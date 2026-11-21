# The night plug-in checks main once a day

## Size: ~220 lines
Bounded growth: the core does not change; the plug-in package is at most 230 lines before spec 96's part.

## What
After this, a project with the night plug-in has its whole check run on `main` once a day, by one box, and the result kept on
the remote where any box can read it. A gate runs on a branch merged with main as it was; two landings that were green apart can
be red together (13 Nov 2026 in the private kit), and only a run on main itself sees it. Ported from the private kit's night.
Its proven rules: one box takes the night, and the remote's refusal of a second push settles the race; a night not finished in
three hours is taken over; a night is never run twice on the same main (zero redo); a red that is green when run again is
flaky, and nothing is blamed for it; landings never wait for the night: the tick never runs the check itself, it takes the
night and starts a child that runs it, as the core's plan tick starts its cut (rudnik/ticks/plan.py).

- **The package.** `plugins/night/`, laid out as spec 90 says: distribution `rudnik-night`, a `rudnik.ticks` entry point
  `night` and a `rudnik.verbs` entry point `night`.
- **When.** The project's `.rudnik.toml` at origin/main may hold `[night] at = "HH:MM"` (the box's local time; default
  `"03:00"`). The tick does nothing before that time of day; nor when today's record has a verdict other than `cannot`; nor
  when origin/main equals the `main` of the newest record whose verdict is `green`, `red` or `flaky` (that main was checked);
  nor when any record of today or yesterday (by the date in its ref) has no verdict and a `started` under three hours old (one
  night runs at a time on the project, so a box whose date has already turned never starts a second run beside one still
  going). A `cannot` is run again at the next tick.
- **The record** is the ref `refs/rudnik/night/<YYYY-MM-DD>` on the project's remote. Its commit (the empty tree, no parent)
  has one JSON message: `box`, `main`, `started` (epoch seconds), then, once known, `verdict` (`green`, `red`, `flaky` or
  `cannot`), `line` (the gate's line), `seconds`. A box takes the night by pushing a record with no verdict and a fresh
  `started`: leased with `--force-with-lease=<ref>:` (the ref must not exist) when today has no record, or leased on the old
  value when today's record is a `cannot`, or has no verdict and a `started` over three hours old (taken over). A refused push
  means another box has it, and this tick does nothing more. The old runner of a record taken over has its verdict push
  refused and writes nothing.
- **The start.** Once its record is pushed, the tick starts the child `rudnik night run <project> <date> <record sha>` (the
  sha of the record commit it pushed) through one function of the plug-in, `start(argv)`: its own session, stdin closed,
  output appended to `<state folder>/<project>/night/night.log`, cwd that folder. The tick then returns; it never waits for the
  child and never reads its result. A child that dies leaves its record with no verdict, and the three-hour takeover runs it
  again. `night run` is the verb's run form, for the child only; `rudnik night` with no words still lists.
- **The run** (the child). `gate.check` (spec 93) on the record's `main` with `base` equal to it, in
  `<state folder>/<project>/night/` (the deps kept from night to night). Green is `green`. Red is run once more on the same
  main: green then is `flaky`, red again is `red`. `cannot ...` is `cannot`.
- **The verdict push** (the child) is one `git push --atomic`: the day's record leased on the sha it was given and, when the
  verdict is `green`, `refs/rudnik/night/green` moved to that main, leased on the value it had just before the push (`:` when it
  did not exist). Both refs move or neither does: a runner whose record was taken over moves no green ref, and no crash leaves a
  green day with a stale green ref. A refusal while the record still holds that sha (only the green ref had moved) reads the
  green ref again and pushes once more, at most three times; a refusal on the record writes nothing.
- **What it never does here.** It writes nothing on `main` and no core file; sending a landing back is spec 96.
- `rudnik night` prints the newest record of each project, one line each: `<project> <date> <verdict or running> <main 12>`.

## Acceptance
- [ ] Test first: `tests/test_night.py::test_one_box_checks_main_once_a_night_and_a_flaky_red_blames_nothing`, the plug-in
  installed with `kit.plugin("night", ...)`, two homes on one remote, the time of day given through a clock the plug-in reads
  in one place, and `start` replaced by a function that records the argv and returns at once; the walk then runs the recorded
  argv's `night run ...` through the verb in-proc, where the check is swapped. The walk checks that: before `at` neither box
  starts anything; after it both tick and exactly one record is pushed and one child started, and when the tick returns no
  check has run and `rudnik night` prints `running` for the project; the run makes the record end `green` and
  `refs/rudnik/night/green` name its main; a second tick on the same main starts nothing; a check that fails once and then
  passes ends `flaky`; a day whose record ended `cannot` is started again at the next tick and its record replaced; while one
  box's record of yesterday has no verdict and is an hour old, the other box, its clock on the next day past `at`, starts
  nothing; a record with no verdict started four hours ago is taken over, and the first runner's green verdict push is refused
  and leaves `refs/rudnik/night/green` where it was. On the code as it is the walk fails.
- [ ] `just check` is green.

16 Nov 2026 (owner's session): one more build, against this spec as the planner mended it at 13:11 (the tick starts the `night run` child; it never runs the check) and the tests locked at c5ac701e: no build has yet run on it. Only the files below; no other test file.

## Files
- plugins/night/pyproject.toml
- plugins/night/rudnik_night/__init__.py
- tests/test_night.py

## Depends on
- 90-the-analysers-plug-in-blocks-only-new-findings
- 93-a-plug-in-checks-any-commit-as-the-gate-does
