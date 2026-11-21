# The gate spreads its units over idle boxes

## Size: ~150 lines
Bounded growth: the core does not change; the workers plug-in grows by at most 150 lines.

## What
Re-cut by 110-split-pyproject-toml (chain split): whatever this spec adds to plugins/workers/pyproject.toml goes into plugins/workers/pyproject.toml.d/105-the-gate-spreads-its-units-over-idle-boxes.toml, a new file; that is the file the text below means.
After this, a project that names its test units has each gate split into parts, posted for idle boxes, and joined back into one
line, so a long check takes the time of its slowest part. The near half of spreading; spec 104 answers the parts. Ported from the
private kit's spread gate. Its proven rules: busy or silent boxes make the gate slower, never skip units (2 Nov 2026): every part
no box answers in time runs on the asking box; the asker runs one part itself while the others are out; a suite too small to
split runs whole.

- The workers plug-in gains a `rudnik.runners` entry point `workers` (spec 103).
- **Units.** The project's `.rudnik.toml` at origin/main may hold `[workers] units = "<glob>"` (e.g. `"tests/test_*.py"`) and
  `parts` (default 4, at least 2). The units are the paths of the merge's tree, read unquoted with
  `git ls-tree -r -z --name-only <merge>`, that match the glob (`fnmatch`), sorted. The core hands units to the check as one
  space-joined `RUDNIK_ONLY`, so a unit must be a plain name: it fullmatches `[A-Za-z0-9_][A-Za-z0-9_./-]*`. The runner
  returns `check(())`, the whole check here as today, when there is no `units`, when any matching path is not a plain name
  (it could not be sent whole), when there are fewer units than twice `parts`, or when the spec has a `## Needs` section (it may
  need a device another box lacks; spec 108).
- **Split.** Unit `i` goes to part `i % parts`. Recorded durations are not used yet; out of scope here.
- **Post.** First the runner deletes every `part`, `taken` and `done` ref of the claim already on the remote: a child of an
  earlier run may push its `done` after that run's cleanup, and no such ref may be read or block this run. Then parts 1 to
  `parts - 1` are pushed as spec 104's `part` refs, `<x>` = `<claim>-<n>` with the feature's claim (read from its status) and
  the merge pushed with them; the runner keeps each part commit's oid. Part 0 runs here at once, through `check(part0)`.
- **Join.** Then the runner fetches the `taken` and `done` refs every 10 s. A part's `done` counts only when its JSON's `part`
  is the oid this run posted for it and its `line` is a gate line by spec 103's rule (first word exactly `green`, `red` or
  `cannot`; a `green` line is the word alone). The runner runs here, after its own part, every part that has no `taken` ref 60 s
  after it was posted, every part taken but with no counted `done` when the gate's minutes have passed since it was posted, and
  every part whose `done` does not count or whose line starts `cannot`. Each part runs here at most once; a part run here has
  that run's line as its line, else its counted `done` line is. The 10 s and the 60 s are module constants, so the walk can make
  them short.
- **One line.** Any part's line starting `cannot` makes the answer that line; else the first `red` line in part order, as
  `red part <n>: <rest of its line>`; else `green` only when every part's line is exactly `green`. Anything else, which the
  rules above should never leave, answers `cannot part <n> gave no gate line`.
- **Cleanup.** The runner deletes every `part`, `taken` and `done` ref of the claim before it returns, whatever the answer,
  part refs first, so a child that has not yet answered sees its part gone and pushes nothing (spec 104). A `done` a child still
  pushes after that is removed by the next run's Post step and never counted: its `part` oid is not one that run posted.

## Acceptance
- [ ] Test first: extend `tests/test_workers.py::test_a_gate_part_goes_to_an_idle_box_and_its_answer_comes_back` with a project
  whose `.rudnik.toml` names eight unit files and `parts = 2`, and the runner called as the gate calls it, with a recording
  `check`. With a second home ticking as an idle box, the runner's own `check` sees four units and the other home's child the
  other four, and the answer is `green`. With no other box, the runner's `check` is called twice, together seeing all eight
  units. A far part answered `red ...` makes the answer start `red part 1:`; a far part answered `maybe` (no gate line) is run
  here and never makes the answer `green` by itself. A stale `done` ref of the claim on the remote before the run is deleted and
  not counted. With three units in the tree, a matching unit whose name holds a space, or a spec with a `## Needs` section,
  `check` is called once with none. No `part`, `taken` or `done` ref of the claim is left on the remote. On the code as it is the
  new cases fail.
- [ ] `just check` is green.

## Files
- plugins/workers/pyproject.toml.d/105-the-gate-spreads-its-units-over-idle-boxes.toml
- plugins/workers/rudnik_workers/__init__.py
- tests/test_workers.py

## Depends on
- 103-a-plug-in-runs-the-gates-check
- 104-an-idle-box-answers-a-gate-part
