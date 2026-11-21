# The gate spreads its units over idle boxes

## What
Split from 105-the-gate-spreads-its-units-over-idle-boxes, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/105-the-gate-spreads-its-units-over-idle-boxes on GitHub: reuse what holds.

The runner half of spec 105, in a new module plugins/workers/rudnik_workers/spread.py, built on spec 117's parts.py (`clear`, `post`, `answers`; it waits for 117). Do not edit rudnik_workers/__init__.py or parts.py. Ported from the private kit's spread gate. Its proven rules: busy or silent boxes make the gate slower, never skip units. Every part no box answers in time runs on the asking box. The asker runs one part itself while the others are out. A suite too small to split runs whole.

- **Entry point.** A new fragment plugins/workers/pyproject.toml.d/118-the-gate-spreads-units-over-idle-boxes.toml adds `[project.entry-points."rudnik.runners"]` `workers = "rudnik_workers.spread"`: the module, not `:run`, because rudnik/gate.py calls `entry.load().run(project, spec, merge, base, check)` (spec 103). spread.py defines that module-level `run`.
- **Settings.** Read `[workers]` from `.rudnik.toml` at origin/main. `units` must be a non-empty string (a glob). `parts` is 4 when absent; otherwise it must be an int that is not a bool and is at least 2. Any other `units` or `parts` (a wrong type, 0, 1, a negative number) is treated like no `units`: the whole check runs here. Nothing ever takes a modulo by a value below 2.
- **Units.** Read the merge's paths with `git ls-tree -r -z --name-only <merge>`, split on NUL, without stripping. Do not use the `_git` helper in `__init__`, which strips. Keep the paths that match the glob with `fnmatch`, and sort them. The runner returns `check(())` (the whole check here) in any of these cases: there is no valid `units`/`parts` (above); any matching path does not fullmatch `[A-Za-z0-9_][A-Za-z0-9_./-]*`; there are fewer units than 2*parts; or the spec text has a `## Needs` section. In each of these cases it first calls `parts.clear(project, claim)` whenever the claim is a valid name. The claim is the feature's claim, read from its status.
- **Split and post.** Unit i goes to part i % parts. The runner calls `clear`, then `post` for parts 1..parts-1 (keeping the oids it returns), then runs part 0 here through `check(part0)`.
- **Join.** Every POLL_SECONDS (10) it calls `answers`. A part is unanswered until `answers` gives it a counted done line. spec 117 returns no line both for a done that does not count and for no done at all; this runner treats the two cases the same. The runner runs a part here (`check(its units)`), at most once per part, in three cases. (a) The part has no taken ref UNTAKEN_SECONDS (60) after posting. (b) The part is taken but still unanswered once the gate's minutes have passed since posting. Read those minutes from `limits.gate.minutes` with the default rudnik/gate.py uses, through a module-level `taken_seconds()` the test can shorten. (c) The part's counted line starts `cannot`. POLL_SECONDS and UNTAKEN_SECONDS are module constants so the test can shorten them.
- **Which line is final.** A part's line is final once it has one of two things. Either the part was run here, and the local run's line is final: no remote answer read before or after replaces it. Or it has a counted remote line that starts `green` or `red`: a remote `green` or `red` is never rerun or replaced. A counted remote `cannot` is not final: it triggers the local run in (c), and the local line replaces it. The join ends when every part has a final line.
- **One line.** This is built from the final lines only. Any final line starting `cannot` makes the answer that line, the first such in part order. Else the first `red` in part order makes the answer `red part <n>: <rest>`. Else the answer is `green`, but only when every final line is exactly `green`. Else it is `cannot part <n> gave no gate line` for the first part whose line is none of these. So a local red is never overwritten by a late remote green. A remote cannot followed by a local green counts as green.
- **Cleanup.** `clear(project, claim)` runs in a finally block, whatever the answer.
- Keep the test's walk within cyclomatic complexity 15: split the cases into helpers.

## Acceptance
- [x] Test first: `tests/test_workers_spread.py::test_the_gate_spreads_its_units_and_joins_one_line`. The project's `.rudnik.toml` names eight unit files and sets `parts = 2`. The runner is loaded through its `rudnik.runners` entry point and called as rudnik/gate.py calls it (`.load().run(...)`), with a recording `check`. Cases:
  - With a second home ticking as an idle box: the runner's own check sees four units, the other home's child sees the other four, and the answer is `green`.
  - With no other box: check is called twice and together sees all eight units.
  - A far part answered `red ...`: the answer starts `red part 1:`.
  - A far part answered `maybe`: that part is run here once `taken_seconds()` passes (shortened by the test), and `maybe` never makes the answer green by itself.
  - A far part answered `cannot ...` whose local rerun is green: the answer is `green`.
  - A stale `done` of the claim present before the run: it is deleted and not counted.
  - Three units in the tree, a matching unit whose name holds a space, `parts = 1`, or a spec with a `## Needs` section: check is called once with no units.
  - After every case: no part, taken or done ref of the claim is on the remote.
  On the code as it is the test fails.
- [x] `just check` is green.

## Files
- plugins/workers/rudnik_workers/spread.py
- plugins/workers/pyproject.toml.d/118-the-gate-spreads-units-over-idle-boxes.toml
- tests/test_workers_spread.py

## Depends on
- 103-a-plug-in-runs-the-gates-check
- 104-an-idle-box-answers-a-gate-part
- 117-117-a-gate-part-is-posted-and-its-answer-read
