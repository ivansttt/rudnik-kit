# 398 — a builder is told its clock, and a fault spec asks a walk to go on

## What
Two things the kit tells a builder are wrong by omission.

A build round is cut at `limits.build.minutes` (30 unless config.toml says otherwise; `rudnik/role.py::ask` turns it into
the call's timeout), and no prompt says so. A cut round learns of its clock only afterwards (`again cut off by the clock`,
or `failed cut off by the clock with no new commit` when it had committed nothing). A model that cannot see its limit
either rushes or runs past it; shown the real limit, it commits in time. After this change `rudnik/build.py::_build_prompt`
ends every prompt, the first round's and a brief's alike, with one more paragraph:
`This round is cut at <N> minutes: commit what stands before then.` `<N>` is the same limit the timeout is made of
(`conf.limit("build", "minutes", default=detect.BUILD_MINUTES)`), in whole minutes rounded down, so the words never promise
time past the cut; a limit under one minute reads `<S> seconds`, whole seconds rounded down. The timeout, the answers of
a cut round and the rulings' place at the top do not change.

A fault spec the kit writes for its own stop (`rudnik/faults.py`, `SPEC`) asks for `a new test`, while the builder's rules
(AGENTS.md) say a walk that already reaches the code goes on and a new test file is the exception; the builder of a fault
then either breaks its rules or the lock holds a test the suite did not need. The box now reads:
`- [ ] an existing walk goes on to reproduce the fault, a new test only where no walk reaches it: it fails at the base and
passes with the fix` (one line in the spec text).

## Acceptance
- [x] Test first: the existing walk `tests/test_build.py::test_a_round_builds_in_the_tree_and_its_commit_reaches_the_hosts_repository`
  goes on. Its first prompt and its prompt with a brief (`first` and `later`) each hold
  `This round is cut at 30 minutes: commit what stands before then.` exactly once, after the spec's path in the first and
  after the brief in the later one. It fails at the base (no prompt names the clock), then passes.
- [x] Test first: the existing walk `tests/test_fault_specs.py::test_a_kit_stop_becomes_one_ready_fault_spec_and_its_shape_again_adds_none`
  goes on: the fault spec it reads from main holds `an existing walk goes on to reproduce the fault` under
  `## Acceptance` and nowhere the words `a new test reproduces`. It fails at the base, then passes.
- [x] tests/test_build.py, tests/test_fault_specs.py, tests/test_fault_take.py and tests/test_plan_faults.py pass.

## Inputs
- what: the build prompt, the limit a round is cut at, and the text of a fault spec
- from: rudnik/build.py, rudnik/role.py, rudnik/faults.py, tests/test_build.py, tests/test_fault_specs.py

## Files
- rudnik/build.py
- rudnik/faults.py
- tests/test_build.py
- tests/test_fault_specs.py
- tests/grants/398-a-builder-is-told-its-clock.txt

## Depends on
-

## Size
~8 lines of code, ~10 of test.

## Out of scope
The review's and the plan's clocks. The prompts the lock's mend sends. Sizing a round from the project's measured gate.
The words of a cut round's answer.
