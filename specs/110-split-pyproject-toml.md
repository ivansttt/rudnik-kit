# Split plugins/workers/pyproject.toml into one fragment per feature

## Size: ~70 lines
Bounded growth: the core does not change; plugins/workers/hatch_build.py is at most 50 lines, tests/kit.py grows by at most 10.

## What
Specs 104, 105 and 106 each add entry points to the workers plug-in. If they all edit one pyproject.toml, only one can land per round. After this spec, each spec adds its own fragment file, and the build puts the fragments together, so they can land together. Nothing on main has `plugins/` yet, so this spec creates the start of the workers package: its pyproject.toml and the assembly. It has no entry points of its own and no fragment, so there is nothing to move.

- **plugins/workers/pyproject.toml**: distribution `rudnik-workers`, version `0.1.0`, `requires-python = ">=3.11"`, dependencies `["rudnik"]`, built with hatchling as the root pyproject.toml is (`[build-system] requires = ["hatchling>=1.27"]`), wheel packages `["rudnik_workers"]` (spec 104 writes the package). It has no `[project.entry-points]` table. It lists `dynamic = ["entry-points"]` and turns on the custom metadata hook (`[tool.hatch.metadata.hooks.custom]`), so hatchling loads `plugins/workers/hatch_build.py` at every build: a wheel, an editable install, `uv tool install --with <checkout>/plugins/workers`.
- **A fragment** is `plugins/workers/pyproject.toml.d/<spec>.toml`. It uses the same format as a pyproject.toml's entry points: one or more `[project.entry-points."<group>"]` tables of `name = "module:attr"` lines, and nothing else. pyproject.toml.d/README.md says this in three lines. Only `*.toml` files are fragments.
- **The assembly** is `entry_points(root)` in plugins/workers/hatch_build.py, standard library only (`tomllib`). It reads every `<root>/pyproject.toml.d/*.toml` in file-name order and returns `{group: {name: value}}`. If two fragments give the same name in one group, it raises `ValueError` naming the group, the name and both files, so the build fails. A fragment that has anything outside `project.entry-points` raises the same way, naming the file. The module's `CustomMetadataHook.update(self, metadata)` sets `metadata["entry-points"] = entry_points(self.root)`. This makes the assembled list the installed dist's `entry_points.txt`, which is what `importlib.metadata.entry_points` reads in rudnik/cli.py and rudnik/loop.py. Its hatchling import is wrapped in `try`/`except ImportError`, with `object` as the base class if hatchling is missing, so the test can load the module without hatchling.
- **The reader in the tests.** `kit.plugin(name, ...)` (spec 90) reads the entry points from `plugins/<name>/pyproject.toml`. When `plugins/<name>/pyproject.toml.d/` exists, it also loads that plug-in's hatch_build.py by path and adds `entry_points(plugins/<name>)` to them. Nothing else in tests/kit.py changes.

## Acceptance
- [x] Test first: `tests/test_split_pyproject_toml.py::test_a_fragment_reaches_the_installed_entry_points`. It copies plugins/workers to a tmp folder and adds two fragments: `a.toml` with a `rudnik.verbs` entry `alpha` and `b.toml` with a `rudnik.ticks` entry `beta`. It checks that `entry_points(<copy>)` returns both. It checks that `CustomMetadataHook.update`, called with `self.root` set to the copy, puts both under `metadata["entry-points"]`. It checks that after `kit.plugin` installs the copy, `importlib.metadata.entry_points(group="rudnik.verbs")` finds `alpha` and the `rudnik.ticks` group finds `beta`. It checks that a third fragment naming `alpha` in `rudnik.verbs` again raises `ValueError` naming `a.toml` and the new file. On the code as it is, the test fails.
- [x] plugins/workers/pyproject.toml has no `[project.entry-points` table and lists `entry-points` in `dynamic`; the same test reads it with `tomllib` and checks both.
- [x] `just check` is green.

## Files
- plugins/workers/pyproject.toml
- plugins/workers/hatch_build.py
- plugins/workers/pyproject.toml.d/README.md
- tests/kit.py
- tests/test_split_pyproject_toml.py

## Depends on
- 89-a-plug-in-judges-the-branch-before-the-review
- 90-the-analysers-plug-in-blocks-only-new-findings
