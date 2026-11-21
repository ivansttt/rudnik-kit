# 026-the-loop-takes-a-ready-spec-and-moves-it-one-step-a-tick's review, after it landed

## What
026-the-loop-takes-a-ready-spec-and-moves-it-one-step-a-tick landed on its last build with a green gate. Its review still named the defect below (owner, 13 Nov 2026: "ship any feature in max 3 builds", a defect left becomes its own spec). Fix it, and every case of its flaw.

The reviewer found defects. Each one names one case of a flaw. Fix every case of that flaw in your change, not only the named one (owner, 27 Oct 2026: three rounds each mended one phrasing of the same fault). Make one targeted fix for each defect, extend the spec's locked walk where it shows the defect, run the checks and commit:
BUG | rudnik/loop.py:189 | Persisting an empty child record before spawning can permanently stop a feature whose child never started. | Kill the loop after the hold writes child={} but before Popen runs. On restart, _live finds no matching process, but _one treats the presence of the child key as an ended child, reads the absent answer as 'failed the step died', and stops the feature instead of starting its step. | cites: "specs/026-the-loop-takes-a-ready-spec-and-moves-it-one-step-a-tick.md: "A feature with no child gets its step's child started, in its own process group."" (id 8ef0ed3ae82a)

**The rule for a child with no recorded pid.** The record `_start` writes before `Popen` is a *start attempt*, not proof that a child ran. It carries a count, `{"starting": n}`: 1 on a first start, and the previous n + 1 when it replaces an earlier pidless attempt. It never carries a pid. A record that holds a pid works as spec 026 says: once it has ended, a missing answer means `failed the step died`.

A tick can find a pidless record with no live process running `step <project> <spec>` and no answer in `work/step.result`. Two cases leave exactly this state: the loop died before `Popen`, or the child started and then died before its pid was recorded or its answer written. Nothing on disk tells these apart, so both are handled one way:
- if n < 2, the step is not judged. The tick starts the same step again, writing `{"starting": n + 1}`. The feature's step is unchanged and nothing is stopped;
- if n >= 2, the feature stops with the reason `failed the step died`, exactly as an ended child with no answer does.

So a start that never ran is retried once, and a step that keeps dying before its pid is known still stops after two tries instead of looping for ever. A pidless record whose answer *is* on disk is a finished child: its answer moves the feature as spec 026 says. The landing path in `_not_mine` already bounds its restarts with `finishing`. It keeps that bound and needs no second count.

If you find a note or finding wrong, answer it in your commit message with a line `NOTE-WRONG: <its id>: <why>`. A third family checks the answer, and what the answers and the fixes measure decides which rules and review categories block (spec 1253).
The analysers' notes (none of them red):
tests/test_loop.py:427 lizard CCN: test_a_ready_spec_is_taken_built_gated_reviewed_and_landed_with_nobody_watching has cyclomatic complexity 27, over 15 (id 74c69c2f5a65)
rudnik/loop.py:158 ruff TRY003: Avoid specifying long messages outside the exception class (id 664195cfdea5)
rudnik/loop.py:194 ruff S603: `subprocess` call: check for execution of untrusted input (id 6aa5d146e1b0)
rudnik/loop.py:195 ruff S607: Starting a process with a partial executable path (id 003617c1aee5)
tests/test_loop.py:1 ruff INP001: File `tests/test_loop.py` is part of an implicit namespace package. Add an `__init__.py`. (id 5e1c68554785)
tests/test_loop.py:30 ruff E402: Module level import not at top of file (id dab34a75370c)
tests/test_loop.py:113 ruff S101: Use of `assert` detected (id b66eee940d13)
tests/test_loop.py:181 ruff SIM105: Use `contextlib.suppress(OSError)` instead of `try`-`except`-`pass` (id 4418d0c8d232)
tests/test_loop.py:361 ruff PLR2004: Magic value used in comparison, consider replacing `3` with a constant variable (id 11c24af628f6)
tests/test_loop.py:361 ruff PT018: Assertion should be broken down into multiple parts (id 445ea5d0ae30)
rudnik/loop.py:308 semgrep opt.semgrep-rules.python.lang.best-practice.arbitrary-sleep: time.sleep() call; did you mean to leave this in? (id 3d2d875cd018)
rudnik/loop.py:440 semgrep opt.semgrep-rules.python.lang.security.audit.non-literal-import: Untrusted user input in `importlib.import_module()` function allows an attacker to load arbitrary code. Avoid dynamic values in `importlib.import_module()` or use a whitelist to prevent running untrusted code. (id 2281c1b177f0)
tests/test_loop.py:282 semgrep opt.semgrep-rules.python.lang.security.audit.dangerous-subprocess-use-audit: Detected subprocess function 'run' without a static string. If this data can be controlled by a malicious actor, it may be an instance of command injection. Audit the use of this call to ensure it is not controllable by an external resource. You may consider using 'shlex.escape()'. (id de4193a1fb2a)
tests/test_loop.py:545 lizard CCN: test_a_spec_waits_for_what_it_depends_on_for_a_file_it_shares_and_for_a_second_family has cyclomatic complexity 30, over 15 (id ae52aa8a21c4)
rudnik/loop.py:233 ruff S603: `subprocess` call: check for execution of untrusted input (id 2d9767870180)
rudnik/loop.py:234 ruff S607: Starting a process with a partial executable path (id 077e5cf4d611)
rudnik/loop.py:241 ruff TRY003: Avoid specifying long messages outside the exception class (id 115083f9bfd0)
rudnik/loop.py:243 ruff TRY003: Avoid specifying long messages outside the exception class (id b07cd7d48f65)
rudnik/loop.py:305 ruff TRY003: Avoid specifying long messages outside the exception class (id 0993e7c2534d)
rudnik/loop.py:411 ruff TRY003: Avoid specifying long messages outside the exception class (id 56aa5d59715d)

## Depends on
- 026-the-loop-takes-a-ready-spec-and-moves-it-one-step-a-tick

## Size
~60 lines

## Acceptance
- [x] Each defect above is gone, and a test that fails on main before the fix shows it.
- [x] The locked walk in tests/test_loop.py is extended, with no new test. A feature whose status holds a pidless child record with n = 1, no live step process and no `step.result` gets its step's child started on the next tick. The feature is not stopped, and its record then names the new child's pid. With n = 2 and the same state, the tick stops the feature with `failed the step died`.
- [x] A pidless record whose `step.result` holds an answer is moved by that answer, as spec 026 says.

## Files
- rudnik/loop.py
- tests/test_loop.py
