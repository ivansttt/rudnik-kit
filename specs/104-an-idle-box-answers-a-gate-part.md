# An idle box answers a gate part

## Size: ~150 lines
Bounded growth: the core does not change; plugins/workers/rudnik_workers/ is at most 150 lines after this spec.

## What
Re-cut by 110-split-pyproject-toml (chain split): whatever this spec adds to plugins/workers/pyproject.toml goes into plugins/workers/pyproject.toml.d/104-an-idle-box-answers-a-gate-part.toml, a new file; that is the file the text below means.
After this, a box with the workers plug-in that has nothing running picks up a part of another box's gate from the project's
remote, checks it, and puts its answer back on the remote. It is the far half of spreading a gate; spec 105 is the near half.
In the core, boxes share only the remote, so a part travels as refs. The remote refuses a second push of the same ref, and that settles who takes
a part, as it does for a claim. Ported from the private kit's far gate part. Its proven rules: a box lends its cores only when idle; a part
is checked exactly as the gate checks it, on the same merge and the same main, told its units; a tick never waits, so the check runs in a child.

- **The package.** `plugins/workers/`. Spec 110 makes its pyproject.toml (distribution `rudnik-workers`, entry points assembled
  from `pyproject.toml.d/`) and its hatch_build.py, and teaches `kit.plugin` to read the fragments. This spec adds the fragment
  above, with a `rudnik.ticks` entry point `workers` and a `rudnik.verbs` entry point `workers`, and the package
  `rudnik_workers`. The plug-in's own state is `<state folder>/<project>/workers/`.
- **A part** `<x>` (`<claim>-<n>`) is three refs on the project's remote:
  - `refs/rudnik/part/<x>`: a commit whose tree is the merge's tree and whose parent is the merge. Its message is one JSON object:
    `asker` (box), `units` (a list of strings), `base` (the main the gate merged), `at`;
  - `refs/rudnik/taken/<x>`: an empty-tree commit with no parent, JSON `box`, `at`, pushed by the box that takes it;
  - `refs/rudnik/done/<x>`: the same shape, JSON `box`, `part` (the oid of the part commit it checked), `line` (the gate's line),
    `seconds`. An answer counts only for the part commit it names: a reader (spec 105) takes a `done` ref only when its `part`
    equals the oid of the `part` ref it posted, and treats any other as no answer.
- **Idle** means no feature of any project on this box has a `child` in its status, and no part child of this plug-in is running.
- **The tick**, on an idle box: lists `refs/rudnik/part/*` on the remote (`git ls-remote`), drops those with a `taken` ref,
  takes the oldest by `at` by pushing its `taken` ref with `--force-with-lease=<ref>:` (a refused push means another box has it),
  and starts the child `rudnik workers part <project> <x>` in its own process group, with its pid in the state folder. One part at a
  time on a box.
- **The child**:
  - It fetches the part's ref into the kit's clone (`project.main(project)`) and notes the part commit's oid.
  - It runs `project.fetch(project)`. If origin/main is then not the part's `base`, the answer is
    `cannot main moved: <base> is not origin/main`. The reason: the check command and its set-up are read from origin/main
    (`project.settings`), so only a box whose main is the asker's base runs the asker's check.
  - Otherwise the answer is `gate.check(project, project.main(project), <part oid>, base, <state>/<project>/workers/<x>, only=units)`.
  - Before it pushes, it lists the remote's `part` ref again. If the ref is gone or names another commit, the asker has moved
    on: the child pushes nothing and exits 0.
  - Otherwise it pushes the `done` ref with `--force-with-lease=refs/rudnik/done/<x>:`, so it never overwrites an answer. A push
    that fails is tried again three times; the child then exits 1, and the asker runs the part itself (spec 105).
  - It removes `<state>/<project>/workers/<x>/tree` whatever happens; gate.check does this.
- `rudnik workers` prints the parts on each project's remote, one line each: `<x> <asker> <units count> <free, taken by <box>,
  or done: <first word of line>>`.

## Acceptance
- [x] Test first: `tests/test_workers.py::test_a_gate_part_goes_to_an_idle_box_and_its_answer_comes_back`. The plug-in is installed
  with `kit.plugin("workers", ...)`, with two homes on the test kit's remote and a check that prints `RUDNIK_ONLY` to its log. A part
  ref with two units and `base` set to the remote's main is pushed by hand. The walk checks that:
  - a home with a feature whose status has a `child` takes nothing;
  - of two idle homes that tick, exactly one pushes `taken`;
  - that home's child pushes a `done` ref whose line is `green`, whose `part` is the part commit's oid, and whose check saw both units;
  - a part whose check fails gets a `done` line starting `red`;
  - a part whose `base` is not the remote's main gets a `done` line starting `cannot`.
  On the code as it is, the walk fails.
- [x] `just check` is green.

## Files
- plugins/workers/pyproject.toml.d/104-an-idle-box-answers-a-gate-part.toml
- plugins/workers/rudnik_workers/__init__.py
- tests/test_workers.py

## Depends on
- 90-the-analysers-plug-in-blocks-only-new-findings
- 93-a-plug-in-checks-any-commit-as-the-gate-does
- 110-split-pyproject-toml
