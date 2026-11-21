# A plug-in runs the gate's check

## Size: ~40 lines
Bounded growth: rudnik/gate.py grows by at most 30 lines.

## What
Re-cut by 109-split-plugins-md (chain split): whatever this spec adds to docs/plugins.md goes into docs/plugins.md.d/103-a-plug-in-runs-the-gates-check.md, a new file; that is the file the text below means.
After this, one installed plug-in may run a feature's gate check its own way, for instance spread over other boxes, and the core
still judges its answer as a gate's line. The workers plug-in needs it: the gate today runs the whole check in one container on
the box that holds the feature, and a tick cannot reach inside a gate. The private kit's gate spreads its tests from inside its
own gate step for the same reason.

- `cli.PLUGIN_RUNNERS = "rudnik.runners"`. An entry point resolves to a module or object with
  `run(project_name: str, spec: str, merge: str, base: str, check: Callable[[Sequence[str]], str]) -> str`. `check(units)` is
  the core's own `gate.check` (spec 93) of this merge on this box, its `only` the given units (none: the whole check); the
  runner returns a gate line.
- When exactly one runner is installed, `gate._judge` calls it instead of calling `check` itself; with none it behaves exactly as
  now. With two or more the gate's line is `cannot two gate runners are installed: <a>, <b>` (packages sorted), and nothing runs.
- A runner that fails to load, raises, or returns anything but a string makes the gate's line
  `raised runner <package> <entry name>: <error>`: a gate that gave no verdict, never green (the core counts it as `no-verdict`).
- The runner's string is normalised before anything reads it: leading and trailing whitespace is stripped, and its first word
  is everything up to the first whitespace character of any kind (space, tab, newline). The normalised line is the gate's line.
  A first word that is not exactly `green`, `red` or `cannot`, an empty line, or a `green` line with anything after the word
  is the same fault as above. So `"green\n"` answers `green`; `"green ok"` and `"Green"` are faults.
- `gate.run` takes the recorded verdict as the line's first word by that same rule (`line.split(maxsplit=1)[0]`, not a split on
  a literal space), so the verdict `steps`, `loop` and `land` read is always exactly `green`, `red`, `cannot` or the fault's
  `raised`, whoever wrote the line.
- docs/plugins.md gains a `rudnik.runners` paragraph.

## Acceptance
- [x] Test first: extend `tests/test_gate.py::test_the_gate_judges_the_branch_merged_with_main_as_it_is_now` with a runner
  package made by `kit.package` that calls `check` on one unit and returns its line: the gate answers that line and the check saw
  `RUDNIK_ONLY` set to the unit. A runner that returns `"green\n"` makes the line exactly `green` and the record's verdict exactly
  `green`; one that returns `maybe` makes the line start `raised runner `; two runner packages make it start
  `cannot two gate runners`. On the code as it is the new cases fail.
- [x] `just check` is green.

## Files
- rudnik/gate.py
- rudnik/cli.py
- docs/plugins.md.d/103-a-plug-in-runs-the-gates-check.md
- tests/test_gate.py

## Depends on
- 93-a-plug-in-checks-any-commit-as-the-gate-does
- 89-a-plug-in-judges-the-branch-before-the-review
