# The analysers plug-in blocks only new findings

## Size: ~200 lines
Bounded growth: the core does not change; the plug-in package is at most 250 lines, its tool table one entry.

## What
After this, a project with the analysers plug-in installed has its branch read by static analysers before the review, and only
a finding the branch added, of a rule that names a flaw by definition, sends it back. It is rudnik-review's first part,
ported from the private kit's analysis. Its proven rules: no baseline file and no "clean the whole file you touched" (that
rule cost 38 extra build rounds in one day, 20 Oct 2026); a finding is matched by what it says, not by its line number, so an
edit above an old finding leaves it old; only rules that name a flaw by definition block (9 Nov 2026), every other finding is a
note the reviewer reads; a tool that is missing or crashes is never a red.

- **The package.** `plugins/analysers/`: a `pyproject.toml` (distribution `rudnik-analysers`, standard library only, requires
  `rudnik`) whose `[project.entry-points."rudnik.judges"]` names `analysers = "rudnik_analysers"`, and the package
  `rudnik_analysers` whose `judge` follows spec 89's contract. It imports the core and writes none of the core's files. This
  is how every plug-in in `plugins/` is laid out; it installs with `uv tool install --force <checkout> --with
  <checkout>/plugins/analysers`, said in the module's docstring.
- **The tools** are a table, `rudnik_analysers/tools.toml`, one `[<tool>]` entry each: `command` (words, `{files}` stands for
  the files), `files` (globs), `reader` (the name of a function in the package that turns the tool's output into findings) and
  `blocks` (rule codes; `*` means every rule). The user's `[analysers.<tool>]` tables in config.toml lay over it
  (`conf.merge`). It ships `ruff`: `ruff check --output-format json --no-fix --no-cache --exit-zero {files}`, files `*.py`
  and `*.pyi`, blocks `F401`, `F811`, `F821`, `F841` (unused import, redefined, undefined name, unused variable).
  `--no-cache` is there because spec 89's judge must not write `tree`, and ruff writes `.ruff_cache` by default.
- **Where a tool runs.** Each run has a root: `tree` for the head, and for the base a scratch directory outside `tree` that
  `git -C <tree> archive <base>` is unpacked into (reading the repository only; a `git worktree add` would write `tree`'s
  `.git`), removed when the judge returns. The tool runs with the root as its working directory and `{files}` as paths
  relative to it. The judge writes nothing under `tree`.
- **A finding** is (tool, rule, path, symbol, text, message, line). `path` is the reported file made relative to its run's
  root, POSIX-style (the reader resolves an absolute or a relative filename against the root, so ruff's absolute filenames
  in the two roots name the same path). `symbol` is the nearest line above the finding with less indentation that starts
  with `def `, `class ` or `async def ` (the whole line stripped, or empty at top level; the same rule reads both roots, so
  it need not be exact), `text` the finding's line with runs of whitespace folded to one space, both read from the file in
  that run's root.
- **New** is decided one for one. The judge runs each tool on the files `git diff --name-only base head` lists that match its
  globs and still exist at the head, in `tree`. Then, only for files where the head has findings and that exist at `base`
  (`git -C <tree> cat-file -e <base>:<path>`), it runs the tool on those files in the base root; a clean head, or one whose
  findings are all in files the branch added, costs one run. Every finding in a file absent at `base` is new. A head finding
  is old when a base finding not yet paired has the same (tool, rule, path, symbol, text); then, for those left, the same
  (tool, rule, path, symbol, message). The rest are new.
- **What it answers.** A new finding whose rule is in its tool's `blocks` is a blocking line,
  `<path>:<line> ANALYSER <tool> <rule> <message>`. Every other new finding is a note in the same shape, at most 20 notes, the
  first finding of each rule before any repeat (one busy rule filled all 20 in the private kit, 11 Nov 2026).
- **A tool that cannot run** (not on PATH, over 300 s, or output its reader cannot read) gives no findings and one note:
  `analyser <tool> could not run: <why>`. It never blocks. When only the base run fails, the head's findings for that tool
  are dropped too (old and new cannot be told apart) and the same note is given. A tool runs on the box, on code it reads
  and never executes.

## Acceptance
- [x] Test first: `tests/test_analysers.py::test_only_a_finding_the_branch_added_blocks`. It installs the plug-in with
  `kit.plugin("analysers", ...)`, a new helper in tests/kit.py built on `kit.package` that reads the entry points from
  `plugins/<name>/pyproject.toml` and puts `plugins/<name>` on the path. A stand-in `ruff` on PATH prints ruff's JSON shape
  (`code`, `message`, `filename` as an absolute path, `location.row`) for each line holding a `# <CODE>` marker. In a git
  repo, the base has an old `# F401` finding; the head adds two lines above it, a new `# F401` line inside a new function, a
  new `# E501` line, and a new file holding a `# F841` line. The test checks that `judge` returns exactly two blocking lines,
  naming the new F401 and the new file's F841, and one note, naming E501; that `tree` has no new or changed file after the
  judge (`git status --porcelain --ignored` is as before); that the entry point is found in the `rudnik.judges` group; that
  with no `ruff` on PATH it returns no blocking line and the `could not run` note; and that a ruff that prints no JSON gives
  the same. On the code as it is the test fails.
- [x] `just check` is green.

## Files
- plugins/analysers/pyproject.toml
- plugins/analysers/rudnik_analysers/__init__.py
- plugins/analysers/rudnik_analysers/tools.toml
- tests/kit.py
- tests/test_analysers.py

## Depends on
- 89-a-plug-in-judges-the-branch-before-the-review
