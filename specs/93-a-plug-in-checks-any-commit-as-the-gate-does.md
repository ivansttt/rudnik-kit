# A plug-in checks any commit as the gate does

## Size: ~60 lines
Bounded growth: rudnik/gate.py, rudnik/build.py and rudnik/sandbox.py together grow by at most 30 lines; the gate's own path
moves onto the new function, so nothing is duplicated.

## What
Re-cut by 109-split-plugins-md (chain split): whatever this spec adds to docs/plugins.md goes into docs/plugins.md.d/93-a-plug-in-checks-any-commit-as-the-gate-does.md, a new file; that is the file the text below means.
After this, a plug-in can run the project's check on any commit of its repository. The commit is set up with the network,
checked with none, on the project's own image, exactly as the gate does, and the plug-in gets the gate's one line back. The
night, the lock and the workers plug-ins each need this. The night checks main and the landings before it, the lock proves
its tests fail on the code as it is, and a worker checks a part of a gate. Today the clone, the set-up and the check sit in
private gate functions that take a feature, so a plug-in would have to copy them. The private kit has one check runner for
all of these, and so should the core.

- `gate.check(project_name: str, repo: Path, commit: str, base: str, folder: Path, only: Sequence[str] = ()) -> str`:
  - `folder` is the caller's and must lie inside `<state folder>/<project_name>/`, as every plug-in's own folder does
    (`night/`, `lock/<spec>/`, `workers/`). A folder anywhere else answers `cannot <folder> is not inside <state
    folder>/<project_name>`. Nothing is cloned or run, and no `ValueError` from the sandbox ever escapes `check`.
  - It clones `repo` at `commit` into `folder/tree` (as `_clone` does now, with the repository as a parameter instead of a
    feature) and sets it up into `folder/deps`, with the set-up's output in `folder/setup.log`.
  - It runs the project's check with `RUDNIK_BASE=base` and `RUDNIK_CHANGED` from `changed(repo, base, commit)`. The
    check's output goes to `folder/gate.log`.
  - It answers the gate's line: `green`, `red ...`, `red out of time ...` or `cannot ...`. A `sandbox.Cannot` becomes
    `cannot <its line>`, as now.
  - It removes `folder/tree` when it returns and keeps `folder/deps`.
- `only`, when given, is passed to the check as `RUDNIK_ONLY`, the units joined by one space. With no units the variable is
  not set.
- The body of the check lives in one private function of `gate`. That function takes the tree, the deps, the set-up log and
  the check log. `check` calls it with the paths above. `gate._judge` calls it on the feature's repository and merge, with
  the feature's `deps/gate`, `work/setup.log` and `work/gate.log` as now. A feature's gate behaves exactly as before.
- The project's image: `sandbox.run` gains a keyword `project: str | None = None`. When it is given, the run takes that
  project's image, picked exactly as `_image` picks it now for a tree under `<state>/<project>/features/`. When it is not
  given, the image is found from the tree's path, as now. Both the set-up and the check pass `project=project_name`, so
  a check in `<state>/<project>/night/` runs on the same image as that project's feature gate. No other caller of
  `sandbox.run` changes.
- `build.install(project_name: str, tree: Path, deps: Path, log: Path) -> str | None` holds the body of today's
  `build.setup`, which needs no feature, and passes `project=project_name` to the sandbox. `build.setup(f, tree, deps)`
  keeps its signature and becomes the call `install(f.project, tree, deps, f.work / "setup.log")`. Its callers (the build
  round, tests/test_build.py, tests/test_tree.py, tests/real/test_real.py) do not change.
- docs/plugins.md gains one paragraph. A plug-in that needs a verdict calls `gate.check` with a folder inside its project's
  state folder. The check's `RUDNIK_ONLY` is a request a project's check may honour (the core's own `just check` does).

## Acceptance
- [x] Test first: extend `tests/test_gate.py::test_the_gate_judges_the_branch_merged_with_main_as_it_is_now` with calls of
  `gate.check` in a folder under `<state folder>/<project>/`:
  - On the remote's main head it answers `green`, leaves `folder/deps` and removes `folder/tree`.
  - On a commit whose check fails it answers a line starting `red`.
  - With `only=("a", "b")` the check sees `RUDNIK_ONLY=a b` (the test's check prints it to the log).
  - With a folder in the test's tmp_path outside the state folder it answers a line starting `cannot`, and no `tree` is
    made there.

  On the code as it is the new cases fail.
- [x] Test first: extend `tests/test_gate.py::test_the_gate_installs_anew_with_the_network_and_checks_without` (fake
  runtime). After its present assertions, main gains a `from` in the project's settings, the machine settings record an
  image built from that base for the project, and `gate.check` runs in `<state folder>/<project>/night/`. Both of its
  containers, set-up with the network and then the check with none, run that project's image tag, not the default image.
  On the code as it is this case fails.
- [x] The existing gate tests (`tests/test_gate.py`, `tests/test_gate_edges.py`) and `tests/test_tree.py` pass with their
  present assertions unchanged.
- [x] `just check` is green.

## Files
- rudnik/gate.py
- rudnik/build.py
- rudnik/sandbox.py
- docs/plugins.md.d/93-a-plug-in-checks-any-commit-as-the-gate-does.md
- tests/test_gate.py
